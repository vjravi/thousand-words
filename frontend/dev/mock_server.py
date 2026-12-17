#!/usr/bin/env python3
"""DEV ONLY — fake local server implementing API contract v0 (docs/architecture/api-contract.md) so the page
can be exercised without the backend/engine. Never part of dist/ or the Docker image.

- Rebuilds frontend/dist/server/ via build.py at start (and on GET / when src/ changed), then serves it.
- Strict request validation like the real server: JSON only, <= 1024 bytes, exactly the four fields,
  unknown fields -> 400. Host allow-list. No CORS. Logs nothing about requests.
- Jobs progress on timers; files are tiny fake PNG/PDF made from the render key (i.e. from the hash, never
  from a message, which the server never receives).

Usage:
  python3 frontend/dev/mock_server.py [--port 7860] [--speed 1.0]
      [--fail none|preview|print] [--oom] [--download] [--queue N] [--templates-index]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import secrets
import struct
import sys
import threading
import time
import zlib
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
FRONTEND = HERE.parent
sys.path.insert(0, str(FRONTEND))
import build  # noqa: E402  (frontend/build.py)

DIST = build.DEFAULT_OUT
ENGINE = "0.0.0-mock"
STYLES = [
    ("flow-field", "Flow Field"), ("color-field", "Color Field"), ("marbling", "Marbling"),
    ("ink-bloom", "Ink Bloom"), ("watercolor-wash", "Watercolor Wash"), ("geometric", "Geometric"),
    ("topographic", "Topographic"), ("stained-glass", "Stained Glass"), ("nebula", "Nebula"),
    ("crystalline", "Crystalline"), ("textile", "Textile"), ("iridescent", "Iridescent"),
]
STYLE_IDS = {s for s, _ in STYLES}
HASH_RE = re.compile(r"^[0-9a-f]{64}$")
ALLOWED = {"kind", "message_hash", "style_id", "engine_version"}
CSP = ("default-src 'self'; connect-src 'self'; img-src 'self' blob: data:; font-src 'self'; style-src 'self'; "
       "script-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".json": "application/json; charset=utf-8", ".woff2": "font/woff2", ".txt": "text/plain; charset=utf-8"}

ARGS = None
LOCK = threading.Lock()
JOBS: dict[str, dict] = {}
STARTED = time.time()
_src_stamp = None


def now_iso(t: float | None) -> str | None:
    return None if t is None else datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def render_key(h: str, style: str) -> bytes:
    return hashlib.sha256(b"hashprint/hp1/render\0" + bytes.fromhex(h) + b"\0" + style.encode() + b"\0" + ENGINE.encode()).digest()


# ---------- fake files ----------
def png(w: int, h: int, key: bytes, strip: int = 0) -> bytes:
    c1, c2 = key[0:3], key[3:6]
    rows = []
    for y in range(h):
        row = bytearray([0])
        for x in range(w):
            if strip and y >= h - strip:
                row += b"\xff\xff\xff" if not (h - strip + 8 < y < h - strip + 12 and 10 < x < w * 0.7) else b"\x33\x33\x33"
                continue
            t = ((x * 7 + y * 3) ^ key[(x // 16 + y // 16) % 32]) & 0xFF
            row += bytes(int(a + (b - a) * t / 255) for a, b in zip(c1, c2))
        rows.append(bytes(row))
    raw = zlib.compress(b"".join(rows), 6)
    def chunk(t: bytes, d: bytes) -> bytes:
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", raw) + chunk(b"IEND", b"")


def pdf(label: str) -> bytes:
    body = f"BT /F1 12 Tf 20 20 Td (MOCK {label}) Tj ET".encode()
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 576 720] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length " + str(len(body)).encode() + b" >>\nstream\n" + body + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>"]
    out, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    x = len(out)
    out += f"xref\n0 {len(objs)+1}\n0000000000 65535 f \n".encode() + b"".join(f"{o:010d} 00000 n \n".encode() for o in offs)
    return out + f"trailer << /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{x}\n%%EOF\n".encode()


def make_files(job: dict) -> None:
    key = render_key(job["hash"], job["style_id"])
    h8, st = job["hash"][:8], job["style_id"]
    specs = ([("base.png", 256, 256, 0, 300)] if job["kind"] == "preview" else
             [("screen.png", 256, 256, 0, 72), ("sheet-8x10.png", 240, 300, 60, 300), ("sheet-10x12.png", 250, 300, 50, 300),
              ("sheet-8x10.pdf", 0, 0, 0, 0), ("sheet-10x12.pdf", 0, 0, 0, 0)])
    files = {}
    for name, w, h, strip, dpi in specs:
        data = pdf(name) if name.endswith(".pdf") else png(w, h, key, strip)
        size = name.split("-", 1)[1].split(".")[0] if name.startswith("sheet") else name.split(".")[0]
        files[name] = {"data": data, "meta": {
            "name": name, "format": name.rsplit(".", 1)[1], "width": w or None, "height": h or None, "dpi": dpi or None,
            "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "url": f"/api/v0/jobs/{job['id']}/files/{name}",
            "download_name": f"tw_{h8}_{st}_{ENGINE}_{size}.{name.rsplit('.', 1)[1]}"}}
    job["files"] = files


# ---------- job timeline ----------
def plan(kind: str) -> list[tuple[str, float, int | None]]:
    if kind == "preview":
        return [("preparing", 0.8, None), ("diffusing", 4.0, 8), ("encoding", 0.5, None)]
    return [("preparing", 0.8, None), ("diffusing", 3.0, 8), ("upscaling", 3.0, 6), ("layout", 0.8, None), ("encoding", 1.0, None)]


def advance(job: dict) -> None:
    if job["state"] in ("succeeded", "failed", "cancelled"):
        return
    t = (time.time() - job["t0"]) * ARGS.speed
    q = job["queue_s"]
    if job["state"] == "cancelling":
        if t - job["cancel_t"] > 1.0:
            job.update(state="cancelled", finished_at=time.time(), stage=None)
        return
    if t < q:
        job.update(state="queued", queue_position=max(1, int((q - t) / 2) + 1))
        return
    job.update(state="running", queue_position=None, started_at=job["started_at"] or time.time())
    t -= q
    stages = plan(job["kind"])
    total = sum(d for _, d, _ in stages)
    acc = 0.0
    for name, dur, steps in stages:
        if t < acc + dur:
            frac = (t - acc) / dur
            job.update(stage=name, step=(max(1, int(frac * steps) + 1) if steps else None), steps=steps,
                       progress=round(t / total, 3), eta_s=round((total - t) / ARGS.speed, 1))
            fail_here = (ARGS.fail == job["kind"] or ARGS.oom) and name == "diffusing" and frac > 0.5
            if fail_here:
                code = "out_of_memory" if ARGS.oom else "internal"
                job.update(state="failed", finished_at=time.time(),
                           error={"code": code, "message": "Mock failure."})
            return
        acc += dur
    make_files(job)
    job.update(state="succeeded", stage=None, step=None, steps=None, progress=1.0, eta_s=0, finished_at=time.time())


def public(job: dict) -> dict:
    return {k: job.get(k) for k in ("id", "kind", "state", "style_id", "engine_version", "hash8", "queue_position", "stage",
                                    "step", "steps", "progress", "eta_s")} | {
        "created_at": now_iso(job["created"]), "started_at": now_iso(job["started_at"]), "finished_at": now_iso(job.get("finished_at")),
        "canonical": "unknown", "error": job.get("error"),
        "files": [f["meta"] for f in job.get("files", {}).values()] if job["state"] == "succeeded" else []}


def info() -> dict:
    t = (time.time() - STARTED) * ARGS.speed
    weights = {"state": "ready", "progress": 1.0, "bytes_done": 5_000_000_000, "bytes_total": 5_000_000_000}
    if ARGS.download and t < 12:
        p = round(t / 12, 3)
        weights = {"state": "downloading" if t < 10 else "verifying", "progress": p, "bytes_done": int(5e9 * p), "bytes_total": 5_000_000_000}
    d = {"api": "v0", "app_version": "0.0.0-dev", "mode": "local", "engine_version": ENGINE, "hash_scheme": "hp1",
         "platform": "mock", "canonical": "unknown", "styles": [{"id": s, "name": n} for s, n in STYLES],
         "outputs": {"preview": ["base.png"], "print": ["screen.png", "sheet-8x10.png", "sheet-10x12.png", "sheet-8x10.pdf", "sheet-10x12.pdf"]},
         "weights": weights, "worker": {"state": "ready"}, "queue": {"running": 0, "waiting": 0, "max_waiting": None},
         "limits": None, "links": {"model_license": "/licenses/MODEL_LICENSE.txt", "source": "https://github.com/example/thousand-words"}}
    return d


def maybe_rebuild() -> None:
    global _src_stamp
    stamp = max((p.stat().st_mtime_ns for p in build.SRC.rglob("*") if p.is_file()), default=0)
    if stamp != _src_stamp:
        build.build(DIST)
        _src_stamp = stamp


def template_index() -> dict | None:
    # --templates-index: advertise template files (they don't exist, so the page falls back to placeholders
    # per image — exercises the error path). Without the flag /templates/... is 404.
    if not ARGS.templates_index:
        return None
    return {"styles": {s: f"styles/{s}.png" for s, _ in STYLES}}


class Handler(BaseHTTPRequestHandler):
    server_version = "tw-mock"
    sys_version = ""

    def log_message(self, *a):  # no access log (G1: never log requests)
        pass

    # ---- helpers ----
    def send(self, status: int, body: bytes, ctype: str, extra: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def json(self, status: int, obj, extra: dict | None = None) -> None:
        self.send(status, json.dumps(obj).encode(), "application/json; charset=utf-8", {"Cache-Control": "no-store", **(extra or {})})

    def err(self, status: int, code: str, msg: str) -> None:
        self.json(status, {"error": {"code": code, "message": msg}})

    def host_ok(self) -> bool:
        host = (self.headers.get("Host") or "").lower()
        name = host.rsplit(":", 1)[0] if not host.startswith("[") else host.split("]")[0] + "]"
        if name in ("localhost", "127.0.0.1", "[::1]"):
            return True
        self.err(421, "bad_host", "Host not allowed.")
        return False

    # ---- routes ----
    def do_GET(self):  # noqa: N802
        if not self.host_ok():
            return
        path = self.path
        if "?" in path:
            path, query = path.split("?", 1)
        else:
            query = ""
        if path == "/api/v0/health":
            return self.json(200, {"status": "ok"})
        if path == "/api/v0/info":
            d = info()
            t = template_index()
            if t:
                d["templates"] = t
            return self.json(200, d)
        m = re.fullmatch(r"/api/v0/jobs/([0-9a-f]{32})(?:/files/([a-z0-9.-]+))?", path)
        if m:
            with LOCK:
                job = JOBS.get(m.group(1))
                if not job:
                    return self.err(404, "not_found", "Unknown job.")
                advance(job)
                if not m.group(2):
                    return self.json(200, public(job))
                f = job.get("files", {}).get(m.group(2)) if job["state"] == "succeeded" else None
            if not f:
                return self.err(404, "not_found", "Unknown file.")
            disp = "inline" if query == "inline=1" else f'attachment; filename="{f["meta"]["download_name"]}"'
            ctype = "application/pdf" if f["meta"]["format"] == "pdf" else "image/png"
            return self.send(200, f["data"], ctype, {"Content-Disposition": disp, "ETag": f'"{f["meta"]["sha256"]}"',
                                                       "Cache-Control": "private, max-age=3600, immutable"})
        if path.startswith("/api/"):
            return self.err(404, "not_found", "No such endpoint.")
        return self.static(path)

    do_HEAD = do_GET

    def static(self, path: str) -> None:
        if path in ("/", "/index.html"):
            maybe_rebuild()
            body = (DIST / "index.html").read_bytes()
            return self.send(200, body, TYPES[".html"], {"Cache-Control": "no-store", "Content-Security-Policy": CSP,
                                                        "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()"})
        if path.startswith("/assets/") and ".." not in path:
            p = DIST / path.lstrip("/")
            if p.is_file():
                return self.send(200, p.read_bytes(), TYPES.get(p.suffix, "application/octet-stream"),
                                 {"Cache-Control": "public, max-age=31536000, immutable"})
        return self.send(404, b"Not found", "text/plain; charset=utf-8")

    def do_POST(self):  # noqa: N802
        if not self.host_ok():
            return
        if self.path != "/api/v0/jobs":
            return self.err(404, "not_found", "No such endpoint.")
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            return self.err(415, "unsupported_media_type", "JSON required.")
        n = int(self.headers.get("Content-Length") or 0)
        if n > 1024:
            return self.err(413, "too_large", "Body too large.")
        try:
            body = json.loads(self.rfile.read(n).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return self.err(400, "invalid_request", "Malformed JSON.")
        if not isinstance(body, dict) or set(body) != ALLOWED:
            return self.err(400, "invalid_request", "Exactly kind, message_hash, style_id, engine_version are accepted.")
        if body["kind"] not in ("preview", "print") or not isinstance(body["message_hash"], str) or not HASH_RE.match(body["message_hash"]):
            return self.err(400, "invalid_request", "Bad kind or message_hash.")
        if body["style_id"] not in STYLE_IDS:
            return self.err(400, "unknown_style", "Unknown style.")
        if body["engine_version"] != ENGINE:
            return self.err(409, "engine_mismatch", "Engine version differs.")
        if info()["weights"]["state"] != "ready":
            return self.json(503, {"error": {"code": "weights_not_ready", "message": "Weights not ready.", "retry_after_s": 5}}, {"Retry-After": "5"})
        with LOCK:
            for j in JOBS.values():  # dedup (kind, render_key) while queued/running
                advance(j)
                if j["kind"] == body["kind"] and j["hash"] == body["message_hash"] and j["style_id"] == body["style_id"] \
                        and j["state"] in ("queued", "running"):
                    return self.json(200, public(j))
            jid = secrets.token_hex(16)
            job = {"id": jid, "kind": body["kind"], "state": "queued", "style_id": body["style_id"], "engine_version": ENGINE,
                   "hash": body["message_hash"], "hash8": body["message_hash"][:8], "queue_position": None, "stage": None,
                   "step": None, "steps": None, "progress": 0.0, "eta_s": None, "created": time.time(), "t0": time.time(),
                   "started_at": None, "queue_s": float(ARGS.queue) * 2.0, "error": None}
            JOBS[jid] = job
            advance(job)
            return self.json(202, public(job), {"Location": f"/api/v0/jobs/{jid}"})

    def do_DELETE(self):  # noqa: N802
        if not self.host_ok():
            return
        m = re.fullmatch(r"/api/v0/jobs/([0-9a-f]{32})", self.path)
        if not m:
            return self.err(404, "not_found", "No such endpoint.")
        with LOCK:
            job = JOBS.get(m.group(1))
            if not job:
                return self.err(404, "not_found", "Unknown job.")
            advance(job)
            if job["state"] == "queued":
                job.update(state="cancelled", finished_at=time.time(), queue_position=None)
            elif job["state"] == "running":
                job.update(state="cancelling", cancel_t=(time.time() - job["t0"]) * ARGS.speed)
            return self.json(200, public(job))


def main(argv: list[str] | None = None) -> int:
    global ARGS
    ap = argparse.ArgumentParser(description="DEV ONLY mock of the Thousand Words local server (API v0).")
    ap.add_argument("--port", type=int, default=7860)
    ap.add_argument("--speed", type=float, default=1.0, help="time multiplier (2 = twice as fast)")
    ap.add_argument("--fail", choices=["none", "preview", "print"], default="none")
    ap.add_argument("--oom", action="store_true", help="jobs fail with out_of_memory")
    ap.add_argument("--download", action="store_true", help="simulate first-run model download (~12 s)")
    ap.add_argument("--queue", type=int, default=0, help="start each job N places back in line")
    ap.add_argument("--templates-index", action="store_true", help="advertise (missing) template images in /info")
    ARGS = ap.parse_args(argv)
    maybe_rebuild()
    srv = ThreadingHTTPServer(("127.0.0.1", ARGS.port), Handler)
    print(f"DEV mock server (not the real engine): http://localhost:{ARGS.port}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
