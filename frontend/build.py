#!/usr/bin/env python3
"""Deterministic stdlib build: frontend/src -> frontend/dist/server/ (ADR-0006 D2, owner amendment: server only).

- Inlines <!--#include partials/x.html--> into index.html.
- Copies assets to dist/server/assets/ keeping the folder layout, with content-hashed file names
  (name.<sha256[:10]>.ext). References are rewritten: url(...) in CSS, ES-module import specifiers in JS
  (processed leaves-first so hashes cascade), href/src in index.html.
- Verifies font SHA-256s against FONTS.md values (unmodified upstream files).
- Privacy lint (G1): only js/api.js may use network APIs; no module may touch browser storage/cookies;
  no absolute http(s) URLs in shipped HTML/CSS/JS except the SVG namespace.
- Output is byte-identical across runs (sorted traversal, no timestamps, LF newlines).
dev/ and tests/ are never included.

Usage: python3 frontend/build.py [--out DIR]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import posixpath
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "src"
DEFAULT_OUT = HERE / "dist" / "server"

FONT_SHA256 = {
    "assets/fonts/inter/InterVariable.woff2": "693b77d4f32ee9b8bfc995589b5fad5e99adf2832738661f5402f9978429a8e3",
    "assets/fonts/inter/OFL.txt": "262481e844521b326f5ecd053e59b98c8b2da78c8ee1bdbb6e8174305e54935a",
    "assets/fonts/space-grotesk/SpaceGrotesk-Bold.woff2": "06d705cebbab916f0c0fe82b6c6f4cae06aa07fd6f5ee078421206040326ef63",
    "assets/fonts/space-grotesk/SpaceGrotesk-Medium.woff2": "f20a85be4c8a74ddad94d46fcce503666498855e5a87755d75cd728d801bbe58",
    "assets/fonts/space-grotesk/OFL.txt": "564ce565c371c5e5bbf286006565a7c9aa55a9f56e7ca58d56e05d649dd61a72",
    "assets/fonts/jetbrains-mono/JetBrainsMono-Regular.woff2": "a9cb1cd82332b23a47e3a1239d25d13c86d16c4220695e34b243effa999f45f2",
    "assets/fonts/jetbrains-mono/JetBrainsMono-Medium.woff2": "086c48dfbea9ddaff1320f7e09399b8e2924e88ce67453721255db3bdbb5a353",
    "assets/fonts/jetbrains-mono/OFL.txt": "30f0c136e3c88e422d0791acd97238870f9054a9729bc34cf2ff0d4ed8cac4ad",
}

INCLUDE_RE = re.compile(r"<!--#include ([A-Za-z0-9_./-]+)-->")
CSS_URL_RE = re.compile(r"""url\(\s*(["']?)([^"')]+)\1\s*\)""")
JS_IMPORT_RE = re.compile(r"""(\bfrom\s*|\bimport\s*\(?\s*)(["'])(\.{1,2}/[^"']+)\2""")
HTML_REF_RE = re.compile(r"""\b(href|src)=(["'])([^"'#:?]+)\2""")
UNHASHED = {".txt"}  # license texts keep their names (not referenced by the page)

NETWORK_RE = re.compile(r"\bfetch\s*\(|XMLHttpRequest|sendBeacon|\bWebSocket\b|\bEventSource\b|\bimportScripts\b")
STORAGE_RE = re.compile(r"\b(localStorage|sessionStorage|indexedDB)\s*[.\[]|document\.cookie|\bcaches\s*\.")
ABS_URL_RE = re.compile(r"https?://(?!www\.w3\.org/2000/svg|localhost[:/])[^\s'\"`)]+")


class BuildError(Exception):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hashed_name(rel: str, data: bytes) -> str:
    base, ext = posixpath.splitext(rel)
    if ext in UNHASHED:
        return rel
    return f"{base}.{sha256(data)[:10]}{ext}"


def strip_js_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(^|[^:'\"\\])//.*$", r"\1", text, flags=re.M)


def lint(rel: str, text: str) -> None:
    code = strip_js_comments(text) if rel.endswith(".js") else text
    if rel.endswith(".js") and rel != "js/api.js" and NETWORK_RE.search(code):
        raise BuildError(f"privacy lint: network API used outside js/api.js in {rel}")
    if STORAGE_RE.search(code):
        raise BuildError(f"privacy lint: browser storage/cookie API used in {rel}")
    m = ABS_URL_RE.search(code)
    if m:
        raise BuildError(f"privacy lint: absolute URL {m.group(0)!r} in {rel} (self-host everything)")


def check_fonts() -> None:
    for rel, want in FONT_SHA256.items():
        p = SRC / rel
        if not p.is_file():
            raise BuildError(f"missing font file {rel}")
        got = sha256(p.read_bytes())
        if got != want:
            raise BuildError(f"font {rel} differs from FONTS.md (sha256 {got})")


def assemble_html() -> str:
    def inc(m: re.Match, depth: int = 0) -> str:
        rel = m.group(1)
        if ".." in rel.split("/"):
            raise BuildError(f"bad include {rel}")
        p = SRC / rel
        if not p.is_file():
            raise BuildError(f"missing include {rel}")
        return INCLUDE_RE.sub(inc, p.read_text("utf-8"))

    return INCLUDE_RE.sub(inc, (SRC / "index.html").read_text("utf-8"))


def collect() -> list[str]:
    out = []
    for p in sorted(SRC.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(SRC).as_posix()
        if rel == "index.html" or rel.startswith("partials/") or p.name.startswith("."):
            continue
        out.append(rel)
    return out


def resolve(from_rel: str, ref: str) -> str:
    return posixpath.normpath(posixpath.join(posixpath.dirname(from_rel), ref))


def js_deps(rel: str, text: str) -> list[str]:
    return [resolve(rel, m.group(3)) for m in JS_IMPORT_RE.finditer(strip_js_comments(text))]


def build(out: Path = DEFAULT_OUT) -> dict:
    check_fonts()
    files = collect()
    texts = {r: (SRC / r).read_text("utf-8") for r in files if r.endswith((".css", ".js", ".json"))}
    mapping: dict[str, str] = {}  # src rel -> dist rel (relative to out/)
    content: dict[str, bytes] = {}

    def out_rel(rel: str) -> str:
        return rel if rel.startswith("assets/") else "assets/" + rel

    # 1. binaries / other files
    for rel in files:
        if rel in texts:
            continue
        data = (SRC / rel).read_bytes()
        mapping[rel] = out_rel(hashed_name(rel, data))
        content[mapping[rel]] = data

    def rewrite_ref(owner: str, ref: str) -> str:
        target = resolve(owner, ref)
        if target not in mapping:
            raise BuildError(f"{owner}: unresolved reference {ref!r}")
        return posixpath.relpath(mapping[target], posixpath.dirname(mapping.get(owner, out_rel(owner))))

    # 2. CSS
    for rel in sorted(r for r in texts if r.endswith(".css")):
        lint(rel, texts[rel])
        def css_sub(m: re.Match, rel=rel) -> str:
            ref = m.group(2)
            if ref.startswith(("data:", "#")):
                return m.group(0)
            return f'url("{rewrite_ref(rel, ref)}")'
        data = CSS_URL_RE.sub(css_sub, texts[rel]).encode("utf-8")
        mapping[rel] = out_rel(hashed_name(rel, data))
        content[mapping[rel]] = data

    # 3. JS + JSON, leaves first
    pending = sorted(r for r in texts if r.endswith((".js", ".json")))
    deps = {r: (js_deps(r, texts[r]) if r.endswith(".js") else []) for r in pending}
    for r, ds in deps.items():
        for d in ds:
            if d not in texts:
                raise BuildError(f"{r}: import of missing module {d}")
    done: set[str] = set()
    while pending:
        ready = [r for r in pending if all(d in done for d in deps[r])]
        if not ready:
            raise BuildError("import cycle among: " + ", ".join(pending))
        for rel in ready:
            text = texts[rel]
            if rel.endswith(".js"):
                lint(rel, text)
                # relative path between files in the same tree; hashed basename only
                def js_sub(m: re.Match, rel=rel) -> str:
                    target = resolve(rel, m.group(3))
                    new = posixpath.relpath(mapping[target], posixpath.dirname(out_rel(rel)))
                    if not new.startswith("."):
                        new = "./" + new
                    return f"{m.group(1)}{m.group(2)}{new}{m.group(2)}"
                text = JS_IMPORT_RE.sub(js_sub, text)
            data = text.encode("utf-8")
            mapping[rel] = out_rel(hashed_name(rel, data))
            content[mapping[rel]] = data
            done.add(rel)
        pending = [r for r in pending if r not in done]

    # 4. index.html
    html = assemble_html()
    lint("index.html", html)

    def html_sub(m: re.Match) -> str:
        ref = m.group(3)
        if ref.startswith("/"):
            return m.group(0)
        key = posixpath.normpath(ref)
        if key not in mapping:
            raise BuildError(f"index.html: unresolved reference {ref!r}")
        return f"{m.group(1)}={m.group(2)}{mapping[key]}{m.group(2)}"

    html = HTML_REF_RE.sub(html_sub, html)
    if INCLUDE_RE.search(html):
        raise BuildError("unprocessed include left in index.html")
    content["index.html"] = html.encode("utf-8")

    manifest = {k: mapping[k] for k in sorted(mapping)}
    content["asset-manifest.json"] = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")

    # write
    if out.exists():
        shutil.rmtree(out)
    for rel in sorted(content):
        p = out / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content[rel])
    return manifest


def tree_digest(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if p.is_file():
            h.update(p.relative_to(root).as_posix().encode() + b"\0" + sha256(p.read_bytes()).encode() + b"\n")
    return h.hexdigest()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args(argv)
    try:
        manifest = build(args.out)
    except BuildError as e:
        print(f"build failed: {e}", file=sys.stderr)
        return 1
    print(f"built {len(manifest)} assets -> {args.out}  (tree sha256 {tree_digest(args.out)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
