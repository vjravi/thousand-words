"""Fetch the locked wheels for linux/amd64 + linux/arm64 (cp312) into a local wheelhouse.

    python3 engine/scripts/fetch_wheels.py <wheelhouse-dir> engine/requirements.lock engine/requirements-test.lock

For flaky networks: resumable downloads (curl -C -) with retries + exponential backoff, and every
file is checked against the SHA-256 in the lock before it is kept (pip --require-hashes checks again
at install). The wheelhouse is a build cache only — never commit it.
"""

import hashlib
import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

TAGS = re.compile(r"(cp312-cp312|py3-none|cp312-abi3)-.*(manylinux.*(x86_64|aarch64)|any)\.whl$")


def lock_pins(path):
    pins, cur = {}, None
    for line in Path(path).read_text().splitlines():
        m = re.match(r"^([a-z0-9_.-]+)==([^ \\]+)", line)
        if m:
            cur = (m.group(1), m.group(2))
            pins[cur] = set()
        for h in re.findall(r"--hash=sha256:([0-9a-f]{64})", line):
            pins[cur].add(h)
    return pins


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def get_json(url, tries=8):
    for i in range(tries):
        try:
            return json.load(urllib.request.urlopen(url, timeout=60))
        except OSError as e:
            print(f"  retry {i + 1}: {e}", file=sys.stderr)
            time.sleep(min(2 ** i, 60))
    raise SystemExit(f"failed: {url}")


def fetch(url, dest, want, tries=10):
    part = dest.with_suffix(dest.suffix + ".part")
    for i in range(tries):
        subprocess.run(["curl", "-sSL", "--fail", "--connect-timeout", "20", "--speed-time", "30",
                        "--speed-limit", "1024", "-C", "-", "-o", str(part), url], check=False)
        if part.exists() and sha256(part) == want:
            part.rename(dest)
            return
        if part.exists() and i % 3 == 2:  # a corrupt partial can't be resumed: restart it
            part.unlink()
        wait = min(2 ** i, 120)
        print(f"  {dest.name}: attempt {i + 1} incomplete, backoff {wait}s", file=sys.stderr)
        time.sleep(wait)
    raise SystemExit(f"failed after {tries} attempts: {dest.name}")


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for lock in sys.argv[2:]:
        for (name, ver), hashes in lock_pins(lock).items():
            meta = get_json(f"https://pypi.org/pypi/{name}/{ver}/json")
            for f in meta["urls"]:
                if not TAGS.search(f["filename"]):
                    continue
                want = f["digests"]["sha256"]
                if want not in hashes:
                    raise SystemExit(f"{f['filename']}: PyPI digest not in lock")
                dest = out / f["filename"]
                if dest.exists() and sha256(dest) == want:
                    continue
                print(f"fetch {f['filename']}", file=sys.stderr)
                fetch(f["url"], dest, want)
    print(f"ok: {len(list(out.glob('*.whl')))} wheels verified in {out}")


if __name__ == "__main__":
    main()
