# infra/ (owner: backend-engineer)
GitHub Actions (CI goldens in Docker, image build), GHCR publish, no GitHub Pages and no hosted demo (owner decisions 2026-12-16).
Agents write config; only the owner publishes/deploys (G8).

## Contents
- `docker/Dockerfile` — app image (base pinned by digest, hashed locks, offline install, UID 1000, HEALTHCHECK).
- `docker/build-requirements.lock` — hashed build tools for offline package installs.
- `scripts/check_locks.py` — every lock pinned + hashed; no pixel-affecting packages in the backend lock.
- `scripts/smoke_image.sh [IMAGE]` — start an image, check health / Host allow-list / one job / no leaks in logs.
- CI lives in `.github/workflows/ci.yml` (amd64 + arm64). There are no publish, Pages or deploy workflows.
