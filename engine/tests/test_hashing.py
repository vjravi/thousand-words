"""hp1 reference implementation vs docs/architecture/hashing-spec.md §1-3 (G1, G3, OQ-5, OQ-11)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from tw_engine import HASH_SCHEME
from tw_engine.hashing import (
    MAX_CODE_POINTS,
    TRIM_CHARS,
    UNICODE_VERSION,
    canonicalize,
    message_hash,
    render_key,
    seed_diffusion,
    seed_params,
)

VECTORS = Path(__file__).parent / "data" / "hp1_vectors.json"


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def test_scheme_and_unicode_pin():
    assert HASH_SCHEME == "hp1"
    assert UNICODE_VERSION == "15.0.0"  # Python 3.12; a change here is a cross-impl risk (spec §1)


def test_known_sha256():
    assert message_hash("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


@pytest.mark.parametrize("ch", list(TRIM_CHARS))
def test_each_trim_char_removed_both_ends(ch):
    assert canonicalize(f"{ch}{ch}hi{ch}") == "hi"


def test_trim_set_is_exactly_eight():
    assert [f"{ord(c):04X}" for c in TRIM_CHARS] == ["0009", "000A", "000B", "000C", "000D", "0020", "00A0", "FEFF"]


@pytest.mark.parametrize("ch", [" ", "　", "​", "\u0085", " ", "᠎", " "])
def test_other_whitespace_not_trimmed(ch):
    # OQ-11: only the explicit set; Python's str.strip() would remove several of these.
    assert canonicalize(f"{ch}hi{ch}") == f"{ch}hi{ch}"


def test_inner_whitespace_case_punctuation_preserved():
    assert canonicalize("  Hello,   World!\t\tOK  ") == "Hello,   World!\t\tOK"


@pytest.mark.parametrize("raw,canon", [
    ("a\r\nb", "a\nb"),
    ("a\rb", "a\nb"),
    ("a\r\r\nb", "a\n\nb"),
    ("a\n\rb", "a\n\nb"),
    ("\r\nx\r\n", "x"),
])
def test_line_endings(raw, canon):
    assert canonicalize(raw) == canon


@pytest.mark.parametrize("raw,canon", [
    ("é", "é"),                      # combining acute composes
    ("각", "각"),           # Hangul jamo -> syllable
    ("Å", "Å"),                       # Angstrom sign singleton -> Å
    ("ﬁ", "ﬁ"),                       # NFC (not NFKC): ligature kept
    ("q̣̇", "q̣̇"),         # canonical reordering of marks
    (" ́", "́"),                      # trim happens after NFC: space removed, mark stays
])
def test_nfc(raw, canon):
    assert canonicalize(raw) == canon


def test_nfc_hash_equals_precomposed():
    assert message_hash("Café") == message_hash("Café") == sha("Café".encode("utf-8"))


@pytest.mark.parametrize("s", [
    "\U0001F468‍\U0001F469‍\U0001F467",   # ZWJ family
    "\U0001F44D\U0001F3FD",                          # skin tone modifier
    "\U0001F1E9\U0001F1EA",                          # flag (regional indicators)
    "שלום עולם",                                     # RTL
    "‮abc‬",                               # bidi override kept as typed
    "我爱你",                                         # CJK
    "a­b",                                      # soft hyphen kept
])
def test_preserved_exactly(s):
    assert canonicalize(s) == s
    assert message_hash(s) == sha(s.encode("utf-8"))


@pytest.mark.parametrize("raw", ["", " ", "\t\n\r ﻿\x0b\x0c", "\r\n\r\n"])
def test_empty(raw):
    with pytest.raises(ValueError, match="^empty$"):
        canonicalize(raw)


def test_length_limit_code_points():
    assert MAX_CODE_POINTS == 1000
    assert canonicalize("a" * 1000) == "a" * 1000
    assert canonicalize("  " + "a" * 1000 + "\n") == "a" * 1000  # counted after trim
    with pytest.raises(ValueError, match="^too_long$"):
        canonicalize("a" * 1001)
    # 1000 astral code points = 2000 UTF-16 units (JS .length!) — still allowed.
    assert len(canonicalize("\U0001F600" * 1000)) == 1000
    # 1200 input code points that NFC-compose to 600 — allowed (counted after normalization).
    assert len(canonicalize("é" * 600)) == 600


@pytest.mark.parametrize("raw", [chr(0xD800), "a" + chr(0xDFFF) + "b", chr(0xD83D) + chr(0xDE00)])
def test_surrogates_rejected(raw):
    with pytest.raises(ValueError, match="^surrogate$"):
        canonicalize(raw)


def test_render_key_layout():
    mh = message_hash("abc")
    expect = hashlib.sha256(b"hashprint/hp1/render\x00" + bytes.fromhex(mh) + b"\x00flow-field\x000.1.0-dev").digest()
    assert render_key(mh, "flow-field", "0.1.0-dev") == expect
    assert render_key(mh, "marbling", "0.1.0-dev") != expect
    assert render_key(mh, "flow-field", "0.1.1-dev") != expect


@pytest.mark.parametrize("bad", ["A" * 64, "a" * 63, "a" * 65, "g" * 64, " " + "a" * 63])
def test_render_key_rejects_bad_hash(bad):
    with pytest.raises(ValueError):
        render_key(bad, "flow-field", "0.1.0-dev")


def test_render_key_rejects_nul_and_empty():
    mh = message_hash("abc")
    with pytest.raises(ValueError):
        render_key(mh, "flow\x00field", "0.1.0-dev")
    with pytest.raises(ValueError):
        render_key(mh, "", "0.1.0-dev")


def test_seeds():
    rk = render_key(message_hash("abc"), "flow-field", "0.1.0-dev")
    sd = seed_diffusion(rk)
    sp = seed_params(rk)
    assert 0 <= sd < 2**64
    assert sd == int.from_bytes(hashlib.sha256(b"seed/diffusion\x00" + rk).digest()[:8], "big")
    assert sp == hashlib.sha256(b"seed/params\x00" + rk).digest() and len(sp) == 32
    assert sp[:8] != sd.to_bytes(8, "big")  # domain separation
    with pytest.raises(ValueError):
        seed_diffusion(rk[:31])


def test_frozen_vectors():
    """Regression: the hp1 vectors this implementation produced must never change (G3)."""
    data = json.loads(VECTORS.read_text("utf-8"))
    assert data["hash_scheme"] == "hp1" and len(data["vectors"]) >= 20
    for v in data["vectors"]:
        raw = v["input"]
        if v.get("error"):
            with pytest.raises(ValueError, match=f"^{v['error']}$"):
                canonicalize(raw)
            continue
        canon = canonicalize(raw)
        assert canon.encode("utf-8").hex() == v["canonical_utf8_hex"]
        mh = message_hash(raw)
        assert mh == v["message_hash"]
        rk = render_key(mh, v["style_id"], v["engine_version"])
        assert rk.hex() == v["render_key"]
        assert seed_diffusion(rk) == int(v["seed_diffusion"])
        assert seed_params(rk).hex() == v["seed_params"]
