"""Fixed style templates (docs/design/styles.md). Part of ENGINE_VERSION (OQ-17).

Each style has a fixed palette vocabulary and named slots. Hash bytes (seed_params) select from the
vocabulary; the message text never does (G1).

Diffusion prompt templates + negative prompts are added with ADR-0005 / T-07. Until then only the
stub generator's parameters live here (``stub`` block), clearly marked as placeholder.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from ..errors import EngineError

# Fixed palette bank (sRGB hex). Changing any entry changes pixels => ENGINE_VERSION bump.
PALETTES: dict[str, tuple[str, ...]] = {
    "ember": ("2b0f0e", "7a1c12", "d1495b", "edae49", "f6e7cb"),
    "ocean": ("0b132b", "1c2541", "3a506b", "5bc0be", "6fffe9"),
    "forest": ("1b2d1e", "386641", "6a994e", "a7c957", "f2e8cf"),
    "dusk": ("22223b", "4a4e69", "9a8c98", "c9ada7", "f2e9e4"),
    "citrus": ("264653", "2a9d8f", "e9c46a", "f4a261", "e76f51"),
    "berry": ("3d0c45", "6a1b4d", "a4245a", "e05780", "ffb3c6"),
    "glacier": ("03045e", "0077b6", "00b4d8", "90e0ef", "caf0f8"),
    "sand": ("582f0e", "7f4f24", "a68a64", "c2c5aa", "ede0d4"),
    "neon": ("10002b", "7b2cbf", "c77dff", "4cc9f0", "f72585"),
    "slate": ("0d1b2a", "1b263b", "415a77", "778da9", "e0e1dd"),
    "sunset": ("03071e", "6a040f", "d00000", "f48c06", "ffba08"),
    "mint": ("081c15", "1b4332", "40916c", "95d5b2", "d8f3dc"),
    "rose": ("590d22", "a4133c", "ff4d6d", "ffb3c1", "fff0f3"),
    "mono": ("111111", "444444", "888888", "bbbbbb", "eeeeee"),
    "pastel": ("cdb4db", "ffc8dd", "ffafcc", "bde0fe", "a2d2ff"),
    "earth": ("3a2e39", "1e555c", "f4d8cd", "edb183", "f15152"),
}

_ALL = tuple(PALETTES)
_WARM = ("ember", "citrus", "sunset", "rose", "earth", "sand", "berry")
_COOL = ("ocean", "glacier", "slate", "mint", "dusk", "neon", "forest")

# Stable order = styles.md table order. (id, name, desc, slots, palettes)
_TABLE: tuple[tuple[str, str, str, tuple[str, ...], tuple[str, ...]], ...] = (
    ("flow-field", "Flow Field", "Streams of fine lines following an invisible current",
     ("palette", "density", "curvature"), _ALL),
    ("color-field", "Color Field", "Large soft-edged blocks of color",
     ("palette", "colors", "arrangement"), _ALL),
    ("marbling", "Marbling", "Paper-marbling swirls of ink on water",
     ("palette", "swirl_scale"), _ALL),
    ("ink-bloom", "Ink Bloom", "Ink diffusing in water, organic plumes",
     ("palette", "bloom_count"), ("ocean", "berry", "slate", "ember", "forest", "neon", "dusk", "sunset")),
    ("watercolor-wash", "Watercolor Wash", "Layered translucent washes, paper grain",
     ("palette", "layering"), ("pastel", "glacier", "rose", "mint", "citrus", "dusk", "sand", "earth")),
    ("geometric", "Geometric", "Bold flat shapes, circles, arcs, grids",
     ("palette", "shape_family"), ("citrus", "earth", "ember", "sunset", "neon", "slate", "berry", "mono")),
    ("topographic", "Topographic", "Contour lines like a terrain map",
     ("palette", "line_spacing"), ("forest", "sand", "earth", "mint", "slate", "glacier", "mono", "dusk")),
    ("stained-glass", "Stained Glass", "Lead-lined cells of luminous color",
     ("palette", "cell_size"), ("ember", "glacier", "berry", "citrus", "sunset", "neon", "ocean", "rose")),
    ("nebula", "Nebula", "Cosmic dust clouds and glow (no stars as objects)",
     ("palette", "glow"), _COOL + ("berry", "ember", "sunset")),
    ("crystalline", "Crystalline", "Faceted shards, refractions",
     ("palette", "facet_scale"), ("glacier", "ocean", "neon", "slate", "pastel", "mint", "dusk", "rose")),
    ("textile", "Textile", "Woven/knit abstract pattern texture",
     ("palette", "weave"), _WARM + ("slate", "forest", "dusk")),
    ("iridescent", "Iridescent", "Oil-slick / holographic gradients",
     ("hue_range", "ripple"), ("neon", "pastel", "glacier", "berry", "ocean", "rose", "mint")),
)

STYLE_IDS: tuple[str, ...] = tuple(t[0] for t in _TABLE)


def list_styles() -> list[dict]:
    """The 12 candidate styles in stable order: [{"id", "name", "desc"}]."""
    return [{"id": i, "name": n, "desc": d} for (i, n, d, _s, _p) in _TABLE]


def get_style(style_id: str) -> dict[str, Any]:
    """Full template for one style. Raises EngineError("bad_style") if unknown."""
    for i, n, d, slots, pals in _TABLE:
        if i == style_id:
            return {
                "id": i,
                "name": n,
                "desc": d,
                "slots": list(slots),
                "stub": {"palettes": [{"name": p, "colors": list(PALETTES[p])} for p in pals]},
                # Filled by ADR-0005 / T-07. Abstract-only (G4); never contains message text (G1).
                "prompt": None,
                "negative_prompt": None,
            }
    raise EngineError("bad_style", "unknown style id")


def template_sha256(style_id: str) -> str:
    """SHA-256 of the canonical JSON of a style template (recorded in the manifest)."""
    blob = json.dumps(get_style(style_id), sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(blob.encode("ascii")).hexdigest()


def hex_rgb(h: str) -> tuple[int, int, int]:
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
