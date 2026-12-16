# T-06 hand-off — UI spec v1 + hi-fi static mock (ui-designer)

Status: ready for review (backlog T-06 → `review`).

## What changed
- `docs/design/ui-spec.md` → v1: layout (360 px mobile, ≥ 900 px desktop), components and interaction rules,
  17 states (S1–S17), three variants (local Docker / GitHub Pages demo site / Hugging Face live demo with queue),
  a complete copy deck (C-xx ids), WCAG 2.1 AA notes, print layout to scale, colour/type tokens.
- `spikes/ui-mock/` — throwaway, dependency-free mock:
  - `index.html` — page markup + a striped "MOCK CONTROLS" bar (variant, theme, next-job outcome, fast timers, first-run download).
  - `style.css` — tokens, light/dark, responsive grid, reduced-motion.
  - `mock-hash.js` — hashing-spec hp1 canonicalization (CRLF/CR→LF, NFC, explicit trim set, code-point length,
    lone-surrogate reject) + Web Crypto SHA-256.
  - `mock-styles.js` — 12 candidate styles as deterministic SVG placeholders.
  - `mock-jobs.js` — fake preview/render timers, HF queue, error/cancel states, sheet preview, mock downloads.
  - `mock.js` — page controller (write, style, confirm, verify, variants).

## How to open
Open `spikes/ui-mock/index.html` directly in a current browser (double-click / `file://`). No server, no build.
Try it: type a message, watch the fingerprint; paste text with a leading space or a zero-width char and look
at step 4; tick the box, make print files; switch "Variant" and "Next job" in the mock bar; toggle dark mode;
narrow the window to 360 px; tab through the whole page.

Not verified here: this agent had no browser or shell, so the mock has been proofread but **not run**.
Please open it once and file any JS/CSS breakage back to T-06. The hash should be cross-checked against
`printf '%s' 'hello' | shasum -a 256` (expect `2cf24dba…9824`).

## Design decisions
1. **All five steps always visible**, not revealed one at a time; unready steps say what they need. Keeps
   focus order stable and the page scannable on mobile.
2. **"Fingerprint (SHA-256 hash)"** as the user-facing word; full 64 hex shown as 8×8 groups so it wraps
   cleanly at 360 px and is easy to compare with a print.
3. **Being sure before committing**: exact normalized message box, opt-in visible whitespace (auto-on when
   invisible characters exist), notices for anything trimmed/normalized, a warning callout, an unticked
   checkbox, and automatic un-ticking + notice if the message or style changes afterwards. Stale previews and
   stale print files are labelled, never shown as current.
4. **Honest privacy copy** per variant (local / demo site / HF), plus a "What's public?" disclosure and a
   non-blocking short-message hint (< 20 chars) explaining guessability.
5. **Spell check off by default** with an opt-in toggle; Grammarly-style extensions disabled on the field;
   no `maxlength` (it truncates pastes and counts UTF-16 units).
6. **Hash is not an aria-live region** (64 chars per keystroke would be unusable); a debounced polite
   summary ("starts 9f2c, ends e41a, 142 characters") is announced instead.
7. **Print sheet**: art flush to the top/sides, 2 in strip band below on both sheets (8×10 and 10×12 leave
   exactly 2 in), two monospace lines at a 0.5 in inset. Exact font/sizes remain T-08.
8. **Style thumbnails** come only from the fixed demo hash (`"hashprint demo 1"` per styles.md); the
   user's own hash drives only their preview. Placeholders are labelled as such everywhere.
9. Mock CSP sets `connect-src 'none'` (plus fonts/frames/forms) so it provably cannot make network requests.
   No fonts, CDNs, analytics or storage APIs are used.

## Notes for other agents
- Naming: mock + spec use "Thousand Words"; other docs still say "Hashprint" (not changed — OQ-15 / T-11).
  The demo-thumbnail seed string `"hashprint demo 1"` follows styles.md; rename together if the name changes.
- frontend-engineer: §2 "privacy hardening" and §6 accessibility in ui-spec are requirements, not suggestions.
- backend-engineer: serve the page with `Cache-Control: no-store`; HF requests carry only `{hash, style_id, engine_version}`.
- architect: copy C-08 assumes lone surrogates are rejected (hashing-spec §1.6); trim set per §1.3 as drafted.
- Spike convention asks for a `REPORT.md` per spike folder; this hand-off serves as the report for `spikes/ui-mock/`.

## Questions for the owner
1. **Visual direction** — keep the quiet, neutral "gallery" look with a single blue accent, or go warmer /
   more expressive (e.g. paper-cream background, serif headings)?
2. **Name** — adopt "Thousand Words" everywhere (docs, strip, filenames) and retire "Hashprint"?
3. **Print sheet** — art flush to the edges with a 2 in strip (most home printers will add their own white
   margin), or inset the art with an even white border? And should the strip also carry the product name/URL,
   or only hash + style + engine version?
4. **Hugging Face demo** — allow full print-file renders there, or previews only (slower 2 vCPU, rate limits)?
5. **Style grid** — one sample per style (current) or four samples per style so people see the range?
6. **Spell check** — keep it off by default for privacy (current), or on by default for convenience?
