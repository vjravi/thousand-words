# engine/ (owner: ml-engineer)
Deterministic pipeline: (message_hash, style_id, ENGINE_VERSION) → diffusion → upscale → print layout → PNG/PDF.
- `versions/<ENGINE_VERSION>.json` — immutable engine manifests (weights SHA-256, deps, flags, goldens).
Empty until Phase 1 is approved. See docs/architecture/determinism.md.
