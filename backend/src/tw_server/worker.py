"""Render worker: one long-lived `spawn` subprocess that loads the Engine once (ADR-0006 D1).

Parent <-> child protocol over a multiprocessing Pipe (tuples, plain types only):
  parent -> child: ("render", job_id, kind, message_hash, style_id, out_dir) | ("shutdown",)
  child -> parent: ("load_progress", stage, step, steps) | ("ready",) | ("load_failed", code)
                   ("progress", job_id, stage, step, steps) | ("done", job_id, {name: path})
                   ("cancelled", job_id) | ("failed", job_id, code)
Cancellation uses a lock-free shared byte (RawValue) that the engine polls via should_cancel(). No
semaphore/lock is shared, so a SIGKILLed worker can never leave the server blocked on a held lock.

Privacy: the worker receives message_hash (never the message) and never logs it. Error messages from
the engine are not forwarded; only the stable error code is.
"""

from __future__ import annotations

import logging
import multiprocessing as mp
import signal
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

log = logging.getLogger("tw.worker")

_KNOWN_FAILURE_CODES = {"out_of_memory", "weights_corrupt", "worker_crashed", "internal", "timeout"}


# ---------------------------------------------------------------- child side (runs in the subprocess)


def _worker_main(conn: Any, cancel_flag: Any, engine_module: str, weights_dir: str, threads: int) -> None:
    # 1. Thread environment BEFORE torch / tw_engine is imported (ADR-0006 D4). Never from host CPU count.
    from tw_server.config import apply_thread_env

    apply_thread_env(threads)
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # Ctrl-C goes to the server; it shuts us down.

    try:
        import torch  # noqa: F401  (optional: absent with the test fake)
    except ImportError:
        torch = None
    if torch is not None:
        torch.set_num_threads(threads)
        try:
            torch.set_num_interop_threads(1)
        except RuntimeError:
            pass  # already set (engine import order); value is fixed by env anyway

    import importlib

    from tw_server.engine_binding import import_engine_class

    root = importlib.import_module(engine_module)
    Cancelled = root.Cancelled
    EngineError = root.EngineError
    Engine = import_engine_class(engine_module)

    def send(*msg: Any) -> None:
        conn.send(msg)

    def should_cancel() -> bool:
        return cancel_flag.value != 0

    try:
        engine = Engine(Path(weights_dir), threads=threads)
        engine.load(progress=lambda stage, step, steps: send("load_progress", stage, step, steps))
    except EngineError as exc:
        send("load_failed", _code(exc, "weights_corrupt"))
        return
    except MemoryError:
        send("load_failed", "out_of_memory")
        return
    except Exception:  # noqa: BLE001 - never forward exception text (could carry paths/user data)
        send("load_failed", "internal")
        return
    send("ready")

    while True:
        try:
            msg = conn.recv()
        except (EOFError, OSError):
            return
        if msg[0] == "shutdown":
            return
        if msg[0] != "render":
            continue
        _, job_id, kind, message_hash, style_id, out_dir = msg
        out = Path(out_dir)

        def progress(stage: str, step: int, steps: int, _job: str = job_id) -> None:
            send("progress", _job, str(stage), int(step), int(steps))

        try:
            if kind == "preview":
                path = engine.render_base(message_hash, style_id, out, progress, should_cancel)
                result = {"base.png": str(path)}
            else:
                paths = engine.render_print(message_hash, style_id, out, progress, should_cancel)
                result = {str(k): str(v) for k, v in paths.items()}
        except Cancelled:
            send("cancelled", job_id)
            continue
        except EngineError as exc:
            send("failed", job_id, _code(exc, "internal"))
            continue
        except MemoryError:
            send("failed", job_id, "out_of_memory")
            continue
        except Exception:  # noqa: BLE001
            send("failed", job_id, "internal")
            continue
        send("done", job_id, result)


def _code(exc: BaseException, default: str) -> str:
    code = getattr(exc, "code", None)
    return code if isinstance(code, str) and code.isidentifier() else default


# ---------------------------------------------------------------- parent side


class WorkerSupervisor:
    """Owns the worker process. Events are delivered to `on_event(generation, msg)` from a reader thread;
    process exit is delivered as `on_exit(generation, exitcode)`."""

    def __init__(
        self,
        engine_module: str,
        weights_dir: Path,
        threads: int,
        on_event: Callable[[int, tuple], None],
        on_exit: Callable[[int, int | None], None],
    ) -> None:
        self._ctx = mp.get_context("spawn")
        self._engine_module = engine_module
        self._weights_dir = str(weights_dir)
        self._threads = threads
        self._on_event = on_event
        self._on_exit = on_exit
        self._lock = threading.Lock()
        self._proc: Any = None
        self._conn: Any = None
        self._cancel: Any = None
        self.generation = 0
        self._stopping = False

    def start(self) -> int:
        with self._lock:
            self.generation += 1
            gen = self.generation
            parent_conn, child_conn = self._ctx.Pipe(duplex=True)
            cancel = self._ctx.RawValue("b", 0)
            proc = self._ctx.Process(
                target=_worker_main,
                args=(child_conn, cancel, self._engine_module, self._weights_dir, self._threads),
                name="tw-render-worker",
                daemon=True,
            )
            proc.start()
            child_conn.close()
            self._proc, self._conn, self._cancel = proc, parent_conn, cancel
        threading.Thread(target=self._reader, args=(gen, proc, parent_conn), daemon=True).start()
        log.info("worker started (generation %d)", gen)
        return gen

    def _reader(self, gen: int, proc: Any, conn: Any) -> None:
        while True:
            try:
                msg = conn.recv()
            except (EOFError, OSError):
                break
            try:
                self._on_event(gen, msg)
            except Exception:  # noqa: BLE001
                log.exception("error handling worker event %s", msg[0] if msg else "?")
        proc.join(timeout=10)
        try:
            conn.close()
        except OSError:
            pass
        if not self._stopping:
            self._on_exit(gen, proc.exitcode)

    def render(self, job_id: str, kind: str, message_hash: str, style_id: str, out_dir: Path) -> None:
        with self._lock:
            self._cancel.value = 0
            self._conn.send(("render", job_id, kind, message_hash, style_id, str(out_dir)))

    def request_cancel(self) -> None:
        with self._lock:
            if self._cancel is not None:
                self._cancel.value = 1

    def kill(self) -> None:
        with self._lock:
            proc = self._proc
        if proc is not None and proc.is_alive():
            log.warning("killing worker (generation %d)", self.generation)
            proc.kill()

    def stop(self, timeout: float = 5.0) -> None:
        self._stopping = True
        with self._lock:
            proc, conn = self._proc, self._conn
        if proc is None:
            return
        try:
            conn.send(("shutdown",))
        except (OSError, ValueError):
            pass
        proc.join(timeout)
        if proc.is_alive():
            proc.kill()
            proc.join(timeout)

    @staticmethod
    def classify_exit(exitcode: int | None) -> str:
        """SIGKILL from the kernel OOM killer is the common cause of a silent worker death."""
        if exitcode is not None and exitcode == -signal.SIGKILL:
            return "out_of_memory"
        return "worker_crashed"


def known_failure_code(code: str) -> str:
    return code if code in _KNOWN_FAILURE_CODES else "internal"


__all__ = ["WorkerSupervisor", "known_failure_code"]
