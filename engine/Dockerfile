# Engine test image (ml-engineer). Build context: engine/.  CPU only, no weights, no network at run time.
# The product image is infra/docker/Dockerfile (backend-engineer); it must use the SAME base digest and
# engine lock, because both are part of the canonical environment (ADR-0006 D4).
#
#   python3 engine/scripts/fetch_wheels.py /tmp/wheelhouse engine/requirements.lock engine/requirements-test.lock
#   docker build --platform linux/arm64 --build-context wheels=/tmp/wheelhouse -t tw-engine-test:arm64 engine
#   docker build --platform linux/amd64 --build-context wheels=/tmp/wheelhouse -t tw-engine-test:amd64 engine
# (--build-context is optional: without it pip downloads from PyPI, with retries + backoff.)
#   docker run --rm --platform linux/<arch> -v "$PWD/tests/golden:/opt/tests/golden:ro" tw-engine-test:<arch>
#
# Optional local wheelhouse (verified by fetch_wheels.py); empty by default.
FROM scratch AS wheels

# python:3.12-slim-bookworm, multi-arch index digest (amd64 + arm64), resolved 2026-12-16.
FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONHASHSEED=0 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_DEFAULT_TIMEOUT=180 \
    PIP_RETRIES=10 \
    TW_THREADS=4 \
    OMP_NUM_THREADS=4 \
    MKL_NUM_THREADS=4 \
    OPENBLAS_NUM_THREADS=4 \
    NUMEXPR_NUM_THREADS=4 \
    TW_CANONICAL_ENV=1

WORKDIR /opt/engine
COPY requirements.lock requirements-test.lock ./
# Flaky networks truncate downloads; --require-hashes rejects them, so retry with backoff. The pip
# cache mount keeps already-verified wheels between attempts and builds.
RUN --mount=type=cache,target=/root/.cache/pip,sharing=locked \
    --mount=type=bind,from=wheels,target=/wheels \
    pip install --require-hashes --no-deps --no-index --find-links /wheels \
      -r requirements.lock -r requirements-test.lock 2>/dev/null && exit 0; \
    for i in 1 2 3 4 5 6; do \
      PIP_NO_CACHE_DIR=0 pip install --require-hashes --no-deps --find-links /wheels \
        -r requirements.lock -r requirements-test.lock && exit 0; \
      echo "pip attempt $i failed; retrying in $((i * 20))s" >&2; sleep $((i * 20)); \
    done; exit 1

# Non-editable wheel install: proves the vendored font ships inside the package (tw_engine._assets).
COPY pyproject.toml ./
COPY src ./src
COPY assets ./assets
RUN pip install --no-deps --no-build-isolation --no-index . \
 && rm -rf build src assets  # tests must use the installed wheel only

COPY versions ./versions
COPY tests ./tests
RUN useradd --uid 1000 --create-home user && mkdir -p /opt/tests/golden
USER user
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"]
