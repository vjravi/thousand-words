"""In-memory FIFO job queue with one running job, dedupe, on-disk cache, cancellation (ADR-0006 D1/D4).

Thread model: HTTP handlers (event loop thread) and the worker reader thread both call into JobManager;
all state is guarded by one re-entrant lock. Nothing here blocks for long while holding it.

Logs contain job id, kind, style_id, state, timings and error codes only — never message_hash.
"""

from __future__ import annotations

import logging
import os
import secrets
import shutil
import threading
import time
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from tw_server import files as F
from tw_server.config import Settings
from tw_server.engine_binding import PREVIEW_OUTPUTS, PRINT_OUTPUTS, EngineBinding
from tw_server.worker import WorkerSupervisor, known_failure_code

log = logging.getLogger("tw.jobs")

STAGE_MAP = {
    "load": "preparing",
    "diffuse": "diffusing",
    "upscale": "upscaling",
    "layout": "layout",
    "encode": "encoding",
}
_RANGES = {
    "preview": {"preparing": (0.0, 0.05), "diffusing": (0.05, 0.95), "encoding": (0.95, 1.0)},
    "print": {
        "preparing": (0.0, 0.02),
        "diffusing": (0.02, 0.40),
        "upscaling": (0.40, 0.80),
        "layout": (0.80, 0.90),
        "encoding": (0.90, 1.0),
    },
}
OUTPUTS = {"preview": PREVIEW_OUTPUTS, "print": PRINT_OUTPUTS}
TERMINAL = frozenset({"succeeded", "failed", "cancelled"})
MAX_TERMINAL_JOBS = 5000

FAILURE_MESSAGES = {
    "out_of_memory": "The render worker ran out of memory and was restarted.",
    "worker_crashed": "The render worker stopped unexpectedly and was restarted.",
    "weights_corrupt": "The model weights failed verification.",
    "timeout": "The job took too long.",
    "internal": "The render failed.",
}


def _rfc3339(t: float | None) -> str | None:
    if t is None:
        return None
    return datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class Unavailable(Exception):
    """Admission refused (HTTP 503). `code` is a contract error code."""

    def __init__(self, code: str, message: str, retry_after_s: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retry_after_s = retry_after_s


@dataclass
class Job:
    id: str
    kind: str
    style_id: str
    engine_version: str
    render_key: str
    _message_hash: str = field(repr=False)  # kept in memory only, for the worker; never logged/echoed
    state: str = "queued"
    stage: str | None = None
    engine_stage: str | None = None
    step: int | None = None
    steps: int | None = None
    progress: float = 0.0
    created_at: float = field(default_factory=time.time)
    started_at: float | None = None
    finished_at: float | None = None
    canonical: str = "unknown"
    error: dict | None = None
    files: list[dict] = field(default_factory=list)

    @property
    def hash8(self) -> str:
        return self._message_hash[:8]

    def public(self, queue_position: int | None) -> dict[str, Any]:
        eta = None
        if self.state == "running" and self.started_at and self.progress > 0.02:
            elapsed = time.time() - self.started_at
            eta = max(0, round(elapsed * (1.0 - self.progress) / self.progress))
        return {
            "id": self.id,
            "kind": self.kind,
            "state": self.state,
            "style_id": self.style_id,
            "engine_version": self.engine_version,
            "hash8": self.hash8,
            "queue_position": queue_position,
            "stage": self.stage,
            "step": self.step,
            "steps": self.steps,
            "progress": round(self.progress, 4),
            "eta_s": eta,
            "created_at": _rfc3339(self.created_at),
            "started_at": _rfc3339(self.started_at),
            "finished_at": _rfc3339(self.finished_at),
            "canonical": self.canonical,
            "error": self.error,
            "files": list(self.files),
        }


class JobManager:
    def __init__(self, settings: Settings, binding: EngineBinding) -> None:
        self.settings = settings
        self.binding = binding
        self.output_dir = settings.output_dir
        self._lock = threading.RLock()
        self._jobs: OrderedDict[str, Job] = OrderedDict()
        self._queue: deque[str] = deque()
        self._running: str | None = None
        self._active: dict[tuple[str, str], str] = {}  # (kind, render_key) -> job id (queued/running)
        self._kill_timer: threading.Timer | None = None
        self._killed_for_cancel = False
        self._load_failed = False
        self._stopping = False
        self.worker_state = "starting"  # starting | ready | busy | restarting
        self.weights_state = "verifying"  # missing | downloading | verifying | ready | error
        self.weights_progress: float | None = None
        self.output_writable = True
        self._supervisor = WorkerSupervisor(
            settings.engine_module, settings.weights_dir, settings.threads, self._on_event, self._on_exit
        )

    # ------------------------------------------------------------------ lifecycle
    def start(self) -> None:
        self._check_output_dir()
        self._supervisor.start()

    def stop(self) -> None:
        with self._lock:
            self._stopping = True
            if self._kill_timer:
                self._kill_timer.cancel()
        self._supervisor.stop()
        with self._lock:
            for jid in list(self._queue) + ([self._running] if self._running else []):
                self._cleanup_tmp(jid)

    def _check_output_dir(self) -> None:
        try:
            self.output_dir.mkdir(parents=True, exist_ok=True)
            probe = self.output_dir / f".tw-write-probe-{os.getpid()}"
            probe.write_bytes(b"")
            probe.unlink()
        except OSError:
            self.output_writable = False
            log.error(
                'output directory is not writable by uid %s. On Linux, add `user: "${UID}:${GID}"` '
                "to the app service in compose.yaml (or chown ./output to 1000:1000).",
                os.getuid() if hasattr(os, "getuid") else "?",
            )

    @property
    def canonical_label(self) -> str:
        # Self-check (verify-engine --quick) is not wired yet: "unknown" for the reference engine.
        return "unknown" if self.binding.is_reference_engine else "no"

    # ------------------------------------------------------------------ queries
    def queue_counts(self) -> dict[str, int | None]:
        with self._lock:
            return {"running": 1 if self._running else 0, "waiting": len(self._queue), "max_waiting": None}

    def get_public(self, job_id: str) -> dict | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return None if job is None else job.public(self._queue_position(job_id))

    def _queue_position(self, job_id: str) -> int | None:
        try:
            return self._queue.index(job_id) + 1
        except ValueError:
            return None

    def file_path(self, job_id: str, name: str) -> tuple[Path, dict] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None or job.state != "succeeded":
                return None
            entry = next((f for f in job.files if f["name"] == name), None)
            if entry is None:
                return None
            path = F.cache_dir(self.output_dir, job.engine_version, job.render_key) / name
        return (path, entry) if path.is_file() else None

    # ------------------------------------------------------------------ submit / cancel
    def submit(self, kind: str, message_hash: str, style_id: str) -> tuple[dict, bool]:
        """Returns (job dict, created_new_queued_job). Raises Unavailable for 503 cases."""
        rk = self.binding.render_key_hex(message_hash, style_id)
        with self._lock:
            existing = self._active.get((kind, rk))
            if existing:
                return self._jobs[existing].public(self._queue_position(existing)), False
            job = Job(
                id=secrets.token_hex(16),
                kind=kind,
                style_id=style_id,
                engine_version=self.binding.engine_version,
                render_key=rk,
                _message_hash=message_hash,
            )
            if self._try_complete_from_cache(job):
                self._remember(job)
                log.info("job %s %s style=%s state=succeeded (cache)", job.id, kind, style_id)
                return job.public(None), False
            if self.weights_state in ("missing", "downloading", "error"):
                raise Unavailable("weights_not_ready", "The model weights are not ready yet.", 5)
            if self.worker_state in ("starting", "restarting"):
                raise Unavailable("worker_starting", "The render worker is loading the model.", 5)
            if not self.output_writable:
                raise Unavailable("internal", "The output folder is not writable.")
            self._remember(job)
            self._queue.append(job.id)
            self._active[(kind, rk)] = job.id
            log.info("job %s %s style=%s state=queued", job.id, kind, style_id)
            self._dispatch()
            return job.public(self._queue_position(job.id)), True

    def cancel(self, job_id: str) -> dict | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            if job.state == "queued":
                self._queue.remove(job_id)
                self._finish(job, "cancelled")
            elif job.state == "running":
                job.state = "cancelling"
                self._active.pop((job.kind, job.render_key), None)
                self._supervisor.request_cancel()
                self._start_kill_timer(job_id)
                log.info("job %s state=cancelling", job_id)
            return job.public(self._queue_position(job_id))

    def _start_kill_timer(self, job_id: str) -> None:
        if self._kill_timer:
            self._kill_timer.cancel()
        t = threading.Timer(self.settings.cancel_kill_s, self._cancel_deadline, args=(job_id,))
        t.daemon = True
        self._kill_timer = t
        t.start()

    def _cancel_deadline(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if self._running != job_id or job is None or job.state != "cancelling":
                return
            log.warning(
                "job %s did not stop within %.0f s; killing worker", job_id, self.settings.cancel_kill_s
            )
            self._killed_for_cancel = True
        self._supervisor.kill()

    # ------------------------------------------------------------------ internals
    def _remember(self, job: Job) -> None:
        self._jobs[job.id] = job
        terminal = [jid for jid, j in self._jobs.items() if j.state in TERMINAL]
        for jid in terminal[: max(0, len(terminal) - MAX_TERMINAL_JOBS)]:
            del self._jobs[jid]

    def _cached_files(self, job: Job) -> list[dict] | None:
        d = F.cache_dir(self.output_dir, job.engine_version, job.render_key)
        names = OUTPUTS[job.kind]
        if not all((d / n).is_file() for n in names):
            return None
        return [F.file_entry(job.id, d / n, n, job.hash8, job.style_id, job.engine_version) for n in names]

    def _try_complete_from_cache(self, job: Job) -> bool:
        entries = self._cached_files(job)
        if entries is None:
            return False
        now = time.time()
        job.state, job.files, job.progress = "succeeded", entries, 1.0
        job.started_at = job.started_at or now
        job.finished_at = now
        job.canonical = self.canonical_label
        return True

    def _dispatch(self) -> None:
        if self._running or self.worker_state != "ready" or self._stopping:
            return
        while self._queue:
            job = self._jobs[self._queue.popleft()]
            # Another job may have produced these outputs while this one waited.
            if self._try_complete_from_cache(job):
                self._active.pop((job.kind, job.render_key), None)
                log.info("job %s state=succeeded (cache)", job.id)
                continue
            tmp = F.tmp_dir(self.output_dir, job.engine_version, job.id)
            shutil.rmtree(tmp, ignore_errors=True)
            tmp.mkdir(parents=True)
            if job.kind == "print":
                cached_base = F.cache_dir(self.output_dir, job.engine_version, job.render_key) / "base.png"
                if cached_base.is_file():  # same pixels either way; lets the engine skip diffusion
                    shutil.copyfile(cached_base, tmp / "base.png")
            job.state, job.started_at, job.stage = "running", time.time(), "preparing"
            self._running = job.id
            self.worker_state = "busy"
            self._killed_for_cancel = False
            log.info("job %s %s style=%s state=running", job.id, job.kind, job.style_id)
            self._supervisor.render(job.id, job.kind, job._message_hash, job.style_id, tmp)
            return

    def _finish(self, job: Job, state: str, code: str | None = None) -> None:
        job.state = state
        job.finished_at = time.time()
        job.canonical = self.canonical_label
        if state == "failed":
            code = known_failure_code(code or "internal")
            job.error = {"code": code, "message": FAILURE_MESSAGES[code]}
        if state == "succeeded":
            job.progress = 1.0
        self._active.pop((job.kind, job.render_key), None)
        took = (job.finished_at - job.started_at) if job.started_at else 0.0
        log.info("job %s state=%s%s took=%.1fs", job.id, state, f" code={code}" if code else "", took)

    def _end_running(self) -> None:
        self._running = None
        if self._kill_timer:
            self._kill_timer.cancel()
            self._kill_timer = None
        if self.worker_state == "busy":
            self.worker_state = "ready"
        self._dispatch()

    def _cleanup_tmp(self, job_id: str) -> None:
        job = self._jobs.get(job_id)
        if job is not None:
            shutil.rmtree(F.tmp_dir(self.output_dir, job.engine_version, job_id), ignore_errors=True)

    def _promote(self, job: Job, result: dict[str, str] | None, only_base: bool = False) -> None:
        tmp = F.tmp_dir(self.output_dir, job.engine_version, job.id)
        dest = F.cache_dir(self.output_dir, job.engine_version, job.render_key)
        dest.mkdir(parents=True, exist_ok=True)
        if result is None:
            result = {"base.png": str(tmp / "base.png")}
        for name, src in result.items():
            if name not in OUTPUTS["preview"] + OUTPUTS["print"]:
                continue
            if only_base and name != "base.png":
                continue
            src_p = Path(src)
            if not src_p.is_file():
                continue
            if src_p.resolve().parent == tmp.resolve():
                os.replace(src_p, dest / name)
            else:
                part = dest / f".{name}.part"
                shutil.copyfile(src_p, part)
                os.replace(part, dest / name)

    # ------------------------------------------------------------------ worker events
    def _on_event(self, gen: int, msg: tuple) -> None:
        kind = msg[0]
        with self._lock:
            if gen != self._supervisor.generation:
                return
            if kind == "load_progress":
                _, _stage, step, steps = msg
                self.weights_state = "verifying"
                self.weights_progress = (step / steps) if steps else None
            elif kind == "ready":
                self.worker_state, self.weights_state, self.weights_progress = "ready", "ready", 1.0
                log.info("worker ready")
                self._dispatch()
            elif kind == "load_failed":
                self._load_failed = True
                code = msg[1]
                self.weights_state = "missing" if code == "weights_missing" else "error"
                log.error("worker failed to load the engine: code=%s", code)
            elif kind in ("progress", "done", "cancelled", "failed"):
                self._on_job_event(msg)

    def _on_job_event(self, msg: tuple) -> None:
        kind, job_id = msg[0], msg[1]
        job = self._jobs.get(job_id)
        if job is None or self._running != job_id:
            return
        if kind == "progress":
            _, _, stage, step, steps = msg
            api_stage = STAGE_MAP.get(stage, job.stage)
            job.engine_stage, job.stage = stage, api_stage
            job.step, job.steps = (step, steps) if steps else (None, None)
            lo, hi = _RANGES[job.kind].get(api_stage, (job.progress, job.progress))
            frac = (step / steps) if steps else 0.0
            job.progress = max(job.progress, min(1.0, lo + (hi - lo) * frac))
            return
        try:
            if kind == "done":
                self._promote(job, msg[2])
                entries = self._cached_files(job)
                if job.state == "cancelling":
                    self._finish(job, "cancelled")  # outputs are complete, so they stay cached
                elif entries is None:
                    self._finish(job, "failed", "internal")
                else:
                    job.files = entries
                    self._finish(job, "succeeded")
            elif kind == "cancelled":
                self._promote_base_if_done(job)
                self._finish(job, "cancelled")
            elif kind == "failed":
                self._promote_base_if_done(job)
                self._finish(job, "cancelled" if job.state == "cancelling" else "failed", msg[2])
        finally:
            self._cleanup_tmp(job_id)
            self._end_running()

    def _promote_base_if_done(self, job: Job) -> None:
        # A finished base stays cached even if the print part is cancelled (api-contract §6).
        if job.kind == "print" and job.engine_stage in ("upscale", "layout", "encode"):
            self._promote(job, None, only_base=True)

    def _on_exit(self, gen: int, exitcode: int | None) -> None:
        with self._lock:
            if gen != self._supervisor.generation or self._stopping:
                return
            if self._load_failed:
                log.error("worker exited after a load failure; not restarting (fix weights, then restart)")
                return
            reason = WorkerSupervisor.classify_exit(exitcode)
            job_id = self._running
            if job_id:
                job = self._jobs[job_id]
                if self._killed_for_cancel or job.state == "cancelling":
                    self._promote_base_if_done(job)
                    self._finish(job, "cancelled")
                else:
                    self._finish(job, "failed", reason)
                self._cleanup_tmp(job_id)
                self._running = None
            if self._kill_timer:
                self._kill_timer.cancel()
                self._kill_timer = None
            log.warning("worker exited (exitcode=%s, %s); restarting", exitcode, reason)
            self.worker_state = "restarting"
        threading.Timer(0.5, self._respawn).start()

    def _respawn(self) -> None:
        with self._lock:
            if self._stopping:
                return
        self._supervisor.start()
