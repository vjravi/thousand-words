# Thousand Words
Write a message → its SHA-256 hash deterministically generates a print-ready (300 dpi) abstract image, with the hash printed on it.

- Product brief: docs/00-product-brief.md
- Guardrails: docs/guardrails.md
- Agents & workflow: docs/workflow/agent-workflow.md, .claude/agents/
- Status: docs/project/roadmap.md · Backlog: docs/project/backlog.md · Costs: docs/project/cost-model.md

## Reproducibility across platforms
The same message + style + engine version is meant to give a **byte-identical** image on every supported
platform: Linux and Windows (x86-64, via Docker) and macOS on Apple Silicon (arm64, via Docker).
This is checked by golden-image tests in CI on both architectures. Until v1 ships, treat this as a goal, not a
guarantee. Run `verify-engine` (coming with the engine) to check your own machine; if it fails, your images may
differ from the official ones — please open an issue with your platform details.
Running outside the official Docker image (e.g. a local Python install, GPU, or Apple MPS) is not supported
for reproducible output.
