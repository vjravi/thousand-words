"""Starlette application: API v0 + static page, Host allow-list, security headers, no CORS, no access log."""

from __future__ import annotations

import contextlib
import logging
from pathlib import Path

from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from tw_server import api
from tw_server.config import Settings
from tw_server.engine_binding import EngineBinding
from tw_server.jobs import JobManager

log = logging.getLogger("tw.app")

CSP = (
    "default-src 'self'; connect-src 'self'; img-src 'self' blob: data:; font-src 'self'; style-src 'self'; "
    "script-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
)
PERMISSIONS_POLICY = (
    "accelerometer=(), autoplay=(), camera=(), clipboard-read=(), display-capture=(), encrypted-media=(), "
    "fullscreen=(), geolocation=(), gyroscope=(), hid=(), magnetometer=(), microphone=(), midi=(), "
    "payment=(), publickey-credentials-get=(), screen-wake-lock=(), serial=(), usb=(), xr-spatial-tracking=()"
)
SECURITY_HEADERS = [
    (b"content-security-policy", CSP.encode()),
    (b"referrer-policy", b"no-referrer"),
    (b"x-content-type-options", b"nosniff"),
    (b"permissions-policy", PERMISSIONS_POLICY.encode()),
    (b"cross-origin-opener-policy", b"same-origin"),
    (b"cross-origin-resource-policy", b"same-origin"),
]

PLACEHOLDER_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Thousand Words</title>
<meta name="viewport" content="width=device-width, initial-scale=1"></head>
<body><h1>Thousand Words</h1>
<p>The server is running, but the web page has not been built into this installation yet
(frontend/dist/server is missing).</p>
<p>The API is available at <a href="/api/v0/info">/api/v0/info</a>.</p>
</body></html>
"""


def host_allowed(host_header: str, allowed: tuple[str, ...]) -> bool:
    """Accept `name` or `name:port` where name is in the allow-list (DNS-rebinding defence)."""
    h = host_header.strip().lower()
    if not h:
        return False
    if h.startswith("["):  # IPv6 literal, e.g. [::1]:7860
        end = h.find("]")
        if end == -1:
            return False
        name, rest = h[: end + 1], h[end + 1 :]
        if rest and not (rest.startswith(":") and rest[1:].isdigit()):
            return False
    else:
        name, _, port = h.partition(":")
        if port and not port.isdigit():
            return False
    return name in allowed


class SecurityMiddleware:
    """Pure ASGI: Host allow-list (421) + security headers on every HTTP response."""

    def __init__(self, app: ASGIApp, allowed_hosts: tuple[str, ...]) -> None:
        self.app = app
        self.allowed_hosts = allowed_hosts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        host = ""
        for k, v in scope.get("headers", []):
            if k == b"host":
                host = v.decode("latin-1")
                break
        if not host_allowed(host, self.allowed_hosts):
            resp = api.error_response(421, "bad_host", "Host not allowed. Open http://localhost:7860.")
            await self._with_headers(resp)(scope, receive, send)
            return
        await self._with_headers(self.app)(scope, receive, send)

    @staticmethod
    def _with_headers(app: ASGIApp) -> ASGIApp:
        async def wrapped(scope: Scope, receive: Receive, send: Send) -> None:
            async def send_wrapper(message: Message) -> None:
                if message["type"] == "http.response.start":
                    existing = {k.lower() for k, _ in message.get("headers", [])}
                    headers = list(message.get("headers", []))
                    headers += [(k, v) for k, v in SECURITY_HEADERS if k not in existing]
                    message["headers"] = headers
                await send(message)

            await app(scope, receive, send_wrapper)

        return wrapped


class CachedStatic(StaticFiles):
    def __init__(self, *args, cache_control: str, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.cache_control = cache_control

    def file_response(self, *args, **kwargs) -> Response:
        resp = super().file_response(*args, **kwargs)
        resp.headers["Cache-Control"] = self.cache_control
        return resp


def _page_routes(settings: Settings) -> list:
    fdir = settings.frontend_dir
    index = fdir / "index.html"

    async def page(request: Request) -> Response:
        headers = {"Cache-Control": "no-store"}
        if index.is_file():
            return FileResponse(index, media_type="text/html; charset=utf-8", headers=headers)
        return HTMLResponse(PLACEHOLDER_HTML, headers=headers)

    async def root_file(request: Request) -> Response:
        # Top-level files of dist/server (e.g. styles.json, favicon). No slashes possible in {name}.
        name = request.path_params["name"]
        p = fdir / name
        if name.startswith(".") or not p.is_file():
            raise HTTPException(404)
        return FileResponse(p, headers={"Cache-Control": "no-cache"})

    routes: list = [Route("/", page), Route("/index.html", page)]
    year = "public, max-age=31536000, immutable"
    if (fdir / "assets").is_dir():
        routes.append(Mount("/assets", CachedStatic(directory=fdir / "assets", cache_control=year)))
    if settings.templates_dir and settings.templates_dir.is_dir():
        routes.append(Mount("/templates", CachedStatic(directory=settings.templates_dir, cache_control=year)))
    if settings.licenses_dir.is_dir():
        routes.append(
            Mount("/licenses", CachedStatic(directory=settings.licenses_dir, cache_control="no-cache"))
        )
    routes.append(Route("/{name:str}", root_file))
    return routes


async def _api_error(request: Request, exc: Exception) -> Response:
    assert isinstance(exc, api.ApiError)
    return api.error_response(exc.status, exc.code, exc.message, exc.retry_after_s)


async def _http_error(request: Request, exc: Exception) -> Response:
    assert isinstance(exc, HTTPException)
    if exc.status_code == 404:
        return api.error_response(404, "not_found", "Not found.")
    if exc.status_code == 405:
        return api.error_response(405, "invalid_request", "Method not allowed.")
    return api.error_response(exc.status_code, "invalid_request", "Bad request.")


async def _internal_error(request: Request, exc: Exception) -> Response:
    # Log the exception type only: messages/tracebacks could carry request data.
    log.error("unhandled %s on %s %s", type(exc).__name__, request.method, request.url.path)
    return api.error_response(500, "internal", "Unexpected server error.")


def create_app(settings: Settings | None = None, binding: EngineBinding | None = None) -> Starlette:
    settings = settings or Settings.from_env()
    binding = binding or EngineBinding.load(settings.engine_module)

    @contextlib.asynccontextmanager
    async def lifespan(app: Starlette):
        jm = JobManager(settings, binding)
        app.state.jobs = jm
        jm.start()
        log.info(
            "engine %s (%s), %d styles, output=%s",
            binding.engine_version,
            binding.hash_scheme,
            len(binding.styles),
            settings.output_dir,
        )
        try:
            yield
        finally:
            jm.stop()

    api_routes = [
        Route("/api/v0/health", api.health, methods=["GET"]),
        Route("/api/v0/info", api.info, methods=["GET"]),
        Route("/api/v0/jobs", api.create_job, methods=["POST"]),
        Route("/api/v0/jobs/{job_id:str}", api.get_job, methods=["GET"]),
        Route("/api/v0/jobs/{job_id:str}", api.cancel_job, methods=["DELETE"]),
        Route("/api/v0/jobs/{job_id:str}/files/{name:str}", api.get_file, methods=["GET"]),
    ]
    app = Starlette(
        routes=api_routes + _page_routes(settings),
        exception_handlers={api.ApiError: _api_error, HTTPException: _http_error, Exception: _internal_error},
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.binding = binding
    # No CORSMiddleware on purpose: cross-origin requests must fail the browser preflight.
    return SecurityMiddleware(app, settings.allowed_hosts)  # type: ignore[return-value]


def frontend_present(settings: Settings) -> bool:
    return (Path(settings.frontend_dir) / "index.html").is_file()
