"""Runtime configuration from environment variables (TW_*). Import-light: no engine import here."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

# Variables the worker overwrites in-process before torch / tw_engine is imported (ADR-0006 D4).
THREAD_ENV_VARS = ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS")

DEFAULT_ALLOWED_HOSTS = ("localhost", "127.0.0.1", "[::1]")

SPACE_MODE_UNAVAILABLE = (
    "TW_MODE=space is not available in v1 (owner amendment to ADR-0006: no Hugging Face Space). "
    "Use TW_MODE=local."
)


class ConfigError(Exception):
    """Invalid configuration. The message never contains user data."""


def _int_env(name: str, default: int, minimum: int = 0) -> int:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer") from exc
    if value < minimum:
        raise ConfigError(f"{name} must be >= {minimum}")
    return value


def _float_env(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be a number") from exc


def _default_frontend_dir() -> Path:
    # Repo checkout: backend/src/tw_server/config.py -> repo root is parents[3].
    here = Path(__file__).resolve()
    candidates = [
        Path("/home/user/app/frontend/dist/server"),  # inside the Docker image
        here.parents[3] / "frontend" / "dist" / "server",
    ]
    for c in candidates:
        if (c / "index.html").is_file():
            return c
    return candidates[-1]


def _default_licenses_dir() -> Path:
    return Path(os.environ.get("TW_APP_DIR", "/home/user/app")) / "licenses"


@dataclass(frozen=True)
class Settings:
    mode: str = "local"
    host: str = "127.0.0.1"
    port: int = 7860
    threads: int = 4
    output_dir: Path = Path("output")
    weights_dir: Path = Path.home() / ".cache" / "tw" / "weights"
    frontend_dir: Path = field(default_factory=_default_frontend_dir)
    licenses_dir: Path = field(default_factory=_default_licenses_dir)
    templates_dir: Path | None = None
    # Python module exposing the engine interface. "tw_engine" in production; tests use "fakes".
    engine_module: str = "tw_engine"
    allowed_hosts: tuple[str, ...] = DEFAULT_ALLOWED_HOSTS
    cancel_kill_s: float = 30.0
    source_url: str | None = None
    log_level: str = "INFO"

    @classmethod
    def from_env(cls, **overrides) -> Settings:
        mode = os.environ.get("TW_MODE", "local").strip().lower() or "local"
        if mode == "space":
            # Seam for a future hosted mode (ADR-0006 D7, parked): rate limits, TTL, X-Forwarded-For.
            raise ConfigError(SPACE_MODE_UNAVAILABLE)
        if mode != "local":
            raise ConfigError("TW_MODE must be 'local'")
        extra_hosts = tuple(
            h.strip().lower() for h in os.environ.get("TW_EXTRA_ALLOWED_HOSTS", "").split(",") if h.strip()
        )
        templates = os.environ.get("TW_TEMPLATES_DIR")
        values = dict(
            mode=mode,
            host=os.environ.get("TW_HOST", "127.0.0.1"),
            port=_int_env("TW_PORT", 7860, 1),
            threads=_int_env("TW_THREADS", 4, 1),
            output_dir=Path(os.environ.get("TW_OUTPUT_DIR", "output")),
            weights_dir=Path(
                os.environ.get("TW_WEIGHTS_DIR", str(Path.home() / ".cache" / "tw" / "weights"))
            ),
            frontend_dir=Path(os.environ["TW_FRONTEND_DIR"])
            if os.environ.get("TW_FRONTEND_DIR")
            else _default_frontend_dir(),
            licenses_dir=Path(os.environ["TW_LICENSES_DIR"])
            if os.environ.get("TW_LICENSES_DIR")
            else _default_licenses_dir(),
            templates_dir=Path(templates) if templates else None,
            engine_module=os.environ.get("TW_ENGINE_MODULE", "tw_engine"),
            allowed_hosts=DEFAULT_ALLOWED_HOSTS + extra_hosts,
            cancel_kill_s=_float_env("TW_CANCEL_KILL_S", 30.0),
            source_url=os.environ.get("TW_SOURCE_URL") or None,
            log_level=os.environ.get("TW_LOG_LEVEL", "INFO").upper(),
        )
        values.update(overrides)
        return cls(**values)


def apply_thread_env(threads: int) -> None:
    """Overwrite the BLAS/OpenMP thread variables. Must run before torch or tw_engine is imported.

    The value comes from TW_THREADS (the engine manifest's thread count), never from the host CPU count.
    """
    for name in THREAD_ENV_VARS:
        os.environ[name] = str(threads)
