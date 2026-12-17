"""Per-style procedural renderers for the StubGenerator. PLACEHOLDER until ADR-0005.

Each ``make_<style>(ctx)`` returns ``band(X, Y) -> int64 (h, w, 3)`` in [0, 255]. All parameters come
from ``ctx`` (seed_diffusion / seed_params-derived); X, Y are int64 pixel coordinates. Integer math
only — see procedural.py for the determinism rules.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np

from .procedural import (
    I64,
    SplitMix64,
    bits,
    build_lut,
    clamp,
    fbm,
    hash1,
    hash2,
    lerp,
    multiply,
    rgb,
    salt_for,
    voronoi,
)

Band = Callable[[np.ndarray, np.ndarray], np.ndarray]


@dataclass(frozen=True)
class StubContext:
    size: int
    salt: int  # from seed_diffusion
    params: bytes  # seed_params (32 bytes): slot choices
    colors: tuple[tuple[int, int, int], ...]  # chosen palette (5 colors, rotated)

    def slot(self, i: int, n: int) -> int:
        """Slot choice i (byte i+2 of seed_params; bytes 0-1 pick the palette)."""
        return self.params[2 + i] % n

    def rng(self, tag: int) -> SplitMix64:
        return SplitMix64(salt_for(self.salt, 1000 + tag))

    def s(self, tag: int) -> int:
        return salt_for(self.salt, tag)


def _expand(v: np.ndarray) -> np.ndarray:
    return v[..., None]


def _grain(X: np.ndarray, Y: np.ndarray, salt: int, amp: int) -> np.ndarray:
    """Per-pixel integer grain in [-amp, amp]."""
    return _expand(bits(hash2(X, Y, salt), 16) * (2 * amp + 1) >> 16) - amp


def make_flow_field(c: StubContext) -> Band:
    period = (20, 28, 36, 48)[c.slot(0, 4)]
    curve = (48, 96, 160, 256)[c.slot(1, 4)]
    lut = build_lut(list(c.colors[1:]))
    bg = rgb(c.colors[0])

    def band(X, Y):
        f = Y * 256 + (fbm(X, Y, 8, 4, c.s(1)) - 32768) * curve // 64
        ph = np.mod(f, period * 256)
        dist = np.abs(ph - period * 128)
        inten = clamp(255 - dist * 255 // 400)  # f has ~256 units/px across lines: ~1.5 px lines
        col = lut[fbm(X, Y, 7, 3, c.s(2)) >> 8]
        return lerp(bg, col, _expand(inten))

    return band


def make_color_field(c: StubContext) -> Band:
    k = 2 + c.slot(0, 3)
    arrangement = c.slot(1, 3)
    r = c.rng(1)
    cols = [rgb(c.colors[(i * 2 + 1) % 5]) for i in range(k)]
    n = c.size
    soft = 56
    cuts = sorted(r.between(n * (2 * j + 1) // (2 * k) + n // 12, n * (2 * j + 3) // (2 * k) - n // 12)
                  for j in range(k - 1))
    inset = [r.between(n // 8, n // 4) for _ in range(4)]

    def step(v):
        return _expand(clamp((v + soft // 2) * 255 // soft))

    def band(X, Y):
        wx = X + (fbm(X, Y, 8, 3, c.s(1)) - 32768) * 48 // 32768
        wy = Y + (fbm(X, Y, 8, 3, c.s(2)) - 32768) * 48 // 32768
        if arrangement == 2:
            out = cols[0] + np.zeros(X.shape + (3,), dtype=I64)
            t = np.minimum(np.minimum(step(wx - inset[0])[..., 0], step(n - inset[1] - wx)[..., 0]),
                           np.minimum(step(wy - inset[2])[..., 0], step(n - inset[3] - wy)[..., 0]))
            out = lerp(out, cols[1 % k], _expand(t))
        else:
            u = wy if arrangement == 0 else wx
            out = cols[0] + np.zeros(X.shape + (3,), dtype=I64)
            for j, cut in enumerate(cuts):
                out = lerp(out, cols[j + 1], step(u - cut))
        return clamp(out + _grain(X, Y, c.s(3), 3))

    return band


def make_marbling(c: StubContext) -> Band:
    k = (6, 7, 8)[c.slot(0, 3)]
    lut = build_lut(list(c.colors), cyclic=True)
    amp = 1 << (k + 1)

    def band(X, Y):
        x1 = X + (fbm(X, Y, k, 4, c.s(1)) - 32768) * amp // 32768
        y1 = Y + (fbm(X, Y, k, 4, c.s(2)) - 32768) * amp // 32768
        w3 = fbm(x1, y1, k - 1, 3, c.s(3))
        t = x1 * 3 + y1 + (w3 - 32768) * amp // 16384
        return lut[np.mod(t, 1024) >> 2]

    return band


def make_ink_bloom(c: StubContext) -> Band:
    count = 3 + c.slot(0, 5)
    r = c.rng(1)
    n = c.size
    blooms = []
    for j in range(count):
        blooms.append((r.between(n // 8, n - n // 8), r.between(n // 8, n - n // 8),
                       r.between(n // 9, n // 3), rgb(c.colors[j % 4]), c.s(10 + j)))
    paper = rgb((246, 243, 236))

    def band(X, Y):
        out = paper + np.zeros(X.shape + (3,), dtype=I64)
        for (cx, cy, rad, col, s) in blooms:
            nz = fbm(X, Y, 6, 4, s)
            reff = rad + (nz - 32768) * rad // 65536
            r2 = reff * reff
            d2 = (X - cx) * (X - cx) + (Y - cy) * (Y - cy)
            a = clamp((r2 - d2) * 255 // r2)
            a = a * a // 255
            ring = clamp(255 - np.abs(r2 - d2) * 255 // (reff * 10)) * 2 // 5
            out = multiply(out, col, _expand(clamp(a + ring)))
        return out

    return band


def make_watercolor_wash(c: StubContext) -> Band:
    layers = 3 + c.slot(0, 4)
    r = c.rng(1)
    spec = [(r.between(26000, 36000), r.between(70, 150), rgb(c.colors[j % 5]), c.s(10 + j),
             r.between(-400, 400), r.between(-400, 400)) for j in range(layers)]
    paper = rgb((250, 248, 242))

    def band(X, Y):
        out = paper + np.zeros(X.shape + (3,), dtype=I64)
        for (th, alpha, col, s, ox, oy) in spec:
            m = fbm(X + ox, Y + oy, 7, 4, s)
            a = clamp((m - th) * 255 // 5000) * alpha // 255
            edge = clamp(255 - np.abs(m - th) * 255 // 700) * alpha // 600
            out = multiply(out, col, _expand(clamp(a + edge)))
        return clamp(out + _grain(X, Y, c.s(3), 5))

    return band


def make_geometric(c: StubContext) -> Band:
    family = c.slot(0, 3)
    r = c.rng(1)
    n = c.size
    bg = rgb(c.colors[r.below(5)])
    shapes = []
    if family == 1:  # grid
        gx, gy = r.between(2, 5), r.between(2, 5)
        for j in range(gy):
            for i in range(gx):
                x0, x1 = i * n // gx, (i + 1) * n // gx
                y0, y1 = j * n // gy, (j + 1) * n // gy
                shapes.append(("rect", x0, y0, x1, y1, rgb(c.colors[r.below(5)])))
                if r.below(2):
                    cx = x0 if r.below(2) else x1
                    cy = y0 if r.below(2) else y1
                    shapes.append(("disc", cx, cy, min(x1 - x0, y1 - y0), 0, rgb(c.colors[r.below(5)])))
    else:
        for _ in range(r.between(6, 12)):
            kind = ("disc", "ring", "rect")[r.below(3 if family == 2 else 2)]
            cx, cy = r.between(0, n), r.between(0, n)
            size = r.between(n // 10, n // 3)
            shapes.append((kind, cx, cy, size, r.below(4), rgb(c.colors[r.below(5)])))

    def band(X, Y):
        out = bg + np.zeros(X.shape + (3,), dtype=I64)
        for sh in shapes:
            kind = sh[0]
            if kind == "rect" and family == 1:
                _, x0, y0, x1, y1, col = sh
                m = (X >= x0) & (X < x1) & (Y >= y0) & (Y < y1)
            elif kind == "rect":
                _, cx, cy, size, _q, col = sh
                m = (np.abs(X - cx) < size) & (np.abs(Y - cy) < size * 2 // 3)
            else:
                _, cx, cy, size, quad, col = sh
                d2 = (X - cx) * (X - cx) + (Y - cy) * (Y - cy)
                m = d2 < size * size
                if kind == "ring":
                    inner = size * 3 // 5
                    m &= d2 >= inner * inner
                    m &= ((X - cx) >= 0) if quad % 2 else ((Y - cy) >= 0)
            out = np.where(m[..., None], col, out)
        return out

    return band


def make_topographic(c: StubContext) -> Band:
    levels = (10, 14, 20, 28)[c.slot(0, 4)]
    lut = build_lut(list(c.colors[1:]))
    line = rgb(c.colors[0])

    def band(X, Y):
        h = fbm(X, Y, 8, 5, c.s(1))
        q = h * levels
        lvl = q >> 16
        frac = q & 0xFFFF
        dl = np.minimum(frac, 65536 - frac)
        a = clamp(255 - dl * 255 // 5000)
        fill = lut[lvl * 255 // levels]
        fill = (fill * 3 + 255) // 4  # paper-light fills
        return lerp(fill, line, _expand(a))

    return band


def make_stained_glass(c: StubContext) -> Band:
    g = (48, 64, 96, 128)[c.slot(0, 4)]
    lead = rgb((24, 22, 28))
    pal = np.array(c.colors, dtype=I64)
    white = rgb((255, 255, 240))

    def band(X, Y):
        d1, d2, bx, by, _px, _py = voronoi(X, Y, g, c.s(1))
        cell = pal[bits(hash2(bx, by, c.s(2)), 16) * 5 >> 16]
        glow = clamp(255 - d1 * 255 // (g * g // 2)) * 2 // 5
        col = lerp(cell, white, _expand(glow))
        ld = clamp((d2 - d1) * 255 // (7 * g))  # ~3.5 px lead line
        return lerp(lead, col, _expand(ld))

    return band


def make_nebula(c: StubContext) -> Band:
    glow = (150, 200, 255)[c.slot(0, 3)]
    lut = build_lut(list(c.colors[1:]))
    lut2 = build_lut([c.colors[4], c.colors[2], c.colors[0]])
    bg = rgb((6, 6, 16))

    def band(X, Y):
        wx = X + (fbm(X, Y, 8, 3, c.s(3)) - 32768) // 256
        n1 = fbm(wx, Y, 8, 5, c.s(1))
        n2 = fbm(X, Y, 7, 5, c.s(2))
        i1 = clamp((n1 - 26000) * 255 // 22000)
        i1 = i1 * i1 // 255
        i2 = clamp((n2 - 34000) * 255 // 16000)
        i2 = i2 * i2 // 255
        out = bg + lut[n2 >> 8] * _expand(i1) * glow // (255 * 255)
        out = out + lut2[n1 >> 8] * _expand(i2) * glow // (255 * 400)
        return clamp(out)

    return band


def make_crystalline(c: StubContext) -> Band:
    g = (64, 96, 128, 160)[c.slot(0, 4)]
    pal = np.array(c.colors, dtype=I64)

    def band(X, Y):
        d1, d2, bx, by, px, py = voronoi(X, Y, g, c.s(1))
        h = hash2(bx, by, c.s(2))
        base = pal[bits(h, 16) * 5 >> 16]
        gx = bits(hash1(bx * 7919 + by, c.s(3)), 8) - 128
        gy = bits(hash1(by * 7919 + bx, c.s(4)), 8) - 128
        shade = clamp(((X - px) * gx + (Y - py) * gy) * 2 // g, -110, 110)
        out = clamp(base + _expand(shade))
        edge = clamp(255 - (d2 - d1) * 255 // (3 * g)) * 3 // 5
        return lerp(out, rgb((250, 252, 255)), _expand(edge))

    return band


def make_textile(c: StubContext) -> Band:
    w = (8, 12, 16)[c.slot(0, 3)]
    weave = c.slot(1, 3)
    r = c.rng(1)
    pal = np.array(c.colors, dtype=I64)
    stripe = [r.below(5) for _ in range(r.between(3, 8))]
    stripe2 = [r.below(5) for _ in range(r.between(3, 8))]
    sp = np.array(stripe, dtype=I64)
    sp2 = np.array(stripe2, dtype=I64)

    def band(X, Y):
        i = X // w
        j = Y // w
        if weave == 0:
            over = (i + j) % 2 == 0
        elif weave == 1:
            over = (i + j) % 4 < 2
        else:
            over = (i // 2 + j // 2) % 2 == 0
        warp_c = pal[sp[i % len(stripe)]]
        weft_c = pal[sp2[j % len(stripe2)]]
        fx = X - i * w
        fy = Y - j * w
        sx = 255 - np.abs(2 * fx - w + 1) * 150 // w
        sy = 255 - np.abs(2 * fy - w + 1) * 150 // w
        top = np.where(over[..., None], warp_c, weft_c)
        sh = np.where(over, sx, sy)
        out = top * _expand(sh) // 255
        return clamp(out + _grain(X, Y, c.s(3), 4))

    return band


def make_iridescent(c: StubContext) -> Band:
    freq = (2, 3, 4, 6)[c.slot(0, 4)]
    lut = build_lut(list(c.colors), cyclic=True)
    white = rgb((255, 255, 255))

    def band(X, Y):
        wx = X + (fbm(X, Y, 8, 3, c.s(1)) - 32768) // 128
        wy = Y + (fbm(X, Y, 8, 3, c.s(2)) - 32768) // 128
        n = fbm(wx, wy, 7, 4, c.s(3))
        t = np.mod((n * freq >> 8) + (wx + wy) // 3, 256)
        col = lut[t]
        sheen = clamp((fbm(X, Y, 6, 3, c.s(4)) - 38000) * 255 // 18000) // 2
        return lerp(col, white, _expand(sheen))

    return band


MAKERS: dict[str, Callable[[StubContext], Band]] = {
    "flow-field": make_flow_field,
    "color-field": make_color_field,
    "marbling": make_marbling,
    "ink-bloom": make_ink_bloom,
    "watercolor-wash": make_watercolor_wash,
    "geometric": make_geometric,
    "topographic": make_topographic,
    "stained-glass": make_stained_glass,
    "nebula": make_nebula,
    "crystalline": make_crystalline,
    "textile": make_textile,
    "iridescent": make_iridescent,
}
