"""The only place the server process touches the engine's *metadata* interface.

Production module layout (tw_engine, owned by ml-engineer):
    tw_engine            ENGINE_VERSION, HASH_SCHEME, Cancelled, EngineError (.code)
    tw_engine.hashing    canonicalize, message_hash, render_key
    tw_engine.styles     list_styles() -> [{"id", "name", "desc"}]
    tw_engine.api        Engine(weights_dir, threads).load / render_base / render_print

A test double may provide every name flat in one module (see backend/tests/fakes.py).
Rendering itself happens only in the worker subprocess (worker.py), never in the server process.
"""

from __future__ import annotations

import importlib
import inspect
from dataclasses import dataclass
from types import ModuleType
from typing import Any

PREVIEW_OUTPUTS = ("base.png",)
PRINT_OUTPUTS = ("screen.png", "sheet-8x10.png", "sheet-10x12.png", "sheet-8x10.pdf", "sheet-10x12.pdf")
ALL_OUTPUTS = PREVIEW_OUTPUTS + PRINT_OUTPUTS
OUTPUTS_BY_KIND = {"preview": PREVIEW_OUTPUTS, "print": PRINT_OUTPUTS}


def _get(root: ModuleType, sub: str, name: str) -> Any:
    if hasattr(root, name):
        return getattr(root, name)
    mod = importlib.import_module(f"{root.__name__}.{sub}")
    return getattr(mod, name)


def import_engine_class(module_name: str) -> Any:
    root = importlib.import_module(module_name)
    return _get(root, "api", "Engine")


@dataclass(frozen=True)
class EngineBinding:
    module_name: str
    engine_version: str
    hash_scheme: str
    styles: tuple[dict, ...]
    _render_key: Any
    _message_hash: Any
    is_reference_engine: bool

    @classmethod
    def load(cls, module_name: str) -> EngineBinding:
        root = importlib.import_module(module_name)
        styles = tuple(
            {"id": str(s["id"]), "name": str(s.get("name", s["id"])), "desc": str(s.get("desc", ""))}
            for s in _get(root, "styles", "list_styles")()
        )
        return cls(
            module_name=module_name,
            engine_version=str(root.ENGINE_VERSION),
            hash_scheme=str(root.HASH_SCHEME),
            styles=styles,
            _render_key=_get(root, "hashing", "render_key"),
            _message_hash=_get(root, "hashing", "message_hash"),
            is_reference_engine=(module_name == "tw_engine"),
        )

    @property
    def style_ids(self) -> frozenset[str]:
        return frozenset(s["id"] for s in self.styles)

    def render_key_hex(self, message_hash: str, style_id: str) -> str:
        """render_key per hashing-spec §3, as 64 lowercase hex.

        Accepts either render_key(message_hash, style_id, engine_version) or
        render_key(message_hash, style_id) (engine supplies its own version), returning bytes or hex.
        """
        fn = self._render_key
        try:
            n_params = len(inspect.signature(fn).parameters)
        except (TypeError, ValueError):
            n_params = 3
        rk = fn(message_hash, style_id) if n_params == 2 else fn(message_hash, style_id, self.engine_version)
        if isinstance(rk, bytes | bytearray):
            rk = bytes(rk).hex()
        rk = str(rk).lower()
        if len(rk) != 64 or any(c not in "0123456789abcdef" for c in rk):
            raise ValueError("engine render_key did not return 32 bytes / 64 hex")
        return rk

    def message_hash(self, message: str) -> str:
        """hp1 message hash (reference implementation in the engine). Used by the CLI only."""
        h = self._message_hash(message)
        if isinstance(h, bytes | bytearray):
            h = bytes(h).hex()
        return str(h).lower()
