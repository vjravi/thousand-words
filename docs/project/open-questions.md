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
| OQ-8 | ✅ DECIDED 2026-12-16: Apple Silicon must reproduce amd64 output byte-for-byte; choose model/runtime to make this true (ADR-0005). Repo README carries a platform-reproducibility note. | owner | — |
| OQ-9 | ✅ DECIDED 2026-12-16: PNG (canonical, 300 dpi, sRGB) + byte-reproducible PDF. | owner | — |
| OQ-10 | ✅ DECIDED 2026-12-16: 30 days retention — now applies only to the optional hosted demo (local files are the user's). | owner | — |
| OQ-11 | ✅ Explicit 8-character trim set (ADR-0006). | architect | — |
| OQ-12 | Fallback if byte-exact reproduction across CPUs fails: 'visually identical' threshold, or switch to procedural art? | owner | Decide after S-1 |
| OQ-13 | ✅ DECIDED 2026-12-16: Apache-2.0; avoid Stability AI Community License models. | owner | — |
| OQ-14 | ✅ REVISED 2026-12-16: no hosted live demo in v1 (HF Spaces on CPU need PRO $9/mo). Videos + GitHub Pages only. | owner | — |
| OQ-15 | Final project name (check GitHub/PyPI/domain availability)? | owner | 'Hashprint' (working) |
| OQ-16 | Donation platform(s): GitHub Sponsors, Buy Me a Coffee, Open Collective? | owner | GitHub Sponsors + Buy Me a Coffee |
| OQ-17 | ✅ DECIDED 2026-12-16: styles are fixed **templates** — grid thumbnails and hero prints are pre-rendered once per ENGINE_VERSION from demo hashes and shipped as static images. Per message: ONE low-res diffusion render of the chosen style = the preview (the base image); the final print = that same base, upscaled + laid out. 'One character' section: live fingerprint diff; its pictures are a pre-rendered demo pair. | owner | — |
| OQ-18 | Local port | owner | ✅ 7860 |
