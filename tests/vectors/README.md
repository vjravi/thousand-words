# tests/vectors — HASH_SCHEME hp1 cross-implementation test vectors

Owner: tester (T-10). Refs: FR-1, FR-2, G1 (browser hashing), G3 (frozen spec), NFR-1.
Spec: [docs/architecture/hashing-spec.md](../../docs/architecture/hashing-spec.md) (still DRAFT until T-05
freezes it) + ADR-0006 D8 (OQ-11: explicit 8-character trim set).

| File | What |
|---|---|
| `hp1.json` | The vectors (101 in `vectors`, 4 in `unicode_divergence_probes`). Generated. Do not hand-edit. |
| `generate_hp1.py` | Independent stdlib-only reference implementation of the spec that writes `hp1.json`. It imports nothing from `engine/`, `frontend/` or `spikes/`. |
| `test_vectors_python.py` | unittest/pytest: the JSON equals a fresh generation; equivalence classes; `tw_engine.hashing` vs every vector (skips if the engine can't be imported). |
| `../js/hash_vectors.test.mjs` | node:test: an independent inline JS reference + `frontend/src/js/hash.js` vs every vector. |

## Producing the vectors
```sh
python3.12 tests/vectors/generate_hp1.py           # rewrite hp1.json
python3.12 tests/vectors/generate_hp1.py --check   # CI: exit 1 if hp1.json is stale or hand-edited
```
- **Canonical generator runtime: CPython 3.12, `unicodedata.unidata_version` = 15.0.0**, the same runtime as
  the engine (ADR-0006 D1). Generated on 2026-12-16 with CPython 3.12.10.
- The main `vectors` do not depend on the Unicode version: `--check` also passes on CPython 3.15
  (Unicode 17.0.0), and Node 26 (ICU 78.3, Unicode 17.0) gives the same results. Only characters assigned
  well before Unicode 15 are used.
- Output is deterministic (no timestamps, fixed order, ASCII-only JSON), so a diff in review shows exactly
  what changed. Once T-05 freezes hp1, vectors may only be **added**, never changed. A changed hash means a
  spec change, which needs a new HASH_SCHEME and an ADR (G3).

## Format
Top level: `hash_scheme`, `unicode_version`, `max_code_points` (1000), `trim_set`, `error_codes`,
`error_precedence`, `render_key_inputs`, `vectors`, `unicode_divergence_probes`.

Each vector:
| Field | Meaning |
|---|---|
| `name` | Unique, stable id (used in failure messages). |
| `input_codepoints` | The input as a list of ints, so invisible characters are unambiguous. May hold lone surrogates (D800–DFFF). No vector puts a high surrogate directly before a low one, so JS and Python build the same string. |
| `input_note` | What the vector tests, in ASCII. |
| `canonical_utf8_hex` | Canonical bytes (spec §1 steps 1–5) as hex, or `null` on error. |
| `canonical_codepoint_count` | Length of the canonical string in code points, or `null`. |
| `message_hash` | SHA-256 of the canonical bytes, 64 lowercase hex, or `null` on error. |
| `error` | `null`, or `"empty"`, `"too_long"` or `"surrogate"`. |
| `style_id`, `engine_version`, `render_key_hex`, `seed_diffusion`, `seed_diffusion_hex`, `seed_params_hex` | Only on vectors with render data (style `color-field`, engine `0.1.0-dev`), spec §3. **`seed_diffusion` is a decimal string**, because a uint64 does not fit in a JS Number (2^53). Parse it with `int()` or `BigInt()`. |

`unicode_divergence_probes`: inputs (scripts added in Unicode 16.0) whose NFC result is different under
Unicode 15.0 and under 16.0+. Each probe has expected results for both: `unicode_15` and `unicode_16_plus`.
They are **informational**. Tests report which branch a runtime follows. They do not fail on the branch,
because the spec doesn't yet say what to do (see "Open issues").

## Spec interpretations made by the reference (need confirmation in T-05)
1. **Order:** line endings → NFC → trim → reject checks → UTF-8, as numbered in the spec.
2. **Length limit** is counted on the **final canonical string (after trim)**, in code points. So
   `"  " + 1000×"a" + "\r\n"` is valid, and 1000×U+0958 is `too_long` (NFC expands each to 2 code points).
3. **Error precedence:** `surrogate` > `empty` > `too_long`. Surrogates are checked on the raw input. This is
   equivalent to checking at the end, because no step adds or removes a surrogate.
4. **Not rejected:** control characters (U+0000), noncharacters (U+FFFE, U+10FFFF), private use. The spec
   lists only empty / too long / surrogate.
5. Trimming works per code point and can leave an orphan combining mark (`" ́x"` → `"́x"`).

## Consuming the vectors
**Engine (Python, pytest or unittest)**: `tw_engine.hashing.canonicalize(str) -> str` raises
`ValueError(code)`. `message_hash(str) -> hex`, `render_key(hex, style, engine) -> bytes`,
`seed_diffusion(bytes) -> int`, `seed_params(bytes) -> bytes`.
```sh
python3.12 -m unittest discover -s tests/vectors -p 'test_*.py' -v
TW_VECTORS_NO_SRC=1 python -m pytest tests/vectors   # inside the container: test the installed package only
```
**Frontend (node:test)**: `frontend/src/js/hash.js` exports `canonicalize`, `validate`, `canonicalBytes`,
`messageHash`. The test maps its `'too-long'` to `too_long`.
```sh
node --test 'tests/js/**/*.test.mjs'    # Node >= 22; Node 26 doesn't accept a bare directory argument
```
Build a JS input with `String.fromCodePoint(...v.input_codepoints)`. Never use `TextEncoder` on a string
with lone surrogates: it silently writes U+FFFD. Reject first.

**Browsers (manual / Playwright, see tests/STRATEGY.md S-VEC-3)**: run the same vectors in Chromium,
Firefox and WebKit, because their ICU/Unicode versions differ from Node's.

## Open issues found while producing the vectors
- **Unicode-version divergence (blocking for the T-05 freeze).** The engine (CPython 3.12) uses Unicode 15.0,
  while current browsers and Node use 16.0/17.0. For text in scripts added in Unicode 16 (Tulu-Tigalari,
  Gurung Khema, Kirat Rai, …), NFC gives **different canonical bytes, so a different message_hash**, in the
  browser than in `tw hash` / `tw verify`. Running the engine on a newer Python would change its hashes too
  (verified on CPython 3.15). The spec has to choose, for example: (a) pin a Unicode version and reject code
  points unassigned in it, in both implementations, or (b) declare the browser hash authoritative and document
  the CLI difference. Filed in the T-10 hand-off.
- `hash.js` uses error code `'too-long'`. The vectors (and `tw_engine`) use `too_long`.
