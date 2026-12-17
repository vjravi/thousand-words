# syntax=docker/dockerfile:1
# Thousand Words app image (ADR-0006 D4). Build context = repo root:
#   docker compose build            (or)   docker build -f infra/docker/Dockerfile .
#
# - Base image pinned by multi-arch index digest (linux/amd64 + linux/arm64). Same base as spike S-1.
#   The digest is part of the engine fingerprint: changing it needs the ENGINE_VERSION process (G2).
# - All Python deps installed with --require-hashes from lock files; packages installed with --no-index.
# - No model weights in the image: they go to the tw-weights volume, SHA-256-verified (G10).
# - Runs as non-root UID/GID 1000. Listens on 0.0.0.0:7860 inside the container only; compose publishes
#   127.0.0.1:7860 on the host.
ARG BASE_IMAGE=python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64

# ---------------------------------------------------------------- builder: venv from hashed locks
FROM ${BASE_IMAGE} AS builder
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_DEFAULT_TIMEOUT=180 \
    PIP_RETRIES=10 \
    PYTHONDONTWRITEBYTECODE=1
RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH

# Locks first so code changes don't reinstall dependencies. The [k] glob keeps the COPY valid while
# engine/requirements.lock does not exist yet; the RUN below then fails with a clear message.
COPY infra/docker/build-requirements.lock /locks/build/requirements.lock
COPY backend/requirements.lock /locks/backend/requirements.lock
COPY engine/requirements.loc[k] /locks/engine/
# Flaky networks truncate downloads; --require-hashes rejects them, so retry with backoff. The pip cache
# mount keeps already-verified wheels between attempts (it is not part of the image).
RUN --mount=type=cache,target=/root/.cache/pip,sharing=locked \
    if [ ! -f /locks/engine/requirements.lock ]; then \
        echo "ERROR: engine/requirements.lock is missing (owned by ml-engineer; ADR-0006 D4)." >&2; exit 1; \
    fi; \
    for i in 1 2 3 4 5 6; do \
      pip install --require-hashes --no-deps -r /locks/build/requirements.lock \
        -r /locks/engine/requirements.lock -r /locks/backend/requirements.lock && exit 0; \
      echo "pip attempt $i failed; retrying in $((i * 20))s" >&2; sleep $((i * 20)); \
    done; exit 1

COPY engine/ /src/engine/
COPY backend/ /src/backend/
RUN pip install --no-deps --no-index --no-build-isolation /src/engine /src/backend \
 && pip check \
 && tw --version

# ---------------------------------------------------------------- frontend: dist/server
# frontend/build.py (frontend-engineer) may import tw_engine for styles, so it runs on the builder venv.
# If build.py is absent, a prebuilt frontend/dist/server (if any) is used; otherwise the server shows a
# placeholder page.
FROM builder AS frontend
ARG FRONTEND_BUILD_ARGS=""
COPY frontend/ /src/frontend/
WORKDIR /src/frontend
RUN if [ -f build.py ]; then python build.py ${FRONTEND_BUILD_ARGS}; fi \
 && mkdir -p dist/server

# ---------------------------------------------------------------- licenses served at /licenses/
FROM ${BASE_IMAGE} AS licenses
RUN --mount=type=bind,source=.,target=/ctx \
    mkdir -p /out/licenses \
 && for f in LICENSE NOTICE THIRD_PARTY.md; do \
        if [ -f "/ctx/$f" ]; then cp "/ctx/$f" /out/licenses/; fi; \
    done \
 && if [ -d /ctx/MODEL_LICENSES ]; then cp -R /ctx/MODEL_LICENSES/. /out/licenses/; fi \
 && if [ -f /ctx/engine/assets/fonts/OFL.txt ]; then cp /ctx/engine/assets/fonts/OFL.txt /out/licenses/OFL-strip-font.txt; fi

# ---------------------------------------------------------------- runtime
FROM ${BASE_IMAGE} AS runtime
RUN groupadd --gid 1000 user \
 && useradd --uid 1000 --gid 1000 --home-dir /home/user --create-home --shell /usr/sbin/nologin user \
 && install -d -o 1000 -g 1000 /output /home/user/app /home/user/.cache /home/user/.cache/tw \
        /home/user/.cache/tw/weights

COPY --from=builder --chown=1000:1000 /opt/venv /opt/venv
COPY --from=frontend --chown=1000:1000 /src/frontend/dist/server /home/user/app/frontend/dist/server
COPY --from=licenses --chown=1000:1000 /out/licenses /home/user/app/licenses

# Thread count is an ENGINE_VERSION property (manifest `threads`), never the host CPU count. The worker
# also overwrites these in-process before importing the engine (HF/other hosts may inject their own).
# ONEDNN_MAX_CPU_ISA: value to come from T-02 (determinism.md); add here once decided.
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONHASHSEED=0 \
    TW_IN_CONTAINER=1 \
    TW_MODE=local \
    TW_THREADS=4 \
    OMP_NUM_THREADS=4 \
    MKL_NUM_THREADS=4 \
    OPENBLAS_NUM_THREADS=4 \
    NUMEXPR_NUM_THREADS=4 \
    MKL_CBWR=COMPATIBLE \
    TW_OUTPUT_DIR=/output \
    TW_WEIGHTS_DIR=/home/user/.cache/tw/weights \
    TW_FRONTEND_DIR=/home/user/app/frontend/dist/server \
    TW_LICENSES_DIR=/home/user/app/licenses \
    HOME=/home/user

USER 1000:1000
WORKDIR /home/user/app
EXPOSE 7860
# Host 127.0.0.1 is on the server's allow-list. Readiness (weights/worker) is reported by /api/v0/info.
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:7860/api/v0/health', timeout=4)"]
CMD ["tw", "serve", "--host", "0.0.0.0", "--port", "7860"]
