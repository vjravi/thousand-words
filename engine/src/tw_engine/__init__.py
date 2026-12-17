"""Thousand Words engine: (message_hash, style_id, ENGINE_VERSION) -> deterministic images.

The message text never enters the engine except inside :mod:`tw_engine.hashing` (reference hp1
implementation). Everything else works from ``message_hash`` only (guardrail G1).

PLACEHOLDER: until ADR-0005 picks the diffusion model, the base image comes from
``StubGenerator`` (procedural, integer-only). Manifests and PNG metadata say ``generator: stub``.
"""

from __future__ import annotations

from .errors import Cancelled, EngineError
from .version import ENGINE_VERSION, HASH_SCHEME

__all__ = ["ENGINE_VERSION", "HASH_SCHEME", "Cancelled", "EngineError", "Engine", "list_styles"]


def __getattr__(name: str):  # lazy: importing hashing alone must not pull numpy/Pillow
    if name == "Engine":
        from .api import Engine

        return Engine
    if name == "list_styles":
        from .styles import list_styles

        return list_styles
    raise AttributeError(name)
