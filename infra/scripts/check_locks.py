#!/usr/bin/env python3
"""Lock-file checks (ADR-0006 D4). Stdlib only.

1. Every requirement in each lock is pinned (==) and carries at least one --hash.
2. Packages present in both the engine lock and the backend lock (or the build lock) have the SAME
   version: a server dependency bump must never change a pixel-affecting package.
3. The backend lock contains no known pixel-affecting packages at all.

Usage: python infra/scripts/check_locks.py [--root REPO_ROOT]
Exit 0 = ok, 1 = violation, 2 = engine lock missing (reported, not a violation of these rules).
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

PIXEL_PACKAGES = {
    "torch",
    "torchvision",
    "diffusers",
    "transformers",
    "numpy",
    "pillow",
    "safetensors",
    "accelerate",
    "opencv-python",
    "opencv-python-headless",
    "scipy",
    "onnxruntime",
    "basicsr",
    "realesrgan",
    "reportlab",
    "pypdf",
    "img2pdf",
    "fpdf2",
    "zlib-ng",
}
REQ_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)(\[[^\]]*\])?\s*==\s*([^\s;\\]+)")


def normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def parse_lock(path: Path) -> tuple[dict[str, str], list[str]]:
    """Returns ({name: version}, [problems])."""
    pins: dict[str, str] = {}
    problems: list[str] = []
    # Join backslash continuations into logical lines.
    logical: list[str] = []
    buf = ""
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split(" #", 1)[0].rstrip() if not raw.lstrip().startswith("#") else ""
        if line.endswith("\\"):
            buf += line[:-1] + " "
            continue
        buf += line
        if buf.strip():
            logical.append(buf.strip())
        buf = ""
    for line in logical:
        if line.startswith("-"):  # options such as --index-url / --extra-index-url
            continue
        m = REQ_RE.match(line)
        if not m:
            problems.append(f"{path}: not pinned with ==: {line.split()[0]}")
            continue
        name, version = normalize(m.group(1)), m.group(3)
        if "--hash=" not in line:
            problems.append(f"{path}: {name}=={version} has no --hash")
        pins[name] = version
    return pins, problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[2]))
    root = Path(ap.parse_args().root)
    engine_lock = root / "engine" / "requirements.lock"
    others = {
        "backend": root / "backend" / "requirements.lock",
        "build": root / "infra" / "docker" / "build-requirements.lock",
    }
    problems: list[str] = []
    parsed: dict[str, dict[str, str]] = {}
    for label, path in others.items():
        if not path.is_file():
            problems.append(f"missing {path}")
            continue
        parsed[label], p = parse_lock(path)
        problems += p
    for name in sorted(set(parsed.get("backend", {})) & PIXEL_PACKAGES):
        problems.append(f"backend lock contains pixel-affecting package {name}; move it to engine/")

    if not engine_lock.is_file():
        print(f"check_locks: {engine_lock} missing; overlap check skipped", file=sys.stderr)
        for msg in problems:
            print(f"FAIL: {msg}")
        return 1 if problems else 2
    engine, p = parse_lock(engine_lock)
    problems += p
    for label, pins in parsed.items():
        for name in sorted(set(pins) & set(engine)):
            if pins[name] != engine[name]:
                problems.append(f"{label} lock pins {name}=={pins[name]} but engine lock has {engine[name]}")
    for msg in problems:
        print(f"FAIL: {msg}")
    if not problems:
        print(
            f"check_locks: ok (engine {len(engine)} pkgs, "
            + ", ".join(f"{k} {len(v)}" for k, v in parsed.items())
            + ")"
        )
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
