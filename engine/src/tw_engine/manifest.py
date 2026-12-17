"""Engine manifest (ADR-0006 D5). ``engine/versions/<ENGINE_VERSION>.json`` must equal
``build_manifest()`` except for the fields filled by CI/release (``goldens``, ``templates``,
``engine_fingerprint``); tests/test_manifest.py enforces this. Exact schema: architect follow-up.
"""

from __future__ import annotations

from .hashing import MAX_CODE_POINTS, TRIM_CHARS
from .pipeline.encode import encoder_settings
from .pipeline.generator import StubGenerator
from .pipeline.layout import FONT_FILE, FONT_SHA256, FONT_SOURCE, layout_constants
from .pipeline.upscale import LANCZOS3_X4, LANCZOS3_X4_DENOM, LanczosUpscaler
from .styles import STYLE_IDS, template_sha256
from .version import ENGINE_VERSION, GENERATOR_ID, HASH_SCHEME

BASE_IMAGE = {
    "ref": "python:3.12-slim-bookworm",
    "index_digest": "sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64",
    "platform_digests": {
        "linux/amd64": "sha256:1475c4f5b6bcb7d35e57661d6f5d7429ec4041275633c15f2b49350ac898276d",
        "linux/arm64": "sha256:209c477b2d5268b578d813ae5a4668682b55252a5b32ad1148dd49e937119101",
    },
}
#: zlib build the PNG/PDF bytes depend on (Debian bookworm zlib1g in the base image, both arches).
EXPECTED_ZLIB = "1.2.13"
THREADS = 4

#: Fields that CI / release fill in; excluded from the code-vs-file comparison.
RELEASE_FIELDS = ("goldens", "templates", "engine_fingerprint", "engine_lock_sha256")


def build_manifest() -> dict:
    enc = encoder_settings()
    enc["zlib_runtime_version"] = EXPECTED_ZLIB
    stub = StubGenerator()
    return {
        "engine_version": ENGINE_VERSION,
        "status": "dev — not released; generator is a PLACEHOLDER until ADR-0005",
        "hash_scheme": HASH_SCHEME,
        "hashing": {"max_code_points": MAX_CODE_POINTS, "trim": [f"U+{ord(c):04X}" for c in TRIM_CHARS],
                    "normalization": "NFC", "unicode_version": "15.0.0"},
        "generator": GENERATOR_ID,
        "generator_config": {"kind": "procedural-integer", "native_px": stub.size, "progress_steps": stub.bands},
        "weights": [],
        "scheduler": None,
        "steps": None,
        "guidance": None,
        "native_resolution": stub.size,
        "master_resolution": stub.size * LanczosUpscaler.factor,
        "upscaler": {"id": LanczosUpscaler.upscaler_id, "factor": LanczosUpscaler.factor,
                     "table": [list(r) for r in LANCZOS3_X4], "denominator": LANCZOS3_X4_DENOM,
                     "edges": "clamp", "tile_rows": 128},
        "resize_filter": "area-exact-integer (box, rational overlaps)",
        "outputs": {"base.png": stub.size, "screen.png": 1024,
                    "sheet-8x10": [2400, 3000], "sheet-10x12": [3000, 3600]},
        "strip": {"font_file": FONT_FILE, "font_sha256": FONT_SHA256, "font_source": FONT_SOURCE,
                  "font_license": "OFL-1.1", "font_version": "2.304", "layout": layout_constants()},
        "encoder": enc,
        "base_image": BASE_IMAGE,
        "threads": THREADS,
        "env_flags": {"OMP_NUM_THREADS": str(THREADS), "MKL_NUM_THREADS": str(THREADS),
                      "OPENBLAS_NUM_THREADS": str(THREADS), "NUMEXPR_NUM_THREADS": str(THREADS)},
        "platforms": ["linux/amd64", "linux/arm64"],
        "styles": [{"id": s, "template_sha256": template_sha256(s)} for s in STYLE_IDS],
        "engine_lock_sha256": None,
        "engine_fingerprint": None,
        "goldens": {"linux/amd64": [], "linux/arm64": []},
        "templates": [],
    }
