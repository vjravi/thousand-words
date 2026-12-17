#!/usr/bin/env python3
"""Independent reference generator for HASH_SCHEME hp1 test vectors (tests/vectors/hp1.json).

Owner: tester (T-10). Requirements: FR-1, FR-2, G1, G3, NFR-1 (cross-implementation determinism).

This file implements docs/architecture/hashing-spec.md DIRECTLY, with the Python standard library only.
It must NOT import tw_engine, frontend code or spike code: its value is that it is a second, independent
implementation of the spec. Engine (pytest) and frontend (node:test) implementations are checked against
the JSON it writes.

Usage (from anywhere):
    python3.12 tests/vectors/generate_hp1.py            # (re)write tests/vectors/hp1.json
    python3.12 tests/vectors/generate_hp1.py --check    # exit 1 if hp1.json differs from a fresh run
    python3.12 tests/vectors/generate_hp1.py --stdout   # print JSON, write nothing

The canonical generator runtime is CPython 3.12 (the engine runtime, ADR-0006 D1), whose unicodedata is
Unicode 15.0.0. The main vectors are chosen so that they do not depend on the Unicode version (all inputs
use characters assigned long before Unicode 15). Inputs whose NFC result DOES depend on the Unicode
version are kept apart in "unicode_divergence_probes" (informational, see README.md).

Output is deterministic: no timestamps, stable ordering, ASCII-only JSON.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import unicodedata

HASH_SCHEME = "hp1"
MAX_CODE_POINTS = 1000  # OQ-5 / FR-1: counted in code points of the canonical string
# hashing-spec section 1.3 / ADR-0006 D8 (OQ-11): the explicit trim set. Nothing else is trimmed.
TRIM_SET = (0x0009, 0x000A, 0x000B, 0x000C, 0x000D, 0x0020, 0x00A0, 0xFEFF)
_TRIM = frozenset(chr(c) for c in TRIM_SET)

RENDER_DOMAIN = b"hashprint/hp1/render"
SEED_DIFFUSION_DOMAIN = b"seed/diffusion"
SEED_PARAMS_DOMAIN = b"seed/params"

# Render-key vectors use these (task T-10).
RK_STYLE = "color-field"
RK_ENGINE = "0.1.0-dev"

# Error precedence used by this reference (an interpretation; see README "Spec interpretations").
ERROR_PRECEDENCE = ["surrogate", "empty", "too_long"]


class CanonError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def canonicalize(text: str) -> bytes:
    """hashing-spec section 1, steps 1-6. Returns canonical UTF-8 bytes or raises CanonError."""
    # Step 6 (surrogates) is checked on the input: no step can create or remove a surrogate
    # (they are not in the trim set and NFC leaves them alone), so the result is the same as checking at
    # the end, and it guarantees "surrogate" wins over "empty"/"too_long".
    if any(0xD800 <= ord(ch) <= 0xDFFF for ch in text):
        raise CanonError("surrogate")
    # Step 1: CRLF and lone CR -> LF. CRLF first, so "\r\r\n" -> "\n\n".
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # Step 2: NFC.
    text = unicodedata.normalize("NFC", text)
    # Step 3: trim the explicit set, by code point, from both ends.
    start, end = 0, len(text)
    while start < end and text[start] in _TRIM:
        start += 1
    while end > start and text[end - 1] in _TRIM:
        end -= 1
    text = text[start:end]
    # Step 6: rejects.
    if len(text) == 0:
        raise CanonError("empty")
    if len(text) > MAX_CODE_POINTS:  # Python str length == code points
        raise CanonError("too_long")
    # Step 5: UTF-8, no BOM.
    return text.encode("utf-8")


def message_hash(canonical: bytes) -> bytes:
    return hashlib.sha256(canonical).digest()


def render_key(msg_hash: bytes, style_id: str, engine_version: str) -> bytes:
    assert len(msg_hash) == 32
    return hashlib.sha256(
        RENDER_DOMAIN + b"\x00" + msg_hash + b"\x00"
        + style_id.encode("utf-8") + b"\x00" + engine_version.encode("utf-8")
    ).digest()


def seed_diffusion(rk: bytes) -> int:
    return int.from_bytes(hashlib.sha256(SEED_DIFFUSION_DOMAIN + b"\x00" + rk).digest()[0:8], "big")


def seed_params(rk: bytes) -> bytes:
    return hashlib.sha256(SEED_PARAMS_DOMAIN + b"\x00" + rk).digest()


# --------------------------------------------------------------------------------------------------
# Vector inputs. Each entry: (name, code points, note, with_render_key).
# --------------------------------------------------------------------------------------------------

def cps(s: str) -> list[int]:
    return [ord(c) for c in s]


TRIM_NAMES = {
    0x0009: "tab", 0x000A: "lf", 0x000B: "vt", 0x000C: "ff",
    0x000D: "cr", 0x0020: "space", 0x00A0: "nbsp", 0xFEFF: "bom",
}


def build_inputs() -> list[tuple[str, list[int], str, bool]]:
    v: list[tuple[str, list[int], str, bool]] = []
    add = lambda name, cp, note, rk=False: v.append((name, cp, note, rk))  # noqa: E731

    # --- ASCII, case, inner whitespace -------------------------------------------------------------
    add("ascii_hello_world", cps("hello world"), "Plain ASCII.", True)
    add("ascii_single_char", cps("a"), "Shortest valid message: one code point.")
    add("ascii_punctuation", cps("I love you!"), "ASCII with punctuation; a guessable message (OQ-6).")
    add("case_preserved_upper", cps("HELLO WORLD"), "Case is preserved: hash differs from ascii_hello_world.")
    add("case_preserved_mixed", cps("Hello World"), "Mixed case; differs from both lower and upper.")
    add("inner_spaces_preserved", cps("hello   world"), "Three inner spaces are kept.")
    add("inner_tab_and_newline_preserved", cps("a\tb\nc"), "Inner TAB and LF are kept.")
    add("ascii_nul_inside", cps("a\x00b"), "U+0000 inside: the spec does not reject control characters.")

    # --- Line endings ------------------------------------------------------------------------------
    add("lf_two_lines", cps("line1\nline2"), "Reference for the line-ending vectors.")
    add("crlf_two_lines", cps("line1\r\nline2"), "CRLF -> LF; same hash as lf_two_lines.")
    add("cr_two_lines", cps("line1\rline2"), "Lone CR -> LF; same hash as lf_two_lines.")
    add("mixed_line_endings", cps("a\r\nb\rc\nd\r\r\ne\n\rf"),
        "CRLF, CR, LF, CR+CRLF (two LFs), LF+CR (two LFs) -> a\\nb\\nc\\nd\\n\\ne\\n\\nf.")
    add("crlf_blank_lines_inside", cps("a\r\n\r\nb"), "Blank line inside is preserved as \\n\\n.")
    add("line_endings_at_both_ends", cps("\r\n\r  hello\r\n \r"), "Leading/trailing CR/LF/space are trimmed.")

    # --- NFC ---------------------------------------------------------------------------------------
    add("nfc_e_acute_decomposed", cps("Café"), "e + U+0301 composes to U+00E9.", True)
    add("nfc_e_acute_precomposed", cps("Café"), "Already NFC; same hash as nfc_e_acute_decomposed.")
    add("nfc_hangul_jamo", [0x1112, 0x1161, 0x11AB, 0x1100, 0x116E, 0x11A8],
        "Conjoining jamo compose to U+D55C U+AD6D (Korean 'hangug').")
    add("nfc_hangul_precomposed", [0xD55C, 0xAD6D], "Same hash as nfc_hangul_jamo.")
    add("nfc_combining_reorder", cps("ậ"),
        "a + circumflex + dot below: canonical reordering then composition to U+1EAD.")
    add("nfc_combining_order_swapped", cps("ậ"), "Other mark order; same hash as nfc_combining_reorder.")
    add("nfc_vietnamese_decomposed", cps("Tiếng Việt"),
        "Stacked Vietnamese marks compose to U+1EBF and U+1EC7.")
    add("nfc_singletons", [0x212B, 0x2126, 0x212A],
        "Angstrom, Ohm, Kelvin signs: NFC singleton mappings to U+00C5 U+03A9 U+004B.")
    add("nfc_cjk_compat_ideograph", [0xF900, 0x8C48],
        "U+F900 is a CJK compatibility ideograph; NFC maps it to U+8C48, so both chars become U+8C48.")
    add("nfc_composition_exclusion_expands", [0x0958],
        "U+0958 DEVANAGARI QA is composition-excluded: NFC yields 2 code points (U+0915 U+093C).")
    add("nfc_kana_voiced_mark", [0x304B, 0x3099, 0x3063, 0x3053, 0x3046],
        "ka + combining voiced mark U+3099 composes to U+304C ('gakkou').")
    add("combining_mark_leading", cps("́abc"), "A leading combining mark has no base and stays.")
    add("combining_mark_after_trimmed_space", cps(" ́x"),
        "Space + U+0301 does not compose; the space is trimmed, leaving an orphan U+0301 at the start.")
    add("combining_mark_after_trailing_space", cps("x ́"),
        "The last code point is U+0301 (not in trim set), so the inner space stays.")
    add("zalgo_many_marks", cps("Z͑ͫ̓ͪ̂a̐̔͆l̖̗g̥o"),
        "Many combining marks; NFC only reorders where ccc requires.")

    # --- Trim set: each char at start and at end ---------------------------------------------------
    for cp in TRIM_SET:
        n = TRIM_NAMES[cp]
        add(f"trim_{n}_leading", [cp] + cps("hello"), f"U+{cp:04X} at start is trimmed; same hash as 'hello'.")
        add(f"trim_{n}_trailing", cps("hello") + [cp], f"U+{cp:04X} at end is trimmed; same hash as 'hello'.")
    add("trim_reference_hello", cps("hello"), "Reference hash for all trim_* vectors.")
    add("trim_all_eight_both_ends_inner_kept",
        list(TRIM_SET) + cps("hello  world﻿x") + list(reversed(TRIM_SET)),
        "All 8 trim chars at both ends are removed; inner space, NBSP and BOM are kept.")

    # --- Whitespace-like characters NOT in the trim set --------------------------------------------
    for cp, label in [(0x2003, "em_space"), (0x3000, "ideographic_space"), (0x200B, "zero_width_space"),
                      (0x2028, "line_separator"), (0x0085, "next_line"), (0x1680, "ogham_space"),
                      (0x180E, "mongolian_vowel_separator"), (0x202F, "narrow_nbsp")]:
        add(f"not_trimmed_{label}", [cp] + cps("hello") + [cp],
            f"U+{cp:04X} at both ends is NOT in the trim set and stays (JS trim()/Python strip() differ here).")
    add("not_trimmed_en_quad_becomes_en_space", [0x2000] + cps("hi"),
        "U+2000 EN QUAD is NFC-mapped to U+2002 EN SPACE, which is not trimmed.")
    add("zero_width_space_only", [0x200B], "Only U+200B: not empty, it is a valid 1-code-point message.")
    add("ideographic_space_only", [0x3000], "Only U+3000: valid, not trimmed.")
    add("bom_in_middle", cps("hello﻿world"), "U+FEFF inside the message is kept.")
    add("bom_both_ends_and_middle", cps("﻿a﻿b﻿"), "Outer BOMs trimmed, inner BOM kept.")
    add("nbsp_inside_kept", cps("a b"), "Inner NBSP is kept.")

    # --- Emoji -------------------------------------------------------------------------------------
    add("emoji_single", [0x1F600], "One astral emoji: 1 code point, 2 UTF-16 units, 4 UTF-8 bytes.")
    add("emoji_zwj_family", [0x1F468, 0x200D, 0x1F469, 0x200D, 0x1F467, 0x200D, 0x1F466],
        "Family ZWJ sequence (7 code points).", True)
    add("emoji_skin_tone", [0x1F44D, 0x1F3FD], "Thumbs up + medium skin tone modifier.")
    add("emoji_zwj_with_skin_tone", [0x1F9D1, 0x1F3FD, 0x200D, 0x1F4BB], "Technologist, medium skin tone.")
    add("emoji_heart_with_vs16", [0x2764, 0xFE0F], "Heart + VS16: VS16 is kept.")
    add("emoji_heart_without_vs16", [0x2764], "Heart without VS16: hash differs from emoji_heart_with_vs16.")
    add("emoji_keycap", [0x0031, 0xFE0F, 0x20E3], "Keycap 1.")
    add("emoji_flags_regional_indicators", [0x1F1E9, 0x1F1EA, 0x1F1EF, 0x1F1F5], "Flags DE + JP.")
    add("emoji_flag_tag_sequence", [0x1F3F4, 0xE0067, 0xE0062, 0xE0065, 0xE006E, 0xE0067, 0xE007F],
        "Flag of England (tag sequence).")
    add("emoji_text_mixed", cps("love ") + [0x1F49C] + cps(" you"), "Emoji between words.")

    # --- Scripts -------------------------------------------------------------------------------------
    add("cjk_chinese", [0x5343, 0x8A00, 0x4E07, 0x8BED], "Chinese 'thousand words'.", True)
    add("cjk_japanese_mixed", cps("日本語のテキスト"), "Japanese kanji + kana.")
    add("rtl_arabic", cps("مرحبا بالعالم"),
        "Arabic 'hello world'; logical order is hashed, not display order.", True)
    add("rtl_arabic_harakat", cps("مُحَمَّد"),
        "Arabic with harakat; shadda+fatha get canonically reordered by NFC.")
    add("rtl_hebrew", cps("שלום"), "Hebrew 'shalom', no points.")
    add("rtl_hebrew_niqqud_reorder", [0x05E9, 0x05B8, 0x05C1, 0x05DC, 0x05D5, 0x05B9, 0x05DD],
        "Hebrew with qamats before shin dot; NFC reorders by combining class.")
    add("rtl_with_bidi_marks", [0x200F] + cps("abc") + [0x200E], "RLM/LRM at the ends are not trimmed.")
    add("mixed_ltr_rtl_digits", cps("Order 66 הזמנה 123"), "Bidi mixed with digits.")

    # --- Other code point edges ------------------------------------------------------------------
    add("max_code_point", cps("x") + [0x10FFFF], "U+10FFFF (noncharacter) is not rejected by the spec.")
    add("private_use", [0xE000, 0xF8FF], "Private-use code points are kept.")
    add("bmp_noncharacter_fffe", cps("a") + [0xFFFE], "U+FFFE is not rejected by the spec.")

    # --- Length limit (code points of the canonical string) -------------------------------------
    add("length_exactly_1000_ascii", cps("a" * 1000), "Exactly 1000 code points: valid.", True)
    add("length_1001_ascii", cps("a" * 1001), "1001 code points: too_long.")
    add("length_1000_astral_emoji", [0x1F600] * 1000,
        "1000 code points but 2000 UTF-16 units: valid (JS .length would say 2000).")
    add("length_1001_astral_emoji", [0x1F600] * 1001, "1001 astral code points: too_long.")
    add("length_2000_raw_1000_after_nfc", cps("é" * 1000),
        "2000 code points typed, 1000 after NFC composition: valid.")
    add("length_1001_after_nfc_composition", cps("é" * 1001), "1001 after NFC: too_long.")
    add("length_1004_raw_1000_after_trim", cps("  " + "a" * 1000 + "\r\n"),
        "1004 typed, 1000 after trim: valid (limit applies to the canonical string).")
    add("length_1001_raw_1000_after_crlf", cps("a" * 500 + "\r\n" + "a" * 499),
        "1001 typed, CRLF->LF gives 1000: valid.")
    add("length_1000_raw_2000_after_nfc_expansion", [0x0958] * 1000,
        "1000 typed, but NFC expands each U+0958 to 2 code points (2000): too_long.")
    add("length_500_raw_1000_after_nfc_expansion", [0x0958] * 500,
        "500 typed, 1000 after NFC expansion: valid.")

    # --- Empty --------------------------------------------------------------------------------------
    add("empty_string", [], "No input: empty.")
    add("whitespace_only_trim_set", cps(" \t\r\n ﻿\x0b\x0c"), "Only trim-set chars: empty.")
    add("crlf_only", cps("\r\n\r\n"), "Only line endings: empty.")

    # --- Surrogates (never place a high surrogate directly before a low one: JS would pair them) --
    add("surrogate_lone_high", [0xD800], "Lone high surrogate: surrogate.")
    add("surrogate_lone_low_inside", cps("a") + [0xDC00] + cps("b"), "Lone low surrogate inside: surrogate.")
    add("surrogate_high_at_end", cps("abc") + [0xD83D], "Truncated emoji (high surrogate at end): surrogate.")
    add("surrogate_reversed_pair", [0xDE00, 0xD83D], "Low then high: two lone surrogates: surrogate.")
    add("surrogate_with_whitespace_only", [0x20, 0xDBFF, 0x20], "surrogate wins over empty (precedence).")
    add("surrogate_with_too_long", cps("a" * 1001) + [0xDFFF], "surrogate wins over too_long (precedence).")
    return v


# Inputs whose NFC output changed between Unicode 15.0 (CPython 3.12) and 16.0+ (current browsers/ICU).
# Values for 16.0+ were observed on CPython 3.15 (Unicode 17.0.0) and Node 26 / ICU 78 (Unicode 17.0).
DIVERGENCE_PROBES = [
    ("tulu_tigalari_vowel_sign_aa_aa", [0x113C2, 0x113C2], [0x113C5],
     "Tulu-Tigalari (added in Unicode 16.0): U+113C2 U+113C2 composes to U+113C5 only in Unicode >= 16."),
    ("tulu_tigalari_ee_au_length", [0x113C2, 0x113B8], [0x113C7],
     "Tulu-Tigalari: U+113C2 U+113B8 composes to U+113C7 only in Unicode >= 16."),
    ("gurung_khema_vowel_signs", [0x1611E, 0x1611E], [0x16121],
     "Gurung Khema (Unicode 16.0): U+1611E U+1611E composes to U+16121 only in Unicode >= 16."),
    ("kirat_rai_vowel_signs", [0x16D63, 0x16D67], [0x16D69],
     "Kirat Rai (Unicode 16.0): U+16D63 U+16D67 composes to U+16D69 only in Unicode >= 16."),
]


def vector_record(name: str, cp: list[int], note: str, with_rk: bool) -> dict:
    rec: dict = {"name": name, "input_codepoints": cp, "input_note": note}
    try:
        canon = canonicalize("".join(chr(c) for c in cp))
    except CanonError as e:
        rec.update(canonical_utf8_hex=None, canonical_codepoint_count=None, message_hash=None, error=e.code)
        return rec
    mh = message_hash(canon)
    rec.update(canonical_utf8_hex=canon.hex(), canonical_codepoint_count=len(canon.decode("utf-8")),
               message_hash=mh.hex(), error=None)
    if with_rk:
        rk = render_key(mh, RK_STYLE, RK_ENGINE)
        sd = seed_diffusion(rk)
        rec.update(style_id=RK_STYLE, engine_version=RK_ENGINE, render_key_hex=rk.hex(),
                   seed_diffusion=str(sd), seed_diffusion_hex=f"{sd:016x}", seed_params_hex=seed_params(rk).hex())
    return rec


def probe_record(name: str, cp: list[int], u16_cp: list[int], note: str) -> dict:
    # In Unicode 15.0 these code points are unassigned, so NFC leaves the input unchanged.
    u15 = "".join(chr(c) for c in cp).encode("utf-8")
    u16 = "".join(chr(c) for c in u16_cp).encode("utf-8")
    nfc_here = unicodedata.normalize("NFC", "".join(chr(c) for c in cp)).encode("utf-8")
    expected_here = u15 if unicodedata.unidata_version.startswith("15.") else u16
    assert nfc_here == expected_here, f"probe {name}: unexpected NFC on Unicode {unicodedata.unidata_version}"
    return {
        "name": name, "input_codepoints": cp, "input_note": note,
        "unicode_15": {"canonical_utf8_hex": u15.hex(), "message_hash": hashlib.sha256(u15).hexdigest()},
        "unicode_16_plus": {"canonical_utf8_hex": u16.hex(), "message_hash": hashlib.sha256(u16).hexdigest()},
    }


def build_document() -> dict:
    vectors = [vector_record(*args) for args in build_inputs()]
    names = [x["name"] for x in vectors]
    assert len(names) == len(set(names)), "duplicate vector names"
    probes = [probe_record(*p) for p in DIVERGENCE_PROBES]
    return {
        "hash_scheme": HASH_SCHEME,
        "spec": "docs/architecture/hashing-spec.md (DRAFT, T-05 not yet frozen) + ADR-0006 D8 (OQ-11 trim set)",
        "generator": "tests/vectors/generate_hp1.py (independent stdlib reference, owner: tester)",
        "generator_python": "3.12",
        "unicode_version": "15.0.0",
        "max_code_points": MAX_CODE_POINTS,
        "trim_set": [f"U+{c:04X}" for c in TRIM_SET],
        "error_codes": ["empty", "too_long", "surrogate"],
        "error_precedence": ERROR_PRECEDENCE,
        "render_key_inputs": {"style_id": RK_STYLE, "engine_version": RK_ENGINE},
        "notes": [
            "input_codepoints are Unicode scalar values or lone surrogates; JS: String.fromCodePoint(...cps).",
            "No vector places a high surrogate directly before a low surrogate.",
            "seed_diffusion is a decimal STRING (uint64 exceeds JS Number precision); seed_diffusion_hex too.",
            "Error vectors have canonical_utf8_hex = message_hash = null.",
            "unicode_divergence_probes are informational: results differ between Unicode 15.0 and 16.0+.",
        ],
        "vectors": vectors,
        "unicode_divergence_probes": probes,
    }


def dump(doc: dict) -> str:
    """ASCII-only, one vector per block, compact lists, stable order."""
    head = {k: v for k, v in doc.items() if k not in ("vectors", "unicode_divergence_probes")}
    out = ["{"]
    for k, v in head.items():
        out.append(f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=True)},")
    for key in ("vectors", "unicode_divergence_probes"):
        out.append(f"  {json.dumps(key)}: [")
        items = doc[key]
        for i, rec in enumerate(items):
            fields = [f"    {json.dumps(fk)}: {json.dumps(fv, ensure_ascii=True)}" for fk, fv in rec.items()]
            out.append("   {\n" + ",\n".join(fields) + "\n   }" + ("," if i < len(items) - 1 else ""))
        out.append("  ]" + ("," if key == "vectors" else ""))
    out.append("}")
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="compare with the committed hp1.json, write nothing")
    ap.add_argument("--stdout", action="store_true", help="print JSON instead of writing the file")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "hp1.json"))
    args = ap.parse_args(argv)

    if not unicodedata.unidata_version.startswith("15."):
        print(f"note: running with Unicode {unicodedata.unidata_version}; the canonical generator is "
              f"CPython 3.12 / Unicode 15.0.0. Main vectors must still match.", file=sys.stderr)
    text = dump(build_document())
    json.loads(text)  # sanity: valid JSON
    if args.stdout:
        sys.stdout.write(text)
        return 0
    if args.check:
        try:
            with open(args.out, encoding="ascii") as f:
                current = f.read()
        except FileNotFoundError:
            print(f"FAIL: {args.out} missing", file=sys.stderr)
            return 1
        if current != text:
            print(f"FAIL: {args.out} differs from a fresh generation", file=sys.stderr)
            return 1
        print(f"OK: {args.out} matches ({len(json.loads(text)['vectors'])} vectors)")
        return 0
    with open(args.out, "w", encoding="ascii", newline="\n") as f:
        f.write(text)
    print(f"wrote {args.out} ({len(json.loads(text)['vectors'])} vectors)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
