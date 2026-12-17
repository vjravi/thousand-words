"""Deterministic integer resampling: 4x upscaler (base -> master) and exact area downsampling.

Everything is separable integer arithmetic with fixed weight tables, so results are exact and
independent of CPU, SIMD width or summation order. Rounding: floor((acc + D/2) / D), then clamp.

``LanczosUpscaler`` is the interim upscaler. ADR-0005 may replace it with a learned upscaler behind
the same ``Upscaler`` protocol (that is an ENGINE_VERSION change).
"""

from __future__ import annotations

from typing import Callable, Protocol

import numpy as np

from ..errors import Cancelled

ProgressFn = Callable[[str, int, int], None]
CancelFn = Callable[[], bool]

I64 = np.int64

#: Lanczos-3 weights for exact 4x magnification, phase p = out % 4, taps in[out//4 - 3 .. out//4 + 3].
#: Derived once from L3(t - ((p + 0.5)/4 - 0.5)), normalized to 4096 and rounded (residual on the
#: centre tap). Frozen as integers so no floating point runs at render time.
LANCZOS3_X4: tuple[tuple[int, ...], ...] = (
    (64, -434, 1802, 3145, -606, 125, 0),
    (8, -125, 494, 3983, -348, 84, 0),
    (0, 84, -348, 3983, 494, -125, 8),
    (0, 125, -606, 3145, 1802, -434, 64),
)
LANCZOS3_X4_DENOM = 4096


class Upscaler(Protocol):
    upscaler_id: str
    factor: int

    def upscale(self, img: np.ndarray, progress: ProgressFn, should_cancel: CancelFn) -> np.ndarray:
        """uint8 (n, n, 3) -> uint8 (n*factor, n*factor, 3). Reports ("upscale", i, k) per tile."""
        ...


def lanczos_x4_taps(n_in: int) -> tuple[np.ndarray, np.ndarray, int]:
    m = n_in * 4
    o = np.arange(m, dtype=I64)
    base = o // 4
    idx = np.clip(base[:, None] + np.arange(-3, 4, dtype=I64)[None, :], 0, n_in - 1)
    w = np.array(LANCZOS3_X4, dtype=I64)[o % 4]
    return idx, w, LANCZOS3_X4_DENOM


def area_taps(n_in: int, n_out: int) -> tuple[np.ndarray, np.ndarray, int]:
    """Exact box (area-average) weights for n_in -> n_out, n_out <= n_in.

    Output i covers input [i*n_in/n_out, (i+1)*n_in/n_out). In units of 1/n_out pixel, input j
    covers [j*n_out, (j+1)*n_out) and output i covers [i*n_in, (i+1)*n_in): overlaps are integers
    summing to n_in.
    """
    if not 0 < n_out <= n_in:
        raise ValueError("area_taps only downsamples")
    lo = [(i * n_in) // n_out for i in range(n_out)]
    hi = [((i + 1) * n_in - 1) // n_out for i in range(n_out)]
    t = max(h - l_ + 1 for l_, h in zip(lo, hi))
    idx = np.zeros((n_out, t), dtype=I64)
    w = np.zeros((n_out, t), dtype=I64)
    for i in range(n_out):
        a0, a1 = i * n_in, (i + 1) * n_in
        for k, j in enumerate(range(lo[i], hi[i] + 1)):
            b0, b1 = j * n_out, (j + 1) * n_out
            idx[i, k] = j
            w[i, k] = min(a1, b1) - max(a0, b0)
        for k in range(hi[i] - lo[i] + 1, t):
            idx[i, k] = hi[i]  # zero-weight padding
    return idx, w, n_in


def resample(img: np.ndarray, taps_y, taps_x, *, stage: str, progress: ProgressFn | None,
             should_cancel: CancelFn | None, tile_rows: int = 128) -> np.ndarray:
    """Separable integer resample of uint8 (H, W, 3) with (idx, w, denom) taps per axis."""
    iy, wy, dy = taps_y
    ix, wx, dx = taps_x
    src = img.astype(I64)
    m_out, n_out = iy.shape[0], ix.shape[0]
    out = np.empty((m_out, n_out, 3), dtype=np.uint8)
    d = dy * dx
    half = d // 2
    tiles = (m_out + tile_rows - 1) // tile_rows
    for t in range(tiles):
        if should_cancel is not None and should_cancel():
            raise Cancelled()
        r0, r1 = t * tile_rows, min((t + 1) * tile_rows, m_out)
        acc_v = np.zeros((r1 - r0, src.shape[1], 3), dtype=I64)
        for k in range(iy.shape[1]):
            acc_v += wy[r0:r1, k][:, None, None] * src[iy[r0:r1, k]]
        acc = np.zeros((r1 - r0, n_out, 3), dtype=I64)
        for k in range(ix.shape[1]):
            acc += wx[:, k][None, :, None] * acc_v[:, ix[:, k]]
        out[r0:r1] = np.clip(np.floor_divide(acc + half, d), 0, 255).astype(np.uint8)
        if progress is not None:
            progress(stage, t + 1, tiles)
    return out


def resize_area(img: np.ndarray, size: int, **kw) -> np.ndarray:
    """Square area downsample to ``size`` (exact integer box filter)."""
    h, w = img.shape[:2]
    return resample(img, area_taps(h, size), area_taps(w, size), **kw)


class LanczosUpscaler:
    """Interim deterministic 4x upscaler: separable integer Lanczos-3 (denominator 4096**2)."""

    upscaler_id = "lanczos3-int4096-x4"
    factor = 4

    def upscale(self, img: np.ndarray, progress: ProgressFn, should_cancel: CancelFn) -> np.ndarray:
        h, w = img.shape[:2]
        return resample(img, lanczos_x4_taps(h), lanczos_x4_taps(w), stage="upscale",
                        progress=progress, should_cancel=should_cancel)
