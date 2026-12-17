# Backend hand-off (server, CLI, Docker, CI)

Owner: backend-engineer · Date: 2026-12-17 · Status: ready for review
(Written by the orchestrator from the backend-engineer's final report; its file-write tool lost its connection.)

## What was built
- `backend/` — package `tw_server` (Starlette + Uvicorn, ADR-0006): `api.py` (strict validation, 1 KiB cap,
  unknown fields rejected, 409 on engine mismatch), `jobs.py` (FIFO, one running job, dedupe by (kind, render_key),
  content-addressed cache, cancel), `worker.py` (long-lived spawn subprocess; SIGKILL → `out_of_memory`, other
  deaths → `worker_crashed`, then respawn; hard kill 30 s after a stuck cancel), `app.py` (Host allow-list → 421,
  CSP/security headers, no CORS, no access logs), `cli.py` (`tw`; message from stdin/prompt only, argv never echoed).
- Locks: `backend/requirements.lock`, `requirements-dev.lock` (hashed, `uv pip compile --generate-hashes --universal`).
- Docker: `infra/docker/Dockerfile` (same base digest as `engine/Dockerfile`, `--require-hashes`, `--no-index`,
  runs `frontend/build.py`, UID 1000, HEALTHCHECK); `compose.yaml` (127.0.0.1:7860 only, `tw-weights` volume,
  `./output` bind mount); `.dockerignore`.
- Scripts: `infra/scripts/check_locks.py`, `infra/scripts/smoke_image.sh`.
- CI: `.github/workflows/ci.yml` — lint + lock check, backend tests, engine tests in the engine image (amd64 + arm64),
  app image build + smoke (amd64 + arm64). Actions pinned by SHA, `contents: read`. No Pages/publish/deploy.

## Test evidence
- `pytest` in backend: 91 passed (agent, and re-run by orchestrator in a clean venv from the hashed locks).
- `docker compose up --build`: health ok, foreign Host → 421, print job with all files, sentinel message and hash
  absent from logs. Smoke script ok on arm64 and amd64; stub outputs byte-identical across arches.

## Open issues
1. Weights download not wired — waits on ADR-0005 / engine manifest; `bytes_done`/`bytes_total` are null.
2. First-run self-check not wired — `canonical` is always "unknown" until engine ships `verify-engine --quick`.
3. Print reuses the cached `base.png` by copying it; ml-engineer to confirm `render_print` reuses it.
4. Engine codes such as `assets_corrupt` / `render_failed` map to job error `internal`. Architect: should
   `assets_corrupt` map to `weights_corrupt`?
5. ~~Root `.gitignore` lacks `output/`~~ — fixed by orchestrator.
6. Linux: a Docker-created `./output` is root-owned; compose has a commented `user: "${UID}:${GID}"`. Document in install docs.
7. `TW_MODE=space` is refused (hook only).
8. No golden check inside the app image yet (CI placeholder until `tw verify-engine`).
9. `ONEDNN_MAX_CPU_ISA` unset — value comes from T-02.
10. `check_locks.py` must stay green when the engine lock gains torch etc.
