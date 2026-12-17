"""API v0 endpoints with strict validation (docs/architecture/api-contract.md).

Privacy by schema: exactly four request fields; anything else (e.g. "message") is a 400. Request bodies are
never logged. Responses never echo message_hash (only hash8).
"""

from __future__ import annotations

import json
import logging
import platform
import re
from typing import Any

from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response

from tw_server import API_VERSION, __version__
from tw_server.engine_binding import PREVIEW_OUTPUTS, PRINT_OUTPUTS
from tw_server.jobs import JobManager, Unavailable

log = logging.getLogger("tw.api")

MAX_BODY = 1024
HASH_RE = re.compile(r"^[0-9a-f]{64}$")
JOB_ID_RE = re.compile(r"^[0-9a-f]{32}$")
REQUIRED_FIELDS = frozenset({"kind", "message_hash", "style_id", "engine_version"})
KINDS = frozenset({"preview", "print"})
ALLOWED_FILE_NAMES = frozenset(PREVIEW_OUTPUTS + PRINT_OUTPUTS)

JSON_HEADERS = {"Cache-Control": "no-store"}


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, retry_after_s: int | None = None) -> None:
        super().__init__(message)
        self.status, self.code, self.message, self.retry_after_s = status, code, message, retry_after_s


def json_response(data: Any, status: int = 200, headers: dict[str, str] | None = None) -> JSONResponse:
    h = dict(JSON_HEADERS)
    if headers:
        h.update(headers)
    return JSONResponse(data, status_code=status, headers=h)


def error_response(status: int, code: str, message: str, retry_after_s: int | None = None) -> JSONResponse:
    err: dict[str, Any] = {"code": code, "message": message}
    headers = {}
    if retry_after_s is not None:
        err["retry_after_s"] = retry_after_s
        headers["Retry-After"] = str(retry_after_s)
    return json_response({"error": err}, status, headers)


def _manager(request: Request) -> JobManager:
    return request.app.state.jobs


# ------------------------------------------------------------------ validation


async def _read_body(request: Request) -> bytes:
    ctype = request.headers.get("content-type", "")
    if ctype.split(";", 1)[0].strip().lower() != "application/json":
        raise ApiError(415, "unsupported_media_type", "Content-Type must be application/json.")
    clen = request.headers.get("content-length")
    if clen is not None:
        try:
            if int(clen) > MAX_BODY:
                raise ApiError(413, "too_large", "Request body is larger than 1024 bytes.")
        except ValueError as exc:
            raise ApiError(400, "invalid_request", "Bad Content-Length.") from exc
    body = bytearray()
    async for chunk in request.stream():  # enforce the cap even without/with a lying Content-Length
        body += chunk
        if len(body) > MAX_BODY:
            raise ApiError(413, "too_large", "Request body is larger than 1024 bytes.")
    return bytes(body)


def _no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise ValueError("duplicate key")
        out[k] = v
    return out


def parse_job_request(body: bytes, engine_version: str, style_ids: frozenset[str]) -> dict[str, str]:
    """Validate a POST /jobs body. Error messages name fields but never echo values."""
    try:
        data = json.loads(body.decode("utf-8"), object_pairs_hook=_no_duplicates)
    except (UnicodeDecodeError, ValueError) as exc:
        raise ApiError(400, "invalid_request", "Body must be a UTF-8 JSON object.") from exc
    if not isinstance(data, dict):
        raise ApiError(400, "invalid_request", "Body must be a JSON object.")
    keys = set(data)
    if keys - REQUIRED_FIELDS:
        raise ApiError(
            400,
            "invalid_request",
            "Unknown field(s) in request. Only kind, message_hash, style_id and engine_version are accepted.",
        )
    if REQUIRED_FIELDS - keys:
        raise ApiError(
            400, "invalid_request", "Missing field(s): " + ", ".join(sorted(REQUIRED_FIELDS - keys))
        )
    if not all(isinstance(data[k], str) for k in REQUIRED_FIELDS):
        raise ApiError(400, "invalid_request", "All fields must be strings.")
    if data["kind"] not in KINDS:
        raise ApiError(400, "invalid_request", "kind must be 'preview' or 'print'.")
    if not HASH_RE.match(data["message_hash"]):
        raise ApiError(400, "invalid_request", "message_hash must be 64 lowercase hex characters.")
    if data["engine_version"] != engine_version:
        raise ApiError(
            409, "engine_mismatch", "This server runs a different engine version. Reload the page."
        )
    if data["style_id"] not in style_ids:
        raise ApiError(400, "unknown_style", "Unknown style_id for this engine.")
    return {k: data[k] for k in REQUIRED_FIELDS}


# ------------------------------------------------------------------ endpoints


async def health(request: Request) -> Response:
    return json_response({"status": "ok"})


def _platform() -> str:
    m = platform.machine().lower()
    arch = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}.get(m, m)
    return f"{platform.system().lower()}/{arch}"


async def info(request: Request) -> Response:
    jm = _manager(request)
    b = jm.binding
    s = jm.settings
    return json_response(
        {
            "api": API_VERSION,
            "app_version": __version__,
            "mode": s.mode,
            "engine_version": b.engine_version,
            "hash_scheme": b.hash_scheme,
            "platform": _platform(),
            "canonical": jm.canonical_label,
            "styles": [{"id": st["id"], "name": st["name"]} for st in b.styles],
            "outputs": {"preview": list(PREVIEW_OUTPUTS), "print": list(PRINT_OUTPUTS)},
            "weights": {
                "state": jm.weights_state,
                "progress": jm.weights_progress,
                "bytes_done": None,
                "bytes_total": None,
            },
            "worker": {"state": jm.worker_state},
            "queue": jm.queue_counts(),
            "limits": None,
            "links": {"model_license": "/licenses/MODEL_LICENSE.txt", "source": s.source_url},
        }
    )


async def create_job(request: Request) -> Response:
    jm = _manager(request)
    body = await _read_body(request)
    req = parse_job_request(body, jm.binding.engine_version, jm.binding.style_ids)
    # Admission hook: no-op in local mode. A future hosted mode adds rate limits here (ADR-0006 D7, parked).
    try:
        job, created = jm.submit(req["kind"], req["message_hash"], req["style_id"])
    except Unavailable as exc:
        status = 500 if exc.code == "internal" else 503
        raise ApiError(status, exc.code, exc.message, exc.retry_after_s) from None
    if created:
        return json_response(job, 202, {"Location": f"/api/v0/jobs/{job['id']}"})
    return json_response(job, 200)


def _job_id(request: Request) -> str:
    job_id = request.path_params["job_id"]
    if not JOB_ID_RE.match(job_id):
        raise ApiError(404, "not_found", "Unknown or expired job.")
    return job_id


async def get_job(request: Request) -> Response:
    job = _manager(request).get_public(_job_id(request))
    if job is None:
        raise ApiError(404, "not_found", "Unknown or expired job.")
    return json_response(job)


async def cancel_job(request: Request) -> Response:
    job = _manager(request).cancel(_job_id(request))
    if job is None:
        raise ApiError(404, "not_found", "Unknown or expired job.")
    return json_response(job)


async def get_file(request: Request) -> Response:
    job_id = _job_id(request)
    name = request.path_params["name"]
    if name not in ALLOWED_FILE_NAMES:
        raise ApiError(404, "not_found", "Unknown file.")
    found = _manager(request).file_path(job_id, name)
    if found is None:
        raise ApiError(404, "not_found", "Unknown or expired file.")
    path, entry = found
    disposition = "inline" if request.query_params.get("inline") == "1" else "attachment"
    return FileResponse(
        path,
        media_type="application/pdf" if entry["format"] == "pdf" else "image/png",
        headers={
            "Content-Disposition": f'{disposition}; filename="{entry["download_name"]}"',
            "Cache-Control": "private, max-age=3600, immutable",
            "ETag": f'"{entry["sha256"]}"',
        },
    )
