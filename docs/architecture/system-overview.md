# System overview (DRAFT — architect owns; stack decision pending ADR-0006)

v1 is local-first and open source (ADR-0007). No cloud infrastructure.

```
User's machine
┌───────────────────────────────────────────────────────────────┐
│ Browser → http://localhost:PORT  (single page)                │
│   ├─ normalize + SHA-256 in browser (Web Crypto)              │
│   └─ POST {message_hash, style_id} → local server             │
│ Docker container (`docker compose up`)                        │
│   └─ engine: diffusion 768² → upscale 4× → sheet + hash strip │
│        └─ writes PNG/PDF to ./output/                         │
│ Weights: downloaded once from official source, SHA-256 checked│
└───────────────────────────────────────────────────────────────┘

GitHub (free)
  ├─ repo + Actions CI (golden tests in official container, x86_64)
  ├─ GHCR: official container images (one tag per ENGINE_VERSION)
  └─ Pages: static demo site (videos, gallery, hash calculator, verify, donate)

Hugging Face Spaces (free CPU, Docker SDK)
  └─ same official image; our own page (hash in browser); job queue (1 at a time) + per-IP rate limit;
     outputs in ephemeral storage, auto-deleted (≤ 30 days, OQ-10); sleeps when idle
```

## Components
- **engine** — Python library + CLI; pure function of (message_hash, style_id, ENGINE_VERSION).
- **local server** — thin HTTP wrapper over engine; serves the single page; binds to localhost only.
- **frontend** — static single page; same build used locally and (minus rendering) on the demo site.
- **site** — static demo site build (can live in `frontend/` or `site/`, architect decides).

## Open architecture decisions (architect)
- ADR-0005 generator/upscaler (after spike S-1) — license must suit an OSS tool used by anyone
- ADR-0006 stack: language/framework, local server framework. Distribution is **Docker** (owner, 2026-12-16):
  one image per ENGINE_VERSION on GHCR, `docker-compose.yml` mounting `./output` and a weights cache volume.
  pip install is not a v1 goal.
- Canonical arch(es): x86_64 only, or x86_64 + arm64 each with own goldens (Apple Silicon users)
- Deliverable format: PNG-300dpi vs PDF vs both; sRGB
- HF Space specifics: queue length, rate limits, whether the demo renders full 300 dpi or preview + 8×8 only
  (2 vCPU may make full renders take many minutes — S-1 measures), cold start with weight download
  (bake weights into the Space image vs download on boot; check weight licenses allow redistribution)

## Parked (future "hosted mode")
AWS Lambda container renderer, S3 delivery, payments. Earlier design: Lambda render worker + S3 + Stripe (see ADR-0001/0007).
