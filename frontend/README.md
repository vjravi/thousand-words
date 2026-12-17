# frontend/ (owner: frontend-engineer)

The single page of Thousand Words. Plain HTML/CSS/ES modules: no framework, no bundler, no npm dependencies,
no CDN, no trackers (ADR-0006 D2). The message is normalized (hp1) and hashed in the browser with Web Crypto.
Only `{kind, message_hash, style_id, engine_version}` is ever sent to the local server (G1).

## Layout
```
src/index.html            page shell; partials/ are inlined at build time
src/partials/*.html       sections: 01 write, try-it, 02 styles, 03 preview, 04 confirm, 05 files, footer
src/css/                  fonts, base (tokens/buttons), hero, steps, components, motion
src/js/hash.js            hp1 canonicalization + SHA-256 only (shared with tests)
src/js/api.js             the ONLY module that makes network requests; allows only the four job fields
src/js/state.js           in-memory store (nothing persisted)
src/js/catalog.js         style catalog (12 candidates) + demo messages for samples
src/js/ui/*.js            one module per section + helpers (dom, motion, art, samples, jobs, text)
src/assets/fonts/         unmodified upstream WOFF2 + OFL.txt (see FONTS.md)
build.py                  stdlib, deterministic build -> dist/server/ (content-hashed assets, privacy lint)
dev/mock_server.py        DEV ONLY fake API server (never in dist/)
tests/                    node:test unit tests, build test (Python), e2e smoke test (headless Chromium via CDP)
```

## Build
```sh
python3 frontend/build.py            # -> frontend/dist/server/  (prints a tree sha256; same input = same output)
```
The build refuses to run if a font differs from FONTS.md, if any module other than `js/api.js` uses a network
API, if anything uses browser storage/cookies, or if a third-party URL appears in shipped files.
There is only one build target, `dist/server/` (the local app). No static / GitHub Pages variant.

## Run it without the backend (dev mock)
```sh
python3 frontend/dev/mock_server.py              # http://localhost:7860  (rebuilds on page reload if src/ changed)
python3 frontend/dev/mock_server.py --speed 4    # faster fake jobs
#   --fail preview|print   --oom   --download (first-run model download)   --queue 3   --port 7861
```
The mock follows api-contract v0 (strict four-field bodies, Host allow-list, CSP header, no request logging).
Its images are fake PNGs; it is not the engine.

## Tests (Node is dev/test only)
```sh
node --test frontend/tests/*.test.mjs                # hash.js vs tests/vectors/hp1.json + local cases, api.js, jobs
python3 -m unittest frontend/tests/test_build.py     # deterministic build, lint
node --test frontend/tests/e2e/smoke.test.mjs        # full flow in headless Chromium (Playwright's cached
                                                     # chrome-headless-shell, or set CHROME_BIN); skips if none
```

## Template images (OQ-17)
Style thumbnails, hero prints and the "one character" picture pair are pre-rendered templates. The page looks for
an index in `GET /api/v0/info` → `templates` (optional additive field), else `GET /templates/<ENGINE_VERSION>/index.json`:
```json
{ "styles": { "flow-field": "styles/flow-field.png" },
  "hero":   [ { "style_id": "flow-field", "file": "hero/1.png", "message_hash": "<64 hex>" }, … 3 entries ],
  "pair":   { "a": { "file": "pair/a.png" }, "b": { "file": "pair/b.png" } } }
```
Paths are relative to `/templates/<ENGINE_VERSION>/`. Until templates exist, the page shows SVG placeholders seeded
from the fixed demo messages `"hashprint demo 1"` / `"hashprint demo 2"`, all labelled "Sample". Nothing is ever
drawn from the user's message except their own preview and print files from the engine.
