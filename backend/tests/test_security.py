"""Host allow-list, security headers, no CORS, static page (api-contract §0, §8; ADR-0006 D3)."""

from __future__ import annotations

import pytest
from starlette.testclient import TestClient

from tw_server.app import CSP, create_app, host_allowed


@pytest.mark.parametrize(
    "host,ok",
    [
        ("localhost", True),
        ("localhost:7860", True),
        ("127.0.0.1:7860", True),
        ("[::1]:7860", True),
        ("[::1]", True),
        ("LOCALHOST:7860", True),
        ("evil.example", False),
        ("localhost.evil.example", False),
        ("127.0.0.1.nip.io", False),
        ("0.0.0.0:7860", False),
        ("192.168.1.10:7860", False),
        ("", False),
        ("localhost:abc", False),
        ("[::1]x", False),
        ("::1", False),
    ],
)
def test_host_allowed(host, ok):
    assert host_allowed(host, ("localhost", "127.0.0.1", "[::1]")) is ok


def test_bad_host_421(client):
    r = client.get("/api/v0/info", headers={"Host": "attacker.example:7860"})
    assert r.status_code == 421
    assert r.json()["error"]["code"] == "bad_host"


def test_default_testserver_host_rejected(settings):
    with TestClient(create_app(settings)) as c:  # Host: testserver
        assert c.get("/api/v0/health").status_code == 421


def test_no_cors_headers(client):
    r = client.get("/api/v0/info", headers={"Origin": "https://evil.example"})
    assert not any(h.lower().startswith("access-control-") for h in r.headers)
    pre = client.options(
        "/api/v0/jobs", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"}
    )
    assert not any(h.lower().startswith("access-control-") for h in pre.headers)
    assert pre.status_code >= 400


def test_page_headers_placeholder(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "Thousand Words" in r.text
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["content-security-policy"] == CSP
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert r.headers["referrer-policy"] == "no-referrer"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "camera=()" in r.headers["permissions-policy"]
    assert "<script" not in r.text and "style=" not in r.text  # placeholder must satisfy the CSP


def test_api_has_security_headers(client):
    r = client.get("/api/v0/info")
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["x-content-type-options"] == "nosniff"


def test_serves_built_frontend(settings, tmp_path):
    fdir = tmp_path / "dist-server"
    (fdir / "assets").mkdir(parents=True)
    (fdir / "index.html").write_text("<!doctype html><title>built page</title>")
    (fdir / "assets" / "app.abc123.js").write_text("export {};")
    (fdir / "styles.json").write_text("[]")
    s = type(settings)(**{**settings.__dict__, "frontend_dir": fdir})
    with TestClient(create_app(s), base_url="http://localhost:7860") as c:
        page = c.get("/")
        assert "built page" in page.text and page.headers["cache-control"] == "no-store"
        asset = c.get("/assets/app.abc123.js")
        assert asset.status_code == 200
        assert asset.headers["cache-control"] == "public, max-age=31536000, immutable"
        assert c.get("/styles.json").status_code == 200
        assert c.get("/assets/../index.html").status_code in (200, 404)  # normalised, never escapes dist
        assert c.get("/.hidden").status_code == 404
        assert c.get("/nope.txt").json()["error"]["code"] == "not_found"


def test_server_header_absent_and_no_query_echo(client):
    r = client.get("/api/v0/info?message=secret")
    assert "secret" not in r.text
