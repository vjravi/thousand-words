"""Fake engine with the same interface as tw_engine, flat in one module (TW_ENGINE_MODULE=fakes).

NOT the hp1 reference implementation; canonicalization here is a simplified stand-in. Produces tiny valid
PNGs and fake PDFs. Behaviour knobs (env, read in the worker process):
  TW_FAKE_STEP_S     seconds per diffusion step (default 0.01)
  TW_FAKE_STEPS      diffusion steps (default 4)
  TW_FAKE_CALL_LOG   if set, append one line "<method> <style_id>" per render call (never the hash)
Special styles: "x-crash" exits the worker, "x-oom" SIGKILLs it, "x-hang" ignores cancellation.
"""

from __future__ import annotations

import hashlib
import os
import signal
import struct
import time
import unicodedata
import zlib
from pathlib import Path

ENGINE_VERSION = "0.0.0-fake"
HASH_SCHEME = "hp1"

_STYLES = [
    {"id": "flow-field", "name": "Flow Field", "desc": "fake"},
    {"id": "ink-bloom", "name": "Ink Bloom", "desc": "fake"},
    {"id": "x-crash", "name": "Crash", "desc": "test only"},
    {"id": "x-oom", "name": "OOM", "desc": "test only"},
    {"id": "x-hang", "name": "Hang", "desc": "test only"},
]
_TRIM = "\t\n\x0b\x0c\r  ﻿"


class EngineError(Exception):
    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code


class Cancelled(Exception):
    pass


def canonicalize(message: str) -> bytes:
    return unicodedata.normalize("NFC", message).strip(_TRIM).encode("utf-8")


def message_hash(message: str) -> str:
    return hashlib.sha256(canonicalize(message)).hexdigest()


def render_key(message_hash: str, style_id: str, engine_version: str) -> str:
    data = (
        b"hashprint/hp1/render\x00"
        + bytes.fromhex(message_hash)
        + b"\x00"
        + style_id.encode()
        + b"\x00"
        + engine_version.encode()
    )
    return hashlib.sha256(data).hexdigest()


def list_styles() -> list[dict]:
    return [dict(s) for s in _STYLES]


def _chunk(ctype: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + ctype + body + struct.pack(">I", zlib.crc32(ctype + body))


def make_png(width: int, height: int, seed: bytes, text: dict[str, str]) -> bytes:
    rows = b"".join(
        b"\x00" + bytes(seed[(x + y) % len(seed)] for x in range(width * 3)) for y in range(height)
    )
    out = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    out += _chunk(b"pHYs", struct.pack(">IIB", 11811, 11811, 1))
    for k, v in text.items():
        out += _chunk(b"tEXt", k.encode("latin-1") + b"\x00" + v.encode("latin-1"))
    return out + _chunk(b"IDAT", zlib.compress(rows, 9)) + _chunk(b"IEND", b"")


class Engine:
    def __init__(self, weights_dir: Path, threads: int = 4) -> None:
        self.weights_dir = Path(weights_dir)
        self.threads = threads
        self.loaded = False

    def load(self, progress=None) -> None:
        if progress:
            progress("load", 1, 1)
        self.loaded = True

    def _log(self, what: str, style_id: str) -> None:
        path = os.environ.get("TW_FAKE_CALL_LOG")
        if path:
            with open(path, "a", encoding="utf-8") as f:
                f.write(f"{what} {style_id}\n")

    def _diffuse(self, style_id: str, progress, should_cancel) -> None:
        steps = int(os.environ.get("TW_FAKE_STEPS", "4"))
        delay = float(os.environ.get("TW_FAKE_STEP_S", "0.01"))
        for i in range(1, steps + 1):
            if style_id == "x-crash" and i == 2:
                os._exit(3)
            if style_id == "x-oom" and i == 2:
                os.kill(os.getpid(), signal.SIGKILL)
            if style_id == "x-hang":
                if should_cancel():
                    while True:  # simulates a stuck native kernel that never checks the flag again
                        time.sleep(1)
            elif should_cancel():
                raise Cancelled()
            time.sleep(delay)
            progress("diffuse", i, steps)

    def render_base(self, message_hash, style_id, out_dir, progress, should_cancel) -> Path:
        assert self.loaded
        self._log("render_base", style_id)
        out_dir = Path(out_dir)
        progress("load", 1, 1)
        self._diffuse(style_id, progress, should_cancel)
        progress("encode", 1, 1)
        meta = {
            "tw:message_hash": message_hash,
            "tw:style": style_id,
            "tw:engine": ENGINE_VERSION,
            "tw:hash_scheme": HASH_SCHEME,
            "tw:canonical": "no",
        }
        path = out_dir / "base.png"
        part = out_dir / ".base.png.part"
        part.write_bytes(make_png(8, 8, bytes.fromhex(message_hash), meta))
        os.replace(part, path)
        return path

    def render_print(self, message_hash, style_id, out_dir, progress, should_cancel) -> dict[str, Path]:
        out_dir = Path(out_dir)
        self._log("render_print", style_id)
        base = out_dir / "base.png"
        if not base.is_file():
            self.render_base(message_hash, style_id, out_dir, progress, should_cancel)
        seed = bytes.fromhex(message_hash)
        meta = {"tw:message_hash": message_hash, "tw:style": style_id, "tw:engine": ENGINE_VERSION}
        out = {"base.png": base}
        for stage in ("upscale", "layout"):
            if should_cancel():
                raise Cancelled()
            progress(stage, 1, 1)
        progress("encode", 1, 1)
        for name, (w, h) in {
            "screen.png": (16, 16),
            "sheet-8x10.png": (24, 30),
            "sheet-10x12.png": (30, 36),
        }.items():
            (out_dir / name).write_bytes(make_png(w, h, seed, meta))
            out[name] = out_dir / name
        for name in ("sheet-8x10.pdf", "sheet-10x12.pdf"):
            (out_dir / name).write_bytes(b"%PDF-1.7\n% fake\n" + seed + b"\n%%EOF\n")
            out[name] = out_dir / name
        return out
