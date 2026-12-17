"""Engine manifest matches the code; canonical environment pins (G2, ADR-0006 D5)."""

from __future__ import annotations

import hashlib
import json
import zlib

import numpy as np
import PIL
import pytest

from tw_engine import ENGINE_VERSION
from tw_engine.manifest import EXPECTED_ZLIB, RELEASE_FIELDS, build_manifest
from tw_engine.pipeline.layout import FONT_SHA256, font_path

from conftest import CANONICAL_ENV, ENGINE_DIR

MANIFEST = ENGINE_DIR / "versions" / f"{ENGINE_VERSION}.json"


def test_manifest_file_matches_code():
    on_disk = json.loads(MANIFEST.read_text("utf-8"))
    code = build_manifest()
    for k in RELEASE_FIELDS:
        on_disk.pop(k, None)
        code.pop(k, None)
    assert on_disk == code


def test_manifest_labels_stub():
    m = build_manifest()
    assert m["generator"] == "stub" and m["weights"] == [] and m["hash_scheme"] == "hp1"
    assert set(m["goldens"]) == {"linux/amd64", "linux/arm64"}


def test_font_checksum():
    assert hashlib.sha256(font_path().read_bytes()).hexdigest() == FONT_SHA256


@pytest.mark.skipif(not CANONICAL_ENV, reason="only inside the pinned engine container")
def test_canonical_environment_pins():
    assert zlib.ZLIB_RUNTIME_VERSION == EXPECTED_ZLIB
    assert np.__version__ == "2.5.5"
    assert PIL.__version__ == "13.0.0"
    from PIL import features
    assert features.version("freetype2") is not None
