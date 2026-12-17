"""Deterministic PNG and PDF encoders (ADR-0006 D8, OQ-9). Part of ENGINE_VERSION.

PNG: 8-bit RGB, no alpha, no interlace; sRGB chunk (perceptual) + spec fallback gAMA/cHRM, no ICC;
optional pHYs; fixed tEXt keys; never tIME. Filtering: per-row adaptive choice by minimum sum of
absolute signed residuals (integer, ties -> lowest filter type). Compression: stdlib ``zlib`` with
fixed level/wbits/memLevel/strategy. The zlib *build* is part of the canonical environment
(Debian's zlib1g in the pinned base image, same version on amd64 and arm64); ``ZLIB_RUNTIME_VERSION``
is recorded in the manifest.

PDF: hand-written PDF 1.4, one page of the exact physical size, the PNG's compressed IDAT stream
embedded as-is (FlateDecode + PNG predictor 15) so the PDF carries exactly the same pixels. Fixed
/CreationDate, /ModDate, /Producer; /ID derived from the content; fixed object order.
"""

from __future__ import annotations

import hashlib
import struct
import zlib
from dataclasses import dataclass

import numpy as np

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
ZLIB_LEVEL = 6  # level 9 measured ~10x slower for ~7% smaller sheets (2026-12-17)
ZLIB_WBITS = 15
ZLIB_MEMLEVEL = 9
ZLIB_STRATEGY = zlib.Z_DEFAULT_STRATEGY
IDAT_CHUNK = 1 << 20
PDF_DATE = "D:20000101000000Z"  # fixed by design; never the wall clock
FILTER_ROWS = 256  # rows per filtering batch (memory bound only; does not change bytes)


def encoder_settings() -> dict:
    return {
        "png": {
            "bit_depth": 8, "color_type": "RGB", "interlace": False,
            "filter": "adaptive-min-abs-sum-per-row", "zlib_level": ZLIB_LEVEL,
            "zlib_wbits": ZLIB_WBITS, "zlib_memlevel": ZLIB_MEMLEVEL, "zlib_strategy": "default",
            "idat_chunk_bytes": IDAT_CHUNK, "chunks": ["IHDR", "sRGB", "gAMA", "cHRM", "pHYs?", "tEXt*", "IDAT+", "IEND"],
            "srgb_intent": 0, "gama": 45455, "time_chunk": False, "icc": False,
        },
        "pdf": {"version": "1.4", "date": PDF_DATE, "image": "png-idat-reuse FlateDecode Predictor15",
                "colorspace": "DeviceRGB", "id": "sha256(stream+meta)[0:16]"},
        "zlib_runtime_version": zlib.ZLIB_RUNTIME_VERSION,
    }


def _chunk(kind: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(kind + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)


def _filter_rows(img: np.ndarray) -> bytes:
    """PNG filtered scanlines (filter byte + residuals) with per-row adaptive selection."""
    h, w, _ = img.shape
    stride = w * 3
    raw_all = img.reshape(h, stride).astype(np.int16)
    out = np.empty((h, stride + 1), dtype=np.uint8)
    for r0 in range(0, h, FILTER_ROWS):
        r1 = min(r0 + FILTER_ROWS, h)
        raw = raw_all[r0:r1]
        up = np.zeros_like(raw)
        if r0 > 0:
            up[0] = raw_all[r0 - 1]
        up[1:] = raw[:-1]
        left = np.zeros_like(raw)
        left[:, 3:] = raw[:, :-3]
        ul = np.zeros_like(raw)
        ul[:, 3:] = up[:, :-3]
        p = left + up - ul
        pa, pb, pc = np.abs(p - left), np.abs(p - up), np.abs(p - ul)
        paeth = np.where((pa <= pb) & (pa <= pc), left, np.where(pb <= pc, up, ul))
        cands = np.stack([raw, raw - left, raw - up, raw - ((left + up) >> 1), raw - paeth])
        cands = np.mod(cands, 256)  # residual bytes, int16 in [0, 255]
        score = np.minimum(cands, 256 - cands).astype(np.int64).sum(axis=2)  # integer: exact
        best = np.argmin(score, axis=0)  # first minimum => ties pick the lowest filter type
        rows = np.arange(r1 - r0)
        out[r0:r1, 0] = best.astype(np.uint8)
        out[r0:r1, 1:] = cands[best, rows].astype(np.uint8)
    return out.tobytes()


@dataclass(frozen=True)
class EncodedPNG:
    png: bytes
    zstream: bytes  # the zlib stream split across IDAT chunks (reused by the PDF)
    width: int
    height: int


def encode_png(img: np.ndarray, *, text: dict[str, str] | None = None, dpi: int | None = None) -> EncodedPNG:
    if img.dtype != np.uint8 or img.ndim != 3 or img.shape[2] != 3:
        raise ValueError("expected uint8 RGB (H, W, 3)")
    h, w, _ = img.shape
    comp = zlib.compressobj(ZLIB_LEVEL, zlib.DEFLATED, ZLIB_WBITS, ZLIB_MEMLEVEL, ZLIB_STRATEGY)
    z = comp.compress(_filter_rows(np.ascontiguousarray(img))) + comp.flush()
    parts = [PNG_SIGNATURE, _chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))]
    parts.append(_chunk(b"sRGB", b"\x00"))
    parts.append(_chunk(b"gAMA", struct.pack(">I", 45455)))
    parts.append(_chunk(b"cHRM", struct.pack(">8I", 31270, 32900, 64000, 33000, 30000, 60000, 15000, 6000)))
    if dpi is not None:
        ppm = (dpi * 10000 + 127) // 254  # px per metre, integer rounding: 300 dpi -> 11811
        parts.append(_chunk(b"pHYs", struct.pack(">IIB", ppm, ppm, 1)))
    for k, v in (text or {}).items():  # caller passes a fixed key order
        kb, vb = k.encode("latin-1"), v.encode("latin-1")
        if not 1 <= len(kb) <= 79 or b"\x00" in kb + vb:
            raise ValueError("bad tEXt")
        parts.append(_chunk(b"tEXt", kb + b"\x00" + vb))
    for i in range(0, len(z), IDAT_CHUNK):
        parts.append(_chunk(b"IDAT", z[i:i + IDAT_CHUNK]))
    parts.append(_chunk(b"IEND", b""))
    return EncodedPNG(b"".join(parts), z, w, h)


def _pdf_str(s: str) -> bytes:
    b = s.encode("latin-1")
    return b"(" + b.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)") + b")"


def encode_pdf(enc: EncodedPNG, *, page_in: tuple[int, int], info: dict[str, str]) -> bytes:
    """One-page PDF of ``page_in`` inches showing the PNG pixels full-bleed."""
    wpt, hpt = page_in[0] * 72, page_in[1] * 72
    content = b"q\n%d 0 0 %d 0 0 cm\n/Im0 Do\nQ\n" % (wpt, hpt)
    image_dict = (b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /DeviceRGB "
                  b"/BitsPerComponent 8 /Filter /FlateDecode /DecodeParms << /Predictor 15 /Colors 3 "
                  b"/BitsPerComponent 8 /Columns %d >> /Length %d >>" % (enc.width, enc.height, enc.width, len(enc.zstream)))
    info_items = [(b"/Producer", info.get("producer", "tw_engine")), (b"/CreationDate", PDF_DATE),
                  (b"/ModDate", PDF_DATE)] + [(b"/" + k.encode("ascii"), v) for k, v in info.items() if k != "producer"]
    info_dict = b"<< " + b" ".join(k + b" " + _pdf_str(v) for k, v in info_items) + b" >>"
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] /Resources << /XObject << /Im0 4 0 R >> >> "
        b"/Contents 5 0 R >>" % (wpt, hpt),
        image_dict + b"\nstream\n" + enc.zstream + b"\nendstream",
        b"<< /Length %d >>\nstream\n" % len(content) + content + b"endstream",
        info_dict,
    ]
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for i, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    doc_id = hashlib.sha256(enc.zstream + info_dict + objs[2]).hexdigest()[:32].encode("ascii")
    out += (b"trailer\n<< /Size %d /Root 1 0 R /Info 6 0 R /ID [<%s> <%s>] >>\nstartxref\n%d\n%%%%EOF\n"
            % (len(objs) + 1, doc_id, doc_id, xref))
    return bytes(out)
