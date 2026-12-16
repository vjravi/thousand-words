# ADR-0001: Use a diffusion model running on CPU

- Status: Accepted (owner, 2026-12-16)
- Deciders: owner

## Context
Images must be identically reproducible from (message hash, style). Options were procedural generative art
(trivially deterministic, vector), CPU diffusion, or a hybrid. Owner chose diffusion for richer imagery.

## Decision
Generate with a small diffusion model on CPU, inside a pinned container, with a deterministic upscaler.
Exact model chosen in ADR-0005 after spike S-1.

## Consequences
- Reproducibility is guaranteed only within a canonical environment per ENGINE_VERSION (see determinism.md).
- Free-tier EC2 is not viable (1 GB RAM). Local Docker is the primary target (ADR-0007); Lambda parked.
- Generation takes tens of seconds to minutes; UI must be async.
- 300 dpi output requires an upscaling stage.
- Model license must allow commercial use.

## Alternatives considered
Procedural art (recommended by Claude for determinism/cost; kept as a fallback if S-1 shows byte-exactness
on Lambda is unachievable). GPU diffusion (cost, non-determinism across GPUs). Hosted image APIs (not reproducible, message/hash to third party).
