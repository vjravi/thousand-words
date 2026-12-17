"""Server + real tw_engine (skipped if the engine isn't installed). Uses the engine's own hp1 hashing."""

from __future__ import annotations

import hashlib

import pytest
from starlette.testclient import TestClient

from conftest import BASE_URL, wait_job, wait_ready
from tw_server.app import create_app

tw_engine = pytest.importorskip("tw_engine")
hashing = pytest.importorskip("tw_engine.hashing")

SENTINEL = "SENTINEL-real-engine-2219"


@pytest.fixture
def real_client(settings):
    s = type(settings)(**{**settings.__dict__, "engine_module": "tw_engine", "threads": 2})
    with TestClient(create_app(s), base_url=BASE_URL) as c:
        wait_ready(c, timeout=60)
        yield c, s


def test_real_engine_preview_and_print(real_client, tmp_path, capfd):
    c, s = real_client
    info = c.get("/api/v0/info").json()
    assert info["engine_version"] == tw_engine.ENGINE_VERSION
    assert info["canonical"] == "unknown"
    style = info["styles"][0]["id"]
    mh = hashing.message_hash(SENTINEL)
    ev = info["engine_version"]
    body = {"kind": "preview", "message_hash": mh, "style_id": style, "engine_version": ev}
    job = wait_job(c, c.post("/api/v0/jobs", json=body).json()["id"], timeout=120)
    assert job["state"] == "succeeded", job
    base = job["files"][0]
    assert hashlib.sha256(c.get(base["url"]).content).hexdigest() == base["sha256"]

    job2 = wait_job(c, c.post("/api/v0/jobs", json={**body, "kind": "print"}).json()["id"], timeout=300)
    assert job2["state"] == "succeeded", job2
    assert {f["name"] for f in job2["files"]} == set(info["outputs"]["print"])
    # determinism through the server: same request again is a cache hit with identical bytes
    again = c.post("/api/v0/jobs", json=body).json()
    assert again["state"] == "succeeded" and again["files"][0]["sha256"] == base["sha256"]

    out, err = capfd.readouterr()
    assert SENTINEL not in out + err and mh not in out + err
    for p in s.output_dir.rglob("*"):
        if p.is_file():
            assert SENTINEL.encode() not in p.read_bytes()
