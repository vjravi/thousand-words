"""Privacy (G1): the message never reaches the server, logs, or files. Hash is never logged either."""

from __future__ import annotations

import logging
from pathlib import Path

from conftest import client_hash, job_body, wait_job

SENTINEL = "SENTINEL-7f3a-do-not-leak été \U0001f511"


def _all_bytes_under(root: Path) -> list[tuple[Path, bytes]]:
    return [(p, p.read_bytes()) for p in root.rglob("*") if p.is_file()]


def test_sentinel_message_never_appears(client, settings, caplog, capfd, tmp_path):
    caplog.set_level(logging.DEBUG)
    mh = client_hash(SENTINEL)  # hashed "client-side"; only the hash is sent
    responses = []
    r = client.post("/api/v0/jobs", json=job_body(mh))
    responses.append(r.text)
    job = wait_job(client, r.json()["id"])
    responses.append(client.get(f"/api/v0/jobs/{job['id']}").text)
    responses.append(client.get(job["files"][0]["url"]).content.decode("latin-1"))
    r2 = client.post("/api/v0/jobs", json=job_body(mh, kind="print"))
    job2 = wait_job(client, r2.json()["id"])
    assert job2["state"] == "succeeded"
    responses.append(client.get("/api/v0/info").text)

    out, err = capfd.readouterr()
    logs = caplog.text + out + err
    needles = [SENTINEL, SENTINEL.encode("utf-8").decode("latin-1"), "SENTINEL-7f3a"]
    for n in needles:
        assert n not in logs
        for text in responses:
            assert n not in text
    for path, data in _all_bytes_under(tmp_path):
        assert b"SENTINEL-7f3a" not in data, path
        assert SENTINEL.encode("utf-8") not in data, path
    # job logs exist but never carry the full hash
    assert "state=succeeded" in caplog.text
    assert mh not in logs
    # the full hash is never echoed in job JSON (only hash8); it lives only in the PNG metadata by design
    assert mh not in responses[0] and mh not in responses[1]


def test_message_field_rejected_and_not_logged(client, caplog, capfd):
    caplog.set_level(logging.DEBUG)
    r = client.post("/api/v0/jobs", json={**job_body(client_hash(SENTINEL)), "message": SENTINEL})
    assert r.status_code == 400
    out, err = capfd.readouterr()
    for blob in (r.text, caplog.text, out, err):
        assert "SENTINEL-7f3a" not in blob


def test_file_names_and_urls_do_not_contain_hash(client, settings):
    mh = client_hash(SENTINEL)
    job = wait_job(client, client.post("/api/v0/jobs", json=job_body(mh)).json()["id"])
    assert mh not in job["files"][0]["url"]
    for p in settings.output_dir.rglob("*"):
        assert mh not in str(p)  # cache dirs use render_key[0:16], never the message hash
