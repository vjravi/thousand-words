"""HASH_SCHEME hp1 — reference implementation of docs/architecture/hashing-spec.md §1–3.

This is the only engine module that ever sees message text. It never logs, stores or returns it
(other than the canonical string to the caller); every other module receives ``message_hash`` only.

Unicode: NFC uses Python's ``unicodedata`` (Python 3.12 => Unicode 15.0.0). The version is
exposed as ``UNICODE_VERSION`` and recorded in the engine manifest; the browser implementation
must be checked against the shared test vectors.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata

from .version import HASH_SCHEME

__all__ = [
    "HASH_SCHEME",
    "MAX_CODE_POINTS",
    "TRIM_CHARS",
    "UNICODE_VERSION",
    "canonicalize",
    "message_hash",
    "render_key",
    "seed_diffusion",
    "seed_params",
    "is_message_hash",
]

UNICODE_VERSION: str = unicodedata.unidata_version

#: OQ-5: max length after canonicalization, in Unicode code points.
MAX_CODE_POINTS = 1000

#: hashing-spec §1.3 / ADR-0006 D8 (OQ-11): explicit trim set, NOT str.strip()'s set.
TRIM_CHARS = "\u0009\u000a\u000b\u000c\u000d  ﻿"

_HEX64 = re.compile(r"[0-9a-f]{64}")
_RENDER_DOMAIN = b"hashprint/hp1/render"  # frozen; does not change with the product name


def _trim(s: str) -> str:
    start, end = 0, len(s)
    while start < end and s[start] in TRIM_CHARS:
        start += 1
    while end > start and s[end - 1] in TRIM_CHARS:
        end -= 1
    return s[start:end]


def canonicalize(message: str) -> str:
    """Return the hp1 canonical form of ``message``.

    Raises ``ValueError`` with args[0] in {"empty", "too_long", "surrogate"}.
    A Python ``str`` produced by a correct decoder never holds surrogate code points (pairs are
    combined), so *any* code point in U+D800..U+DFFF is treated as an unpaired surrogate.
    """
    if not isinstance(message, str):
        raise TypeError("message must be str")
    if any("\ud800" <= ch <= "\udfff" for ch in message):
        raise ValueError("surrogate")
    s = message.replace("\r\n", "\n").replace("\r", "\n")  # §1.1
    s = unicodedata.normalize("NFC", s)  # §1.2
    s = _trim(s)  # §1.3
    if not s:
        raise ValueError("empty")
    if len(s) > MAX_CODE_POINTS:
        raise ValueError("too_long")
    return s


def message_hash(message: str) -> str:
    """SHA-256 of the canonical UTF-8 bytes, 64 lowercase hex chars (§2)."""
    return hashlib.sha256(canonicalize(message).encode("utf-8")).hexdigest()


def is_message_hash(value: object) -> bool:
    return isinstance(value, str) and _HEX64.fullmatch(value) is not None


def _check_component(name: str, value: str) -> bytes:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{name} must be a non-empty str")
    b = value.encode("utf-8")
    if b"\x00" in b:
        raise ValueError(f"{name} must not contain NUL")
    return b


def render_key(message_hash_hex: str, style_id: str, engine_version: str) -> bytes:
    """§3: SHA-256("hashprint/hp1/render" 00 hash(32) 00 style 00 engine) -> 32 bytes."""
    if not is_message_hash(message_hash_hex):
        raise ValueError("message_hash must be 64 lowercase hex chars")
    data = b"\x00".join(
        [
            _RENDER_DOMAIN,
            bytes.fromhex(message_hash_hex),
            _check_component("style_id", style_id),
            _check_component("engine_version", engine_version),
        ]
    )
    return hashlib.sha256(data).digest()


def _check_rk(rk: bytes) -> bytes:
    if not isinstance(rk, (bytes, bytearray)) or len(rk) != 32:
        raise ValueError("render_key must be 32 bytes")
    return bytes(rk)


def seed_diffusion(render_key: bytes) -> int:
    """§3: uint64 big-endian of SHA-256("seed/diffusion" 00 render_key)[0:8]."""
    d = hashlib.sha256(b"seed/diffusion\x00" + _check_rk(render_key)).digest()
    return int.from_bytes(d[:8], "big")


def seed_params(render_key: bytes) -> bytes:
    """§3: SHA-256("seed/params" 00 render_key) -> 32 bytes (palette/composition slot choices)."""
    return hashlib.sha256(b"seed/params\x00" + _check_rk(render_key)).digest()
