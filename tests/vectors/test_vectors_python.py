"""hp1 test vectors — Python side. Owner: tester (T-10). Refs: FR-1, FR-2, G1, G3, NFR-1.

stdlib unittest only (no conftest, no pytest plugins); pytest collects it as well.

    python3.12 -m unittest discover -s tests/vectors -p 'test_*.py' -v
    python3.12 -m pytest tests/vectors            # when pytest is installed

Suites:
  ReferenceGenerator  hp1.json equals a fresh run of the independent generator; internal invariants.
  EngineHashing       tw_engine.hashing vs every vector. Skips cleanly when tw_engine is not importable.
                      Import order: installed package first, then <repo>/engine/src (stdlib-only module).
                      Set TW_VECTORS_NO_SRC=1 to test only an installed package (CI inside the container).
"""
from __future__ import annotations

import importlib
import importlib.util
import json
import os
import sys
import unicodedata
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
VECTORS_PATH = os.path.join(HERE, "hp1.json")

with open(VECTORS_PATH, encoding="ascii") as _f:
    DOC = json.load(_f)
VECTORS = DOC["vectors"]
BY_NAME = {v["name"]: v for v in VECTORS}


def _input(v: dict) -> str:
    return "".join(chr(c) for c in v["input_codepoints"])


def _load_generator():
    spec = importlib.util.spec_from_file_location("generate_hp1", os.path.join(HERE, "generate_hp1.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _load_engine_hashing():
    """Return (module, origin) or (None, reason)."""
    try:
        return importlib.import_module("tw_engine.hashing"), "installed"
    except ImportError as e:
        installed_err = e
    if os.environ.get("TW_VECTORS_NO_SRC") == "1":
        return None, f"tw_engine not installed ({installed_err}); TW_VECTORS_NO_SRC=1"
    src = os.path.join(ROOT, "engine", "src")
    if not os.path.isfile(os.path.join(src, "tw_engine", "hashing.py")):
        return None, "tw_engine not installed and engine/src/tw_engine/hashing.py not present yet"
    sys.path.insert(0, src)
    old_dwb, sys.dont_write_bytecode = sys.dont_write_bytecode, True  # never write .pyc into engine/
    try:
        for k in [k for k in sys.modules if k == "tw_engine" or k.startswith("tw_engine.")]:
            del sys.modules[k]
        return importlib.import_module("tw_engine.hashing"), f"source tree {src}"
    except Exception as e:  # e.g. package __init__ imports torch which is absent here
        return None, f"engine/src present but import failed: {type(e).__name__}: {e}"
    finally:
        sys.path.remove(src)
        sys.dont_write_bytecode = old_dwb


class ReferenceGenerator(unittest.TestCase):
    """The committed JSON is exactly what the independent reference produces (no hand edits)."""

    def test_json_matches_fresh_generation(self):
        gen = _load_generator()
        with open(VECTORS_PATH, encoding="ascii") as f:
            self.assertEqual(f.read(), gen.dump(gen.build_document()),
                             "hp1.json differs from generate_hp1.py output; regenerate with Python 3.12")

    def test_shape(self):
        self.assertEqual(DOC["hash_scheme"], "hp1")
        self.assertGreaterEqual(len(VECTORS), 30)
        self.assertEqual(len(BY_NAME), len(VECTORS), "duplicate names")
        for v in VECTORS:
            for k in ("name", "input_codepoints", "input_note", "canonical_utf8_hex", "message_hash", "error"):
                self.assertIn(k, v, v["name"])
            self.assertIn(v["error"], (None, "empty", "too_long", "surrogate"))
            if v["error"] is None:
                self.assertRegex(v["message_hash"], r"^[0-9a-f]{64}$")
            else:
                self.assertIsNone(v["message_hash"])
                self.assertIsNone(v["canonical_utf8_hex"])
        self.assertGreaterEqual(sum(1 for v in VECTORS if "render_key_hex" in v), 3)
        for e in ("empty", "too_long", "surrogate"):
            self.assertTrue(any(v["error"] == e for v in VECTORS), e)

    def test_equivalence_classes(self):
        """Inputs the spec says are equivalent must share a hash; deliberate near-misses must not."""
        same = [
            ["lf_two_lines", "crlf_two_lines", "cr_two_lines"],
            ["nfc_e_acute_decomposed", "nfc_e_acute_precomposed"],
            ["nfc_hangul_jamo", "nfc_hangul_precomposed"],
            ["nfc_combining_reorder", "nfc_combining_order_swapped"],
            ["trim_reference_hello"] + [n for n in BY_NAME if n.startswith("trim_") and
                                       (n.endswith("_leading") or n.endswith("_trailing"))],
        ]
        for group in same:
            hashes = {BY_NAME[n]["message_hash"] for n in group}
            self.assertEqual(len(hashes), 1, group)
        self.assertEqual(len(same[-1]), 17)  # 8 trim chars x 2 positions + reference
        different = [
            ("ascii_hello_world", "case_preserved_upper"),
            ("ascii_hello_world", "case_preserved_mixed"),
            ("emoji_heart_with_vs16", "emoji_heart_without_vs16"),
            ("trim_reference_hello", "not_trimmed_em_space"),
            ("trim_reference_hello", "not_trimmed_zero_width_space"),
            ("trim_reference_hello", "not_trimmed_next_line"),
        ]
        for a, b in different:
            self.assertNotEqual(BY_NAME[a]["message_hash"], BY_NAME[b]["message_hash"], (a, b))

    def test_length_boundaries(self):
        self.assertEqual(BY_NAME["length_exactly_1000_ascii"]["canonical_codepoint_count"], 1000)
        self.assertEqual(BY_NAME["length_1001_ascii"]["error"], "too_long")
        self.assertEqual(BY_NAME["length_2000_raw_1000_after_nfc"]["error"], None)
        self.assertEqual(BY_NAME["length_1000_raw_2000_after_nfc_expansion"]["error"], "too_long")

    def test_generator_unicode_note(self):
        """Main vectors are Unicode-version independent; record what this run used."""
        print(f"\n[vectors] python {sys.version.split()[0]} unicodedata {unicodedata.unidata_version}",
              file=sys.stderr)


_ENGINE, _ENGINE_ORIGIN = _load_engine_hashing()


@unittest.skipIf(_ENGINE is None, f"tw_engine.hashing unavailable: {_ENGINE_ORIGIN}")
class EngineHashing(unittest.TestCase):
    """tw_engine.hashing (the CLI/server reference) against every vector."""

    @classmethod
    def setUpClass(cls):
        print(f"\n[vectors] tw_engine.hashing from {_ENGINE_ORIGIN}; "
              f"UNICODE_VERSION={getattr(_ENGINE, 'UNICODE_VERSION', '?')}", file=sys.stderr)

    @staticmethod
    def _error_code(exc: BaseException) -> str | None:
        for attr in ("code", "reason"):
            val = getattr(exc, attr, None)
            if isinstance(val, str):
                return val
        return exc.args[0] if exc.args and isinstance(exc.args[0], str) else None

    def test_constants(self):
        self.assertEqual(_ENGINE.HASH_SCHEME, "hp1")
        self.assertEqual(_ENGINE.MAX_CODE_POINTS, DOC["max_code_points"])
        trim = sorted(f"U+{ord(c):04X}" for c in _ENGINE.TRIM_CHARS)
        self.assertEqual(trim, sorted(DOC["trim_set"]))

    def test_canonicalize_and_hash(self):
        for v in VECTORS:
            with self.subTest(v["name"]):
                text = _input(v)
                if v["error"] is not None:
                    with self.assertRaises(ValueError) as cm:
                        _ENGINE.canonicalize(text)
                    self.assertEqual(self._error_code(cm.exception), v["error"])
                    with self.assertRaises(ValueError):
                        _ENGINE.message_hash(text)
                    continue
                canon = _ENGINE.canonicalize(text)
                self.assertEqual(canon.encode("utf-8").hex(), v["canonical_utf8_hex"])
                self.assertEqual(len(canon), v["canonical_codepoint_count"])
                self.assertEqual(_ENGINE.message_hash(text), v["message_hash"])

    def test_render_key_and_seeds(self):
        n = 0
        for v in VECTORS:
            if "render_key_hex" not in v:
                continue
            n += 1
            with self.subTest(v["name"]):
                rk = _ENGINE.render_key(v["message_hash"], v["style_id"], v["engine_version"])
                self.assertEqual(bytes(rk).hex(), v["render_key_hex"])
                self.assertEqual(_ENGINE.seed_diffusion(rk), int(v["seed_diffusion"]))
                self.assertEqual(f"{_ENGINE.seed_diffusion(rk):016x}", v["seed_diffusion_hex"])
                self.assertEqual(bytes(_ENGINE.seed_params(rk)).hex(), v["seed_params_hex"])
        self.assertGreaterEqual(n, 3)

    def test_unicode_divergence_probes_follow_declared_version(self):
        """Informational branch check: the engine must follow its own UNICODE_VERSION consistently."""
        uv = getattr(_ENGINE, "UNICODE_VERSION", unicodedata.unidata_version)
        branch = "unicode_15" if uv.startswith("15.") else "unicode_16_plus"
        for p in DOC["unicode_divergence_probes"]:
            with self.subTest(p["name"]):
                canon = _ENGINE.canonicalize("".join(chr(c) for c in p["input_codepoints"]))
                self.assertEqual(canon.encode("utf-8").hex(), p[branch]["canonical_utf8_hex"])


if __name__ == "__main__":
    unittest.main()
