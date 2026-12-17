# Spike S-1 benchmark image. Throwaway. CPU only.
# Base pinned by multi-arch index digest (AWS public ECR mirror of the Docker official image;
# Docker Hub auth was unreachable from this network on 2026-12-16).
FROM public.ecr.aws/docker/library/python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_DEFAULT_TIMEOUT=120 \
    PIP_RETRIES=10 \
    HF_HOME=/cache/hf \
    HF_HUB_DISABLE_TELEMETRY=1 \
    HF_HUB_OFFLINE=0 \
    DO_NOT_TRACK=1 \
    # fixed thread count baked into the image (overridable per run for the probe)
    OMP_NUM_THREADS=4 \
    MKL_NUM_THREADS=4 \
    MKL_CBWR=COMPATIBLE \
    TOKENIZERS_PARALLELISM=false

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt && pip freeze > /app/requirements.lock.txt
COPY *.py /app/
ENTRYPOINT ["python"]
