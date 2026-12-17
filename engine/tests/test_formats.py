"""Output formats: sizes, PNG chunks/metadata, PDF structure (ADR-0004, ADR-0006 D8 / OQ-9, G2)."""

from __future__ import annotations

import re
import struct
import zlib

import numpy as np
import pytest
from PIL import Image

from tw_engine import ENGINE_VERSION
from tw_engine.pipeline.layout import SHEETS, strip_lines

from conftest import DEMO1

EXPECTED_TEXT_KEYS = ["tw:message_hash", "tw:style", "tw:engine", "tw:hash_scheme", "tw:generator", "tw:file"]


def chunks(data: bytes):
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos, out = 8, []
    while pos < len(data):
        (n,) = struct.unpack(">I", data[pos:pos + 4])
        kind = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + n]
        (crc,) = struct.unpack(">I", data[pos + 8 + n:pos + 12 + n])
        assert crc == zlib.crc32(kind + body) & 0xFFFFFFFF
        out.append((kind.decode("ascii"), body))
        pos += 12 + n
    assert out[-1][0] == "IEND" and pos == len(data)
    return out


@pytest.mark.parametrize("name,size", [("base.png", (768, 768)), ("screen.png", (1024, 1024)),
                                       ("sheet-8x10.png", (2400, 3000)), ("sheet-10x12.png", (3000, 3600))])
def test_png_sizes_and_chunks(print_set, name, size):
    data = print_set[name].read_bytes()
    cs = chunks(data)
    kinds = [k for k, _ in cs]
    w, h, depth, ctype, comp, filt, inter = struct.unpack(">IIBBBBB", cs[0][1])
    assert (w, h) == size and (depth, ctype, comp, filt, inter) == (8, 2, 0, 0, 0)
    assert kinds[0] == "IHDR" and kinds[1:4] == ["sRGB", "gAMA", "cHRM"]
    assert dict(cs)["sRGB"] == b"\x00"
    for banned in ("tIME", "iTXt", "zTXt", "iCCP", "PLTE", "tRNS"):
        assert banned not in kinds
    texts = [b.split(b"\x00", 1) for k, b in cs if k == "tEXt"]
    assert [k.decode() for k, _ in texts] == EXPECTED_TEXT_KEYS
    meta = {k.decode(): v.decode("latin-1") for k, v in texts}
    assert meta["tw:message_hash"] == DEMO1 and meta["tw:engine"] == ENGINE_VERSION
    assert meta["tw:generator"] == "stub" and meta["tw:hash_scheme"] == "hp1"
    if name.startswith("sheet"):
        assert dict(cs)["pHYs"] == struct.pack(">IIB", 11811, 11811, 1)  # 300 dpi
        with Image.open(print_set[name]) as im:
            assert round(im.info["dpi"][0]) == 300
    else:
        assert "pHYs" not in kinds
    with Image.open(print_set[name]) as im:
        assert im.mode == "RGB" and im.size == size


def test_no_wallclock_anywhere(print_set):
    for p in print_set.values():
        data = p.read_bytes()
        assert re.search(rb"20[2-9][0-9]-[01][0-9]-[0-3][0-9]", data[:4096] + data[-4096:]) is None


@pytest.mark.parametrize("spec", SHEETS, ids=lambda s: s.name)
def test_pdf_structure_and_same_pixels(print_set, spec):
    pdf = print_set[f"sheet-{spec.name}.pdf"].read_bytes()
    png = print_set[f"sheet-{spec.name}.png"].read_bytes()
    assert pdf.startswith(b"%PDF-1.4\n") and pdf.endswith(b"%%EOF\n")
    wpt, hpt = spec.page_in[0] * 72, spec.page_in[1] * 72
    assert b"/MediaBox [0 0 %d %d]" % (wpt, hpt) in pdf
    assert pdf.count(b"/CreationDate (D:20000101000000Z)") == 1
    assert pdf.count(b"/ModDate (D:20000101000000Z)") == 1
    assert re.search(rb"/ID \[<[0-9a-f]{32}> <[0-9a-f]{32}>\]", pdf)
    # xref offsets point at the objects
    xref = int(pdf.rsplit(b"startxref\n", 1)[1].split(b"\n")[0])
    entries = pdf[xref:].split(b"\n")[3:9]
    for i, e in enumerate(entries, start=1):
        off = int(e[:10])
        tag = b"%d 0 obj\n" % i
        assert pdf[off:off + len(tag)] == tag
    # the embedded image stream is byte-identical to the PNG's IDAT stream => same pixels
    idat = b"".join(b for k, b in chunks(png) if k == "IDAT")
    assert idat in pdf
    assert b"/Width %d /Height %d" % (spec.width_px, spec.height_px) in pdf


def test_sheet_layout(print_set):
    """Art flush top equals the 8x8 art; strip is white with dark text in the middle."""
    with Image.open(print_set["sheet-8x10.png"]) as im:
        a = np.asarray(im)
    strip = a[2400:]
    assert strip.shape == (600, 2400, 3)
    assert (strip[:150] == 255).all() and (strip[-150:] == 255).all()
    assert (strip.min(axis=2) < 80).sum() > 5000  # text present
    assert not (a[:2400] == 255).all()


def test_strip_lines():
    mh = "0123456789abcdef" * 4
    assert strip_lines(mh, "marbling", "0.1.0-dev", "hp1") == [
        "01234567 89abcdef 01234567 89abcdef",
        "01234567 89abcdef 01234567 89abcdef",
        "marbling · engine 0.1.0-dev · hp1",
    ]
