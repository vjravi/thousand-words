"""Shared fixtures. Tests reference guardrails/requirements: G1 privacy, G2 determinism, OQ-5/9/11/17."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from tw_engine import Engine
from tw_engine.hashing import message_hash

ENGINE_DIR = Path(__file__).resolve().parents[1]
REPO_GOLDEN_DIR = Path(os.environ.get("TW_GOLDEN_DIR", ENGINE_DIR.parent / "tests" / "golden"))
CANONICAL_ENV = os.environ.get("TW_CANONICAL_ENV") == "1"

DEMO1 = message_hash("hashprint demo 1")


def never() -> bool:
    return False


class Recorder:
    def __init__(self) -> None:
        self.events: list[tuple[str, int, int]] = []

    def __call__(self, stage: str, step: int, steps: int) -> None:
        self.events.append((stage, step, steps))


@pytest.fixture(scope="session")
def engine(tmp_path_factory) -> Engine:
    e = Engine(tmp_path_factory.mktemp("weights"), threads=4)
    e.load()
    return e


@pytest.fixture(scope="session")
def print_set(engine, tmp_path_factory) -> dict[str, Path]:
    """One full print render shared by the format/size tests (it is the slow part)."""
    out = tmp_path_factory.mktemp("print")
    return engine.render_print(DEMO1, "stained-glass", out, Recorder(), never)
