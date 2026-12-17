# Requirements

IDs are referenced by tasks, tests, and reviews.

## Functional
- **FR-1** User enters a message (UTF-8, max 1000 characters after normalization, in Unicode code points) and sees its hash update live.
- **FR-2** Message is normalized and hashed per `architecture/hashing-spec.md`.
- **FR-3** User selects one abstract style from a grid (initial target: 8–12 styles).
- **FR-4** Confirmation step shows normalized message, hash, style, and a "different message ⇒ different image" warning.
- **FR-5** Preview = one diffusion render of the chosen style at native resolution (the base image), cached by render_key.
  The final print reuses that base (upscale + layout only). Style grid thumbnails are pre-rendered templates.
- **FR-6** Print output: square art at 300 dpi, 8×8" art on an 8×10" sheet and 10×10" art on a 10×12" sheet,
  with a bottom margin strip containing: full SHA-256 hex, style id, engine version.
- **FR-7** Deliverables: print file(s) (PNG with 300 dpi metadata and/or PDF — architect to decide), plus screen preview.
- **FR-8** Same (hash, style, engine version) always produces byte-identical deliverables on the canonical environment.
- **FR-9** CLI: `render`, `preview`, `hash`, `verify` (does a file match message+style?), `verify-engine` (does
  this machine reproduce the goldens?).
- **FR-10** ~~Static demo site~~ — no GitHub Pages (owner, 2026-12-16). README: videos, style gallery, install guide, donation links. Hash calculator + verify live in the local app.
- **FR-11** ~~Hosted live demo~~ — dropped for v1 (HF Spaces need a paid plan); revisit later.

## Non-functional
- **NFR-1 Determinism**: golden tests pass byte-exact in the official container on **both linux/amd64 and linux/arm64** (Apple Silicon), in CI (free GitHub runners have both).
- **NFR-2 Privacy**: locally the message never leaves the machine; in any hosted demo only the hash is sent.
- **NFR-3 Performance**: print render ≤ 3 min on a 4-core laptop CPU with 16 GB RAM; preview ≤ 30 s.
- **NFR-4 Cost**: project running cost ≈ $0/month (domain optional); see cost model.
- **NFR-5 Install**: Docker only — `docker compose up` then open http://localhost:PORT, on Linux/macOS/Windows (WSL2). Weights download to a cached volume on first run.
- **NFR-6 Licensing**: OSS license for code; model/font licenses allow use and output by any user.
- **NFR-7 Accessibility**: page meets WCAG 2.1 AA.
