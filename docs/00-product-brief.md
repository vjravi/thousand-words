# Product brief — Hashprint (working name)

## Idea
You write a message for someone. The message is hashed; the hash — and only the hash — generates an
abstract image. The same message always yields the same image; any change to the message yields a
completely different one. The printed artwork carries its hash, so the recipient (or anyone with the
message) can verify it.

Hashprint is an **open-source, local-first** project (ADR-0007): you run it on your own computer, it costs
nothing to use, and the project is supported by donations.

Run it: `docker compose up`, open http://localhost:PORT.

## Core user flow (single page, served locally)
1. **Write** — compose the message (max 1000 chars). Live character count; the hash updates as you type.
2. **Choose a style** — a grid of abstract styles with samples from fixed demo hashes.
3. **Preview** — quick low-res render of your own image (diffusion stage only).
4. **Confirm & render** — confirm the exact normalized message, hash and style ("change one character →
   a different image"), then render print files (300 dpi).
5. **Download & print yourself** — 8×8" art on an 8×10" sheet, 10×10" on 10×12", hash in the bottom strip.
6. **Verify** — paste a message + style → shows the hash and whether it matches a print.
A "Support this project" link is visible but never blocks anything.

## Public presence (no running servers required)
- Static site (GitHub Pages): demo videos, gallery of all styles, in-browser hash calculator, verify page,
  install instructions, donation links.
- Free live demo on Hugging Face Spaces (Docker Space, same image), queued and rate-limited, may sleep.

## Decisions so far (owner, 2026-12-16)
| Topic | Decision |
|---|---|
| Distribution | Open source, local-first via Docker, donations — ADR-0007 |
| Engine | Diffusion model on CPU (pinned, deterministic) — ADR-0001 |
| Message storage | Hash only; locally nothing leaves the machine — ADR-0002 |
| Hash | Public SHA-256 of normalized message — ADR-0003 |
| Normalization | Minimal: Unicode NFC, trim, normalize line endings — hashing-spec |
| Print | Square 300 dpi; 8×8 on 8×10, 10×10 on 10×12; hash strip; self-print — ADR-0004 |
| Preview | Free preview of own image (OQ-2) |
| Max message length | 1000 characters (OQ-5) |
| Monetization | Donations only; no payments in code (OQ-2a) |
| Demo | Videos + GitHub Pages site + free Hugging Face Space (OQ-14) |
| Stack | Architect agent to decide (ADR-0006 pending) |

## Non-goals (v1)
Payments, accounts, hosted rendering service, cloud infrastructure, galleries/social, print fulfilment,
non-abstract styles, mobile apps.
