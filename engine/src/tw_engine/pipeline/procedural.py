"""Integer-only procedural primitives for the StubGenerator (PLACEHOLDER until ADR-0005).

Rules that make the output byte-identical on any CPU (amd64, arm64, ...):
- No floating point anywhere. Only int64/uint64 numpy arithmetic (exact, order-independent) and
  Python ints.
- uint64 multiplication wraps modulo 2**64 (numpy array semantics, no overflow checks).
- Signed division / shifts use ``np.floor_divide`` (numpy-defined floor semantics), never ``>>``
  on possibly negative values.
- Every function is a pure function of integer pixel coordinates, so rendering in row bands
  gives exactly the same pixels as rendering the full image.
"""

from __future__ import annotations

import numpy as np

U64 = np.uint64
I64 = np.int64
M64 = (1 << 64) - 1

_K1 = U64(0x9E3779B97F4A7C15)
_K2 = U64(0xC2B2AE3D27D4EB4F)
_M1 = U64(0xBF58476D1CE4E5B9)
_M2 = U64(0x94D049BB133111EB)


def mix64(z: np.ndarray) -> np.ndarray:
    """splitmix64 finalizer on a uint64 array."""
    z = z ^ (z >> U64(30))
    z = z * _M1
    z = z ^ (z >> U64(27))
    z = z * _M2
    return z ^ (z >> U64(31))


def _u(a: np.ndarray) -> np.ndarray:
    a = np.ascontiguousarray(a, dtype=I64)
    return a.view(U64)  # two's-complement reinterpretation, well defined


def hash2(ix: np.ndarray, iy: np.ndarray, salt: int) -> np.ndarray:
    """uint64 hash of integer lattice coordinates (any sign) and a salt."""
    salt_term = U64((salt * 0x165667B19E3779F9) & M64)  # Python-int math: no numpy scalar overflow
    z = _u(ix) * _K1 + _u(iy) * _K2 + salt_term
    return mix64(z)


def hash1(i: np.ndarray, salt: int) -> np.ndarray:
    return hash2(i, np.zeros_like(np.asarray(i, dtype=I64)), salt)


def bits(h: np.ndarray, nbits: int) -> np.ndarray:
    """Top ``nbits`` of a uint64 hash as int64 in [0, 2**nbits)."""
    return (h >> U64(64 - nbits)).astype(I64)


def salt_for(base: int, tag: int) -> int:
    """Derive an independent salt (pure Python ints)."""
    z = (base + 0x9E3779B97F4A7C15 * (tag + 1)) & M64
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & M64
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & M64
    return z ^ (z >> 31)


class SplitMix64:
    """Deterministic scalar PRNG in pure Python ints (no numpy scalar overflow semantics)."""

    def __init__(self, seed: int) -> None:
        self.state = seed & M64

    def next(self) -> int:
        self.state = (self.state + 0x9E3779B97F4A7C15) & M64
        z = self.state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & M64
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & M64
        return z ^ (z >> 31)

    def below(self, n: int) -> int:
        """Integer in [0, n) (multiply-shift, deterministic)."""
        return (self.next() * n) >> 64

    def between(self, lo: int, hi: int) -> int:
        """Integer in [lo, hi)."""
        return lo + self.below(hi - lo)


def _smooth(f: np.ndarray, k: int) -> np.ndarray:
    """Smoothstep weight for fraction f in [0, 2**k) -> [0, 65536]."""
    c = 1 << k
    s = f * f * (3 * c - 2 * f)  # in [0, c**3]
    return (s << 16) >> (3 * k)  # non-negative => shifts are exact floor


def value_noise(x: np.ndarray, y: np.ndarray, k: int, salt: int) -> np.ndarray:
    """Smooth value noise with lattice cell 2**k px. Returns int64 in [0, 65535]."""
    c = 1 << k
    ix = np.floor_divide(x, c)
    iy = np.floor_divide(y, c)
    wx = _smooth(x - ix * c, k)
    wy = _smooth(y - iy * c, k)
    v00 = bits(hash2(ix, iy, salt), 16)
    v10 = bits(hash2(ix + 1, iy, salt), 16)
    v01 = bits(hash2(ix, iy + 1, salt), 16)
    v11 = bits(hash2(ix + 1, iy + 1, salt), 16)
    a = (v00 * (65536 - wx) + v10 * wx) >> 16
    b = (v01 * (65536 - wx) + v11 * wx) >> 16
    return (a * (65536 - wy) + b * wy) >> 16


def fbm(x: np.ndarray, y: np.ndarray, k: int, octaves: int, salt: int) -> np.ndarray:
    """Fractal sum of value noise; octave i uses cell 2**(k-i). int64 in [0, 65535]."""
    total = np.zeros(np.broadcast(x, y).shape, dtype=I64)
    wsum = 0
    for i in range(octaves):
        kk = max(k - i, 0)
        w = 1 << (octaves - 1 - i)
        total += value_noise(x, y, kk, salt_for(salt, i)) * w
        wsum += w
    return total // wsum


def clamp(a: np.ndarray, lo: int = 0, hi: int = 255) -> np.ndarray:
    return np.clip(a, lo, hi)


def lerp(a: np.ndarray, b: np.ndarray, t: np.ndarray) -> np.ndarray:
    """Integer blend: t in [0,255] (broadcast on last axis), a,b int64 color arrays."""
    return (a * (255 - t) + b * t + 127) // 255


def multiply(base: np.ndarray, color: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """Multiply-blend ``color`` onto ``base`` with coverage alpha in [0,255]."""
    mult = (base * color + 127) // 255
    return lerp(base, mult, alpha)


def build_lut(colors: list[tuple[int, int, int]], n: int = 256, cyclic: bool = False) -> np.ndarray:
    """Piecewise-linear gradient LUT (n, 3) int64 through ``colors`` (pure integer)."""
    cols = list(colors) + ([colors[0]] if cyclic else [])
    segs = len(cols) - 1
    out = np.zeros((n, 3), dtype=I64)
    denom = n if cyclic else max(n - 1, 1)
    for i in range(n):
        p = i * segs * 256 // denom
        s = min(p >> 8, segs - 1)
        t = p - s * 256
        if t > 256:
            t = 256
        a, b = cols[s], cols[s + 1]
        for ch in range(3):
            out[i, ch] = (a[ch] * (256 - t) + b[ch] * t + 128) >> 8
    return out


def rgb(c: tuple[int, int, int]) -> np.ndarray:
    return np.array(c, dtype=I64)


def voronoi(x: np.ndarray, y: np.ndarray, g: int, salt: int):
    """Jittered-grid Voronoi with cell size g px.

    Returns (d1, d2, cell_x, cell_y, px, py): squared distances to the nearest and second-nearest
    feature points, the nearest point's cell coords and its position. All int64.
    """
    cx = np.floor_divide(x, g)
    cy = np.floor_divide(y, g)
    big = np.iinfo(I64).max // 4
    d1 = np.full(cx.shape, big, dtype=I64)
    d2 = np.full(cx.shape, big, dtype=I64)
    bx = np.zeros_like(cx)
    by = np.zeros_like(cy)
    bpx = np.zeros_like(cx)
    bpy = np.zeros_like(cy)
    margin = g // 8
    span = g - 2 * margin
    for oy in (-1, 0, 1):
        for ox in (-1, 0, 1):
            nx = cx + ox
            ny = cy + oy
            h = hash2(nx, ny, salt)
            px = nx * g + margin + (bits(h, 16) * span >> 16)
            py = ny * g + margin + ((bits(h ^ U64(0x5851F42D4C957F2D), 16)) * span >> 16)
            d = (x - px) * (x - px) + (y - py) * (y - py)
            closer = d < d1  # strict: ties keep the earlier (fixed-order) candidate
            d2 = np.where(closer, d1, np.minimum(d2, d))
            d1 = np.where(closer, d, d1)
            bx = np.where(closer, nx, bx)
            by = np.where(closer, ny, by)
            bpx = np.where(closer, px, bpx)
            bpy = np.where(closer, py, bpy)
    return d1, d2, bx, by, bpx, bpy
