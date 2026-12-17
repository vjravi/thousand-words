# Test strategy — Thousand Words / Hashprint (T-10)

Owner: tester. Status: v1 for the Build phase (2026-12-16). Sources: docs/01-requirements.md,
docs/guardrails.md, hashing-spec.md (hp1 DRAFT), determinism.md, ADR-0004, ADR-0006 (with owner amendments),
api-contract.md v0, ui-spec.md.

## 1. Principles
- **Every test names its IDs** (FR-x, NFR-x, Gx) in its docstring or test title. The coverage matrix (§5) is
  checked in review.
- **Determinism is the product.** Golden tests compare **bytes** (SHA-256 of whole files), not pixels
  or perceptual hashes. Any fallback to "visually identical" needs an owner decision (OQ-12) and a new
  version of this strategy.
- **Privacy is tested by trying to break it.** Each privacy test types a unique sentinel message and
  scans every possible sink in every common encoding (`tests/privacy/sentinel_scan.py`).
- **Independent oracles.** Hash vectors come from a separate stdlib reference (`tests/vectors/generate_hp1.py`),
  not from the engine. Print-file checks parse PNG/PDF with our own stdlib parsers, not the encoder under test.
- The tester doesn't fix product code. Failures are reported with exact commands and outputs in
  `docs/reviews/test-<task>.md`, and a task is filed in `docs/project/backlog.md` via the orchestrator.
- Tests are stdlib `unittest` (also collected by pytest) and `node:test`. Playwright is the only planned
  dev-only third-party test dependency (with `@axe-core/playwright` for NFR-7), pinned with a lockfile.

## 2. Layout (`tests/`)
| Path | Contents | Owner |
|---|---|---|
| `vectors/` | `hp1.json`, the generator, the Python cross-check | tester |
| `js/` | node:test suites (`hash_vectors.test.mjs`; later `api_client.test.mjs`) | tester |
| `privacy/` | `sentinel_scan.py` helper + unit tests; leak suites S-PRIV-* | tester |
| `unit/` | engine/server unit tests that need no weights (render_key use, validation, PNG/PDF encoder settings on synthetic images) | tester |
| `integration/` | Starlette `TestClient` + stub engine: API contract, job lifecycle, CLI | tester |
| `print/` | print-file checkers (sizes, pHYs, chunks, PDF structure, reproducibility) | tester |
| `determinism/` | repeated-run / cold-start / env-override runners (driven by CI workflows) | tester |
| `e2e/` | Playwright: smoke against the frontend dev mock and against the server with the stub engine | tester |
| `golden/<ENGINE_VERSION>.json` | expected SHA-256 per (hash, style, file, platform) | **ml-engineer** |

## 3. Environments
| Name | What | Used for |
|---|---|---|
| DEV | contributor laptop, CPython 3.12, Node ≥ 22 | vectors, unit, privacy helper, integration with stub engine |
| CI-AMD64 | GitHub `ubuntu-24.04` runner, inside the built app image (linux/amd64) | everything in `ci.yml` + `engine.yml` |
| CI-ARM64 | GitHub `ubuntu-24.04-arm`, native linux/arm64 image | goldens, determinism (owner: Macs must reproduce) |
| MAC | Apple Silicon + Docker Desktop, arm64 image (and Rosetta amd64 if ADR-0005 uses it) | manual release check M-2 |
| WSL2 | Windows + Docker Desktop | manual install check M-4 |

The canonical environment = engine manifest + base image digest per arch (ADR-0006 D4). Golden tests always run
**inside** the image, never on the runner's host Python.

## 4. Suites

### 4.1 Cross-implementation hash vectors — FR-1, FR-2, G1, G3, NFR-1
| ID | Test | Gate | Status |
|---|---|---|---|
| S-VEC-1 | `generate_hp1.py --check`: committed `hp1.json` equals a fresh run (no hand edits, no stale file) | ci.yml, blocking | ready |
| S-VEC-2 | `tests/vectors/test_vectors_python.py`: invariants + `tw_engine.hashing` vs all vectors, incl. render_key / seed_diffusion / seed_params. Inside the image with `TW_VECTORS_NO_SRC=1` | ci.yml, blocking | ready (passes today against engine/src) |
| S-VEC-3 | `tests/js/hash_vectors.test.mjs`: independent JS reference + `frontend/src/js/hash.js` vs all vectors | ci.yml, blocking | ready (passes today) |
| S-VEC-4 | Same vectors in real browsers (Playwright Chromium, Firefox, WebKit) by loading `hash.js` in a page. Browser ICU versions differ from Node's | ci.yml, blocking | planned |
| S-VEC-5 | `unicode_divergence_probes`: report which Unicode branch each runtime follows (Python engine = 15.0) | informational until T-05 decides (see §7) | ready |
| S-VEC-6 | CLI `tw hash` (message on stdin) prints the vector hash for a sample of vectors; `tw hash <arg>` with a message in argv is refused (G1, ADR-0006 D1) | ci.yml | planned |

After T-05 freezes hp1, vectors may only be added. A changed expected value is a G3 violation unless it
comes with a new HASH_SCHEME and an ADR.

### 4.2 Golden images, byte-exact — FR-8, NFR-1, G2
Golden expectations `tests/golden/<ENGINE_VERSION>.json` (ml-engineer) hold SHA-256 of **every deliverable**:
`base.png`, `screen.png`, `sheet-8x10.png`, `sheet-10x12.png`, `sheet-8x10.pdf`, `sheet-10x12.pdf`, for fixed
(message_hash, style) pairs, plus the template images from the manifest.

| ID | Test | Gate | Status |
|---|---|---|---|
| S-GOLD-1 | Golden subset (≥ 3 pairs, full pipeline, all 6 files) inside the image on **linux/amd64** | engine.yml, required | planned (needs ADR-0005 + manifest) |
| S-GOLD-2 | The **same** golden hashes on **linux/arm64** (native). Owner amendment OQ-8: Macs must reproduce amd64 byte-for-byte, so this is a required gate, not informational | engine-arm64.yml, required (see §7 issue 3) | planned |
| S-GOLD-3 | Full golden set + all templates on both arches | release.yml, required | planned |
| S-GOLD-4 | Golden file hygiene: schema valid, one entry per (pair, file, platform), platforms list contains both arches, the hashes agree across arches, ENGINE_VERSION matches `engine/versions/<v>.json`, released files never modified (git diff check vs tag) | ci.yml | planned |
| S-GOLD-5 | Engine fingerprint check: the manifest's base digest/lock SHA/threads/flags equal what the image reports | engine.yml | planned |
| S-GOLD-6 | Stub-engine goldens: the stub generator (until ADR-0005) is also deterministic and hashed, so the pipeline after diffusion (upscale, layout, encode) is gated from day one | engine.yml | planned |

On failure: upload the produced files and a pixel-diff image as a short-lived artifact. Never "update the
goldens to make it green" without an ENGINE_VERSION bump + ADR (G2).

### 4.3 Determinism: repeated runs, restarts, environment — FR-5, FR-8, NFR-1, G2
| ID | Test | Gate |
|---|---|---|
| S-DET-1 | Same job 3× in one worker process → identical bytes (global RNG / caches leak between jobs?) | engine.yml |
| S-DET-2 | Cold start: new container per run, 3 runs → identical bytes | engine.yml (1 extra run), release (3) |
| S-DET-3 | Interleaving: render A, B, A in one worker; A₁ == A₂ | engine.yml |
| S-DET-4 | Host env injection: `OMP_NUM_THREADS=1` and `=16`, `MKL_NUM_THREADS`, `--cpus=2` limit → identical bytes (the worker overrides them in-process, ADR-0006 D4) | engine.yml |
| S-DET-5 | Preview → print: the `base.png` from a preview job is bit-identical to the base used by a later print; a print with an empty cache gives identical sheets (OQ-17) | integration + engine.yml |
| S-DET-6 | Cache-hit path (dedup / already succeeded) serves the identical bytes; cancelled-then-rerun gives identical bytes | integration |
| S-DET-7 | Different CPU generations per arch (CI runner pool vs laptop vs another machine) | manual M-1, each release |
| S-DET-8 | Apple Silicon Docker Desktop (arm64, and Rosetta amd64 if used) matches the goldens via `tw verify-engine` | manual M-2, each release |

### 4.4 verify / verify-engine — FR-9, G2, G10
| ID | Test |
|---|---|
| S-VE-1 | `tw verify-engine` in the canonical image: exit 0, reports every golden as match, `canonical: yes` |
| S-VE-2 | Tampered expectation (one golden hash changed via a test fixture copy): exit ≠ 0, names the failing file, machine labelled `canonical: no` in `/info` and in output file metadata, **strip unchanged** |
| S-VE-3 | Weights with a wrong SHA-256: load aborts (`weights_corrupt`), no render happens |
| S-VE-4 | `tw verify` (message on stdin + style + file): match; one-character message change → mismatch; wrong style → mismatch; one flipped byte in the PNG → mismatch; non-canonical file is reported as such |
| S-VE-5 | First-run self-check runs exactly once after weights are verified, and the result is stamped on jobs |

### 4.5 Privacy-leak suite — G1, NFR-2 (tests/privacy)
All use `make_sentinel()`. A sink is clean only if `scan_*` returns no findings for the full message **and**
its ASCII marker (truncated leaks) in all encodings. For server logs the `message_hash` is added as an
extra needle (api-contract §0: logs never contain it).
| ID | Sink / test | Gate |
|---|---|---|
| S-PRIV-1 | **API schema**: body with unknown field `"message"` → 400 `invalid_request` (also `"text"`, `"msg"`, nested `{"meta":{"message":…}}`, extra field next to valid ones); body > 1024 B → 413; non-JSON → 415; `message_hash` uppercase / 63 chars / non-hex → 400. The error response and the logs do **not** echo the rejected value | ci.yml |
| S-PRIV-2 | **Server logs**: `capture_logging()` + stdout/stderr of a real Uvicorn run during a full preview+print flow and during all S-PRIV-1 rejects | ci.yml |
| S-PRIV-3 | **Browser network** (Playwright): type the sentinel, change it, confirm, preview, print, download. Record every request (URL, headers, body) and WebSocket frame; scan all. Also assert every request is same-origin and that the POST body has exactly 4 keys | ci.yml |
| S-PRIV-4 | **Browser storage**: localStorage, sessionStorage, IndexedDB, Cache Storage, cookies, service workers; plus the page URL/history (`location.href`, `history.length` deltas) | ci.yml |
| S-PRIV-5 | **Files**: `scan_dir` over the output dir, cache dir, weights volume, `/tmp` and the container's writable layer (`docker diff` + export) after the flow | ci.yml (stub engine), engine.yml (real) |
| S-PRIV-6 | **Container output**: `docker compose logs` / `docker logs` of the app scanned after CLI and web flows | engine.yml |
| S-PRIV-7 | **PNG/PDF metadata**: `scan_png` / `scan_pdf` on every deliverable; the tEXt key set is exactly `tw:message_hash, tw:style, tw:engine, tw:hash_scheme, tw:canonical` | engine.yml + print suite |
| S-PRIV-8 | **CLI**: message only via stdin/prompt; while `tw hash` waits on stdin, the process command lines (`/proc/*/cmdline`, `ps`) are scanned; error paths (surrogate, too long) do not echo the message on stderr | ci.yml |
| S-PRIV-9 | **Static checks**: no third-party hosts in `frontend/dist` (fonts, analytics, CDNs), CSP header/meta as in api-contract §8, `api.js` is the only module calling `fetch`/`XMLHttpRequest`/`sendBeacon`/`WebSocket` | ci.yml |
| S-PRIV-10 | **Error tracking / crash**: force an exception in the UI after typing → no console output or report containing the sentinel (Playwright `page.on('console')`) | ci.yml |

### 4.6 API contract — FR-5, FR-9, G1, G7, G10
Integration tests with Starlette `TestClient` and the stub engine: every endpoint and error code in
api-contract §1–§7. This covers the job state machine incl. `cancelling`, dedup (same `(kind, render_key)` returns the
same job), 409 `engine_mismatch`, Host allow-list (421 for `evil.example`), no CORS headers, `Cache-Control`
values, `Retry-After` on 429/503, random 32-hex job ids not derived from the hash, `files[].sha256` equal to the
served bytes, download names, `?inline=1`. Server binds to 127.0.0.1 by default, and compose publishes `127.0.0.1:7860` (G10).

### 4.7 Print-file checks — FR-6, FR-7, FR-8, G2 (tests/print)
Parsed with stdlib parsers (`png_chunks` from `tests/privacy/sentinel_scan.py`; a small PDF reader):
| ID | Check |
|---|---|
| S-PRINT-1 | `sheet-8x10.png` is 2400×3000, `sheet-10x12.png` is 3000×3600; square art region 2400 / 3000 px; IHDR 8-bit RGB (color type 2), no alpha, non-interlaced |
| S-PRINT-2 | `pHYs` = 11811 × 11811 px/m, unit 1 (= 300 dpi), on both sheets |
| S-PRINT-3 | `sRGB` chunk (intent 0) + spec fallback `gAMA`/`cHRM`, no `iCCP`, **no `tIME`**, no text chunks except the fixed `tw:*` keys; `tw:message_hash` equals the job's hash |
| S-PRINT-4 | PDF: one page, MediaBox `[0 0 576 720]` (8×10 in) / `[0 0 720 864]` (10×12 in); image is the PNG's pixels (Flate, lossless: decoded pixels equal); `/CreationDate`, `/ModDate` absent or equal to the manifest's fixed value; fixed `/ID`; **two renders in two cold containers are byte-identical** |
| S-PRINT-5 | **Strip shows the full hash**: (a) engine layout unit test: the strip string equals `<64 hex> · <style_id> · <engine_version>` (format per T-08); (b) pixel test: two hashes differing **only in the first** hex digit, and two differing **only in the last** one, give different strip-region pixels while the art region is identical → no truncation; (c) golden hash covers the strip; (d) release: OCR (tesseract, manual M-3) of the strip equals the hash |
| S-PRINT-6 | `screen.png` size per manifest (T-08), sRGB, no metadata timestamps |
| S-PRINT-7 | File download headers: `Content-Disposition` names per api-contract §5; bytes unchanged (no gzip) |

### 4.8 End-to-end (Playwright) — FR-1…FR-7, NFR-7
| ID | Run against | Flow |
|---|---|---|
| S-E2E-1 | **Frontend dev mock** (frontend's mock API, no server) | type message → live hash equals the hp1 vector; counter in code points (1000 emoji = 1000); too long / empty states; invisible-char boxes (C-33); style select; confirm shows the normalized message + hash; preview; print; downloads present |
| S-E2E-2 | Real server + stub engine (CI) | same flow through the real API; downloaded sheet passes S-PRINT-1..3 |
| S-E2E-3 | a11y: axe-core on each UI state + keyboard-only run of the flow (WCAG 2.1 AA) | |
| S-E2E-4 | Error states: 409 → reload hint, 503 weights_not_ready, worker restart (mocked) | |

### 4.9 Other suites
| ID | What | Refs | Gate |
|---|---|---|---|
| S-PERF-1 | Preview ≤ 30 s, print ≤ 3 min on a 4-core/16 GB machine (timed, real weights) | NFR-3 | manual M-5 + nightly-ish release run (report only) |
| S-SAFE-1 | Content post-check (classifier from ml-engineer) runs over goldens/templates and fails CI on a flag; never re-rolls seeds | G4 | engine.yml |
| S-PROMPT-1 | Prompts come from hash bytes + versioned vocab only: the prompt builder accepts only 32 bytes (`seed_params`), and the prompt text captured from the stub generator during a sentinel flow never contains the sentinel | G1, G4 | ci.yml |
| S-LIC-1 | Manifest lists license + URL + SHA-256 for every weight and font; THIRD_PARTY.md has entries for every vendored asset; no file > 5 MB and no weights in git; no `.env` files | G6, G7, G10, NFR-6 | ci.yml |
| S-PAY-1 | No payment SDKs/endpoints, nothing gated (grep + UI check that all features work without donation) | G5 | ci.yml |
| S-INST-1 | `docker compose up` on Linux, macOS (Apple Silicon), Windows WSL2; first-run weight download; port 7860 on 127.0.0.1 only | NFR-5, G10 | manual M-4 |

## 5. Coverage matrix
| ID | Suites |
|---|---|
| FR-1 | S-VEC-1..4, S-E2E-1 (live hash, code-point counter) |
| FR-2 | S-VEC-1..6 |
| FR-3 | S-E2E-1/2 (style grid), S-API (`unknown_style`) |
| FR-4 | S-E2E-1 (confirm step shows normalized message, hash, style, warning; C-33 invisible chars) |
| FR-5 | S-DET-5, S-DET-6, S-API dedup/cache |
| FR-6 | S-PRINT-1, -2, -5 |
| FR-7 | S-PRINT-3, -4, -6, -7 |
| FR-8 | S-GOLD-1..3, S-DET-1..8, S-PRINT-4 |
| FR-9 | S-VE-1..5, S-VEC-6, S-PRIV-8 |
| FR-10 | manual M-6 (README: videos, gallery, install, donation links; no Pages workflow present) |
| FR-11 | dropped for v1. S-LIC/G8 check: no Space/Pages workflow is enabled |
| NFR-1 | S-GOLD-1..3 (amd64 **and** arm64), S-DET-*, S-VEC-* |
| NFR-2 | S-PRIV-1..10 |
| NFR-3 | S-PERF-1 |
| NFR-4 | no test (process: cost model). CI uses free standard runners only (S-LIC-1 checks workflow `runs-on`) |
| NFR-5 | S-INST-1, M-4 |
| NFR-6 | S-LIC-1 |
| NFR-7 | S-E2E-3 |
| G1 | S-PRIV-*, S-VEC-3/4 (hash in browser), S-PROMPT-1 |
| G2 | S-GOLD-*, S-DET-*, S-VE-*, S-PRINT-3/4 |
| G3 | S-VEC-1 (JSON stable), review rule in §4.1 |
| G4 | S-SAFE-1, S-PROMPT-1 |
| G5 | S-PAY-1 |
| G6, G10 | S-LIC-1, S-API (127.0.0.1 binding), S-VE-1 (public reproducibility) |
| G7 | S-LIC-1 (no secrets), S-API (Host allow-list, no CORS), workflow permission lint |
| G8 | S-LIC-1 (no Pages/Space workflows enabled before phase 6) |

## 6. What runs where
| Where | Suites | Needs weights |
|---|---|---|
| `ci.yml` (every PR, amd64) | S-VEC-1..4, S-VEC-6, privacy helper unit tests, S-PRIV-1..4, -8, -9, -10, S-PRIV-5 (stub), S-API, S-DET-5/6 (stub), S-E2E-1..4, S-GOLD-4, S-PROMPT-1, S-LIC-1, S-PAY-1 | no |
| `engine.yml` (PRs touching engine/locks/docker/golden, amd64, required) | S-GOLD-1, -5, -6, S-DET-1..4, S-VE-1..3, S-PRIV-5..7, S-PRINT-1..7, S-SAFE-1 | yes (cached) |
| `engine-arm64.yml` (same trigger, arm64) | S-GOLD-2, S-DET-1..4, S-VE-1 | yes |
| `release.yml` (owner dispatch, both arches) | S-GOLD-3, S-DET-2 ×3, S-PERF-1 (report only), everything above | yes |
| Manual, each release (checklist in `docs/reviews/test-release-<ver>.md`) | M-1 CPU generations (S-DET-7); M-2 Mac Docker Desktop `verify-engine` (S-DET-8); M-3 OCR of strip + a physical test print at "Actual size" (ruler check: art is 8.00 in / 10.00 in); M-4 install on Linux/macOS/WSL2 (S-INST-1); M-5 timing (S-PERF-1); M-6 README review | — |

Local commands available today:
```sh
python3.12 tests/vectors/generate_hp1.py --check
python3.12 -m unittest discover -s tests/vectors -p 'test_*.py' -v
python3.12 -m unittest discover -s tests/privacy -p 'test_*.py' -v
node --test 'tests/js/**/*.test.mjs'
```

## 7. Open issues that affect testing
1. **Unicode-version divergence in NFC (blocks the hp1 freeze, T-05).** CPython 3.12 (engine) uses Unicode 15.0,
   while browsers and Node use 16.0/17.0. For text in scripts added in Unicode 16, the browser hash and the CLI
   hash differ (see `tests/vectors/hp1.json` → `unicode_divergence_probes`). The spec must define the behaviour.
2. **Spec ambiguities that the vectors assume:** the length limit applies after trim; error precedence is
   surrogate > empty > too_long; control characters and noncharacters are allowed. T-05 should confirm them
   or change the vectors before the freeze.
3. **arm64 gate conflict:** ADR-0006 D4/D6 say "amd64 only canonical, arm64 informational", but the owner
   amendment (OQ-8) and NFR-1 require arm64 byte-equality. This strategy treats S-GOLD-2 as **required**. The
   architect should update D6.
4. Error-code spelling: `hash.js` returns `'too-long'`, while engine and vectors use `too_long`. This is
   harmless today (UI-only), but one spelling is better for shared tests and logs.
5. The "frontend dev mock" for S-E2E-1 does not exist yet in `frontend/`. The frontend-engineer needs to
   provide a mock API mode (or the tester uses Playwright `page.route` stubs against `dist/server`).
6. Stub-engine determinism (S-GOLD-6) needs the stub to be part of the manifest/golden scheme. Ask the ml-engineer.

## 8. Reporting
Each run: `docs/reviews/test-<task-id>.md` with the commit/tree state, exact commands, environment (arch,
image digest, Python/Node/ICU versions) and verbatim pass/fail output. Failures → a backlog task
(owner = the area's agent) via the orchestrator. The tester never edits product code.
