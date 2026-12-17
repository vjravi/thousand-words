# Hand-off: engine core (model-independent part) — ml-engineer, 2026-12-17

Status: **done for ENGINE_VERSION `0.1.0-dev` (unreleased)**. The generator is a **PLACEHOLDER**
(`StubGenerator`, `generator: "stub"`) until ADR-0005 picks the diffusion model. Nothing in
`spikes/` was touched or imported.

## What exists
| Path | What |
|---|---|
| `engine/pyproject.toml` | package `tw_engine` (src layout, Python 3.12). The wheel also carries the strip font as `tw_engine._assets` |
| `engine/src/tw_engine/__init__.py` | re-exports `ENGINE_VERSION="0.1.0-dev"`, `HASH_SCHEME="hp1"`, `Cancelled`, `EngineError`, `Engine`, `list_styles` |
| `…/hashing.py` | hp1 reference: `canonicalize`, `message_hash`, `render_key`, `seed_diffusion`, `seed_params` (+ `is_message_hash`) |
| `…/styles/__init__.py` | the 12 styles from styles.md in table order, palette vocab per style, `template_sha256` |
| `…/api.py` | `Engine(weights_dir, threads=4)`, `.load()`, `.render_base()`, `.render_print()` exactly as specified |
| `…/pipeline/generator.py` | `Generator` protocol + `StubGenerator` (768², 8 progress steps, cancel between steps) |
| `…/pipeline/procedural.py`, `stub_styles.py` | integer-only procedural primitives and the 12 stub styles |
| `…/pipeline/upscale.py` | `Upscaler` protocol, `LanczosUpscaler` (integer Lanczos-3 ×4, frozen int table), exact integer area downsampling |
| `…/pipeline/layout.py` | 8×10 / 10×12 sheets, art flush top, 600 px white strip with 3 centred lines |
| `…/pipeline/encode.py` | hand-written deterministic PNG + PDF encoders |
| `…/manifest.py`, `engine/versions/0.1.0-dev.json` | manifest skeleton (ADR-0006 D5 fields). A test keeps file and code equal |
| `engine/assets/fonts/` | JetBrains Mono 2.304 Regular + OFL.txt + README (URL, SHA-256) |
| `engine/requirements.lock`, `requirements-test.lock` | `--require-hashes` locks (numpy 2.5.5, Pillow 13.0.0; pytest 9.2.0 …) |
| `engine/Dockerfile` | pinned test container `python:3.12-slim-bookworm@sha256:44cf1793…8c64` |
| `engine/scripts/` | `fetch_wheels.py` (resumable, backoff, hash-verified), `make_goldens.py`, `merge_goldens.py`, `gen_hp1_vectors.py` |
| `engine/tests/` | 115 tests: hashing, formats, pipeline/cancel, manifest, goldens |
| `tests/golden/0.1.0-dev.json` | 14 golden cases, **identical on linux/amd64 and linux/arm64** |

## Outputs (per job directory)
`base.png` 768² (preview), `screen.png` 1024², `sheet-8x10.png` 2400×3000, `sheet-10x12.png` 3000×3600,
`sheet-8x10.pdf` (576×720 pt), `sheet-10x12.pdf` (720×864 pt).
Pipeline: base → integer Lanczos ×4 → 3072² master → exact area downsample to 2400 / 3000 / 1024 (ratios 25/32,
125/128, 1/3) → sheet + strip → PNG. The PDF embeds the PNG's IDAT stream byte-for-byte (Flate + PNG predictor),
so it holds the same pixels.
Strip: `5396c108 7473aacc 66dd24c6 a4cd547e` / `eb164ab5 935166c7 f184c45a 97268bf0` /
`stained-glass · engine 0.1.0-dev · hp1` (typography provisional until T-08).

## How cross-arch byte identity is achieved
- **No floating point at render time.** Stub, upscaler and resizer use only int64/uint64 numpy and Python
  ints, so results are exact and independent of SIMD width or summation order. The Lanczos weights are frozen integers.
- **Own PNG/PDF writer.** Filtering is integer (adaptive per row, ties go to the lowest filter). Compression uses stdlib
  `zlib` level 6, i.e. Debian bookworm's zlib **1.2.13** in the base image, on both arches (asserted in-container).
  Pillow's encoder isn't used: its wheels bundle their own zlib(-ng) build, which we don't control.
- Text goes through Pillow's bundled FreeType with `Layout.BASIC`, at integer positions, with integer compositing.
- No `tIME`, no dates. The PDF uses the fixed `/CreationDate`/`/ModDate` `D:20000101000000Z` and `/ID` = SHA-256 of content.

## Cross-arch golden results (`tests/golden/0.1.0-dev.json`)
Every SHA-256 below was produced independently on **linux/arm64 (native, Apple Silicon)** and
**linux/amd64 (emulated)** and they were equal (`merge_goldens.py` refuses to write on any mismatch).
Demo message 1 = `"hashprint demo 1"` → `5396c108…97268bf0`. Demo 2 = `"hashprint demo 2"`.

| case | file | sha256 |
|---|---|---|
| preview demo1 flow-field | base.png | `0cfb8d4561e3c4f0470d4c0819346f248ac1e9b4652f2ae348634bbe0885f792` |
| preview demo1 color-field | base.png | `187c18bf02acea23da8a32a1e77e83e467bf4608b80787067d199bf25a8ede60` |
| preview demo1 marbling | base.png | `b70ed3a44c5824fd22191e7de7640bec0bf98575be036fdc01a7f18cd800ef27` |
| preview demo1 ink-bloom | base.png | `21745307cc752953d31ef433866deedd945e4f51d8aaa54f6fcd6285ceb4fd53` |
| preview demo1 watercolor-wash | base.png | `8cd7821f27b1169d095775891a58c0de105dd7215379879a9fe17611732235eb` |
| preview demo1 geometric | base.png | `ef067a130fff8e7dd221461693ef99ca80d1d1ba2f269faa626561d137c9d5fe` |
| preview demo1 topographic | base.png | `6552aa238b7c8593d92f46ffe3fe26a70ec1156a0a8ccf1c49c695774365f4aa` |
| preview demo1 stained-glass | base.png | `3de8c51c2711196a0c74e3754902c1a4bd486fda35af8d3220275fa9b955c547` |
| preview demo1 nebula | base.png | `ed2a370caebbf48fc9756295c932fedcbe4a5c3f43645254962377d2858bc75a` |
| preview demo1 crystalline | base.png | `e6450c05a41d4c46a597ef2715c51801e78b3efb4ef338d90c48ee6c536d635d` |
| preview demo1 textile | base.png | `ae075532f6a6d6b9c4d4b6bbaf678b87801fb050d0715df6ef8920c780ed8ad9` |
| preview demo1 iridescent | base.png | `3e485ae71348913b945d8dd753c4b4559996be06ee42eddf54d392f5c47f6db1` |
| print demo1 stained-glass | screen.png | `ca00477a65c40b3bcf23ca582205b534ca632385a2777d816a825036beb390dc` |
| | sheet-8x10.png | `4f6c155623345545db13a96e854e0c751c5f3348ecf169cb58ccb643f8df2b67` |
| | sheet-8x10.pdf | `c2e1e50802d4590a2be2f99e269f6cd8892955783220febe53f1256e1f5fe131` |
| | sheet-10x12.png | `54cd8b93c7658e2392230b562188e15d5b9dcf8362763996ee1e5c71a644d192` |
| | sheet-10x12.pdf | `4a600c2c600c7f177a7f0a4608d96110a335cb2016d2e3a00e1b44d319969740` |
| print demo2 marbling | base.png | `99c02cef51a736e966796567590f1898e57540af4bb33a49762cf936737c6540` |
| | screen.png | `410ddc2742c5819dfa56c07552f0dda2ba8832a74b69b5f797a470a85befeae3` |
| | sheet-8x10.png | `ebd64c25d72253e465c72afc4c5627e6dacfa32396c4f2b0e9c9199246e3f96e` |
| | sheet-8x10.pdf | `0188645971cdf164ff46ce43747883cef47192afc09c0aad3896d0935781431a` |
| | sheet-10x12.png | `ed2c333554b3633c20b35cf097cdebe139295f591d1ec70848939274f8935255` |
| | sheet-10x12.pdf | `339b301876a25f6e78e086ceb4f36bafe37a984533e382e8d119da5d0e24f531` |

These are **stub** goldens. They are replaced when ADR-0005 lands (new ENGINE_VERSION).

## How to run
```sh
# from the repo root; the wheelhouse step is optional (it makes builds work on a flaky network)
python3 engine/scripts/fetch_wheels.py /tmp/wheelhouse engine/requirements.lock engine/requirements-test.lock
for a in arm64 amd64; do
  docker build --platform linux/$a --build-context wheels=/tmp/wheelhouse -t tw-engine-test:$a engine
  docker run --rm --platform linux/$a -v "$PWD/tests/golden:/opt/tests/golden:ro" tw-engine-test:$a
done
# tester's cross-impl vectors against the installed engine:
docker run --rm --platform linux/arm64 -e TW_VECTORS_NO_SRC=1 -v "$PWD/tests/vectors:/v:ro" \
  tw-engine-test:arm64 python -m unittest discover -s /v -p 'test_*.py'
# regenerate goldens (only with an ENGINE_VERSION change):
docker run --rm --platform linux/$a -v "$PWD/engine/scripts:/s:ro" tw-engine-test:$a python /s/make_goldens.py > goldens-$a.json
python3 engine/scripts/merge_goldens.py tests/golden/0.1.0-dev.json goldens-arm64.json goldens-amd64.json
```

## Test results (2026-12-17)
- `docker run --rm --platform linux/arm64 -v "$PWD/tests/golden:/opt/tests/golden:ro" tw-engine-test:arm64` → **115 passed in 50.02s**
- `docker run --rm --platform linux/amd64 -v "$PWD/tests/golden:/opt/tests/golden:ro" tw-engine-test:amd64` → **115 passed in 60.84s**
- Tester vectors (`tests/vectors/`, 101 vectors) against the installed wheel: **OK (9 tests)** on arm64 and amd64.
- Coverage: hp1 spec (trim set incl. negative cases, CR/CRLF, NFC incl. reordering/Hangul/singletons, ZWJ/flags/RTL/CJK,
  1000-code-point limit incl. astral and NFC-shrinking input, surrogates, render_key layout, seeds, 30 frozen vectors),
  determinism (every style twice, fresh engine, cached-base print = one-shot print, band-size independence),
  PNG chunks (IHDR, sRGB/gAMA/cHRM, pHYs 11811 = 300 dpi on sheets, exact tEXt keys, no tIME/iTXt/zTXt/iCCP, CRCs),
  PDF (MediaBox, fixed dates, /ID, xref offsets, IDAT reuse), sheet sizes and strip, cancellation (during diffuse,
  upscale and layout; base kept; no partials), progress order, error codes, G1 API signature, manifest = code,
  font checksum, pinned zlib/numpy/Pillow in the container, 14 goldens.

## What the backend must know
1. **Install:** `pip install --require-hashes --no-deps -r engine/requirements.lock`, then
   `pip install --no-deps engine` (a normal wheel install is enough: the font ships inside as `tw_engine._assets`).
   The product image **must** use the same base digest
   (`python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64`),
   because PNG bytes depend on its zlib 1.2.13. Don't install another zlib into the runtime image.
2. **Progress stages** are `load`, `diffuse`, `upscale`, `layout`, `encode` (map them to the API's
   `preparing/diffusing/upscaling/layout/encoding`). `render_base` emits `diffuse 0..8/8` then `encode 0..1/1`.
   A cached base emits a single `diffuse 1/1`. `render_print` then emits `upscale 1..24/24`, `layout 0..3/3`, `encode 0..5/5`.
3. **Cancellation:** `should_cancel` is polled before every diffuse step, every upscale/resize tile (128 rows)
   and between encodes. The engine raises `Cancelled` and has already removed the files written in that call and
   any `.*.part`. A finished `base.png` is kept. Measured latency is within one step (≤ ~0.3 s on arm64 for the stub).
4. **`render_print` return value:** a dict keyed by file name, **including `"base.png"`**, plus the 5 print files. If all
   5 print files already exist it returns at once (no re-encode).
5. **Caching contract:** `render_base` reuses *any* `out_dir/base.png` without re-hashing it. `out_dir` must therefore be
   keyed by render key + engine (ADR-0006 D4: `/output/<ENGINE_VERSION>/<render_key[0:16]>/`). Compute the key with
   `tw_engine.hashing.render_key(message_hash, style_id, ENGINE_VERSION)`. Writes are atomic (`.name.part` + `os.replace`).
6. **Error codes** (`EngineError.code`): `bad_hash`, `bad_style`, `not_loaded`, `assets_corrupt` (strip-font SHA-256),
   `weights_missing`, `weights_corrupt` (reserved for ADR-0005), `render_failed` (the message is only the exception
   type name; no user data). `bad_hash`, `not_loaded` and `assets_corrupt` are **in addition** to the codes listed in the brief.
7. **Threads:** the stub is single-threaded integer numpy and ignores `threads`. The worker should still overwrite
   `OMP_NUM_THREADS` etc. before importing the engine (ADR-0006 D4), so the code path is ready for torch.
8. `Engine` is one-per-worker-process and not thread-safe. `import tw_engine.hashing` pulls in no numpy/Pillow.
9. PNG `tEXt` keys written: `tw:message_hash`, `tw:style`, `tw:engine`, `tw:hash_scheme`, `tw:generator`, `tw:file`.
   **`tw:canonical` is not written** (see open issues).

## Measurements (stub, single-threaded, uncontended run on 2026-12-17, Apple Silicon host)
| | linux/arm64 (native) | linux/amd64 (emulated by Docker Desktop) |
|---|---|---|
| preview `base.png`, marbling demo 2 | 0.36 s | 0.43 s |
| preview, all 12 styles (golden run, shared host) | 0.1–1.3 s | 0.5–4.7 s |
| print from base (upscale + screen + 2 sheets PNG+PDF), marbling demo 2 | 6.5 s | 7.1 s |
| peak RSS for base + print | 446 MB | 466 MB |
| test image (content size / `docker image ls` on-disk size) | 78 MB / 359 MB | 79 MB / 335 MB |
| full engine suite (115 tests incl. goldens) | 50 s | 61 s |
Golden-run timings taken while the S-1 benchmark shared the CPU were 2–5× higher (kept in the golden JSON as `timings_s`).
zlib level 9 measured ~29 s per 10×12 sheet against 2.75 s at level 6 (files only 7% smaller), so the encoder uses level 6.

## Open issues / follow-ups
1. **`tw:canonical` PNG key (ADR-0006 D8) conflicts with byte identity.** The value depends on the machine's
   self-check, so it would change file bytes and break goldens. I propose that canonical status lives only in the API/job
   metadata (or a sidecar file), never inside the canonical PNG/PDF. **Architect decision needed.**
2. Lock files were generated from PyPI's JSON file digests (`uv` couldn't download over the flaky network). They are
   equivalent to `uv pip compile --universal --generate-hashes` for these no-dependency pins. Regenerate with uv when the network allows.
3. `engine_lock_sha256` and `engine_fingerprint` are `null` in the manifest (CI computes them, backend/infra task). The final manifest
   schema is the architect's follow-up after ADR-0005.
4. Tests do not cover `tests/vectors/hp1.json` directly (tester-owned). I ran the tester's suite against the installed
   engine: 9/9 pass with all 101 vectors. My own 30 regression vectors are in `engine/tests/data/hp1_vectors.json`.
5. T-08 may change the strip font, size or spacing and the `screen.png` size. T-07 adds the real prompt templates to `styles/`. Each is an
   ENGINE_VERSION change.
6. Stub visuals are placeholders. flow-field in particular is low-contrast. Don't tune them: they get replaced with ADR-0005.
7. The PDF uses `/DeviceRGB` with no ICC profile (it follows "no ICC" in D8). If the architect wants the PDF explicitly sRGB-tagged, that
   needs a vendored sRGB ICC profile and is an encoder change.
8. THIRD_PARTY.md needs a JetBrains Mono 2.304 (OFL-1.1) entry (project-manager). G6 also asks for the font to be recorded in the
   ADR that releases the engine.
9. CI (backend/infra): run `engine/Dockerfile` on native `ubuntu-24.04` and `ubuntu-24.04-arm` runners with
   `tests/golden` mounted. The suite takes ~1 min per arch. Network flakiness: use `engine/scripts/fetch_wheels.py` (resumable, backoff,
   SHA-256 checked) or the Dockerfile's built-in pip retry loop.
