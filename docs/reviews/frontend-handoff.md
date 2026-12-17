# Frontend hand-off — single page, build, dev mock, tests (frontend-engineer, 2026-12-17)

Status: ready for review. No git commits made.

## What was built
- `frontend/src/` — the page from the owner-approved canvas (`docs/design/canvas/Main.dc.html`), re-implemented in
  plain HTML/CSS/ES modules: dark navy hero ("Thousand Words", nav, coral CTA, `docker compose up`, stacked
  sample prints) → lavender "How it works" band → 01 Write → "One character changes everything" → 02 Choose a
  style (12 cards) → 03 Preview + 04 Confirm → 05 Print files (+ "Verify a print") → footer (`docker compose up`,
  `http://localhost:7860`, Support, Source code, Model license, engine version). Light theme only.
- `hash.js` — hp1 canonicalization (CRLF/CR→LF, NFC, the explicit 8-character trim set, code-point length ≤ 1000,
  lone-surrogate rejection) + Web Crypto SHA-256. Error codes `empty`, `too_long`, `surrogate` (vector spelling).
- `api.js` — the only module with network calls. `createJob` builds a new body from exactly
  `kind, message_hash, style_id, engine_version`; any other key or bad value is rejected **before** a request is
  made, and errors never echo values. Job ids and file/template URLs are validated.
- Behaviour per ui-spec v1 + v2: live 8×8 fingerprint with flash; polite SR summary 1 s after typing; assertive
  errors on entering C-06/07/08; short-message hint; spellcheck off with opt-in toggle; Grammarly-style attributes
  off; no `maxlength`; preview job with elapsed time, queue position, stage, cancel, stale overlay (C-25);
  confirm with exact message, show-whitespace (auto-on for invisible characters, `[U+…]` boxes), notices
  C-30..C-34, summary, checkbox reset + C-38 on any change, canvas button labels ("Write a message first" /
  "Tick the box above to continue" / "Make print files" / "Print files ready ↓") plus a visible reason line;
  print job with five named stages, progress bar, ETA, cancel, errors C-80..C-86 with "Try again", focus to
  "Your print files are ready." once; downloads for every file the server lists (PNG 8×10, PNG 10×12, two PDFs,
  screen image) with format/size/dimensions; stale-files note C-56; first-run download banner; engine
  unreachable banner with retry; no-Web-Crypto banner (S17).
- Motion (owner round 1): smooth scroll to the next step when it is answered (Continue → 02; style picked by
  click/tap or Enter → 03; preview done → 04; box ticked → button; print started → 05), arrival ring + number pop,
  fade/slide reveal. Arrow keys in the style group don't move the page. Focus follows with `preventScroll`. All
  of it is off under `prefers-reduced-motion` (checked in e2e).
- Fonts: Inter 4.1 (variable), Space Grotesk 2.0.0 (Medium/Bold), JetBrains Mono 2.304 (Regular/Medium),
  unmodified WOFF2 from the official GitHub releases, each with its OFL.txt. URLs + SHA-256 in
  `frontend/FONTS.md`; `build.py` checks them.
- `frontend/build.py` — stdlib, deterministic (two runs give the same tree sha256). Output is `dist/server/` only
  (no static/Pages variant): inlines partials, content-hashes every asset, rewrites CSS `url()`, ES-module imports
  (leaves first) and HTML refs, writes `asset-manifest.json`, adds a `<meta>` CSP as defence in depth. It also
  lints: network APIs only in `js/api.js`, no storage/cookie APIs anywhere, no third-party URLs.
- `frontend/dev/mock_server.py` — DEV ONLY stdlib server implementing api-contract v0 with timed fake jobs, fake
  PNG/PDF files, strict validation, Host allow-list, CSP header, no request logging. Flags: `--speed`,
  `--fail preview|print`, `--oom`, `--download`, `--queue N`, `--templates-index`, `--port`. Not in `dist/`.

## How to view
```sh
cd /Users/vijayravichandran/code/git_projects/personalized_image_generation
python3 frontend/dev/mock_server.py --speed 4      # then open http://localhost:7860
```

## Tests (all passing on 2026-12-17)
- `node --test frontend/tests/*.test.mjs` → 21/21: hash.js matches all 101 vectors in `tests/vectors/hp1.json`
  (canonical bytes, code-point count, message_hash, error code) plus local cases; api.js sends exactly the four
  fields and refuses `message`/other extras with zero fetch calls; jobs polling intervals/cancel/error copy.
- `python3 -m unittest frontend/tests/test_build.py` → 3/3 (deterministic build, no dev files, lint).
- `node --test frontend/tests/e2e/smoke.test.mjs` → 2/2, headless Chromium over CDP against the mock (no npm
  packages; uses Playwright's cached `chrome-headless-shell` or `CHROME_BIN`). Covers the full flow, then checks:
  every request same-origin; the message (or any word of it) is in no URL or request body; each POST has exactly
  the four keys; `localStorage`/`sessionStorage` empty, no cookies; no console errors or CSP violations; confirm
  reset + stale labels after an edit; empty / too-long / cancel states; reduced-motion disables smooth scroll.
- Tester's `node --test tests/js/*.test.mjs` → 4/4 against the current `hash.js`.

## Decisions / deviations to review
1. **Template index format** is not in the API contract. I propose an optional additive `templates` field in
   `/api/v0/info`, falling back to `/templates/<ENGINE_VERSION>/index.json` (format in `frontend/README.md`).
   → architect/backend-engineer to confirm.
2. **Placeholders**: until templates exist, the hero prints, style thumbnails and the try-it pair are SVG
   abstractions (ported from the canvas generator) seeded **only** from `"hashprint demo 1"`/`"… 2"`, each
   labelled "Sample". The canvas drew these from the user's message; OQ-17 overrides that.
3. **Try-it section** uses the user's *normalized* message and canonicalizes the flipped variant too; before the
   user writes anything it shows the demo pair. The count and both fingerprints are live; pictures are samples.
4. "Continue to styles" is always enabled (browsing styles first is fine); a style pick only auto-scrolls to 03 when
   the message is valid.
5. "Verify a print" (ui-spec v1) is kept as a closed disclosure at the bottom of 05; client-side only.
6. Spec copy kept where the canvas was silent; canvas copy used where it differs (e.g. confirm checkbox wording
   uses the spec's C-36 with an em dash).

## Open issues / follow-ups
- **Backend** must serve `dist/server/` per api-contract §8 (CSP header incl. `frame-ancestors 'none'`,
  `no-store` on `/`, immutable `/assets/`); asset links in `index.html` are relative (`assets/...`), so the page
  must be served at `/`.
- `/info` has no `links.support` yet (OQ-16, donation platform). The Support link falls back to the footer anchor
  until the server provides an https URL.
- The style list is the 12 candidates; the server's `styles` list decides which are offered (v1 ships 8, T-07).
- THIRD_PARTY.md (project-manager) should list the three font families from `frontend/FONTS.md`.
- No Playwright package is installed; the e2e uses a tiny CDP client instead. If the tester prefers
  `@playwright/test`, the same scenarios port directly.
- Node 26 needs explicit file globs for `node --test` (a directory argument fails); the tester's README says
  `node --test tests/js/`, which errors on this machine — use `node --test tests/js/*.test.mjs`.
- Not done: a manual screen-reader pass (VoiceOver/NVDA) and an automated axe audit; contrast was checked by
  token calculation only. Recommended for the reviewer/tester.
