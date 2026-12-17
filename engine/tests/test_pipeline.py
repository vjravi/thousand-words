"""Determinism, caching, cancellation, progress and API errors (G1, G2, ADR-0006 D1, OQ-17)."""

from __future__ import annotations

import hashlib
import inspect

import numpy as np
import pytest

from tw_engine import Cancelled, Engine, EngineError, list_styles
from tw_engine.api import PRINT_FILES
from tw_engine.hashing import message_hash, render_key
from tw_engine.pipeline.generator import StubGenerator
from tw_engine.pipeline.upscale import LanczosUpscaler, area_taps, resize_area

from conftest import DEMO1, Recorder, never

STYLE_IDS = ["flow-field", "color-field", "marbling", "ink-bloom", "watercolor-wash", "geometric",
             "topographic", "stained-glass", "nebula", "crystalline", "textile", "iridescent"]


def sha(p) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_list_styles_stable():
    s = list_styles()
    assert [x["id"] for x in s] == STYLE_IDS
    assert all(set(x) == {"id", "name", "desc"} for x in s)


@pytest.mark.parametrize("style", STYLE_IDS)
def test_base_deterministic_per_style(engine, tmp_path, style):
    a = engine.render_base(DEMO1, style, tmp_path / "a", Recorder(), never)
    b = engine.render_base(DEMO1, style, tmp_path / "b", Recorder(), never)
    assert a.read_bytes() == b.read_bytes()


def test_fresh_engine_same_bytes(engine, tmp_path):
    a = engine.render_base(DEMO1, "marbling", tmp_path / "a", Recorder(), never)
    e2 = Engine(tmp_path / "w2", threads=4)
    e2.load()
    b = e2.render_base(DEMO1, "marbling", tmp_path / "b", Recorder(), never)
    assert sha(a) == sha(b)


def test_one_char_changes_everything(engine, tmp_path):
    a = engine.render_base(message_hash("hashprint demo 1"), "nebula", tmp_path / "a", Recorder(), never)
    b = engine.render_base(message_hash("hashprint demo 2"), "nebula", tmp_path / "b", Recorder(), never)
    assert sha(a) != sha(b)


def test_styles_differ(engine, tmp_path):
    hs = {sha(engine.render_base(DEMO1, s, tmp_path / s, Recorder(), never)) for s in STYLE_IDS}
    assert len(hs) == len(STYLE_IDS)


def test_print_deterministic(engine, print_set, tmp_path):
    again = engine.render_print(DEMO1, "stained-glass", tmp_path, Recorder(), never)
    assert set(again) == {"base.png", *PRINT_FILES}
    for name in again:
        assert sha(again[name]) == sha(print_set[name]), name


def test_print_from_cached_base_is_identical(engine, print_set, tmp_path):
    """OQ-17: print starts from the cached base (decoded PNG) — same bytes as an all-in-one run."""
    engine.render_base(DEMO1, "stained-glass", tmp_path, Recorder(), never)
    rec = Recorder()
    out = engine.render_print(DEMO1, "stained-glass", tmp_path, rec, never)
    assert not any(stage == "diffuse" and steps > 1 for stage, _, steps in rec.events)
    assert sha(out["sheet-10x12.png"]) == sha(print_set["sheet-10x12.png"])


def test_base_reused_not_regenerated(engine, tmp_path, monkeypatch):
    p = engine.render_base(DEMO1, "geometric", tmp_path, Recorder(), never)
    before = p.read_bytes()

    def boom(*a, **k):
        raise AssertionError("generator called although base.png is cached")

    monkeypatch.setattr(engine.generator, "generate", boom)
    assert engine.render_base(DEMO1, "geometric", tmp_path, Recorder(), never).read_bytes() == before


def test_progress_stages(engine, tmp_path):
    rec = Recorder()
    engine.render_print(DEMO1, "textile", tmp_path, rec, never)
    order = []
    for stage, _, _ in rec.events:
        if not order or order[-1] != stage:
            order.append(stage)
    assert order == ["diffuse", "encode", "upscale", "layout", "encode"]
    diffuse = [(s, n) for st, s, n in rec.events if st == "diffuse"]
    assert diffuse[0] == (0, 8) and diffuse[-1] == (8, 8)
    for st, s, n in rec.events:
        assert 0 <= s <= n


def test_load_progress(tmp_path):
    rec = Recorder()
    e = Engine(tmp_path)
    e.load(rec)
    assert rec.events[0] == ("load", 0, 1) and rec.events[-1] == ("load", 1, 1)


class CancelAfter:
    def __init__(self, n: int) -> None:
        self.n = n
        self.calls = 0

    def __call__(self) -> bool:
        self.calls += 1
        return self.calls > self.n


@pytest.mark.parametrize("after", [0, 3, 7])
def test_cancel_during_diffuse(engine, tmp_path, after):
    with pytest.raises(Cancelled):
        engine.render_base(DEMO1, "nebula", tmp_path, Recorder(), CancelAfter(after))
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("after", [2, 12, 40])
def test_cancel_during_print_keeps_base(engine, tmp_path, after):
    base = engine.render_base(DEMO1, "flow-field", tmp_path, Recorder(), never)
    digest = sha(base)
    with pytest.raises(Cancelled):
        engine.render_print(DEMO1, "flow-field", tmp_path, Recorder(), CancelAfter(after))
    assert sorted(p.name for p in tmp_path.iterdir()) == ["base.png"]
    assert sha(base) == digest


def test_cancel_honoured_within_one_step(engine, tmp_path):
    rec = Recorder()
    with pytest.raises(Cancelled):
        engine.render_base(DEMO1, "iridescent", tmp_path, rec, CancelAfter(4))
    assert max(s for st, s, _ in rec.events if st == "diffuse") == 4


def test_errors(engine, tmp_path):
    with pytest.raises(EngineError) as ei:
        engine.render_base("A" * 64, "marbling", tmp_path, Recorder(), never)
    assert ei.value.code == "bad_hash"
    with pytest.raises(EngineError) as ei:
        engine.render_base(DEMO1, "portrait", tmp_path, Recorder(), never)
    assert ei.value.code == "bad_style"
    with pytest.raises(EngineError) as ei:
        Engine(tmp_path).render_base(DEMO1, "marbling", tmp_path, Recorder(), never)
    assert ei.value.code == "not_loaded"
    assert list(tmp_path.iterdir()) == []


def test_api_takes_no_message():
    """G1: the render API accepts only message_hash; there is no parameter that could carry text."""
    for fn in (Engine.render_base, Engine.render_print):
        params = list(inspect.signature(fn).parameters)
        assert params == ["self", "message_hash", "style_id", "out_dir", "progress", "should_cancel"]
    import tw_engine.api as api_mod
    src = inspect.getsource(api_mod)
    assert "canonicalize" not in src and "hashing import message_hash" not in src


def test_stub_band_independence():
    """Pixels are a pure function of coordinates: band size must not change bytes."""
    rk = render_key(DEMO1, "crystalline", "0.1.0-dev")
    g1, g2 = StubGenerator(), StubGenerator()
    g2.bands = 4
    a = g1.generate(rk, "crystalline", lambda *x: None, never)
    b = g2.generate(rk, "crystalline", lambda *x: None, never)
    assert a.dtype == np.uint8 and a.shape == (768, 768, 3)
    assert np.array_equal(a, b)


def test_area_and_upscale_exactness():
    for n_in, n_out in [(3072, 2400), (3072, 3000), (3072, 1024), (10, 3)]:
        _, w, d = area_taps(n_in, n_out)
        assert (w.sum(axis=1) == d).all()
    const = np.full((64, 64, 3), 137, dtype=np.uint8)
    up = LanczosUpscaler().upscale(const, lambda *a: None, never)
    assert up.shape == (256, 256, 3) and (up == 137).all()
    assert (resize_area(up, 100, stage="t", progress=None, should_cancel=None) == 137).all()
    rng = np.arange(9 * 9 * 3, dtype=np.int64).reshape(9, 9, 3) % 256
    img = rng.astype(np.uint8)
    out = resize_area(img, 3, stage="t", progress=None, should_cancel=None)
    blocks = img.astype(np.int64).reshape(3, 3, 3, 3, 3).sum(axis=(1, 3))
    assert np.array_equal(out, ((blocks + 4) // 9).astype(np.uint8))
