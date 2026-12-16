# UI spec — single page (owner: ui-designer · status: DRAFT)

One vertical page, four steps, progressively revealed. Mobile-first; works at 360 px width.

```
┌──────────────────────────────────────────────┐
│  Hashprint                                   │
│  "Every character changes the art."          │
├──────────────────────────────────────────────┤
│ 1  WRITE                                     │
│  ┌────────────────────────────────────────┐  │
│  │ Your message…                          │  │
│  └────────────────────────────────────────┘  │
│  142 / 1000                                  │
│  sha256 ▸ 9f2c…e41a   (updates live)         │
├──────────────────────────────────────────────┤
│ 2  CHOOSE A STYLE                            │
│  ┌────┐┌────┐┌────┐┌────┐                    │
│  │    ││    ││    ││    │   3–4 cols desktop │
│  └────┘└────┘└────┘└────┘   2 cols mobile    │
│  ┌────┐┌────┐┌────┐┌────┐   samples come     │
│  │    ││    ││    ││    │   from demo hashes │
│  └────┘└────┘└────┘└────┘   (never the msg)  │
├──────────────────────────────────────────────┤
│ 3  CONFIRM                                   │
│  Message (exactly as it will be hashed)      │
│  Hash: 9f2c…  Style: Ink Bloom               │
│  ⚠ Change one character → a different image  │
│  ☐ I'm sure this is the message I want       │
│  [ Render print files ]                      │
├──────────────────────────────────────────────┤
│ 4  YOUR PRINT                                │
│  progress · download 8×8 / 10×10 · ♥ support │
└──────────────────────────────────────────────┘
```

## Interaction rules
- Hash display updates on every keystroke (debounced ~100 ms) — makes "every character matters" tangible.
- Show visible whitespace/emoji warnings in confirm step (e.g. trailing newline was trimmed, invisible chars detected).
- Free low-res preview of the user's own image is allowed (OQ-2). It must be cheap (diffusion stage only,
  no upscale); rate-limited on the hosted demo. The confirmation step and checkbox remain before downloading print files.
- "Render print files" disabled until the confirmation checkbox is ticked.
- A small "Support this project" link (donations) — never blocks or nags.
- Privacy note near the textarea: "Your message never leaves this device." (Hosted demo variant: "Only its fingerprint (hash) is sent.")
- Privacy caveat: short/common messages can be guessed from a printed hash (OQ-6).

## Print layout (FR-6)
```
┌───────────────────────────┐
│                           │
│        ART (square)       │  8×8" = 2400 px  /  10×10" = 3000 px
│                           │
├───────────────────────────┤
│ sha256 9f2c…full 64 hex   │  margin strip, height TBD (~0.5")
│ style ink-bloom · eng 1.0 │  monospace, small, vendored font
└───────────────────────────┘
```
Decided (OQ-1): fit standard paper — 8×8" art on an 8×10" sheet (2400×3000 px), 10×10" art on a 10×12" sheet
(3000×3600 px); the hash strip sits in the extra space. Open: strip font and exact type sizes (T-08).

## Visual language
Minimal, gallery-like. Neutral background, the art provides color. Monospace for hashes. WCAG AA contrast.

## Demo site variant (GitHub Pages, no rendering)
Same page, but step 4 is replaced by the pre-rendered gallery and embedded demo videos; the hash calculator and
verify work fully in the browser. Prominent "Run it yourself" install box + donation links.
