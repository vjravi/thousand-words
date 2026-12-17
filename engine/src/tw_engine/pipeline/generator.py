"""Base-image generators.

``Generator`` is the seam where the ADR-0005 diffusion model plugs in. Until then the engine uses
``StubGenerator``: a PLACEHOLDER procedural renderer (integer-only numpy, byte-identical on any CPU).
It is labelled ``generator: "stub"`` in the manifest and in PNG metadata.
"""

from __future__ import annotations

from typing import Callable, Protocol

import numpy as np

from ..errors import Cancelled, EngineError
from ..hashing import seed_diffusion, seed_params
from ..styles import STYLE_IDS, get_style, hex_rgb
from .stub_styles import MAKERS, StubContext

ProgressFn = Callable[[str, int, int], None]
CancelFn = Callable[[], bool]


class Generator(Protocol):
    """Produces the base image (= the preview) from the render key. Must be deterministic."""

    #: identifier recorded in the manifest and PNG metadata ("stub" until ADR-0005)
    generator_id: str
    #: native square resolution in px
    size: int

    def load(self, progress: ProgressFn | None = None) -> None:
        """Load + SHA-256-verify weights (raise EngineError weights_missing/weights_corrupt)."""
        ...

    def generate(self, render_key: bytes, style_id: str, progress: ProgressFn,
                 should_cancel: CancelFn) -> np.ndarray:
        """Return uint8 RGB array (size, size, 3). Report ("diffuse", i, n); raise Cancelled
        between steps when should_cancel() is True."""
        ...


class StubGenerator:
    """PLACEHOLDER until ADR-0005: procedural abstract image per style, 768x768, integer-only."""

    generator_id = "stub"
    size = 768
    bands = 8  # progress steps; each step renders size/bands rows

    def load(self, progress: ProgressFn | None = None) -> None:
        if progress:
            progress("load", 1, 1)

    def context(self, render_key: bytes, style_id: str) -> StubContext:
        if style_id not in STYLE_IDS:
            raise EngineError("bad_style", "unknown style id")
        sd = seed_diffusion(render_key)
        sp = seed_params(render_key)
        pals = get_style(style_id)["stub"]["palettes"]
        pal = pals[int.from_bytes(sp[0:2], "big") % len(pals)]["colors"]
        rot = sp[31] % 2  # reverse palette direction or not
        cols = tuple(hex_rgb(h) for h in (pal[::-1] if rot else pal))
        return StubContext(size=self.size, salt=sd, params=sp, colors=cols)

    def generate(self, render_key: bytes, style_id: str, progress: ProgressFn,
                 should_cancel: CancelFn) -> np.ndarray:
        ctx = self.context(render_key, style_id)
        band_fn = MAKERS[style_id](ctx)
        n = self.size
        rows = n // self.bands
        out = np.empty((n, n, 3), dtype=np.uint8)
        xs = np.arange(n, dtype=np.int64)
        progress("diffuse", 0, self.bands)
        for b in range(self.bands):
            if should_cancel():
                raise Cancelled()
            ys = np.arange(b * rows, (b + 1) * rows, dtype=np.int64)
            Y, X = np.meshgrid(ys, xs, indexing="ij")
            band = band_fn(X, Y)
            if band.shape != (rows, n, 3):
                raise EngineError("render_failed", "stub band has wrong shape")
            out[b * rows:(b + 1) * rows] = np.clip(band, 0, 255).astype(np.uint8)
            progress("diffuse", b + 1, self.bands)
        return out
