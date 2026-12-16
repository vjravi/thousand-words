# Hashprint — personalized, hash-derived abstract images

A user writes a message → we normalize and SHA-256 hash it → the hash deterministically drives a
CPU diffusion pipeline → a print-ready (300 dpi) abstract image with the hash printed in a margin strip.
Same message + same style + same engine version ⇒ **byte-identical** image, forever.
Open source, local-first, donation-supported (ADR-0007): users render on their own machines
via **Docker** (`docker compose up` → open localhost); running cost ≈ $0.

Start here: [docs/00-product-brief.md](docs/00-product-brief.md) · Guardrails: [docs/guardrails.md](docs/guardrails.md) ·
Agent workflow: [docs/workflow/agent-workflow.md](docs/workflow/agent-workflow.md)

## Current phase: DESIGN (no production code yet)
Until `docs/project/roadmap.md` marks Phase 1 "Design" as **approved by the owner**, agents produce
documents, ADRs, specs and spikes only. Throwaway spike code goes in `spikes/` and is never imported elsewhere.

## Non-negotiable rules (summary — full list in docs/guardrails.md)
1. **Message privacy**: the raw message is never logged, persisted, put in a prompt, sent to a third party
   (analytics, error trackers, demo-host logs), or included in URLs. Only the hash leaves the
   hashing function.
2. **Determinism is the product**: any change that can alter output pixels (model weights, scheduler,
   dependency versions, prompt templates, upscaler, normalization, seed derivation, image encoding) requires
   bumping `ENGINE_VERSION`, a new ADR, and regenerated golden images. Old engine versions stay reproducible.
3. **The canonicalization + hashing spec is frozen** once approved (docs/architecture/hashing-spec.md).
4. **Abstract only**: no people, faces, text, logos, or recognizable subjects in outputs.
5. **No payments in code**: donation links only; nothing gated. No recurring costs without owner approval.
6. **Model licenses** must permit commercial use; record license + weights SHA-256 in an ADR.
7. **No secrets or model weights in the repo**. No cloud resources, package/image publishing, or purchases without owner approval.
8. Stay inside your agent's ownership area (see docs/workflow/agent-workflow.md). Cross-area changes go
   through a task in docs/project/backlog.md.

## Layout
- `docs/` — product brief, requirements, design, architecture, ADRs, project mgmt, reviews
- `engine/` — deterministic hash → image pipeline (diffusion + upscale + print layout)
- `backend/` — local server + CLI wrapping the engine; packaging (container, pip)
- `frontend/` — single-page web app
- `infra/` — CI workflows, container build, static-site deploy, optional demo host config
- `tests/` — golden-image, unit, integration, e2e
- `spikes/` — throwaway experiments (model benchmarks, determinism checks)
