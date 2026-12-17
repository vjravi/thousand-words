"""Unit tests for tests/privacy/sentinel_scan.py. Owner: tester (T-10). Refs: G1, NFR-2.

    python3.12 -m unittest discover -s tests/privacy -p 'test_*.py' -v

A leak detector that misses leaks is worse than none, so every encoding and layer is proven to be found,
and clean inputs (including the allowed message_hash) are proven to give no findings.
"""
from __future__ import annotations

import base64
import gzip
import hashlib
import json
import logging
import os
import struct
import sys
import tempfile
import unittest
import urllib.parse
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sentinel_scan as ss  # noqa: E402


def _chunk(ctype: bytes, payload: bytes) -> bytes:
    return struct.pack(">I", len(payload)) + ctype + payload + struct.pack(">I", zlib.crc32(ctype + payload))


def make_png(text_chunks: list[bytes] = ()) -> bytes:
    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    idat = zlib.compress(b"\x00\xff\x00\x00")
    phys = struct.pack(">IIB", 11811, 11811, 1)
    return (ss.PNG_SIG + _chunk(b"IHDR", ihdr) + _chunk(b"pHYs", phys) + b"".join(text_chunks)
            + _chunk(b"IDAT", idat) + _chunk(b"IEND", b""))


def make_pdf(title_hex: bytes | None = None, stream_text: bytes = b"BT /F1 12 Tf (ok) Tj ET") -> bytes:
    info = b"<< /Producer (tw) " + (b"/Title <" + title_hex + b"> " if title_hex else b"") + b">>"
    body = zlib.compress(stream_text)
    return (b"%PDF-1.7\n1 0 obj " + info + b" endobj\n2 0 obj << /Length " + str(len(body)).encode()
            + b" /Filter /FlateDecode >>\nstream\n" + body + b"\nendstream\nendobj\n%%EOF\n")


class Encodings(unittest.TestCase):
    def setUp(self):
        self.s = ss.make_sentinel("unit")

    def test_sentinel_is_canonical_and_unique(self):
        import unicodedata
        self.assertEqual(unicodedata.normalize("NFC", self.s.message), self.s.message)
        self.assertTrue(self.s.message.startswith(self.s.marker))
        self.assertNotEqual(ss.make_sentinel().marker, ss.make_sentinel().marker)

    def test_expected_encodings_present(self):
        names = set(ss.encodings(self.s.message))
        for n in ["utf8", "utf8_nfd", "utf16le", "utf16be", "url_quote", "url_quote_plus", "url_quote_lowerhex",
                  "json_ascii", "json_ascii_upperhex", "json_utf8", "hex_lower", "hex_upper", "py_str_repr",
                  "py_bytes_repr", "html_escape", "pdf_utf16be_hex_upper", "base64_std@0", "base64_std@1",
                  "base64_std@2"]:
            self.assertIn(n, names)
        # URL-safe variants are dropped as duplicates when they equal the standard alphabet output.
        encs = ss.encodings(self.s.message)
        for k in range(3):
            self.assertTrue(f"base64_url@{k}" in names or b"+" not in encs[f"base64_std@{k}"]
                            and b"/" not in encs[f"base64_std@{k}"], k)

    def test_each_encoding_is_found_inside_noise(self):
        for name, pat in ss.encodings(self.s.message).items():
            with self.subTest(name):
                blob = os.urandom(97) + b" log line: " + pat + b" trailing " + os.urandom(31)
                hits = ss.scan_bytes(blob, self.s)
                self.assertTrue(any(f.needle == "message" and f.encoding == name for f in hits), hits)

    def test_base64_found_at_every_alignment_in_larger_blob(self):
        u8 = self.s.message.encode()
        for k in range(6):
            for alt, label in ((None, "std"), (b"-_", "url")):
                with self.subTest(k=k, alt=label):
                    blob = base64.b64encode(b"{\"x\":" + b"A" * k + u8 + b"\"}", altchars=alt)
                    self.assertTrue(any(f.needle == "message" for f in ss.scan_bytes(blob, self.s)))

    def test_real_world_serializers(self):
        msg = self.s.message
        samples = {
            "query_string": ("GET /api?msg=" + urllib.parse.quote_plus(msg)).encode(),
            "json_python": json.dumps({"message": msg}).encode(),
            "json_js_style": json.dumps({"message": msg}, ensure_ascii=False).encode(),
            "python_logging_repr": repr({"message": msg}).encode("utf-8"),
            "bytes_repr": repr(msg.encode()).encode(),
            "nfd_form": __import__("unicodedata").normalize("NFD", msg).encode(),
        }
        for name, blob in samples.items():
            with self.subTest(name):
                self.assertTrue(ss.scan_bytes(blob, self.s), name)

    def test_truncated_leak_found_by_marker(self):
        hits = ss.scan_text("DEBUG body=" + self.s.message[:len(self.s.marker) + 3], self.s)
        self.assertTrue(hits)
        self.assertTrue(all(f.needle == "marker" for f in hits))

    def test_marker_not_double_reported_when_full_message_found(self):
        hits = ss.scan_text(self.s.message, self.s)
        self.assertEqual([f.encoding for f in hits if f.needle == "marker" and f.encoding == "utf8"], [])

    def test_clean_inputs_have_no_findings(self):
        h = hashlib.sha256(self.s.message.encode()).hexdigest()
        clean = f'{{"kind":"preview","message_hash":"{h}","style_id":"color-field","engine_version":"1.0.0"}}'
        self.assertEqual(ss.scan_text(clean, self.s), [])
        self.assertEqual(ss.scan_bytes(os.urandom(1 << 20), self.s), [])

    def test_extra_needles_for_message_hash(self):
        h = hashlib.sha256(self.s.message.encode()).hexdigest()
        s2 = ss.Sentinel(self.s.message, self.s.marker, extra_needles=(h,))
        hits = ss.scan_text(f"INFO job=abc hash={h}", s2)
        self.assertTrue(any(f.needle == "extra[0]" for f in hits))

    def test_assert_clean(self):
        ss.assert_clean([])
        with self.assertRaises(AssertionError) as cm:
            ss.assert_clean(ss.scan_text(self.s.message, self.s), "unit")
        self.assertIn("G1 privacy leak in unit", str(cm.exception))


class Containers(unittest.TestCase):
    def setUp(self):
        self.s = ss.make_sentinel("box")

    def test_png_compressed_text_chunks(self):
        u8 = self.s.message.encode()
        ztxt = _chunk(b"zTXt", b"Comment\x00\x00" + zlib.compress(u8))
        itxt = _chunk(b"iTXt", b"Description\x00\x01\x00en\x00\x00" + zlib.compress(u8))
        for name, ch in (("zTXt", ztxt), ("iTXt", itxt)):
            with self.subTest(name):
                png = make_png([ch])
                self.assertEqual(ss.scan_bytes(png, self.s), [], "compressed: raw scan alone must miss it")
                hits = ss.scan_png(png, self.s)
                self.assertTrue(any(f.layer.startswith(f"png:{name}") for f in hits), hits)

    def test_png_plain_text_and_clean(self):
        h = hashlib.sha256(self.s.message.encode()).hexdigest()
        clean = make_png([_chunk(b"tEXt", b"tw:message_hash\x00" + h.encode())])
        self.assertEqual(ss.scan_png(clean, self.s), [])
        leaky = make_png([_chunk(b"tEXt", b"Comment\x00" + self.s.message.encode("latin-1", "replace"))])
        self.assertTrue(ss.scan_png(leaky, self.s))  # marker survives latin-1 replacement
        types = [t for t, _ in ss.png_chunks(clean)]
        self.assertEqual(types, [b"IHDR", b"pHYs", b"tEXt", b"IDAT", b"IEND"])

    def test_pdf_info_hexstring_and_flate_stream(self):
        title = b"FEFF" + self.s.message.encode("utf-16-be").hex().upper().encode()
        self.assertTrue(ss.scan_pdf(make_pdf(title_hex=title), self.s))
        in_stream = make_pdf(stream_text=b"BT (" + self.s.marker.encode() + b") Tj ET")
        self.assertEqual(ss.scan_bytes(in_stream, self.s), [])
        self.assertTrue(any(f.layer.startswith("pdf:stream") for f in ss.scan_pdf(in_stream, self.s)))
        self.assertEqual(ss.scan_pdf(make_pdf(), self.s), [])

    def test_scan_dir_contents_names_gzip_png_pdf(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "cache", "sub"))
            with open(os.path.join(d, "cache", "clean.json"), "w") as f:
                f.write('{"ok": true}')
            self.assertEqual(ss.scan_dir(d, self.s), [])
            with open(os.path.join(d, "cache", "sub", "app.log"), "w", encoding="utf-8") as f:
                f.write("INFO x\nDEBUG body=" + json.dumps({"m": self.s.message}) + "\n")
            with open(os.path.join(d, "cache", "old.log.gz"), "wb") as f:
                f.write(gzip.compress(self.s.message.encode()))
            with open(os.path.join(d, "out.png"), "wb") as f:
                f.write(make_png([_chunk(b"zTXt", b"c\x00\x00" + zlib.compress(self.s.marker.encode()))]))
            with open(os.path.join(d, "out.pdf"), "wb") as f:
                f.write(make_pdf(stream_text=self.s.marker.encode()))
            open(os.path.join(d, self.s.marker + ".png"), "wb").close()
            hits = ss.scan_dir(d, self.s)
            where = {(os.path.relpath(f.where, d), f.layer.split(":")[0]) for f in hits}
            self.assertIn((os.path.join("cache", "sub", "app.log"), "raw"), where)
            self.assertIn((os.path.join("cache", "old.log.gz"), "gzip"), where)
            self.assertIn(("out.png", "png"), where)
            self.assertIn(("out.pdf", "pdf"), where)
            self.assertIn((self.s.marker + ".png", "filename"), where)

    def test_capture_logging(self):
        log = logging.getLogger("tw_server.fake")
        with ss.capture_logging() as lines:
            log.debug("request body %s", {"message": self.s.message})
            log.info("job started")
        self.assertTrue(ss.scan_text("\n".join(lines), self.s))
        with ss.capture_logging() as lines:
            log.info("job %s started", "3f9c")
        self.assertEqual(ss.scan_text("\n".join(lines), self.s), [])


if __name__ == "__main__":
    unittest.main()
