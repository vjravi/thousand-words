"""Generate hp1 test vectors from the reference implementation (run in the engine container).

    python scripts/gen_hp1_vectors.py > tests/data/hp1_vectors.json

Candidate input for tests/vectors/hp1.json (owned by tester / T-05). Inputs are synthetic test
strings, never user messages.
"""

import json
import sys

from tw_engine.hashing import (HASH_SCHEME, UNICODE_VERSION, canonicalize, message_hash, render_key,
                               seed_diffusion, seed_params)

INPUTS = [
    ("abc", "ascii"),
    ("hashprint demo 1", "demo hash 1"),
    ("hashprint demo 2", "demo hash 2"),
    ("hashprint demo 3", "demo hash 3"),
    ("hashprint demo 4", "demo hash 4"),
    ("  I love you \n", "trim spaces + LF"),
    ("﻿ \tI love you \r\n", "trim BOM/NBSP/TAB/CRLF"),
    ("line1\r\nline2\rline3\n", "line endings"),
    ("Café", "NFC compose"),
    ("Café", "precomposed equals NFC compose"),
    ("각", "hangul jamo"),
    ("Å", "angstrom singleton"),
    ("ﬁ", "ligature kept (not NFKC)"),
    ("q̣̇", "mark reordering"),
    (" ́x", "leading space then combining mark"),
    ("\U0001F468‍\U0001F469‍\U0001F467", "ZWJ emoji"),
    ("\U0001F44D\U0001F3FD \U0001F1E9\U0001F1EA", "skin tone + flag"),
    ("שלום עולם", "RTL hebrew"),
    ("مرحبا", "RTL arabic"),
    ("我爱你 　", "CJK + ideographic space not trimmed"),
    (" x ", "line separator not trimmed"),
    ("​x", "zero width space not trimmed"),
    ("Hello,   World!\t\tOK", "inner whitespace kept"),
    ("a" * 1000, "max length"),
    ("\U0001F600" * 1000, "1000 astral code points"),
    ("é" * 600, "1200 code points -> 600 after NFC"),
    ("a" * 1001, "too long"),
    ("", "empty"),
    (" \t\r\n ﻿\x0b\x0c", "only trim chars"),
    ("\ud800", "lone surrogate"),
]
STYLES = ["flow-field", "color-field", "marbling", "nebula"]


def main() -> None:
    out = []
    for i, (raw, note) in enumerate(INPUTS):
        v = {"note": note, "input": raw, "style_id": STYLES[i % len(STYLES)], "engine_version": "0.1.0-dev"}
        try:
            canon = canonicalize(raw)
        except ValueError as e:
            v["error"] = e.args[0]
            out.append(v)
            continue
        mh = message_hash(raw)
        rk = render_key(mh, v["style_id"], v["engine_version"])
        v.update({"canonical_utf8_hex": canon.encode("utf-8").hex(), "message_hash": mh,
                  "render_key": rk.hex(), "seed_diffusion": str(seed_diffusion(rk)),
                  "seed_params": seed_params(rk).hex()})
        out.append(v)
    doc = {"hash_scheme": HASH_SCHEME, "unicode_version": UNICODE_VERSION,
           "note": "seed_diffusion is a decimal string (uint64 exceeds JS Number precision)", "vectors": out}
    json.dump(doc, sys.stdout, ensure_ascii=True, indent=1)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
