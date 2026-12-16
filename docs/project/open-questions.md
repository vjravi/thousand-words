# Open questions

| ID | Question | Owner | Default if unanswered |
|---|---|---|---|
| OQ-1 | ✅ DECIDED 2026-12-16: fit standard paper — 8×8 art on 8×10 sheet, 10×10 art on 10×12. Users download and print themselves (no fulfilment). | owner | — |
| OQ-2 | ✅ DECIDED 2026-12-16: free preview of the user's own image. OQ-2a ✅: open source, donations only, no payments (ADR-0007). | owner | — |
| OQ-3 | ❎ OBSOLETE — no pricing/credits (ADR-0007). | — | — |
| OQ-4 | ❎ OBSOLETE — files are saved locally; re-render any time. | — | — |
| OQ-5 | ✅ DECIDED 2026-12-16: max message length 1000 characters (after normalization, counted in Unicode code points). | owner | — |
| OQ-6 | How prominently to warn that short messages are guessable from the printed hash? Offer optional "add a secret word" tip? | owner | Short note + tip in confirm step |
| OQ-7 | Should the printed strip also show a short human-friendly title/date (not the message)? | owner | No — hash, style, engine only |
| OQ-8 | Canonical arch: x86_64 only, or x86_64 + arm64 with separate goldens? | architect (S-1) | x86_64 canonical; arm64 if it is self-consistent |
| OQ-9 | Deliverable format: PNG, PDF, or both? sRGB only? | architect | PNG (300 dpi pHYs) + PDF, sRGB |
| OQ-10 | ✅ DECIDED 2026-12-16: 30 days retention — now applies only to the optional hosted demo (local files are the user's). | owner | — |
| OQ-11 | Trim set: explicit 8 chars vs all Unicode White_Space? | architect | Explicit set in hashing-spec |
| OQ-12 | Fallback if byte-exact reproduction across CPUs fails: 'visually identical' threshold, or switch to procedural art? | owner | Decide after S-1 |
| OQ-13 | Project license: MIT, Apache-2.0, or GPL-3.0? (Must be compatible with model weight licenses.) | owner / architect | Apache-2.0 |
| OQ-14 | ✅ DECIDED 2026-12-16: static site + videos **and** a free Hugging Face Spaces live demo (Docker Space). | owner | — |
| OQ-15 | Final project name (check GitHub/PyPI/domain availability)? | owner | 'Hashprint' (working) |
| OQ-16 | Donation platform(s): GitHub Sponsors, Buy Me a Coffee, Open Collective? | owner | GitHub Sponsors + Buy Me a Coffee |
| OQ-17 | ✅ DECIDED 2026-12-16: styles are fixed **templates** — grid thumbnails and hero prints are pre-rendered once per ENGINE_VERSION from demo hashes and shipped as static images. Per message: ONE low-res diffusion render of the chosen style = the preview (the base image); the final print = that same base, upscaled + laid out. 'One character' section: live fingerprint diff; its pictures are a pre-rendered demo pair. | owner | — |
