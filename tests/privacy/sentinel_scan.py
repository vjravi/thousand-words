"""Sentinel-scan helper for privacy-leak tests. Owner: tester (T-10). Refs: G1, NFR-2, FR-2.

Idea: tests type a unique *sentinel* message, drive the product, then scan everything the product could
have leaked into (log text, captured network payloads, files on disk, container output, PNG/PDF metadata)
for the sentinel in any common encoding. A finding means the raw message left the hashing step.

stdlib only. Typical use:

    from sentinel_scan import make_sentinel, scan_text, scan_dir, assert_clean
    s = make_sentinel()
    ... run the product with s.message ...
    assert_clean(scan_text(captured_logs, s) + scan_dir(output_dir, s))

Encodings searched (for the full message AND for its ASCII marker, so truncated leaks are caught too):
UTF-8 (NFC and NFD), UTF-16LE/BE, URL-encoded (quote / quote_plus, upper and lower hex), JSON-escaped
(ensure_ascii on/off, lower/upper \\u hex), base64 (standard and URL-safe, all 3 byte alignments, so a
sentinel in the middle of a larger base64 blob is found), hex (lower/upper), Python str/bytes repr,
HTML-escaped and PDF UTF-16BE hex strings.
Layers searched: raw bytes; file and directory names; gzip members; PNG tEXt/zTXt/iTXt (decompressed);
PDF Flate streams (decompressed) and PDF hex strings.

Do NOT add the message_hash as a needle by default: the hash is allowed to leave the browser. To check
"no message_hash in logs" (api-contract section 0) pass it via ``extra_needles``.
"""
from __future__ import annotations

import base64
import binascii
import contextlib
import dataclasses
import gzip
import html
import json
import logging
import os
import re
import secrets
import struct
import unicodedata
import urllib.parse
import zlib
from typing import Iterable, Iterator

__all__ = [
    "Sentinel", "Finding", "make_sentinel", "encodings", "scan_bytes", "scan_text", "scan_file",
    "scan_dir", "scan_png", "scan_pdf", "png_chunks", "png_text_chunks", "pdf_streams", "assert_clean",
    "capture_logging",
]


@dataclasses.dataclass(frozen=True)
class Sentinel:
    """``message`` is what the test types; ``marker`` is its unique ASCII prefix (catches truncation)."""
    message: str
    marker: str
    extra_needles: tuple[str, ...] = ()


@dataclasses.dataclass(frozen=True)
class Finding:
    where: str      # file path, "<text>", "<bytes>"
    layer: str      # "raw", "filename", "gzip", "png:zTXt:<key>", "pdf:stream#3", "pdf:hexstring", ...
    needle: str     # "message", "marker" or "extra[i]"
    encoding: str   # e.g. "utf8", "base64_std@1", "json_ascii"
    offset: int

    def __str__(self) -> str:
        return f"{self.where} [{self.layer}] {self.needle} as {self.encoding} at {self.offset}"


def make_sentinel(tag: str = "") -> Sentinel:
    """A unique message that exercises escaping: non-ASCII, astral emoji, quotes, angle brackets, newline.

    It is already NFC and has no trim-set chars at the ends, so message == canonical form.
    """
    marker = f"tw-sentinel-{tag + '-' if tag else ''}{secrets.token_hex(6)}"
    message = marker + ' Grüße "千言" <&> \U0001F600\nend'
    return Sentinel(message=message, marker=marker)


# --------------------------------------------------------------------------------------------------
# Encodings
# --------------------------------------------------------------------------------------------------

def _b64_aligned(data: bytes, alt: bytes | None) -> dict[str, bytes]:
    """Base64 of ``data`` at byte offsets 0, 1, 2 inside a larger buffer, minus the edge chars that
    depend on the neighbouring bytes."""
    out: dict[str, bytes] = {}
    for k in range(3):
        enc = base64.b64encode(b"\x00" * k + data, altchars=alt)
        start = -(-8 * k // 6)               # ceil(8k / 6): first char made only of data bits
        end = (8 * (k + len(data))) // 6     # last char made only of data bits (exclusive)
        frag = enc[start:end]
        if len(frag) >= 8:
            out[f"base64_{'url' if alt else 'std'}@{k}"] = frag
    return out


def encodings(text: str) -> dict[str, bytes]:
    """All byte patterns under which ``text`` might appear. Duplicates are removed (first name wins)."""
    u8 = text.encode("utf-8")
    cand: list[tuple[str, bytes]] = [
        ("utf8", u8),
        ("utf8_nfd", unicodedata.normalize("NFD", text).encode("utf-8")),
        ("utf16le", text.encode("utf-16-le")),
        ("utf16be", text.encode("utf-16-be")),
        ("url_quote", urllib.parse.quote(text, safe="").encode("ascii")),
        ("url_quote_plus", urllib.parse.quote_plus(text, safe="").encode("ascii")),
        ("url_quote_lowerhex", re.sub(r"%[0-9A-F]{2}", lambda m: m.group(0).lower(),
                                      urllib.parse.quote(text, safe="")).encode("ascii")),
        ("json_ascii", json.dumps(text, ensure_ascii=True)[1:-1].encode("ascii")),
        ("json_ascii_upperhex", re.sub(r"\\u([0-9a-f]{4})", lambda m: "\\u" + m.group(1).upper(),
                                       json.dumps(text, ensure_ascii=True)[1:-1]).encode("ascii")),
        ("json_utf8", json.dumps(text, ensure_ascii=False)[1:-1].encode("utf-8")),
        ("hex_lower", u8.hex().encode("ascii")),
        ("hex_upper", u8.hex().upper().encode("ascii")),
        ("py_str_repr", repr(text)[1:-1].encode("utf-8")),
        ("py_bytes_repr", repr(u8)[2:-1].encode("ascii")),
        ("html_escape", html.escape(text, quote=True).encode("utf-8")),
        ("pdf_utf16be_hex_upper", b"FEFF" + text.encode("utf-16-be").hex().upper().encode("ascii")),
        ("pdf_utf16be_hex_lower", b"feff" + text.encode("utf-16-be").hex().encode("ascii")),
    ]
    cand += list(_b64_aligned(u8, None).items()) + list(_b64_aligned(u8, b"-_").items())
    out: dict[str, bytes] = {}
    seen: set[bytes] = set()
    for name, pat in cand:
        if pat and pat not in seen:
            seen.add(pat)
            out[name] = pat
    return out


def _needles(s: Sentinel) -> list[tuple[str, dict[str, bytes]]]:
    items = [("message", encodings(s.message)), ("marker", encodings(s.marker))]
    items += [(f"extra[{i}]", encodings(x)) for i, x in enumerate(s.extra_needles)]
    return items


# --------------------------------------------------------------------------------------------------
# Scanning
# --------------------------------------------------------------------------------------------------

def scan_bytes(data: bytes, s: Sentinel, where: str = "<bytes>", layer: str = "raw") -> list[Finding]:
    found: list[Finding] = []
    for needle, encs in _needles(s):
        for enc, pat in encs.items():
            i = data.find(pat)
            if i >= 0:
                found.append(Finding(where, layer, needle, enc, i))
    # The marker is a substring of the message: report only the most specific hit per (layer, encoding).
    msg_encs = {f.encoding for f in found if f.needle == "message"}
    return [f for f in found if not (f.needle == "marker" and f.encoding in msg_encs)]


def scan_text(text: str, s: Sentinel, where: str = "<text>") -> list[Finding]:
    """Scan captured log text, stdout/stderr, HAR bodies, request dumps..."""
    return scan_bytes(text.encode("utf-8", "surrogatepass"), s, where)


# ---- PNG -----------------------------------------------------------------------------------------
PNG_SIG = b"\x89PNG\r\n\x1a\n"


def png_chunks(data: bytes) -> Iterator[tuple[bytes, bytes]]:
    """Yield (chunk_type, payload). Reusable by print-file checks (pHYs, tIME, tEXt...)."""
    if not data.startswith(PNG_SIG):
        raise ValueError("not a PNG")
    pos = len(PNG_SIG)
    while pos + 8 <= len(data):
        (length,) = struct.unpack(">I", data[pos:pos + 4])
        ctype = data[pos + 4:pos + 8]
        yield ctype, data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if ctype == b"IEND":
            break


def png_text_chunks(data: bytes) -> list[tuple[str, str, bytes]]:
    """[(chunk_type, keyword, text_bytes)] for tEXt/zTXt/iTXt, decompressed; plus eXIf as raw."""
    out = []
    for ctype, p in png_chunks(data):
        t = ctype.decode("latin-1")
        try:
            if ctype == b"tEXt":
                k, _, v = p.partition(b"\x00")
                out.append((t, k.decode("latin-1"), v))
            elif ctype == b"zTXt":
                k, _, rest = p.partition(b"\x00")
                out.append((t, k.decode("latin-1"), zlib.decompress(rest[1:])))
            elif ctype == b"iTXt":
                k, _, rest = p.partition(b"\x00")
                comp_flag, rest = rest[0], rest[2:]
                _lang, _, rest = rest.partition(b"\x00")
                _tkey, _, txt = rest.partition(b"\x00")
                out.append((t, k.decode("latin-1"), zlib.decompress(txt) if comp_flag else txt))
            elif ctype == b"eXIf":
                out.append((t, "", p))
        except (zlib.error, IndexError) as e:
            out.append((t, f"<undecodable: {e}>", p))
    return out


def scan_png(data: bytes, s: Sentinel, where: str = "<png>") -> list[Finding]:
    found = scan_bytes(data, s, where, "raw")
    for t, k, v in png_text_chunks(data):
        found += scan_bytes(v, s, where, f"png:{t}:{k}")
        found += scan_bytes(k.encode("latin-1", "replace"), s, where, f"png:{t}:keyword")
    return found


# ---- PDF -----------------------------------------------------------------------------------------
_PDF_STREAM = re.compile(rb"stream\r?\n(.*?)\r?\n?endstream", re.S)
_PDF_HEXSTR = re.compile(rb"<([0-9A-Fa-f\s]{4,})>")


def pdf_streams(data: bytes) -> list[bytes]:
    """Decompressed Flate streams (others returned raw). Minimal: no object-stream/xref parsing."""
    out = []
    for m in _PDF_STREAM.finditer(data):
        raw = m.group(1)
        try:
            out.append(zlib.decompress(raw))
        except zlib.error:
            out.append(raw)
    return out


def scan_pdf(data: bytes, s: Sentinel, where: str = "<pdf>") -> list[Finding]:
    found = scan_bytes(data, s, where, "raw")
    for i, st in enumerate(pdf_streams(data)):
        found += scan_bytes(st, s, where, f"pdf:stream#{i}")
        for m in _PDF_HEXSTR.finditer(st):  # hex strings inside decompressed object streams
            with contextlib.suppress(ValueError, binascii.Error):
                found += scan_bytes(bytes.fromhex(re.sub(rb"\s", b"", m.group(1)).decode()), s, where,
                                    f"pdf:stream#{i}:hexstring")
    for m in _PDF_HEXSTR.finditer(data):
        with contextlib.suppress(ValueError, binascii.Error):
            found += scan_bytes(bytes.fromhex(re.sub(rb"\s", b"", m.group(1)).decode()), s, where,
                                "pdf:hexstring")
    return found


# ---- files and directories ---------------------------------------------------------------------------
def scan_file(path: str, s: Sentinel) -> list[Finding]:
    with open(path, "rb") as f:
        data = f.read()
    if data.startswith(PNG_SIG):
        found = scan_png(data, s, path)
    elif data.startswith(b"%PDF-"):
        found = scan_pdf(data, s, path)
    else:
        found = scan_bytes(data, s, path)
    if data.startswith(b"\x1f\x8b"):
        with contextlib.suppress(OSError, EOFError, zlib.error):
            found += scan_bytes(gzip.decompress(data), s, path, "gzip")
    return found


def scan_dir(root: str, s: Sentinel, follow_symlinks: bool = False) -> list[Finding]:
    """Recursively scan every file's contents plus every file and directory name under ``root``."""
    found: list[Finding] = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=follow_symlinks):
        for name in dirnames + filenames:
            found += scan_bytes(name.encode("utf-8", "surrogateescape"), s, os.path.join(dirpath, name),
                                "filename")
        for fn in filenames:
            p = os.path.join(dirpath, fn)
            if os.path.islink(p) and not follow_symlinks:
                continue
            with contextlib.suppress(FileNotFoundError, PermissionError, IsADirectoryError):
                found += scan_file(p, s)
    return found


def assert_clean(findings: Iterable[Finding], context: str = "") -> None:
    findings = list(findings)
    if findings:
        lines = "\n  ".join(str(f) for f in findings[:50])
        more = f"\n  ... and {len(findings) - 50} more" if len(findings) > 50 else ""
        raise AssertionError(f"G1 privacy leak{(' in ' + context) if context else ''}: sentinel found "
                             f"{len(findings)} time(s):\n  {lines}{more}")


# ---- log capture -------------------------------------------------------------------------------------
class _ListHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.NOTSET)
        self.lines: list[str] = []
        self.setFormatter(logging.Formatter("%(levelname)s %(name)s %(message)s"))

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(self.format(record))  # includes exc_info / stack traces
        self.lines.append(repr(record.args))    # args even if a filter would drop them later


@contextlib.contextmanager
def capture_logging(level: int = logging.DEBUG) -> Iterator[list[str]]:
    """Capture ALL log records (every logger, DEBUG and up) in-process; yields the list of lines."""
    h = _ListHandler()
    root = logging.getLogger()
    old = root.level
    root.addHandler(h)
    root.setLevel(level)
    try:
        yield h.lines
    finally:
        root.removeHandler(h)
        root.setLevel(old)
