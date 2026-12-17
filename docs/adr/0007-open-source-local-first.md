# ADR-0007: Open source, local-first, near-zero hosting cost

- Status: Accepted (owner, 2026-12-16)
- Supersedes: payment/credit parts of the brief, FR-5b, the AWS-hosted render path in system-overview (v1)

## Context
Owner wants Hashprint to be an open-source project supported by donations, cheap to run and easy to demo.
Server-side diffusion rendering is the only significant running cost, and payments add the most build work.

## Decision
1. **Open source** (license chosen in OQ-13). Public GitHub repo.
2. **Local-first engine, distributed as Docker**: the canonical way to make an image is to run the official
   container image (GHCR) on your own machine via `docker compose up`. A local web UI (the single page) talks to a local server on `localhost`.
3. ~~**Public demo = static site** on GitHub Pages~~ — **dropped (owner, 2026-12-16): no GitHub Pages.** Demo = videos
   + gallery in the README. Original plan: demo videos, pre-rendered gallery of all styles,
   in-browser hash calculator, and a "verify" page. No server-side rendering.
4. **No hosted live demo in v1** (owner, 2026-12-16): Hugging Face Docker/Gradio Spaces on CPU now require a
   paid PRO plan ($9/mo, checked 2026-12-16 at https://huggingface.co/docs/hub/spaces-overview), which breaks
   the $0 target. Demo = videos + README gallery (no GitHub Pages). The Space design (ADR-0006 D7) is parked.
5. **Support** via donation links only (GitHub Sponsors / Buy Me a Coffee / Open Collective). No payment
   processing, credits, or accounts in the codebase.
6. **No AWS in v1.** Lambda/S3 design is parked as a possible future "hosted" mode.

## Consequences
- Running cost ≈ $0/month (domain optional). See cost-model.md.
- Determinism must hold across *users' machines*: the canonical environment is the published container
  image on a stated CPU architecture. A `verify-engine` command checks a machine against the golden images.
- Model weights are not committed; they download on first run from official sources, with SHA-256 check.
  Weight licenses must allow redistribution of outputs and use by third parties (use restrictions passed on).
- Users need ~8–16 GB RAM and wait ~1–3 min per print render on CPU.
- Privacy is stronger: locally, nothing leaves the machine.
