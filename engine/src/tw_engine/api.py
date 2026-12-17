"""Public engine API used by the backend worker (tw_server.worker).

Only ``message_hash`` (64 lowercase hex) ever reaches this module — never the message (G1).
Exceptions carry no user data. Outputs are written atomically (``.part`` + rename); on cancel or
failure, files written by the current call are removed, while a finished ``base.png`` stays cached.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Callable

import numpy as np
from PIL import Image

from .errors import Cancelled, EngineError
from .hashing import is_message_hash, render_key
from .pipeline.encode import encode_pdf, encode_png
from .pipeline.generator import Generator, StubGenerator
from .pipeline.layout import SHEETS, compose_sheet, strip_lines, verify_font
from .pipeline.upscale import LanczosUpscaler, Upscaler, resize_area
from .styles import STYLE_IDS
from .version import ENGINE_VERSION, HASH_SCHEME

ProgressFn = Callable[[str, int, int], None]
CancelFn = Callable[[], bool]

SCREEN_PX = 1024
PRINT_FILES = ("screen.png", "sheet-8x10.png", "sheet-10x12.png", "sheet-8x10.pdf", "sheet-10x12.pdf")


def _noop(_stage: str, _step: int, _steps: int) -> None:
    return None


def _write_atomic(path: Path, data: bytes, written: list[Path]) -> None:
    part = path.with_name("." + path.name + ".part")
    with open(part, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(part, path)
    written.append(path)


class Engine:
    """Deterministic renderer. One instance per worker process; not thread-safe."""

    def __init__(self, weights_dir: Path, threads: int = 4) -> None:
        self.weights_dir = Path(weights_dir)
        self.threads = int(threads)
        # PLACEHOLDER until ADR-0005: the stub needs no weights; weights_dir is kept for the real model.
        self.generator: Generator = StubGenerator()
        self.upscaler: Upscaler = LanczosUpscaler()
        self._loaded = False

    # -- lifecycle -------------------------------------------------------------------------
    def load(self, progress: ProgressFn | None = None) -> None:
        """Verify engine assets (strip font SHA-256) and load/verify generator weights."""
        p = progress or _noop
        p("load", 0, 1)
        verify_font()
        self.generator.load(None)
        self._loaded = True
        p("load", 1, 1)

    # -- helpers ---------------------------------------------------------------------------
    def _validate(self, message_hash: str, style_id: str) -> bytes:
        if not self._loaded:
            raise EngineError("not_loaded", "call Engine.load() first")
        if not is_message_hash(message_hash):
            raise EngineError("bad_hash", "message_hash must be 64 lowercase hex chars")
        if style_id not in STYLE_IDS:
            raise EngineError("bad_style", "unknown style id")
        return render_key(message_hash, style_id, ENGINE_VERSION)

    def _meta(self, message_hash: str, style_id: str, extra: dict[str, str] | None = None) -> dict[str, str]:
        m = {
            "tw:message_hash": message_hash,
            "tw:style": style_id,
            "tw:engine": ENGINE_VERSION,
            "tw:hash_scheme": HASH_SCHEME,
            "tw:generator": self.generator.generator_id,
        }
        m.update(extra or {})
        return m

    @staticmethod
    def _cleanup(paths: list[Path], out_dir: Path) -> None:
        for path in paths:
            path.unlink(missing_ok=True)
        for part in out_dir.glob(".*.part"):
            part.unlink(missing_ok=True)

    def _base_array(self, message_hash: str, style_id: str, out_dir: Path, progress: ProgressFn,
                    should_cancel: CancelFn) -> tuple[Path, np.ndarray]:
        rk = self._validate(message_hash, style_id)
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / "base.png"
        if path.is_file():
            with Image.open(path) as im:
                arr = np.asarray(im.convert("RGB"), dtype=np.uint8)
            n = self.generator.size
            if arr.shape != (n, n, 3):
                raise EngineError("render_failed", "cached base.png has unexpected size")
            progress("diffuse", 1, 1)
            return path, arr
        written: list[Path] = []
        try:
            arr = self.generator.generate(rk, style_id, progress, should_cancel)
            if should_cancel():
                raise Cancelled()
            progress("encode", 0, 1)
            enc = encode_png(arr, text=self._meta(message_hash, style_id, {"tw:file": "base"}))
            _write_atomic(path, enc.png, written)
            progress("encode", 1, 1)
        except (Cancelled, EngineError):
            self._cleanup(written, out_dir)
            raise
        except Exception as e:  # noqa: BLE001 — never leak details; type name only
            self._cleanup(written, out_dir)
            raise EngineError("render_failed", type(e).__name__) from e
        return path, arr

    # -- public API ------------------------------------------------------------------------
    def render_base(self, message_hash: str, style_id: str, out_dir: Path,
                    progress: ProgressFn, should_cancel: Callable[[], bool]) -> Path:
        """Write ``out_dir/base.png`` (the preview); reuse it if present."""
        path, _ = self._base_array(message_hash, style_id, Path(out_dir), progress or _noop, should_cancel)
        return path

    def render_print(self, message_hash: str, style_id: str, out_dir: Path,
                     progress: ProgressFn, should_cancel: Callable[[], bool]) -> dict[str, Path]:
        """Base (cached or rendered) -> 4x master -> screen.png + two sheets as PNG and PDF."""
        out_dir = Path(out_dir)
        p = progress or _noop
        base_path, base = self._base_array(message_hash, style_id, out_dir, p, should_cancel)
        result = {"base.png": base_path} | {name: out_dir / name for name in PRINT_FILES}
        if all(result[n].is_file() for n in PRINT_FILES):
            return result
        written: list[Path] = []
        try:
            master = self.upscaler.upscale(base, p, should_cancel)
            lines = strip_lines(message_hash, style_id, ENGINE_VERSION, HASH_SCHEME)
            p("layout", 0, 1 + len(SHEETS))
            screen = resize_area(master, SCREEN_PX, stage="layout", progress=None, should_cancel=should_cancel)
            p("layout", 1, 1 + len(SHEETS))
            sheets = {}
            for i, spec in enumerate(SHEETS):
                art = resize_area(master, spec.art_px, stage="layout", progress=None, should_cancel=should_cancel)
                sheets[spec] = compose_sheet(spec, art, lines)
                p("layout", 2 + i, 1 + len(SHEETS))
            del master
            steps = 1 + 2 * len(SHEETS)
            p("encode", 0, steps)
            if should_cancel():
                raise Cancelled()
            enc = encode_png(screen, text=self._meta(message_hash, style_id, {"tw:file": "screen"}))
            _write_atomic(result["screen.png"], enc.png, written)
            p("encode", 1, steps)
            k = 1
            for spec, sheet in sheets.items():
                if should_cancel():
                    raise Cancelled()
                enc = encode_png(sheet, dpi=300,
                                 text=self._meta(message_hash, style_id, {"tw:file": f"sheet-{spec.name}"}))
                _write_atomic(result[f"sheet-{spec.name}.png"], enc.png, written)
                k += 1
                p("encode", k, steps)
                if should_cancel():
                    raise Cancelled()
                pdf = encode_pdf(enc, page_in=spec.page_in, info={
                    "producer": f"Thousand Words tw_engine {ENGINE_VERSION} (generator: {self.generator.generator_id})",
                    "Title": f"Thousand Words {spec.name} sheet",
                    "Subject": f"sha256 {message_hash}",
                    "Keywords": f"style={style_id} engine={ENGINE_VERSION} hash_scheme={HASH_SCHEME}",
                })
                _write_atomic(result[f"sheet-{spec.name}.pdf"], pdf, written)
                k += 1
                p("encode", k, steps)
        except (Cancelled, EngineError):
            self._cleanup(written, out_dir)
            raise
        except Exception as e:  # noqa: BLE001
            self._cleanup(written, out_dir)
            raise EngineError("render_failed", type(e).__name__) from e
        return result
