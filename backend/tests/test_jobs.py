"""Job lifecycle, dedupe, cancel, cache reuse, worker crash/OOM/hard-kill (ADR-0006 D1, contract 3-6)."""

from __future__ import annotations

import hashlib
import time

import pytest
from starlette.testclient import TestClient

from conftest import BASE_URL, hash_of, job_body, wait_job, wait_ready
from tw_server.app import create_app


@pytest.fixture
def slow_client(settings, monkeypatch):
    # Env is read by the worker process, which inherits it at spawn time.
    monkeypatch.setenv("TW_FAKE_STEP_S", "0.1")
    monkeypatch.setenv("TW_FAKE_STEPS", "30")
    with TestClient(create_app(settings), base_url=BASE_URL) as c:
        wait_ready(c)
        yield c


def post(c, body):
    return c.post("/api/v0/jobs", json=body)


def wait_state(c, job_id, state, timeout=10.0):
    return wait_job(c, job_id, states=(state,), timeout=timeout)


def test_preview_lifecycle_and_file_download(client, settings):
    h = hash_of(1)
    r = post(client, job_body(h))
    assert r.status_code == 202
    job = r.json()
    assert job["state"] in ("queued", "running")
    assert job["hash8"] == h[:8]
    assert h not in r.text  # full hash is never echoed
    done = wait_job(client, job["id"])
    assert done["state"] == "succeeded" and done["progress"] == 1.0 and done["error"] is None
    assert [f["name"] for f in done["files"]] == ["base.png"]
    f = done["files"][0]
    resp = client.get(f["url"])
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/png"
    assert resp.headers["cache-control"] == "private, max-age=3600, immutable"
    assert resp.headers["etag"] == f'"{f["sha256"]}"'
    assert resp.headers["content-disposition"] == f'attachment; filename="{f["download_name"]}"'
    assert hashlib.sha256(resp.content).hexdigest() == f["sha256"]
    assert client.get(f["url"] + "?inline=1").headers["content-disposition"].startswith("inline;")
    # content-addressed cache layout
    rk_dir = next((settings.output_dir / "0.0.0-fake").iterdir())
    assert len(rk_dir.name) == 16 and (rk_dir / "base.png").is_file()
    # no temp dirs left behind
    assert not [p for p in (settings.output_dir / "0.0.0-fake").iterdir() if p.name.startswith(".tmp-")]


def test_unknown_file_name_404(client):
    done = wait_job(client, post(client, job_body(hash_of(2))).json()["id"])
    for name in ("sheet-8x10.png", "../base.png", "base.PNG", "calls.log"):
        assert client.get(f"/api/v0/jobs/{done['id']}/files/{name}").status_code == 404


def test_print_lifecycle_reuses_cached_base(client, calls):
    h = hash_of(3)
    wait_job(client, post(client, job_body(h)).json()["id"])
    assert calls() == ["render_base flow-field"]
    r = post(client, job_body(h, kind="print"))
    assert r.status_code == 202
    done = wait_job(client, r.json()["id"])
    assert done["state"] == "succeeded"
    assert [f["name"] for f in done["files"]] == [
        "screen.png",
        "sheet-8x10.png",
        "sheet-10x12.png",
        "sheet-8x10.pdf",
        "sheet-10x12.pdf",
    ]
    # print started from the cached base: no second diffusion
    assert calls() == ["render_base flow-field", "render_print flow-field"]
    pdf = next(f for f in done["files"] if f["name"] == "sheet-8x10.pdf")
    assert client.get(pdf["url"]).headers["content-type"] == "application/pdf"
    assert pdf["download_name"].endswith("_8x10.pdf")


def test_cache_hit_returns_succeeded_job_immediately(client, calls):
    h = hash_of(4)
    first = wait_job(client, post(client, job_body(h)).json()["id"])
    r = post(client, job_body(h))
    assert r.status_code == 200
    again = r.json()
    assert again["state"] == "succeeded" and again["id"] != first["id"]
    assert again["files"][0]["sha256"] == first["files"][0]["sha256"]
    assert calls() == ["render_base flow-field"]
    # a different style is a different render_key
    assert post(client, job_body(h, "ink-bloom")).status_code == 202


def test_dedupe_same_kind_and_render_key(slow_client):
    h = hash_of(5)
    a = post(slow_client, job_body(h))
    b = post(slow_client, job_body(h))
    assert a.status_code == 202 and b.status_code == 200
    assert a.json()["id"] == b.json()["id"]
    # different kind is a different job
    c = post(slow_client, job_body(h, kind="print"))
    assert c.status_code == 202 and c.json()["id"] != a.json()["id"]
    for j in (a, c):
        slow_client.delete(f"/api/v0/jobs/{j.json()['id']}")


def test_fifo_queue_positions_and_cancel_queued(slow_client, calls):
    ids = [post(slow_client, job_body(hash_of(10 + i))).json()["id"] for i in range(3)]
    wait_state(slow_client, ids[0], "running")
    q1 = slow_client.get(f"/api/v0/jobs/{ids[1]}").json()
    q2 = slow_client.get(f"/api/v0/jobs/{ids[2]}").json()
    assert (q1["state"], q1["queue_position"]) == ("queued", 1)
    assert (q2["state"], q2["queue_position"]) == ("queued", 2)
    info = slow_client.get("/api/v0/info").json()
    assert info["queue"]["running"] == 1 and info["queue"]["waiting"] == 2
    assert info["worker"]["state"] == "busy"

    r = slow_client.delete(f"/api/v0/jobs/{ids[1]}")
    assert r.status_code == 200 and r.json()["state"] == "cancelled"
    assert slow_client.get(f"/api/v0/jobs/{ids[2]}").json()["queue_position"] == 1
    # idempotent on terminal states
    assert slow_client.delete(f"/api/v0/jobs/{ids[1]}").json()["state"] == "cancelled"
    for jid in (ids[0], ids[2]):
        slow_client.delete(f"/api/v0/jobs/{jid}")
    wait_job(slow_client, ids[0])
    assert len(calls()) <= 2  # the cancelled queued job never reached the worker


def test_cancel_running_job(slow_client, settings):
    jid = post(slow_client, job_body(hash_of(20))).json()["id"]
    job = wait_state(slow_client, jid, "running")
    deadline = time.monotonic() + 5
    while job["stage"] != "diffusing" and time.monotonic() < deadline:
        job = slow_client.get(f"/api/v0/jobs/{jid}").json()
    assert job["stage"] == "diffusing" and job["steps"] == 30
    r = slow_client.delete(f"/api/v0/jobs/{jid}")
    assert r.json()["state"] in ("cancelling", "cancelled")
    done = wait_job(slow_client, jid, timeout=5)
    assert done["state"] == "cancelled" and done["files"] == []
    ev_dir = settings.output_dir / "0.0.0-fake"
    assert not [p for p in ev_dir.iterdir() if p.name.startswith(".tmp-")]  # partial outputs deleted
    assert not [p for p in ev_dir.iterdir() if not p.name.startswith(".")]  # nothing cached
    # the worker survived and takes the next job
    assert wait_job(slow_client, post(slow_client, job_body(hash_of(21))).json()["id"], timeout=15)


def test_stuck_cancel_kills_and_respawns_worker(slow_client):
    jid = post(slow_client, job_body(hash_of(30), "x-hang")).json()["id"]
    wait_state(slow_client, jid, "running")
    time.sleep(0.3)
    slow_client.delete(f"/api/v0/jobs/{jid}")
    done = wait_job(slow_client, jid, timeout=10)  # cancel_kill_s = 1.5 in tests
    assert done["state"] == "cancelled"
    wait_ready(slow_client)
    assert (
        wait_job(slow_client, post(slow_client, job_body(hash_of(31))).json()["id"], timeout=15)["state"]
        == "succeeded"
    )


@pytest.mark.parametrize("style,code", [("x-oom", "out_of_memory"), ("x-crash", "worker_crashed")])
def test_worker_death_fails_job_and_respawns(client, style, code):
    jid = post(client, job_body(hash_of(40), style)).json()["id"]
    done = wait_job(client, jid)
    assert done["state"] == "failed"
    assert done["error"]["code"] == code and done["error"]["message"]
    # while restarting, new non-cached work is refused with worker_starting, or accepted once ready
    wait_ready(client)
    assert wait_job(client, post(client, job_body(hash_of(41))).json()["id"])["state"] == "succeeded"


def test_worker_starting_503(settings, monkeypatch):
    with TestClient(create_app(settings), base_url=BASE_URL) as c:
        wait_ready(c)
        jm = c.app.app.state.jobs
        jm.worker_state = "starting"  # simulate model loading
        r = post(c, job_body(hash_of(50)))
        assert r.status_code == 503
        assert r.json()["error"]["code"] == "worker_starting"
        assert r.headers["retry-after"] == str(r.json()["error"]["retry_after_s"])
