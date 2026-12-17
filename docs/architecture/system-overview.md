# System overview (architect owns · stack per ADR-0006, Proposed)

v1 is local-first and open source (ADR-0007). No cloud infrastructure. Product name: "Thousand Words"
(working, OQ-15). `tw*` names are placeholders.

```
User's machine
┌──────────────────────────────────────────────────────────────────────────────┐
│ Browser → http://localhost:7860  (single page, plain HTML/CSS/JS)            │
│   ├─ hp1 normalize + SHA-256 in browser (Web Crypto) — message never leaves  │
│   ├─ shows pre-rendered style templates (/templates/<ENGINE_VERSION>/…)      │
│   └─ POST /api/v0/jobs {kind, message_hash, style_id, engine_version}; polls │
│                                                                              │
│ Docker container  (compose publishes 127.0.0.1:7860 only; UID 1000)          │
│   ├─ tw_server: Starlette + Uvicorn — API v0, static page, FIFO job queue    │
│   └─ render worker subprocess (1 job at a time, fixed threads, fp32)         │
│        preview: diffuse(render_key) → base.png (cached by render_key)        │
│        print:   base → upscale 4× → sheets + hash strip → PNG + PDF          │
│ Volumes: tw-weights (SHA-256-verified weights) · ./output (user's files)     │
└──────────────────────────────────────────────────────────────────────────────┘

GitHub (free for public repos — verified 2026-12-16, see ADR-0006)
  ├─ Actions: ci (unit, vectors, privacy, e2e with stub engine), engine goldens in the
  │   built image on amd64, arm64 informational; release/pages/space-sync are manual + owner-approved
  ├─ GHCR: multi-arch image, tags engine-<ver> and app-<semver>, attested; never deleted
  ├─ Releases engine-<ver>: template images + reference PNGs (not in git)
  └─ (no GitHub Pages — owner decision 2026-12-16; README holds videos + gallery)

Hugging Face Docker Space (OPTIONAL — now requires HF PRO $9/mo; off unless owner approves, ADR-0006 D7)
  └─ FROM the GHCR image by digest + weights baked at Space build; TW_MODE=space:
     1 running + ≤5 waiting, per-IP limits (6 previews/h, 2 prints/h), files deleted after 1 h,
     sleeps after 48 h idle
```

## Components
- **engine** (`engine/`, ml-engineer): Python package `tw_engine`. It is a pure function of
  (message_hash, style_id, ENGINE_VERSION) → base / print files, and holds the reference hp1 implementation.
  Its immutable manifests live in `engine/versions/`.
- **server + CLI** (`backend/`, backend-engineer): `tw_server`, a thin HTTP wrapper plus job queue, worker
  supervision, weights download, rate-limit hooks and cleanup. The CLI `tw` provides `serve, render, preview,
  hash, verify, verify-engine, fetch-weights, templates, prune`. The CLI reads the message only from stdin.
- **frontend** (`frontend/`, frontend-engineer): one source, `build.py` → `dist/server` (in the image) and
  `dist/static` (Pages). Self-hosted OFL fonts; no framework, no CDN.
- **infra** (`infra/`, `.github/workflows/`, `compose.yaml`; backend-engineer): Dockerfile, compose, CI,
  Pages and Space templates.

## Contracts (architect owns)
- Hashing + seeds: [hashing-spec.md](hashing-spec.md) (HASH_SCHEME `hp1`)
- HTTP API: [api-contract.md](api-contract.md) (v0)
- Determinism + canonical environment: [determinism.md](determinism.md)
- Engine manifest: field list in ADR-0006 D5. Full schema to follow with ADR-0005.

## Key flows
1. **First run:** `docker compose up` → page loads at once → weights download into the volume and are
   SHA-256-checked (UI state S16) → worker loads → background one-golden self-check sets `canonical`.
2. **Preview:** POST `kind=preview` → queued → diffusing (step i/n) → `base.png`, cached under
   `./output/<engine>/<render_key16>/`.
3. **Print:** POST `kind=print` → reuses the cached base → upscaling → layout → encoding → PNG + PDF sheets +
   screen image.
4. **Cancel:** DELETE job → stops within one step or tile. Worker killed and respawned if stuck for 30 s.

## Canonical environment
The official image on **linux/amd64** with the manifest's thread count and flags. linux/arm64 is published but
non-canonical until T-02 answers OQ-8 (options in ADR-0006 D4). Golden tests gate engine changes in CI.

## Decided (pending owner acceptance of ADR-0006)
Stack, job model, API v0, Docker layout, repo layout, CI shape, Space design, deliverable format (PNG
canonical + PDF wrapper, sRGB: OQ-9), trim set (explicit 8: OQ-11), license recommendation (Apache-2.0: OQ-13).

## Still open
- ADR-0005 generator/upscaler (T-03). Weights must be fetchable from more than one source with fixed SHA-256
  (the original SD 2.x HF repos are gone).
- OQ-8 arm64 / Rosetta (T-02). Thread count and ISA flags (S-1/T-02).
- HF Space: pay $9/mo, drop it, or wait (owner).

## Parked (future "hosted mode")
AWS Lambda container renderer, S3 delivery, payments (see ADR-0001/0007).
