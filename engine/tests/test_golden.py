"""Golden output hashes (G2): every case in tests/golden/<ENGINE_VERSION>.json must reproduce
byte-for-byte. Runs only inside the pinned engine container (TW_CANONICAL_ENV=1); the same
expectations hold for linux/amd64 and linux/arm64 (owner decision OQ-8)."""

from __future__ import annotations

import hashlib
import json
import platform

import pytest

from tw_engine import ENGINE_VERSION

from conftest import CANONICAL_ENV, REPO_GOLDEN_DIR, Recorder, never

GOLDEN = REPO_GOLDEN_DIR / f"{ENGINE_VERSION}.json"

pytestmark = pytest.mark.skipif(not CANONICAL_ENV, reason="goldens apply only in the pinned engine container")


def _cases():
    if not GOLDEN.is_file():
        return []
    return json.loads(GOLDEN.read_text("utf-8"))["cases"]


def test_golden_file_present():
    assert GOLDEN.is_file(), f"mount tests/golden at {REPO_GOLDEN_DIR}"
    doc = json.loads(GOLDEN.read_text("utf-8"))
    assert doc["engine_version"] == ENGINE_VERSION and doc["generator"] == "stub"
    assert doc["verified_on"], "goldens must list the platforms they were verified on"


@pytest.mark.parametrize("case", _cases(), ids=lambda c: f"{c['kind']}-{c['style_id']}-{c['message_hash'][:8]}")
def test_golden(engine, tmp_path, case):
    if case["kind"] == "preview":
        files = {"base.png": engine.render_base(case["message_hash"], case["style_id"], tmp_path, Recorder(), never)}
    else:
        files = engine.render_print(case["message_hash"], case["style_id"], tmp_path, Recorder(), never)
    got = {n: hashlib.sha256(p.read_bytes()).hexdigest() for n, p in files.items()}
    assert got == case["sha256"], f"golden mismatch on {platform.machine()}"
