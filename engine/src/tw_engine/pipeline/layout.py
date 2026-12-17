"""Print sheet layout (ADR-0004, owner decisions 2026-12-16). Part of ENGINE_VERSION.

Sheet = square art flush top + white bottom strip with three centred lines:
    line 1: message_hash[0:32]  as 4 groups of 8 hex, single spaces
    line 2: message_hash[32:64] as 4 groups of 8 hex
    line 3: "<style-id> · engine <ENGINE_VERSION> · hp1"
Typography is provisional until T-08 (ui-designer). Text is rasterised by Pillow's bundled FreeType
with the BASIC layout engine (no raqm/HarfBuzz), integer positions, and composited with integer math.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ..errors import EngineError

FONT_FILE = "JetBrainsMono-Regular.ttf"
FONT_SHA256 = "a0bf60ef0f83c5ed4d7a75d45838548b1f6873372dfac88f71804491898d138f"
FONT_SOURCE = "https://github.com/JetBrains/JetBrainsMono/releases/download/v2.304/JetBrainsMono-2.304.zip"

PAPER = 255
INK = 26  # #1a1a1a


@dataclass(frozen=True)
class SheetSpec:
    name: str  # "8x10" / "10x12"
    art_px: int
    width_px: int
    height_px: int
    page_in: tuple[int, int]
    font_px: int
    line_px: int  # baseline-to-baseline step
    gap_px: int  # extra space before the third line


SHEETS: tuple[SheetSpec, ...] = (
    SheetSpec("8x10", 2400, 2400, 3000, (8, 10), font_px=42, line_px=64, gap_px=24),
    SheetSpec("10x12", 3000, 3000, 3600, (10, 12), font_px=50, line_px=76, gap_px=28),
)


def layout_constants() -> dict:
    return {
        "art": "flush top, square",
        "strip": "white, 3 centred lines: hash[0:32] / hash[32:64] in groups of 8, then style · engine · scheme",
        "paper": PAPER, "ink": INK, "dpi": 300, "layout_engine": "pillow-basic",
        "sheets": [s.__dict__ | {"page_in": list(s.page_in)} for s in SHEETS],
    }


def font_path() -> Path:
    """Locate the vendored strip font (wheel: tw_engine._assets; source tree: engine/assets)."""
    try:
        p = resources.files("tw_engine._assets").joinpath("fonts", FONT_FILE)
        if p.is_file():
            return Path(str(p))
    except (ModuleNotFoundError, TypeError):
        pass
    p = Path(__file__).resolve().parents[3] / "assets" / "fonts" / FONT_FILE
    if p.is_file():
        return p
    raise EngineError("assets_corrupt", "strip font not found")


def verify_font() -> Path:
    p = font_path()
    if hashlib.sha256(p.read_bytes()).hexdigest() != FONT_SHA256:
        raise EngineError("assets_corrupt", "strip font SHA-256 mismatch")
    return p


def strip_lines(message_hash: str, style_id: str, engine_version: str, scheme: str) -> list[str]:
    g = [message_hash[i:i + 8] for i in range(0, 64, 8)]
    return [" ".join(g[0:4]), " ".join(g[4:8]), f"{style_id} · engine {engine_version} · {scheme}"]


_FONTS: dict[int, ImageFont.FreeTypeFont] = {}


def _font(px: int) -> ImageFont.FreeTypeFont:
    if px not in _FONTS:
        _FONTS[px] = ImageFont.truetype(str(verify_font()), px, layout_engine=ImageFont.Layout.BASIC)
    return _FONTS[px]


def render_strip(spec: SheetSpec, lines: list[str]) -> np.ndarray:
    """uint8 RGB strip (height - art, width, 3)."""
    h = spec.height_px - spec.art_px
    w = spec.width_px
    font = _font(spec.font_px)
    mask = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(mask)
    ascent, descent = font.getmetrics()
    block = 2 * spec.line_px + spec.gap_px + ascent + descent
    top = (h - block) // 2
    for i, text in enumerate(lines):
        y = top + i * spec.line_px + (spec.gap_px if i == 2 else 0)
        x0, _y0, x1, _y1 = font.getbbox(text)
        x = (w - (x1 - x0)) // 2 - x0
        draw.text((x, y), text, fill=255, font=font)
    a = np.asarray(mask, dtype=np.int64)
    v = (PAPER * (255 - a) + INK * a + 127) // 255
    return np.repeat(v[..., None], 3, axis=2).astype(np.uint8)


def compose_sheet(spec: SheetSpec, art: np.ndarray, lines: list[str]) -> np.ndarray:
    if art.shape != (spec.art_px, spec.art_px, 3):
        raise EngineError("render_failed", "art has wrong size for sheet")
    sheet = np.empty((spec.height_px, spec.width_px, 3), dtype=np.uint8)
    sheet[: spec.art_px] = art
    sheet[spec.art_px:] = render_strip(spec, lines)
    return sheet
