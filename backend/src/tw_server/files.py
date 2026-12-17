"""Output-file helpers: content-addressed cache layout, SHA-256 (memoized), PNG/PDF metadata.

Cache layout (ADR-0006 D4): <output>/<ENGINE_VERSION>/<render_key[0:16]>/<name>
Temporary render dirs:     <output>/<ENGINE_VERSION>/.tmp-<job_id>/   (deleted on cancel/failure)
"""

from __future__ import annotations

import hashlib
import struct
import threading
import zlib
from pathlib import Path

_DOWNLOAD_SUFFIX = {
    "base.png": "base.png",
    "screen.png": "screen.png",
    "sheet-8x10.png": "8x10.png",
    "sheet-10x12.png": "10x12.png",
    "sheet-8x10.pdf": "8x10.pdf",
    "sheet-10x12.pdf": "10x12.pdf",
}

_sha_lock = threading.Lock()
_sha_memo: dict[tuple[str, int, int], str] = {}


def cache_dir(output_dir: Path, engine_version: str, render_key_hex: str) -> Path:
    return output_dir / engine_version / render_key_hex[:16]


def tmp_dir(output_dir: Path, engine_version: str, job_id: str) -> Path:
    return output_dir / engine_version / f".tmp-{job_id}"


def download_name(hash8: str, style_id: str, engine_version: str, name: str) -> str:
    return f"tw_{hash8}_{style_id}_{engine_version}_{_DOWNLOAD_SUFFIX[name]}"


def sha256_file(path: Path) -> str:
    st = path.stat()
    key = (str(path), st.st_size, st.st_mtime_ns)
    with _sha_lock:
        hit = _sha_memo.get(key)
    if hit:
        return hit
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    digest = h.hexdigest()
    with _sha_lock:
        _sha_memo[key] = digest
    return digest


def png_info(path: Path) -> tuple[int | None, int | None, int | None]:
    """(width, height, dpi) from IHDR / pHYs. dpi is None if pHYs is absent or not in metres."""
    try:
        with path.open("rb") as f:
            if f.read(8) != b"\x89PNG\r\n\x1a\n":
                return None, None, None
            width = height = dpi = None
            while True:
                head = f.read(8)
                if len(head) < 8:
                    break
                length, ctype = struct.unpack(">I4s", head)
                if ctype == b"IHDR":
                    width, height = struct.unpack(">II", f.read(8))
                    f.seek(length - 8 + 4, 1)
                elif ctype == b"pHYs":
                    ppx, _ppy, unit = struct.unpack(">IIB", f.read(9))
                    if unit == 1:
                        dpi = round(ppx * 0.0254)
                    f.seek(4, 1)
                elif ctype in (b"IDAT", b"IEND"):
                    break
                else:
                    f.seek(length + 4, 1)
            return width, height, dpi
    except OSError:
        return None, None, None


def png_text_chunks(path: Path) -> dict[str, str]:
    """tEXt key/value pairs (latin-1). Used by `tw verify` to read tw:message_hash etc."""
    out: dict[str, str] = {}
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG file")
    pos = 8
    while pos + 8 <= len(data):
        length, ctype = struct.unpack(">I4s", data[pos : pos + 8])
        body = data[pos + 8 : pos + 8 + length]
        if ctype == b"tEXt" and b"\x00" in body:
            k, v = body.split(b"\x00", 1)
            out[k.decode("latin-1")] = v.decode("latin-1")
        elif ctype == b"zTXt" and b"\x00" in body:
            k, rest = body.split(b"\x00", 1)
            out[k.decode("latin-1")] = zlib.decompress(rest[1:]).decode("latin-1")
        if ctype == b"IEND":
            break
        pos += 12 + length
    return out


def file_entry(job_id: str, path: Path, name: str, hash8: str, style_id: str, engine_version: str) -> dict:
    fmt = "pdf" if name.endswith(".pdf") else "png"
    width = height = dpi = None
    if fmt == "png":
        width, height, dpi = png_info(path)
    else:
        png_twin = path.with_suffix(".png")
        if png_twin.is_file():
            width, height, dpi = png_info(png_twin)
    return {
        "name": name,
        "format": fmt,
        "width": width,
        "height": height,
        "dpi": dpi,
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
        "url": f"/api/v0/jobs/{job_id}/files/{name}",
        "download_name": download_name(hash8, style_id, engine_version, name),
    }
