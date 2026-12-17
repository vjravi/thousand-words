from __future__ import annotations

import hashlib
import time
from pathlib import Path

import pytest
from starlette.testclient import TestClient

import fakes
from tw_server.app import create_app
from tw_server.config import Settings

BASE_URL = "http://localhost:7860"


def client_hash(message: str) -> str:
    """Stands in for the browser's hp1 hashing: the server only ever sees the result."""
    return fakes.message_hash(message)


def hash_of(i: int) -> str:
    return hashlib.sha256(f"test-{i}".encode()).hexdigest()


def job_body(message_hash: str, style_id: str = "flow-field", kind: str = "preview", **extra) -> dict:
    body = {
        "kind": kind,
        "message_hash": message_hash,
        "style_id": style_id,
        "engine_version": fakes.ENGINE_VERSION,
    }
    body.update(extra)
    return body


@pytest.fixture
def settings(tmp_path: Path, monkeypatch) -> Settings:
    monkeypatch.setenv("TW_FAKE_CALL_LOG", str(tmp_path / "calls.log"))
    monkeypatch.setenv("TW_FAKE_STEP_S", "0.01")
    monkeypatch.setenv("TW_FAKE_STEPS", "4")
    return Settings(
        output_dir=tmp_path / "output",
        weights_dir=tmp_path / "weights",
        frontend_dir=tmp_path / "no-frontend",
        licenses_dir=tmp_path / "no-licenses",
        engine_module="fakes",
        cancel_kill_s=1.5,
        threads=1,
    )


def wait_ready(c: TestClient, timeout: float = 20.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if c.get("/api/v0/info").json()["worker"]["state"] == "ready":
            return
        time.sleep(0.05)
    raise AssertionError("worker never became ready")


def wait_job(c: TestClient, job_id: str, states=("succeeded", "failed", "cancelled"), timeout=20.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = c.get(f"/api/v0/jobs/{job_id}").json()
        if job["state"] in states:
            return job
        time.sleep(0.02)
    raise AssertionError(f"job {job_id} stuck in {job['state']}")


@pytest.fixture
def client(settings: Settings):
    app = create_app(settings)
    with TestClient(app, base_url=BASE_URL) as c:
        wait_ready(c)
        yield c


@pytest.fixture
def calls(settings: Settings, tmp_path: Path):
    def read() -> list[str]:
        p = tmp_path / "calls.log"
        return p.read_text().splitlines() if p.exists() else []

    return read
