# UI spec v1 — single page (owner: ui-designer · status: REVIEW, T-06)

Working product name in this spec and the mock: **Thousand Words** (repo `thousand-words`). Other docs still
say "Hashprint"; renaming them is out of scope for T-06 (see OQ-15 / T-11).

Hi-fi static mock: `spikes/ui-mock/index.html` (open the file directly in a browser; no server, no network).

## 0. Principles
1. **One page, one direction.** Write → Choose a style → Preview → Confirm → Print files. Every section is
   always visible (no hidden steps); a section that isn't ready yet shows a one-line "what's needed" hint.
2. **Make people sure before they commit.** The fingerprint (hash) changes visibly on every keystroke; the
   confirm step shows the *exact normalized* message with optional visible whitespace, flags anything that was
   trimmed/normalized/invisible, and requires an explicit checkbox. Any later edit resets preview + confirmation.
3. **Honest privacy.** Say what stays local, what is public (the printed hash), and that short messages are guessable.
4. **The art provides the colour.** Neutral, gallery-like chrome; monospace for hashes.
5. **Nothing is gated.** "Support this project" is a quiet link, never a modal, never a step.

## 1. Layout

### Mobile (360 px, single column, 16 px side padding)
```
┌────────────────────────────────┐
│ Thousand Words      Support ♥  │  header (sticky: no)
│ A message becomes a picture.   │
│ Change one character, and the  │
│ picture changes completely.    │
├────────────────────────────────┤
│ 1 Write your message           │
│ ┌────────────────────────────┐ │
│ │                            │ │  textarea, 6 rows, grows to 12
│ └────────────────────────────┘ │
│ 142 / 1000          [hint]     │
│ FINGERPRINT (SHA-256)          │
│ 9f2c1a07 33be41d0 5a6c2e19 …   │  8 groups of 8, wraps to 2–4 lines
│ ▌Your message stays here …     │  privacy note + "What's public?" disclosure
├────────────────────────────────┤
│ 2 Choose a style               │
│ ┌──────┐┌──────┐               │  2 columns
│ │ art  ││ art  │               │  radio cards, 12 styles
│ │Name  ││Name  │               │
│ └──────┘└──────┘  …            │
├────────────────────────────────┤
│ 3 Preview                      │
│ ┌────────────────────────────┐ │  square, max 512 px
│ │ low-res preview            │ │
│ └────────────────────────────┘ │
│ [ Make a preview ]             │
├────────────────────────────────┤
│ 4 Confirm                      │
│ ┌ exact message box ─────────┐ │
│ └────────────────────────────┘ │
│ ☐ Show spaces and line breaks  │
│ Fingerprint · Style · Engine   │
│ ⚠ One character changes …      │
│ ☐ I'm sure this is my message  │
│ [ Make print files ] (disabled)│
├────────────────────────────────┤
│ 5 Print files                  │
│ progress / sheet preview /     │
│ download buttons               │
├────────────────────────────────┤
│ Verify a print (disclosure)    │
│ footer: open source · support  │
└────────────────────────────────┘
```

### Desktop (≥ 900 px, content max-width 1080 px)
```
┌──────────────────────────────────────────────────────────────┐
│ Thousand Words                                   Support ♥   │
│ A message becomes a picture. …                               │
├───────────────────────────────┬──────────────────────────────┤
│ 1 Write your message          │ 3 Preview                    │
│ [textarea                   ] │ ┌──────────────────────────┐ │
│ 142 / 1000                    │ │                          │ │
│ FINGERPRINT 9f2c1a07 …        │ │   preview (sticky)       │ │
│ privacy note                  │ │                          │ │
├───────────────────────────────┤ └──────────────────────────┘ │
│ 2 Choose a style              │ [ Make a preview ]           │
│ ┌───┐┌───┐┌───┐┌───┐          │                              │
│ └───┘└───┘└───┘└───┘ ×3 rows  │                              │
├───────────────────────────────┴──────────────────────────────┤
│ 4 Confirm (full width)                                       │
├──────────────────────────────────────────────────────────────┤
│ 5 Print files (full width: sheet preview left, downloads rt) │
├──────────────────────────────────────────────────────────────┤
│ Verify a print · footer                                      │
└──────────────────────────────────────────────────────────────┘
```
- ≥ 900 px: two columns for steps 1–3 (left 3fr: Write + Style; right 2fr: Preview, `position: sticky`).
  Steps 4–5 span full width so the exact message is easy to read.
- 600–899 px: single column, style grid 3 columns. < 600 px: grid 2 columns.
- DOM order = visual order = step order (1, 2, 3, 4, 5) at every breakpoint, so focus order never jumps.

## 2. Components and interaction rules

### Step 1 — Write
- `<textarea>` with visible `<label>`. **No `maxlength`** (it counts UTF-16 units and silently truncates
  pastes); length is validated after normalization, in code points, per hashing-spec §1.
- Counter `n / 1000` counts code points of the *normalized* message. ≥ 900: counter turns warning colour;
  > 1000: error state (see §3), hash still shown greyed with "not valid" so the user sees why.
- Fingerprint = SHA-256 of the normalized message (hashing-spec hp1), computed in the browser with Web Crypto,
  debounced 80 ms. Shown in full as 8 groups of 8 lowercase hex chars (wraps cleanly at 360 px).
  The changed hash gets a 300 ms background flash (none under reduced motion). "Copy" button copies the
  plain 64-char hex.
- Short-message hint (non-blocking) when the normalized message has < 20 code points (see copy C-13).
- Privacy note under the hash + a `<details>` "What's public?" disclosure (copy C-10/C-11).
- Privacy hardening of the field (frontend must implement): `autocomplete="off"`, `autocapitalize="sentences"`,
  `spellcheck="false"` by default with a visible opt-in toggle "Check spelling" (some browsers' enhanced spell
  check sends text to a cloud service), `data-gramm="false"` / `data-gramm_editor="false"` /
  `data-enable-grammarly="false"`. Never put the message in the URL, `localStorage`, `sessionStorage`,
  IndexedDB, cookies, logs or error reports. Clear the field on `pagehide` is **not** required (user may want
  it back), but the page sets `Cache-Control: no-store` so bfcache/disk cache don't keep it (backend task).

### Step 2 — Choose a style
- Native radio group (`<fieldset>` + `<legend>`, one `<input type="radio">` per card) so arrow keys,
  screen-reader "1 of 12" and form semantics come for free. Card = thumbnail + name + one-line concept.
- Thumbnails are **pre-rendered from fixed demo hashes** (SHA-256 of `"hashprint demo 1"`), never from
  the user's message. Caption above the grid says so (C-20). In the mock they are SVG placeholders with a
  "Placeholder" badge.
- 12 candidate styles from styles.md shown in the mock; v1 ships the 8 picked in T-07. Grid order = table order.
- Selected card: 3 px accent outline + check badge + `aria-checked` via native radio. Hover: subtle lift
  (none under reduced motion).
- Optional (owner question): each card can expand to show 4 demo samples instead of 1.

### Step 3 — Preview
- Low-res (diffusion stage only, ~512 px) preview of the user's *own* image (OQ-2, FR-5).
- Button "Make a preview" enabled when message valid + style chosen. Shows spinner + elapsed time;
  NFR-3 budget ≤ 30 s locally. "Cancel" available while running.
- The preview image is labelled with the first 8 hash chars + style name so the user can tell previews apart.
- If message or style changes after a preview: preview dims to 40 % with overlay "Out of date — your message
  or style changed" and the button reads "Update preview". Never silently show a stale preview as current.

### Step 4 — Confirm
- Read-only box with the **exact normalized message** (after CRLF→LF, NFC, trim), preserving line breaks,
  `white-space: pre-wrap`, `dir="auto"`.
- Toggle "Show spaces and line breaks": renders `·` for space, `→` for tab, `↵` for newline and any invisible /
  bidi / zero-width char as a boxed code (e.g. `[U+200B]`). Off by default; auto-on if invisible chars exist.
- Normalization notices (only those that apply, C-30..C-34): trimmed leading/trailing whitespace, line endings
  converted, characters normalized (NFC changed the string), invisible characters present, emoji/ZWJ present.
- Summary list (`<dl>`): Fingerprint (full 64 hex, grouped), Style (name + id), Engine version, Print sizes.
- Warning callout (C-35): one character changes everything.
- Checkbox (C-36), unchecked by default. "Make print files" is `disabled` until checked **and** state valid.
  Use real `disabled` + a visible reason line under the button (C-37) so keyboard users know why.
- Any edit to message or style after ticking → checkbox unticks, notice C-38 appears (polite live region).

### Step 5 — Print files
- Progress with named stages (C-50..C-54) and a determinate bar per stage where available; "Cancel".
  NFR-3 budget ≤ 3 min locally; copy says "about 1–3 minutes on a laptop".
- Sheet preview: 8×10 / 10×12 toggle showing the art square + bottom strip to scale (§7).
- Downloads (one button each, with size + pixel dimensions + format): 8×10 sheet, 10×12 sheet, screen image.
  Format PNG @300 dpi is assumed; PDF pending FR-7 decision.
- After download: "Print tips" disclosure and a single quiet support line (C-60). No modal, no nag.
- "Start over" link scrolls to step 1 without clearing the message (clearing is a separate "Clear message").

### Verify a print (below step 5, `<details>`, closed by default)
- Paste the fingerprint from a print's strip; it is compared with the fingerprint of the message in step 1.
  Result: "Match" / "No match" (C-70..C-72). Pure client-side, no network. Full file verification stays in the CLI
  (FR-9) and the demo site.

### Header / footer
- Header: product name (`<h1>`), tagline, quiet "Support this project" link.
- Footer: "Open source · Runs on your computer · Source code · Support this project · Engine <version>".

## 3. States

| # | State | Trigger | What the user sees |
|---|---|---|---|
| S1 | Empty | Page load / message cleared | Placeholder C-02; counter `0 / 1000`; fingerprint row shows C-05 in muted text; steps 3–5 show "needs" hints C-21/C-41 |
| S2 | Typing / valid | Valid normalized message | Live counter + full fingerprint, flash on change; short hint C-13 if < 20 chars |
| S3 | Near limit | 900–1000 code points | Counter in warning colour + C-04 |
| S4 | Too long | > 1000 code points | Field `aria-invalid="true"`, error C-06 linked via `aria-describedby`; fingerprint greyed + "not valid"; preview/confirm disabled with reason |
| S5 | Invalid text | Only whitespace / unpaired surrogate | C-07 / C-08; same disabling as S4 |
| S6 | Style selected | Radio chosen | Card selected; step 3 button enabled if S2/S3 |
| S7 | Preview loading | "Make a preview" | Spinner, C-22 + elapsed seconds, Cancel; button disabled; `aria-busy="true"` on preview figure |
| S8 | Preview done | Engine returns | Image + caption C-24; button becomes "Update preview" (disabled until something changes) |
| S9 | Preview stale | Message/style changed after S8 | Dim + overlay C-25 |
| S10 | Ready to confirm | Valid + style | Confirm box filled; checkbox enabled; button disabled + C-37 until ticked |
| S11 | Confirmed | Checkbox ticked | Button enabled |
| S12 | Confirmation reset | Edit after S11 | Checkbox unticked, C-38 |
| S13 | Rendering | "Make print files" | Stage list C-50..C-54, progress bar, elapsed, Cancel; steps 1–4 stay editable; an edit does not cancel the render, but the result is then labelled as made from the previous message (C-56) |
| S14 | Done | Render complete | Sheet preview, 3 download buttons, print tips, C-60 |
| S15 | Error | Engine failed / unreachable / cancelled | Error callout (role="alert") with cause-specific copy C-80..C-85 and a retry button; message is never cleared |
| S16 | First run | Engine still downloading weights | Banner C-86 with progress; preview/render disabled with reason |
| S17 | No Web Crypto | `crypto.subtle` missing (very old browser / insecure origin) | C-87; nothing else works; never fall back to sending the message anywhere |

## 4. Variants (same page, one build flag)

| | Local (Docker, canonical) | Demo site (GitHub Pages) | Live demo (Hugging Face Space) |
|---|---|---|---|
| Steps 1, 2, 4, Verify | Full | Full (hash in browser) | Full |
| Step 3 Preview | Local engine | Replaced by "See this style in the gallery" link + C-90 | Queued, rate-limited |
| Step 5 Print files | Local engine | Replaced by "Run it yourself" box (C-91, `docker compose up` snippet with copy button) + demo video slot + gallery link | Queued, rate-limited; print files allowed (owner to confirm, Q-4) |
| Privacy note | C-10 | C-10d | C-10h |
| Extra banner | — | C-92 "This is a demo site" | C-93 "Free live demo, may be slow or asleep" |

**HF queue state** (S7/S13 in the HF variant): before work starts, show C-95 "You're number N in line"
(`aria-live="polite"`, announced only when N changes and at most every 10 s), estimated wait, and
"Run it yourself for no wait" link. Waking from sleep: C-94. Rate limit hit: C-84 with retry time.
Only `{hash, style_id, engine_version}` are sent (FR-11); the request must never include the message.

## 5. UI copy (exact strings; `{x}` = variable)

Voice: plain, warm, short. Say "fingerprint" for the user, with "SHA-256 hash" alongside once per screen.

**Header / footer**
- C-00 Title: `Thousand Words`
- C-01 Tagline: `A message becomes a picture. Change one character, and the picture changes completely.`
- C-03 Support link: `Support this project`
- C-09 Footer: `Open source · Runs on your computer · Source code · Support this project · Engine {engine_version}`

**Step 1 — Write**
- Heading: `1  Write your message` · Label: `Your message`
- C-02 Placeholder: `Write something for someone. Every letter, space and line break counts.`
- Counter: `{n} / 1000` (screen-reader text: `{n} of 1000 characters`)
- C-04 Near limit: `{1000−n} characters left.`
- C-05 Empty fingerprint: `Your fingerprint will appear here as you type.`
- Fingerprint label: `Fingerprint (SHA-256 hash)` · Copy button: `Copy` → `Copied`
- C-06 Too long: `That's {n} characters. The limit is 1000 — please shorten it by {n−1000}.`
- C-07 Only whitespace: `Your message is empty once spaces and line breaks at the start and end are removed.`
- C-08 Broken character: `Your message contains a broken character (often from a bad copy-paste). Please retype the last few characters you pasted.`
- C-10 Privacy (local): `Your message stays on this device. The art is made from its fingerprint by the engine running on your own computer.`
- C-10d Privacy (demo site): `Everything on this page runs in your browser. Nothing you type is sent anywhere.`
- C-10h Privacy (HF live demo): `Your message stays in this browser tab. Only its fingerprint and your style choice are sent to the demo server.`
- C-11 Disclosure `What's public?`: `The fingerprint is printed on your artwork, so anyone who sees the print can read it. It can't be turned back into your message — but a short or common message (like "I love you" or a name) can be found by someone who guesses it and checks. For a message only the two of you know, make it longer and personal.`
- C-12 Spell check toggle: `Check spelling` + hint `Some browsers send text to an online spelling service when this is on.`
- C-13 Short hint: `Short messages are easy to guess from the printed fingerprint. That's fine if it isn't a secret.`
- Clear button: `Clear message` (confirm: `Clear your message? This can't be undone.`)

**Step 2 — Style**
- Heading: `2  Choose a style`
- C-20 Caption: `Samples are made from demo messages, not yours. Your image will be different.`
- C-21 Needs (steps 3–5 when nothing chosen): `Choose a style to continue.`
- Mock-only badge: `Placeholder`

**Step 3 — Preview**
- Heading: `3  Preview` · Button: `Make a preview` / `Update preview` · Cancel: `Cancel`
- C-22 Loading: `Making a quick preview… {s} s` (sub-line: `Usually under 30 seconds.`)
- C-23 Needs: `Write a message and choose a style to see a preview.`
- C-24 Caption: `Low-resolution preview · {hash8} · {style_name}. The print file is sharper but the same picture.`
- C-25 Stale: `Out of date — your message or style changed.`

**Step 4 — Confirm**
- Heading: `4  Confirm` · Box label: `Your message, exactly as it will be fingerprinted`
- Toggle: `Show spaces and line breaks`
- C-30 `We removed {n} space(s) or line break(s) from the start or end. These don't count.`
- C-31 `Line breaks were converted to a standard form. This doesn't change how your message looks.`
- C-32 `Some characters were converted to their standard Unicode form. They look the same.`
- C-33 `Your message contains {n} invisible character(s), shown as [U+…]. They change the fingerprint. Remove them if you didn't mean to add them.`
- C-34 `Emoji and accented letters are kept exactly. On another device they may look slightly different but the fingerprint is the same.`
- Summary terms: `Fingerprint` · `Style` · `Engine version` · `Print sizes` (`8×8 in on 8×10 in sheet · 10×10 in on 10×12 in sheet`)
- C-35 Warning: `One character changes everything. A different letter, space, capital or line break makes a completely different picture and fingerprint. Check your message carefully.`
- C-36 Checkbox: `I've checked it — this is exactly the message I want.`
- Button: `Make print files`
- C-37 Disabled reason: `Tick the box above to continue.` / `Fix your message first.` / `Choose a style first.`
- C-38 Reset: `You changed your message or style, so please check and confirm again.`
- C-41 Needs: `Write a message and choose a style first.`

**Step 5 — Print files**
- Heading: `5  Print files` · Lead: `About 1–3 minutes on a laptop. You can keep this tab in the background.`
- C-50 `Preparing`  · C-51 `Painting (step {i} of {n})` · C-52 `Sharpening to 300 dpi` · C-53 `Adding the fingerprint strip` · C-54 `Saving files`
- C-55 Done: `Your print files are ready.`
- C-56 Changed since: `These files were made from your previous message ({hash8}…). Make print files again to use the current one.`
- Downloads: `8×10 in sheet — PNG, 2400×3000 px, 300 dpi` · `10×12 in sheet — PNG, 3000×3600 px, 300 dpi` · `Screen image — PNG, 1024×1024 px`
- Sheet toggle: `8×10 in` / `10×12 in` · Strip caption: `The bottom strip carries the fingerprint, style and engine version, so anyone can verify the print.`
- C-57 Print tips: `Print at 100 % / "Actual size", not "Fit to page". Use matte photo paper for best colour. If your printer adds a white border, that's fine — the strip stays readable.`
- C-60 Support line: `Made something you love? You can support this project — it's free and always will be.`
- Start over: `Make another` · Cancel: `Cancel`

**Verify**
- Summary: `Verify a print` · Label: `Fingerprint from the print's strip`
- C-70 Match: `Match. This print was made from the message above.`
- C-71 No match: `No match. The message above makes a different fingerprint. Check every character, space and line break.`
- C-72 Bad input: `A fingerprint is 64 characters, 0–9 and a–f.`

**Errors and system**
- C-80 Engine unreachable (local): `Can't reach the engine on your computer. Is "docker compose up" still running?` · `Try again`
- C-81 Render failed: `Something went wrong while making your image. Your message is still here. Try again — if it keeps failing, see Troubleshooting.`
- C-82 Out of memory: `Your computer ran out of memory. Close other apps and try again (8 GB free is recommended).`
- C-83 Cancelled: `Cancelled. Nothing was saved.`
- C-84 Rate limit (HF): `The free demo is limited to {n} images per hour. Try again in {m} min, or run it yourself — no limits.`
- C-85 Demo busy (HF): `The free demo is busy right now. Try again soon, or run it yourself.`
- C-86 First run: `First run: downloading the art model ({p} %). This happens once.`
- C-87 No Web Crypto: `This browser can't compute fingerprints. Please use a current version of Firefox, Chrome, Edge or Safari.`

**Variants**
- C-90 Demo site, step 3: `Previews and print files are made on your own computer. Browse the gallery to see this style.`
- C-91 Run it yourself: `Run it yourself — free, private, no account.` + `docker compose up` then `open http://localhost:{port}`
- C-92 Demo site banner: `Demo site: write a message and see its fingerprint. To make the art, run it yourself or try the live demo.`
- C-93 HF banner: `Free live demo. It may be slow, queued or asleep. For the full experience, run it yourself.`
- C-94 Waking: `Waking up the demo server… this can take a minute.`
- C-95 Queue: `You're number {n} in line · about {m} min.`

## 6. Accessibility (WCAG 2.1 AA)
- **Landmarks / headings:** `header`, `main`, `footer`; one `h1`; each step is a `section` with an `h2`
  (`aria-labelledby`). Step numbers are part of the heading text.
- **Focus order** (Tab): skip link → Support link → textarea → Check spelling → Clear → Copy fingerprint →
  "What's public?" → style radio group (one tab stop, arrows move) → Make a preview → Cancel (if shown) →
  Show spaces toggle → confirm checkbox → Make print files → sheet toggle → downloads → Verify → footer links.
  Never move focus automatically while typing. After "Make print files" completes, focus moves to C-55 heading
  (`tabindex="-1"`) once; on error, to the alert.
- **Live regions:** the visible hash is **not** live (it would read 64 chars per keystroke). A separate
  visually-hidden `aria-live="polite"` region announces, 1 s after typing stops:
  `Fingerprint updated, starts {first4}, ends {last4}. {n} characters.` Errors (C-06/07/08) go to an
  `aria-live="assertive"` region only when entering the error state. Progress: stage names announced politely;
  bar is `role="progressbar"` with `aria-valuenow`/`aria-valuetext`.
- **Contrast:** text ≥ 4.5:1, large text/UI components/focus ring ≥ 3:1 in both themes (tokens in §8).
  Disabled button text still ≥ 4.5:1 against its own background (we show the reason, not just greyed text).
- **Focus visible:** 3 px solid accent outline with 2 px offset on every interactive element; never removed.
- **Targets:** ≥ 44×44 px for buttons, radio cards, checkboxes (label wraps the input).
- **Not colour alone:** errors have an icon + text; selected card has a check badge; match/no-match have words.
- **Reduced motion:** `prefers-reduced-motion: reduce` disables the hash flash, card lift, spinner rotation
  (replaced by text "Working…") and smooth scrolling.
- **Zoom / reflow:** works at 400 % zoom (320 CSS px) without horizontal scroll; hash wraps by group.
- **Language / direction:** `lang="en"` on page; message box and confirm box use `dir="auto"` for RTL text.
- **Images:** style thumbnails `alt=""` (the radio label names the style); preview `alt="Preview of your
  image in the {style} style"`; sheet preview has a text description of the layout.

## 7. Print layout (FR-6)
```
8×10 in sheet (2400×3000 px)            10×12 in sheet (3000×3600 px)
┌───────────────────────────┐ ─┐        same structure, art 3000 px,
│                           │  │        strip band 600 px (2 in)
│      ART 8×8 in           │  8 in
│      2400×2400 px         │  │
│                           │  │
├───────────────────────────┤ ─┤
│                           │  │  2 in band (600 px), paper white
│ sha256 9f2c1a07…(64 hex)  │  │  text block vertically centred,
│ style flow-field · engine │  │  left/right inset 0.5 in
│ 1.0.0 · hp1               │  │
└───────────────────────────┘ ─┘
```
- Both sheets: art square flush to top/left/right, a **2 in band** below it. The band holds 2 lines,
  left-aligned at a 0.5 in inset, vertically centred: line 1 `sha256 <64 lowercase hex>`; line 2
  `style <style_id> · engine <ENGINE_VERSION> · <HASH_SCHEME>`.
- Type (proposal for T-08): vendored open-licensed monospace, ~9 pt on 8×10 (≈ 37 px at 300 dpi),
  ~10 pt on 10×12, ink colour #333 on white. 64 hex chars at 9 pt mono ≈ 4.8 in, fits in the 7 in line.
- Mock shows this in step 5 at proportional scale (aspect 4:5 and 5:6).
- Open (owner Q / T-08): most home printers can't print borderless, so the art's top/side edges will get a
  printer margin; option B is to inset the art by 0.25 in on all sides (art becomes 7.5×7.5 in visible). Final
  strip font + sizes belong to T-08.

## 8. Visual language and tokens
Minimal, gallery-like. Neutral background, the art provides colour. System UI font stack (no web fonts, no
CDN); monospace stack for hashes: `ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace`.

| Token | Light | Dark | Use / contrast |
|---|---|---|---|
| `--bg` | #FAFAF7 | #121212 | page |
| `--surface` | #FFFFFF | #1C1C1E | cards, sections |
| `--text` | #1A1A1A | #EDEDED | ≥ 15:1 |
| `--muted` | #555555 | #A8A8A8 | ≥ 7:1 on surface |
| `--border` | #CFCFC8 | #3A3A3C | decorative only |
| `--field-border` | #767670 | #8A8A8E | inputs, cards; ≥ 3:1 (non-text) |
| `--accent` | #3346C9 | #9AA8FF | buttons, focus, selection; ≥ 4.5:1 |
| `--on-accent` | #FFFFFF | #0B0B14 | button text |
| `--warn-bg` / `--warn` | #FFF4E0 / #7A4A00 | #2A2112 / #F5C26B | warning callout |
| `--err` | #B3261E | #FF8A80 | errors |
| `--ok` | #1E6B3A | #7DD99B | match / done |

Spacing scale 4/8/12/16/24/32/48; radius 10 px cards, 8 px inputs; one shadow level. Theme follows
`prefers-color-scheme`; no in-product theme switch in v1 (the mock has one for review only).

## 9. Hand-off
See `docs/reviews/T-06-handoff.md` for design decisions and owner questions.

## Owner feedback round 1 (2026-12-16) — applied to the mock
- **Lighter look**: light theme is the default (dark only when chosen); page background `#FDFDFB`.
- **Top banner**: full-width banner with the product name "Thousand Words", eyebrow line, tagline, and the
  support link, on a soft pastel abstract gradient (dark-mode variant provided).
- **Step-to-step transition**: when a step is answered the page smoothly scrolls to the next step, which
  briefly highlights (accent ring + number "pop"); steps also fade/slide in as they enter the viewport.
  Triggers: "Continue to styles ↓" (step 1) → style picked by click/tap or Enter (step 2) → preview finished
  (step 3) → confirm box ticked scrolls to "Make print files" → render started (step 5).
  Arrow keys in the style grid do not jump the page. Focus moves to the new step (preventScroll) so keyboard
  and screen-reader users follow along. `prefers-reduced-motion`: no animation, instant jump.

## Visual design moved to Claude Design canvas (2026-12-16)
Owner found the mock too bland; visual design continues on a Design canvas (owner-private):
https://claude.ai/artifact/MbqbjEbEkTej2VvSFXHkBQ — the canvas is now the source of truth for the look;
`spikes/ui-mock/` stays the reference for behaviour (hashing, states, transitions, a11y).

## v2 — owner's design from the canvas (fetched 2026-12-16)
Snapshot: `docs/design/canvas/Main.dc.html` (+ `canvas.json`), canvas version 1797432388-141e.
**This snapshot is now the visual source of truth.** frontend-engineer builds from it; `spikes/ui-mock/`
remains the reference only for behaviour the canvas doesn't model (error/queue states, variants, a11y details).

Visual system
- Light page `#FBFBF9`, white cards with `#E6E4DE` borders, radius 16 (cards) / 10 (controls).
- Ink `#15172B` (also the hero band and dark panels), muted `#5B5E72` / `#4A4D63`, indigo accent `#3B3FD8`,
  coral action `#F0643C` (with ink text), soft lavender band `#EEEDF8`, warn panel `#FFF1EA` / `#7A2E12`.
- Type: Space Grotesk 700 headings (hero 76px, section 36px), Inter body, JetBrains Mono for hashes/labels.
  (Self-host these fonts in the real build — no Google Fonts requests, per G1/G10.)

Page structure (top → bottom)
1. **Hero band (dark)**: wordmark + nav (How it works · Make one · Styles · Run it yourself · Support pill);
   eyebrow "SHA-256 → ABSTRACT ART → 300 DPI PRINT"; big "Thousand / Words"; pitch; CTAs "Write your message"
   (coral) and `docker compose up`; a stack of three tilted prints drawn **live from the message below**, the
   front one in the selected style with its hash strip.
2. **How it works band (lavender)**: You write → SHA-256 fingerprints it → The same picture, every time.
3. **01 Write**: textarea (1000 max, spellcheck off), counter, dark live fingerprint panel (8×8 groups,
   aria-live), empty-message warning, "Continue to styles" (smooth-scroll anchor).
4. **Try it — "One character changes everything" (dark)**: the message vs. the same message with its last
   character flipped; both fingerprints with changed digits highlighted, big "N/64 digits changed" counter, and
   both pictures side by side.
5. **02 Choose a style**: 12 cards, each thumbnail **drawn from the user's own message**; selected = indigo ring.
6. **03 Preview** (framed print on a grey wall) + **04 Confirm** (exact message, style, sizes, characters,
   fingerprint start, warning, checkbox, button with states: "Write a message first" / "Tick the box above to
   continue" / "Make print files" / "Print files ready ↓").
7. **05 Print files**: locked (dashed placeholders) until made; then Download 8×10 / 10×12 buttons.
8. **Footer**: "Open source. Runs on your computer." + `docker compose up` + Support link.
Transitions: smooth scrolling between steps (`scroll-behavior: smooth`, "Make print files" scrolls to 05).
Real build adds the round-1 arrival highlight + reveal, honouring `prefers-reduced-motion`.

Rendering decisions (OQ-17, owner 2026-12-16)
- **Style grid & hero prints**: static template images, pre-rendered once per ENGINE_VERSION from demo hashes
  (`"hashprint demo 1".."4"`), shipped with the app and the demo site. Caption: "Samples made from a demo message."
- **One character changes everything**: the two fingerprints and the "N/64 changed" count stay live (cheap);
  the two pictures are a pre-rendered demo pair.
- **03 Preview**: one diffusion render of the chosen style at native resolution — the *base image*. Shows a
  progress state (~10–30 s CPU estimate; S-1 measures). Only one style is ever rendered per request.
- **05 Print files**: the same base image upscaled 4× and laid out with the hash strip — same picture,
  sharper. No second diffusion run.

Differences from the spec that the build must resolve
- The canvas hashes the raw text; the real build must apply hashing-spec `hp1` normalization first.
- The canvas art is in-browser procedural SVG used as a stand-in; replaced by the template images and the
  engine's preview/print output.
- The canvas loads Google Fonts; the real build self-hosts them.
