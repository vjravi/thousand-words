"""`tw` command line.

G1: a message is read ONLY from stdin or an interactive prompt, never from argv (argv shows up in `ps`,
shell history and container logs). No option takes message text. The message is held in memory only for
hashing and is never printed, logged or written.
"""

from __future__ import annotations

import argparse
import logging
import os
import shutil
import sys
import time
from pathlib import Path

from tw_server import __version__
from tw_server.config import ConfigError, Settings, apply_thread_env

EXIT_UNAVAILABLE = 2
HASH_HELP = "use this message_hash (64 hex) instead of reading a message from stdin"

LOG_CONFIG = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {
        "stderr": {"class": "logging.StreamHandler", "formatter": "plain", "stream": "ext://sys.stderr"}
    },
    "loggers": {
        "tw": {"handlers": ["stderr"], "level": "INFO", "propagate": False},
        "uvicorn": {"handlers": ["stderr"], "level": "INFO", "propagate": False},
        "uvicorn.error": {"level": "INFO"},
        # Access log disabled: it would contain client addresses and paths.
        "uvicorn.access": {"handlers": [], "level": "CRITICAL", "propagate": False},
    },
}


def _die(msg: str, code: int = 1) -> None:
    print(f"tw: {msg}", file=sys.stderr)
    raise SystemExit(code)


def _settings() -> Settings:
    try:
        return Settings.from_env()
    except ConfigError as exc:
        _die(str(exc))
        raise  # unreachable


def read_message() -> str:
    """Read the message from stdin (pipe) or an interactive prompt. Never echoes it back."""
    if sys.stdin.isatty():
        print("Type your message, then press Ctrl-D (Ctrl-Z Enter on Windows):", file=sys.stderr)
    raw = sys.stdin.buffer.read()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        _die("the message on stdin is not valid UTF-8")
    if sys.stdin.isatty() and text.endswith("\n"):
        text = text[:-1]  # the Enter before Ctrl-D is not part of the message
    return text


def _binding(settings: Settings):
    apply_thread_env(settings.threads)  # before tw_engine (and torch) is imported
    from tw_server.engine_binding import EngineBinding

    try:
        return EngineBinding.load(settings.engine_module)
    except ImportError:
        _die(f"engine module '{settings.engine_module}' is not installed")
        raise


def _resolve_hash(args, binding) -> str:
    if args.hash:
        h = args.hash.strip().lower()
        if len(h) != 64 or any(c not in "0123456789abcdef" for c in h):
            _die("--hash must be 64 hex characters")
        return h
    msg = read_message()
    if not msg.strip():
        _die("empty message")
    h = binding.message_hash(msg)
    del msg
    return h


# ------------------------------------------------------------------ commands


def cmd_serve(args) -> None:
    settings = _settings()
    host = args.host or settings.host
    port = args.port or settings.port
    if host not in ("127.0.0.1", "localhost", "::1") and not os.environ.get("TW_IN_CONTAINER"):
        print(
            f"tw: warning: listening on {host}; anyone who can reach this address can use the server",
            file=sys.stderr,
        )
    apply_thread_env(settings.threads)
    import uvicorn

    from tw_server.app import create_app, frontend_present

    settings = Settings.from_env(host=host, port=port)
    app = create_app(settings)
    if not frontend_present(settings):
        print("tw: note: frontend/dist/server not found; serving a placeholder page", file=sys.stderr)
    shown = "localhost" if os.environ.get("TW_IN_CONTAINER") else host
    print(f"tw: open http://{shown}:{port}", file=sys.stderr)
    uvicorn.run(
        app,
        host=host,
        port=port,
        access_log=False,
        log_config=LOG_CONFIG,
        proxy_headers=False,
        server_header=False,
        timeout_graceful_shutdown=20,
    )


def cmd_hash(args) -> None:
    binding = _binding(_settings())
    print(_resolve_hash(argparse.Namespace(hash=None), binding))


def _render(args, kind: str) -> None:
    settings = _settings()
    binding = _binding(settings)
    if args.style not in binding.style_ids:
        _die(f"unknown style; choose one of: {', '.join(sorted(binding.style_ids))}")
    mh = _resolve_hash(args, binding)
    from tw_server import files as F
    from tw_server.engine_binding import OUTPUTS_BY_KIND, import_engine_class

    rk = binding.render_key_hex(mh, args.style)
    out_root = Path(args.out) if args.out else settings.output_dir
    dest = F.cache_dir(out_root, binding.engine_version, rk)
    wanted = OUTPUTS_BY_KIND[kind]
    if all((dest / n).is_file() for n in wanted) and not args.force:
        _report(dest, wanted, cached=True)
        return
    import importlib

    root = importlib.import_module(settings.engine_module)
    Engine = import_engine_class(settings.engine_module)
    engine = Engine(settings.weights_dir, threads=settings.threads)

    def progress(stage: str, step: int, steps: int) -> None:
        if not args.quiet:
            print(f"\r{stage:>8} {step}/{steps}   ", end="", file=sys.stderr, flush=True)

    tmp = F.tmp_dir(out_root, binding.engine_version, f"cli-{os.getpid()}")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        engine.load(progress=progress)
        if kind == "print" and (dest / "base.png").is_file():
            shutil.copyfile(dest / "base.png", tmp / "base.png")
        t0 = time.monotonic()
        if kind == "preview":
            result = {"base.png": engine.render_base(mh, args.style, tmp, progress, lambda: False)}
        else:
            result = engine.render_print(mh, args.style, tmp, progress, lambda: False)
        if not args.quiet:
            print(f"\rdone in {time.monotonic() - t0:.1f} s" + " " * 20, file=sys.stderr)
        dest.mkdir(parents=True, exist_ok=True)
        for name, path in result.items():
            src = Path(path)
            if name not in OUTPUTS_BY_KIND["preview"] + OUTPUTS_BY_KIND["print"] or not src.is_file():
                continue
            if src.parent.resolve() == tmp.resolve():
                os.replace(src, dest / name)
            else:
                shutil.copyfile(src, dest / name)
    except root.EngineError as exc:
        _die(f"render failed: {getattr(exc, 'code', 'internal')}")
    except KeyboardInterrupt:
        _die("cancelled", 130)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    _report(dest, wanted, cached=False)


def _report(dest: Path, names: tuple[str, ...], cached: bool) -> None:
    from tw_server import files as F

    if cached:
        print("tw: already rendered (cached)", file=sys.stderr)
    for n in names:
        p = dest / n
        print(f"{F.sha256_file(p)}  {p}")


def cmd_preview(args) -> None:
    _render(args, "preview")


def cmd_render(args) -> None:
    _render(args, "print")


def cmd_verify(args) -> None:
    """Check that a PNG was made from the message on stdin (or --hash): compares tw:message_hash."""
    from tw_server import files as F

    settings = _settings()
    binding = _binding(settings)
    path = Path(args.file)
    try:
        meta = F.png_text_chunks(path)
    except (OSError, ValueError):
        _die("cannot read PNG metadata from that file")
    embedded = meta.get("tw:message_hash")
    if not embedded:
        _die("file has no tw:message_hash metadata (not a Thousand Words PNG?)")
    mh = _resolve_hash(args, binding)
    if embedded.lower() != mh:
        print("NO MATCH: this image was not made from that message.")
        raise SystemExit(1)
    print(
        f"MATCH: message hash {mh[:8]}… style={meta.get('tw:style', '?')} "
        f"engine={meta.get('tw:engine', '?')} canonical={meta.get('tw:canonical', '?')}"
    )
    if args.rerender:
        style = meta.get("tw:style")
        if not style:
            _die("file has no tw:style metadata; cannot re-render")
        print(
            "Re-rendering to compare bytes is not available yet (needs `tw verify-engine`).", file=sys.stderr
        )
        raise SystemExit(EXIT_UNAVAILABLE)


def cmd_prune(args) -> None:
    settings = _settings()
    root = Path(args.out) if args.out else settings.output_dir
    if not root.is_dir():
        print(f"tw: nothing to prune ({root} does not exist)", file=sys.stderr)
        return
    current = None
    if args.other_engines:
        current = _binding(settings).engine_version
    cutoff = time.time() - args.older_than_days * 86400 if args.older_than_days is not None else None
    victims: list[Path] = []
    for ev_dir in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")):
        if current is not None and ev_dir.name != current:
            victims.append(ev_dir)
            continue
        for d in sorted(ev_dir.iterdir()):
            if not d.is_dir():
                continue
            if d.name.startswith(".tmp-"):
                victims.append(d)  # leftovers from an interrupted render
            elif cutoff is not None and d.stat().st_mtime < cutoff:
                victims.append(d)
    for v in victims:
        print(("deleting " if args.yes else "would delete ") + str(v))
        if args.yes:
            shutil.rmtree(v, ignore_errors=True)
    if victims and not args.yes:
        print("tw: dry run; add --yes to delete", file=sys.stderr)


def cmd_not_available(name: str):
    def run(args) -> None:
        _die(
            f"`tw {name}` is not available yet: the engine does not support it in this version.",
            EXIT_UNAVAILABLE,
        )

    return run


# ------------------------------------------------------------------ parser


class _Parser(argparse.ArgumentParser):
    """Never echo unexpected argv back: it may be a message someone typed as an argument (G1)."""

    def error(self, message: str):  # type: ignore[override]
        if "unrecognized arguments" in message:
            message = "unexpected arguments. Messages are read from stdin or a prompt, never from arguments."
        elif "invalid choice" in message:
            message = "unknown command or choice. See `tw --help`."
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


def build_parser() -> argparse.ArgumentParser:
    p = _Parser(
        prog="tw",
        description="Thousand Words. Messages are read from stdin or a prompt only, never from arguments.",
    )
    p.add_argument("--version", action="version", version=f"tw {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("serve", help="run the local web app (default 127.0.0.1:7860)")
    s.add_argument("--host", default=None)
    s.add_argument("--port", type=int, default=None)
    s.set_defaults(func=cmd_serve)

    s = sub.add_parser("hash", help="print the message hash of the message on stdin")
    s.set_defaults(func=cmd_hash)

    for name, func, helptext in (
        ("preview", cmd_preview, "render the base image (message on stdin, or --hash)"),
        ("render", cmd_render, "render print files: PNG + PDF sheets (message on stdin, or --hash)"),
    ):
        s = sub.add_parser(name, help=helptext)
        s.add_argument("--style", required=True)
        s.add_argument("--hash", default=None, help=HASH_HELP)
        s.add_argument("--out", default=None, help="output root (default: TW_OUTPUT_DIR or ./output)")
        s.add_argument("--force", action="store_true", help="render even if cached")
        s.add_argument("--quiet", action="store_true")
        s.set_defaults(func=func)

    s = sub.add_parser("verify", help="check a PNG against the message on stdin (or --hash)")
    s.add_argument("file")
    s.add_argument("--hash", default=None, help=HASH_HELP)
    s.add_argument("--rerender", action="store_true", help="also re-render and compare bytes")
    s.set_defaults(func=cmd_verify)

    s = sub.add_parser("prune", help="delete leftover temp dirs and, optionally, old outputs")
    s.add_argument("--out", default=None)
    s.add_argument("--other-engines", action="store_true", help="delete outputs of other engine versions")
    s.add_argument("--older-than-days", type=float, default=None)
    s.add_argument("--yes", action="store_true", help="actually delete (default is a dry run)")
    s.set_defaults(func=cmd_prune)

    for name, helptext in (
        ("verify-engine", "render the golden set and check this machine is canonical"),
        ("fetch-weights", "download and SHA-256-verify the model weights"),
        ("templates", "render the style template images (release workflow)"),
    ):
        s = sub.add_parser(name, help=helptext + " (not yet available)")
        s.set_defaults(func=cmd_not_available(name))
    return p


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.WARNING, format="tw: %(levelname)s %(name)s: %(message)s")
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
