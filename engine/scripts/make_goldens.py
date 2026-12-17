"""Render the golden cases and print their SHA-256s as JSON (run inside the engine container).

    docker run --rm --platform linux/<arch> -v "$PWD/engine/scripts:/s:ro" tw-engine-test:<arch> \
        python /s/make_goldens.py > /tmp/goldens-<arch>.json

Cases: demo hash 1 ("hashprint demo 1") x every style as preview (base.png), plus two full print
sets. Merge the per-arch outputs into tests/golden/<ENGINE_VERSION>.json only if they are equal.
"""

import hashlib
import json
import platform
import sys
import tempfile
import time
from pathlib import Path

from tw_engine import ENGINE_VERSION, Engine, list_styles
from tw_engine.hashing import message_hash

DEMO = {i: message_hash(f"hashprint demo {i}") for i in (1, 2)}
CASES = [{"kind": "preview", "demo": 1, "style_id": s["id"]} for s in list_styles()] + [
    {"kind": "print", "demo": 1, "style_id": "stained-glass"},
    {"kind": "print", "demo": 2, "style_id": "marbling"},
]


def main() -> None:
    eng = Engine(Path(tempfile.mkdtemp()))
    eng.load()
    out, timings = [], {}
    for c in CASES:
        mh = DEMO[c["demo"]]
        d = Path(tempfile.mkdtemp())
        t = time.monotonic()
        if c["kind"] == "preview":
            files = {"base.png": eng.render_base(mh, c["style_id"], d, lambda *a: None, lambda: False)}
        else:
            files = eng.render_print(mh, c["style_id"], d, lambda *a: None, lambda: False)
        timings[f"{c['kind']}:{c['style_id']}"] = round(time.monotonic() - t, 2)
        out.append({"kind": c["kind"], "message_hash": mh, "demo_message": f"hashprint demo {c['demo']}",
                    "style_id": c["style_id"],
                    "sha256": {n: hashlib.sha256(p.read_bytes()).hexdigest() for n, p in sorted(files.items())}})
    json.dump({"engine_version": ENGINE_VERSION, "machine": platform.machine(), "cases": out,
               "timings_s": timings}, sys.stdout, indent=1)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
