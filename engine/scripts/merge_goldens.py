"""Merge per-arch make_goldens.py outputs into tests/golden/<ENGINE_VERSION>.json.

    python3 engine/scripts/merge_goldens.py tests/golden/0.1.0-dev.json goldens-arm64.json goldens-amd64.json

Refuses to write if any case differs between platforms (owner decision OQ-8: one image per input).
"""

import json
import sys

PLATFORM = {"aarch64": "linux/arm64", "x86_64": "linux/amd64"}


def main() -> None:
    out_path, inputs = sys.argv[1], sys.argv[2:]
    runs = [json.load(open(p, encoding="utf-8")) for p in inputs]
    ref = runs[0]
    bad = []
    for r in runs[1:]:
        if r["engine_version"] != ref["engine_version"] or len(r["cases"]) != len(ref["cases"]):
            raise SystemExit("runs are not comparable")
        for a, b in zip(ref["cases"], r["cases"]):
            if a != b:
                bad.append((a["kind"], a["style_id"], r["machine"]))
    if bad:
        raise SystemExit(f"CROSS-ARCH MISMATCH, not writing goldens: {bad}")
    doc = {
        "engine_version": ref["engine_version"],
        "hash_scheme": "hp1",
        "generator": "stub",
        "note": "PLACEHOLDER generator until ADR-0005. SHA-256 of output files; identical on every listed platform.",
        "container": "engine/Dockerfile (python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64)",
        "verified_on": sorted(PLATFORM[r["machine"]] for r in runs),
        "timings_s": {PLATFORM[r["machine"]]: r["timings_s"] for r in runs},
        "cases": ref["cases"],
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1, ensure_ascii=True)
        f.write("\n")
    print(f"wrote {out_path}: {len(doc['cases'])} cases, verified on {doc['verified_on']}")


if __name__ == "__main__":
    main()
