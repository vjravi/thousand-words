# T-10 hand-off — test strategy + hp1 vectors (tester)

Status: ready for review. No product code, docs outside `docs/reviews/`, or backlog were edited. No commits.

## Delivered
| File | What |
|---|---|
| `tests/STRATEGY.md` | Suites S-VEC, S-GOLD, S-DET, S-VE, S-PRIV, S-API, S-PRINT, S-E2E, S-PERF/SAFE/LIC/PAY/INST, the FR/NFR/G coverage matrix, CI vs manual split, and open issues |
| `tests/vectors/generate_hp1.py` | Independent stdlib reference of hashing-spec hp1 (does not import engine/frontend code). `--check` mode for CI |
| `tests/vectors/hp1.json` | **101 vectors** (88 valid, 3 empty, 4 too_long, 6 surrogate; 6 with render_key/seeds for `color-field` / `0.1.0-dev`) + 4 Unicode divergence probes |
| `tests/vectors/README.md` | Format, how to produce and consume the vectors, spec interpretations |
| `tests/vectors/test_vectors_python.py` | unittest/pytest: JSON == fresh generation, equivalence classes, `tw_engine.hashing` vs all vectors (skips if not importable) |
| `tests/js/hash_vectors.test.mjs` | node:test: independent JS reference + `frontend/src/js/hash.js` vs all vectors |
| `tests/privacy/sentinel_scan.py` + `test_sentinel_scan.py` | Reusable sentinel-leak scanner (text, bytes, dirs, file names, gzip, PNG tEXt/zTXt/iTXt, PDF Flate streams/hex strings; up to 23 encodings incl. base64 at all alignments) + 15 unit tests |
| `tests/README.md` | Layout + commands |

Generator runtime: CPython 3.12.10, `unicodedata` 15.0.0 (= the engine runtime). Main vectors also verified
identical on CPython 3.15.2 (Unicode 17.0.0) and Node v26.7.0 (ICU 78.3, Unicode 17.0).

## Results (2026-12-16, macOS arm64 dev host, `PYTHONDONTWRITEBYTECODE=1`)
```
$ python3.12 tests/vectors/generate_hp1.py --check      -> OK ... matches (101 vectors), exit 0
$ python3 tests/vectors/generate_hp1.py --check         -> (3.15 / Unicode 17) OK, exit 0
$ python3.12 -m unittest discover -s tests/vectors -p 'test_*.py'   -> Ran 9 tests, OK (engine/src imported)
$ TW_VECTORS_NO_SRC=1 python3.12 -m unittest discover -s tests/vectors -p 'test_*.py' -> OK (skipped=4)
$ python3.12 -m unittest discover -s tests/privacy -p 'test_*.py'   -> Ran 15 tests, OK (10/10 repeated runs OK)
$ node --test 'tests/js/**/*.test.mjs'                  -> tests 4, pass 4, fail 0
```
- `tw_engine.hashing` (engine/src, current state) matches all 101 vectors, including render_key and seeds.
- `frontend/src/js/hash.js` (current state) matches all 101 vectors.
- Mutation check (scratch script, not committed): str.strip(), no CRLF handling, NFKC, NFD, no NFC, length
  checked before NFC, UTF-16 length, trim set missing BOM, and no trim are each caught by 1–23 vectors.

## Findings / tasks to file (orchestrator / project-manager)
1. **architect (T-05), blocking for the freeze: NFC depends on the Unicode version.** CPython 3.12 = Unicode
   15.0, current browsers/Node = 16.0+. Text in scripts added in Unicode 16 (Tulu-Tigalari, Gurung Khema,
   Kirat Rai) gets a different message_hash in the browser than in `tw hash`/`tw verify`
   (`hp1.json` → `unicode_divergence_probes`, verified on CPython 3.12 vs 3.15 and Node 26). A future Python
   bump in the engine image would also silently change CLI hashes. Options: pin a Unicode version and reject
   code points unassigned in it, in both implementations (the browser would need a shipped table, because
   `\p{Cn}` follows the browser's own Unicode version), or declare the browser result authoritative and
   document the CLI gap.
2. **architect (T-05): confirm the interpretations** the vectors encode: the length limit applies after
   trim; error precedence surrogate > empty > too_long; U+0000, noncharacters and private-use are allowed;
   trimming can leave an orphan leading combining mark. Also: the spec says "≥ 20 vectors produced by
   ml/back-end". These tester-produced vectors are independent, so the spec text can point to them.
3. **architect: ADR-0006 D4/D6 vs the owner amendment (OQ-8).** D6 still lists `engine-arm64.yml` as
   "informational", and D4 recommends amd64-only canonical. NFR-1 and the amendment require arm64 byte-equality.
   The strategy treats arm64 goldens (S-GOLD-2) as a required gate.
4. **frontend-engineer:** `hash.js` returns `'too-long'`, while engine and vectors use `too_long`. Choose one.
   Also needed: a dev mock API mode for Playwright S-E2E-1, if it is not planned already.
5. **ml-engineer:** golden expectations should cover all 6 deliverables per pair and both platforms. A
   deterministic, golden-hashed stub generator gates upscale/layout/encode before ADR-0005 (S-GOLD-6). Expose
   the strip text (or a layout hook) for S-PRINT-5a.
6. **backend-engineer (CI):** wire `generate_hp1.py --check`, both unittest discovers and `node --test
   'tests/js/**/*.test.mjs'` into `ci.yml`. On Node 26, `node --test tests/js/` (bare directory) fails;
   use the glob. Inside the image run with `TW_VECTORS_NO_SRC=1`.
7. Deviation from the brief: `seed_diffusion` is stored as a **decimal string** (plus `seed_diffusion_hex`),
   because uint64 values exceed JS Number precision and `JSON.parse` would silently round them.

## Housekeeping note
An early run of the Python cross-check (before `sys.dont_write_bytecode` was added) wrote `.pyc` files into
`engine/src/tw_engine/__pycache__/`. Only those files (timestamped 21:59, created by this task) were deleted,
and the test no longer writes bytecode there.

## Next for tester
S-PRIV-1/2 and S-API integration tests against `tw_server` (TestClient + stub engine) once it is importable.
Print-file checkers (`tests/print/`). Playwright setup (S-VEC-4, S-E2E-*, S-PRIV-3/4).
