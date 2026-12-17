"""CLI: message only via stdin, never argv; stubs; prune; verify (G1, ADR-0006 D1)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

import fakes
from tw_server.cli import build_parser

BACKEND = Path(__file__).resolve().parents[1]
SENTINEL = "SENTINEL-cli-4411 hello"


def run_tw(args, stdin: str = "", env_extra=None, tmp_path: Path | None = None):
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(BACKEND / "src"), str(BACKEND / "tests")])
    env["TW_ENGINE_MODULE"] = "fakes"
    if tmp_path is not None:
        env["TW_OUTPUT_DIR"] = str(tmp_path / "out")
        env["TW_WEIGHTS_DIR"] = str(tmp_path / "w")
    env.update(env_extra or {})
    return subprocess.run(
        [sys.executable, "-m", "tw_server", *args],
        input=stdin.encode(),
        capture_output=True,
        env=env,
        timeout=60,
    )


def test_no_option_accepts_message_text():
    parser = build_parser()
    for action in parser._subparsers._group_actions:  # noqa: SLF001
        for name, sub in action.choices.items():
            opts = {o for a in sub._actions for o in a.option_strings}  # noqa: SLF001
            assert not any("message" in o or o in ("-m", "--text", "--msg") for o in opts), name
            positionals = [a.dest for a in sub._actions if not a.option_strings and a.dest != "help"]
            assert positionals in ([], ["file"]), name


def test_hash_from_stdin(tmp_path):
    r = run_tw(["hash"], stdin=SENTINEL + "\n", tmp_path=tmp_path)
    assert r.returncode == 0, r.stderr
    assert r.stdout.decode().strip() == fakes.message_hash(SENTINEL)
    assert b"SENTINEL-cli" not in r.stdout + r.stderr


def test_message_in_argv_is_refused(tmp_path):
    r = run_tw(["hash", SENTINEL], tmp_path=tmp_path)
    assert r.returncode == 2
    assert b"SENTINEL-cli" not in r.stdout + r.stderr  # argparse must not echo it back
    r = run_tw([SENTINEL], tmp_path=tmp_path)
    assert r.returncode == 2 and b"SENTINEL-cli" not in r.stdout + r.stderr


def test_preview_and_render_from_stdin(tmp_path):
    r = run_tw(["preview", "--style", "flow-field", "--quiet"], stdin=SENTINEL, tmp_path=tmp_path)
    assert r.returncode == 0, r.stderr
    out = r.stdout.decode()
    assert "base.png" in out
    assert b"SENTINEL-cli" not in r.stdout + r.stderr
    r = run_tw(["render", "--style", "flow-field", "--quiet"], stdin=SENTINEL, tmp_path=tmp_path)
    assert r.returncode == 0, r.stderr
    assert "sheet-10x12.pdf" in r.stdout.decode()
    files = list((tmp_path / "out").rglob("*"))
    assert not [f for f in files if ".tmp-" in str(f)]
    for f in files:
        if f.is_file():
            assert b"SENTINEL-cli" not in f.read_bytes()
    # cached second time
    r = run_tw(["preview", "--style", "flow-field"], stdin=SENTINEL, tmp_path=tmp_path)
    assert b"cached" in r.stderr


def test_verify(tmp_path):
    run_tw(["preview", "--style", "flow-field", "--quiet"], stdin=SENTINEL, tmp_path=tmp_path)
    png = next((tmp_path / "out").rglob("base.png"))
    ok = run_tw(["verify", str(png)], stdin=SENTINEL, tmp_path=tmp_path)
    assert ok.returncode == 0 and b"MATCH" in ok.stdout
    bad = run_tw(["verify", str(png)], stdin="another message", tmp_path=tmp_path)
    assert bad.returncode == 1 and b"NO MATCH" in bad.stdout


def test_prune_dry_run_then_yes(tmp_path):
    tmpdir = tmp_path / "out" / "0.0.0-fake" / ".tmp-deadbeef"
    tmpdir.mkdir(parents=True)
    old = tmp_path / "out" / "0.9.0" / "abcdabcdabcdabcd"
    old.mkdir(parents=True)
    r = run_tw(["prune", "--other-engines"], tmp_path=tmp_path)
    assert r.returncode == 0 and tmpdir.exists() and old.exists()
    assert b"would delete" in r.stdout
    r = run_tw(["prune", "--other-engines", "--yes"], tmp_path=tmp_path)
    assert r.returncode == 0 and not tmpdir.exists() and not old.parent.exists()


@pytest.mark.parametrize("cmd", ["verify-engine", "fetch-weights", "templates"])
def test_stub_commands(cmd, tmp_path):
    r = run_tw([cmd], tmp_path=tmp_path)
    assert r.returncode == 2
    assert b"not available yet" in r.stderr


def test_space_mode_refused(tmp_path):
    r = run_tw(["serve"], env_extra={"TW_MODE": "space"}, tmp_path=tmp_path)
    assert r.returncode != 0 and b"not available in v1" in r.stderr
