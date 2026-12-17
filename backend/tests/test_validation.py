"""Strict request validation (api-contract §0, §1, §3)."""

from __future__ import annotations

import json

import pytest

from conftest import hash_of, job_body


def post_raw(client, body: bytes, ctype: str = "application/json", **headers):
    return client.post("/api/v0/jobs", content=body, headers={"Content-Type": ctype, **headers})


def assert_error(r, status: int, code: str) -> dict:
    assert r.status_code == status, r.text
    data = r.json()
    assert set(data) == {"error"}
    assert data["error"]["code"] == code
    assert isinstance(data["error"]["message"], str) and data["error"]["message"]
    assert r.headers["content-type"].startswith("application/json")
    assert r.headers["cache-control"] == "no-store"
    return data


def test_valid_request_accepted(client):
    r = client.post("/api/v0/jobs", json=job_body(hash_of(1)))
    assert r.status_code == 202
    assert r.headers["location"] == f"/api/v0/jobs/{r.json()['id']}"


def test_request_with_message_field_is_rejected(client):
    secret = "please never send me"
    r = client.post("/api/v0/jobs", json=job_body(hash_of(1), message=secret))
    data = assert_error(r, 400, "invalid_request")
    assert secret not in r.text
    assert "message_hash" not in data["error"].get("field", "")


@pytest.mark.parametrize("extra", [{"render_key": "00" * 32}, {"msg": "x"}, {"Message": "x"}, {"": 1}])
def test_unknown_fields_rejected(client, extra):
    assert_error(client.post("/api/v0/jobs", json=job_body(hash_of(1), **extra)), 400, "invalid_request")


@pytest.mark.parametrize("missing", ["kind", "message_hash", "style_id", "engine_version"])
def test_missing_field_rejected(client, missing):
    body = job_body(hash_of(1))
    del body[missing]
    assert_error(client.post("/api/v0/jobs", json=body), 400, "invalid_request")


@pytest.mark.parametrize(
    "bad_hash",
    [
        "",
        "abc",
        "A" * 64,
        hash_of(1).upper(),
        hash_of(1)[:-1],
        hash_of(1) + "0",
        "g" * 64,
        " " + hash_of(1)[1:],
        hash_of(1)[:-1] + "\n",
    ],
)
def test_bad_message_hash_rejected(client, bad_hash):
    assert_error(client.post("/api/v0/jobs", json=job_body(bad_hash)), 400, "invalid_request")


@pytest.mark.parametrize("kind", ["", "PREVIEW", "thumbnail", "print "])
def test_bad_kind_rejected(client, kind):
    assert_error(client.post("/api/v0/jobs", json=job_body(hash_of(1), kind=kind)), 400, "invalid_request")


def test_non_string_values_rejected(client):
    body = job_body(hash_of(1))
    body["style_id"] = ["flow-field"]
    assert_error(client.post("/api/v0/jobs", json=body), 400, "invalid_request")


def test_unknown_style(client):
    assert_error(
        client.post("/api/v0/jobs", json=job_body(hash_of(1), "no-such-style")), 400, "unknown_style"
    )


def test_engine_mismatch_409(client):
    body = job_body(hash_of(1))
    body["engine_version"] = "9.9.9"
    assert_error(client.post("/api/v0/jobs", json=body), 409, "engine_mismatch")


@pytest.mark.parametrize("body", [b"", b"{", b"[]", b'"x"', b"null", b"\xff\xfe{}", b"{}"])
def test_malformed_json(client, body):
    assert_error(post_raw(client, body), 400, "invalid_request")


def test_duplicate_keys_rejected(client):
    h = hash_of(1)
    raw = (
        f'{{"kind":"preview","message_hash":"{h}","message_hash":"{h}","style_id":"flow-field",'
        '"engine_version":"0.0.0-fake"}'
    ).encode()
    assert_error(post_raw(client, raw), 400, "invalid_request")


@pytest.mark.parametrize(
    "ctype", ["text/plain", "application/x-www-form-urlencoded", "multipart/form-data", ""]
)
def test_content_type_required(client, ctype):
    body = json.dumps(job_body(hash_of(1))).encode()
    assert_error(post_raw(client, body, ctype), 415, "unsupported_media_type")


def test_json_with_charset_ok(client):
    body = json.dumps(job_body(hash_of(1))).encode()
    assert post_raw(client, body, "application/json; charset=utf-8").status_code == 202


def test_body_cap_1kib(client):
    body = json.dumps(job_body(hash_of(1))).encode()
    padded = body[:-1] + b" " * (1024 - len(body)) + b"}"
    assert len(padded) == 1024
    assert post_raw(client, padded).status_code == 202
    too_big = body[:-1] + b" " * (1025 - len(body)) + b"}"
    assert_error(post_raw(client, too_big), 413, "too_large")


def test_body_cap_without_content_length(client):
    def gen():
        yield b"{" + b" " * 2000 + b"}"

    r = client.post("/api/v0/jobs", content=gen(), headers={"Content-Type": "application/json"})
    assert_error(r, 413, "too_large")


def test_job_ids_and_unknown_routes(client):
    assert_error(client.get("/api/v0/jobs/" + "0" * 32), 404, "not_found")
    assert_error(client.get("/api/v0/jobs/not-a-job-id"), 404, "not_found")
    assert_error(client.delete("/api/v0/jobs/" + "0" * 32), 404, "not_found")
    assert_error(client.get("/api/v0/nope"), 404, "not_found")
    assert_error(client.put("/api/v0/jobs"), 405, "invalid_request")


def test_info_shape(client):
    info = client.get("/api/v0/info").json()
    assert info["api"] == "v0"
    assert info["mode"] == "local"
    assert info["engine_version"] == "0.0.0-fake"
    assert info["hash_scheme"] == "hp1"
    assert info["limits"] is None
    assert {"id": "flow-field", "name": "Flow Field"} in info["styles"]
    assert info["outputs"]["print"] == [
        "screen.png",
        "sheet-8x10.png",
        "sheet-10x12.png",
        "sheet-8x10.pdf",
        "sheet-10x12.pdf",
    ]
    assert info["weights"]["state"] == "ready"
    assert info["worker"]["state"] in ("ready", "busy")
    assert info["canonical"] == "no"  # fake engine is never canonical


def test_health(client):
    r = client.get("/api/v0/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}
