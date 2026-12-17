# API contract v0 (owner: architect · status: DRAFT, with ADR-0006 Proposed)

The contract between the single page (`frontend/`) and the server (`backend/`, Starlette) inside the Docker
image. The same contract applies in `local` and `space` mode. The GitHub Pages build (`static` variant) never
calls it. Any breaking change goes to `/api/v1/` and needs architect sign-off. Additive optional response
fields are allowed in v0.

## 0. Rules for every endpoint
- **Never** accepted anywhere: message text, or any part of it. The server receives only `message_hash`
  (64 lowercase hex), `style_id`, `engine_version` and `kind`.
- Request bodies: `Content-Type: application/json` is required (otherwise 415), at most **1024 bytes**
  (otherwise 413), UTF-8 JSON object, and **unknown fields are rejected with 400 `invalid_request`**.
- No query strings carry user data. Job ids are random 128-bit values (32 hex), not derived from the hash.
- Responses: `Content-Type: application/json; charset=utf-8`, `Cache-Control: no-store` (files: see §5).
- Local mode: the `Host` header must be `localhost`, `127.0.0.1` or `[::1]` (any port). Otherwise 421
  `bad_host`. No CORS headers in any mode.
- The server logs no request bodies, no client IPs, and no access lines (Uvicorn `access_log=False`). App logs
  may contain job id, kind, style_id, state, timings and error codes. They never contain `message_hash`, IPs
  or the message.
- Timestamps: RFC 3339 UTC strings. Durations in seconds (number).

## 1. Error shape (all 4xx/5xx and failed jobs)
```json
{ "error": { "code": "rate_limited", "message": "Human-readable English, no user data.", "retry_after_s": 1260 } }
```
`retry_after_s` is present only when meaningful, and the HTTP `Retry-After` header is set too.

| HTTP | code | When | UI copy |
|---|---|---|---|
| 400 | `invalid_request` | Malformed JSON, unknown field, bad `message_hash` format, bad `kind` | C-81 (dev bug) |
| 400 | `unknown_style` | `style_id` not in this engine | C-81 |
| 404 | `not_found` | Unknown or expired job id or file name | C-81 (Space: "files expired, make them again") |
| 409 | `engine_mismatch` | Request `engine_version` ≠ server engine | Reload page |
| 413 | `too_large` | Body > 1024 bytes | — |
| 415 | `unsupported_media_type` | Not JSON | — |
| 421 | `bad_host` | Host header not allowed (local) | — |
| 429 | `rate_limited` | Space per-IP limit, or one active job per IP | C-84 |
| 503 | `weights_not_ready` | Weights downloading or not verified | C-86 |
| 503 | `queue_full` | Space: 5 jobs already waiting | C-85 |
| 503 | `worker_starting` | Worker (re)loading the model | C-94 |
| 500 | `internal` | Anything unexpected | C-81 |

Job failure codes (in `job.error.code`, HTTP 200 on GET): `out_of_memory` (worker killed by SIGKILL / OOM,
C-82), `timeout` (Space 15 min cap), `weights_corrupt`, `worker_crashed`, `internal`.

## 2. `GET /api/v0/info`
What the page needs at load and while weights download. Poll every 2 s while `weights.state != "ready"`.
```json
{
  "api": "v0",
  "app_version": "0.1.0",
  "mode": "local",                          // "local" | "space"
  "engine_version": "1.0.0",
  "hash_scheme": "hp1",
  "platform": "linux/amd64",
  "canonical": "unknown",                   // "yes" | "no" | "unknown" (self-check result, see ADR-0006 D4)
  "styles": [ { "id": "flow-field", "name": "Flow Field" } ],
  "outputs": {
    "preview": ["base.png"],
    "print":   ["screen.png", "sheet-8x10.png", "sheet-10x12.png", "sheet-8x10.pdf", "sheet-10x12.pdf"]
  },
  "weights": { "state": "downloading", "progress": 0.42, "bytes_done": 2100000000, "bytes_total": 5000000000 },
                                             // state: "missing" | "downloading" | "verifying" | "ready" | "error"
  "worker":  { "state": "ready" },          // "starting" | "ready" | "busy" | "restarting"
  "queue":   { "running": 1, "waiting": 2, "max_waiting": 5 },
  "limits":  { "print_enabled": true, "preview_per_hour": 6, "print_per_hour": 2, "files_ttl_s": 3600 },
                                             // limits: null in local mode
  "links":   { "model_license": "/licenses/MODEL_LICENSE.txt", "source": "https://github.com/<owner>/<repo>" }
}
```
`styles` come from the engine manifest. The frontend also ships `styles.json` from the same manifest and
warns if `engine_version` differs from its build (stale cached page).
(`//` comments in examples are explanatory only and are not part of the JSON.)

## 3. `POST /api/v0/jobs` — start (or join) a preview or print job
Request: exactly these four fields.
```json
{ "kind": "preview", "message_hash": "9f2c1a07…64 hex…", "style_id": "flow-field", "engine_version": "1.0.0" }
```
- `kind`: `"preview"` (base image only) | `"print"` (base, from cache or rendered, + upscale + sheets).
- The server computes `render_key` (hashing-spec §3). The client never sends it.
- **Dedup:** if a job with the same `(kind, render_key)` is `queued` or `running`, the server returns that job
  (200). If all outputs of `kind` are cached on disk, it returns a new job already `succeeded` (200). A cache
  hit doesn't count against rate limits.
- Otherwise it enqueues and returns **202** with the job (§4) and `Location: /api/v0/jobs/{id}`.
- Space mode, checked in order: weights/worker ready → per-IP active-job limit → per-IP rate bucket for
  `kind` → queue capacity. A rejection consumes no token.

## 4. Job object — `GET /api/v0/jobs/{id}`
```json
{
  "id": "3f9c0d6e8a1b4c2d9e7f6a5b4c3d2e1f",
  "kind": "print",
  "state": "running",                       // see state machine below
  "style_id": "flow-field",
  "engine_version": "1.0.0",
  "hash8": "9f2c1a07",                      // first 8 hex, for labels (C-24, C-56); the full hash isn't echoed
  "queue_position": null,                   // 1-based while queued (C-95), else null
  "stage": "upscaling",                     // "preparing" | "diffusing" | "upscaling" | "layout" | "encoding"
  "step": 3, "steps": 8,                    // within the stage; null if not determinate
  "progress": 0.55,                         // 0..1 overall estimate
  "eta_s": 70,                              // estimate, may be null
  "created_at": "2026-12-16T10:00:00Z", "started_at": "2026-12-16T10:00:04Z", "finished_at": null,
  "canonical": "unknown",                   // stamped when the job finishes: "yes" | "no" | "unknown"
  "error": null,                            // { "code": "...", "message": "..." } when state = failed
  "files": []                               // filled when succeeded, see §5
}
```
Stage → UI copy: `preparing` C-50, `diffusing` C-51 (step i of n), `upscaling` C-52, `layout` C-53,
`encoding` C-54. A preview job goes through `preparing → diffusing → encoding` only.

**State machine**
```
queued ──► running ──► succeeded
  │           │  └───► failed
  │           └─(DELETE)─► cancelling ──► cancelled
  └─(DELETE / abandoned)────────────────► cancelled
```
- Terminal states: `succeeded`, `failed`, `cancelled`. Terminal jobs stay readable until their files expire
  (local: while the server runs; Space: 1 h). After that the job id returns 404.
- **Polling:** clients poll every 1 s while `running` or `cancelling`, and every 3 s while `queued` (5 s if
  `queue_position > 3`). They stop on a terminal state. In Space mode a non-terminal job that isn't polled for
  180 s is cancelled (`abandoned`). Local mode never does this.

## 5. Files — `GET /api/v0/jobs/{id}/files/{name}`
`files` entries in a succeeded job:
```json
{ "name": "sheet-8x10.png", "format": "png", "width": 2400, "height": 3000, "dpi": 300,
  "bytes": 9876543, "sha256": "…", "url": "/api/v0/jobs/3f9c…/files/sheet-8x10.png",
  "download_name": "tw_9f2c1a07_flow-field_1.0.0_8x10.png" }
```
- Names: `base.png` (preview; native resolution), `screen.png`, `sheet-8x10.png`, `sheet-10x12.png`,
  `sheet-8x10.pdf`, `sheet-10x12.pdf`. Exact sizes are fixed by the engine manifest (ADR-0004, T-08).
- Response: the bytes, unchanged (no re-encoding, no gzip of PNG/PDF), `Content-Type` image/png or
  application/pdf, `Content-Disposition: attachment; filename="<download_name>"` (`inline` if
  `?inline=1`, used by the preview `<img>`), `Cache-Control: private, max-age=3600, immutable`, `ETag` =
  sha256. Contents are deterministic, so caching is safe.
- `sha256` lets the UI and tests check integrity, and matches the golden hash for golden inputs.

## 6. `DELETE /api/v0/jobs/{id}` — cancel
- `queued` → `cancelled` immediately. `running` → `cancelling`, then `cancelled` within one diffusion step or
  upscale tile (≤ 30 s, otherwise the worker is killed and respawned). Terminal states are unchanged.
- Response 200 with the job object. Idempotent. A finished base stays cached even if the print part is
  cancelled. Partial outputs are deleted.
- In Space mode the random job id is the only capability: whoever holds it can cancel. There are no accounts.

## 7. `GET /api/v0/health`
`200 {"status":"ok"}` once the HTTP server is up, even while weights download. Used by the Docker
`HEALTHCHECK` and by HF. Readiness is in `/info`.

## 8. Static routes (no API semantics)
- `GET /` → `index.html` with `Cache-Control: no-store`, the CSP header
  (`default-src 'self'; connect-src 'self'; img-src 'self' blob: data:; font-src 'self'; style-src 'self';
  script-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'`), `Referrer-Policy:
  no-referrer`, `X-Content-Type-Options: nosniff`, and `Permissions-Policy` denying everything unused.
- `GET /assets/<content-hashed-name>` → `Cache-Control: public, max-age=31536000, immutable`.
- `GET /templates/<ENGINE_VERSION>/<file>` → pre-rendered template images (OQ-17), immutable.
- `GET /licenses/<file>` → license texts (project, model, fonts).

## 9. Rate-limiting hooks (implemented as one middleware + one admission function)
| Setting (env) | local default | space default | Meaning |
|---|---|---|---|
| `TW_MODE` | `local` | `space` | Turns on the rows below and `X-Forwarded-For` trust |
| `TW_QUEUE_MAX_WAITING` | unlimited | 5 | Waiting jobs before `queue_full` |
| `TW_MAX_ACTIVE_PER_IP` | off | 1 | Non-terminal jobs per client |
| `TW_RATE_PREVIEW_PER_HOUR` | off | 6 | Token bucket per client IP |
| `TW_RATE_PRINT_PER_HOUR` | off | 2 | Token bucket per client IP |
| `TW_SPACE_PRINT` | — | 1 | 0 = Space is preview-only (`limits.print_enabled=false`; `print` → 400 `invalid_request`) |
| `TW_JOB_TIMEOUT_S` | off | 900 | Hard cap per job → `failed: timeout` |
| `TW_FILES_TTL_S` | off (kept) | 3600 | Delete outputs N s after finish (OQ-10 max 30 days) |
| `TW_ABANDON_S` | off | 180 | Cancel unpolled jobs |

Client identity in space mode = HMAC-SHA256(per-process random salt, first `X-Forwarded-For` address),
kept in memory only, evicted 1 h after last use, never logged or written to disk.

## 10. Versioning
- The path prefix `/api/v0/` and `info.api` identify the contract version. The frontend build pins the API
  version it speaks and shows C-81 plus a reload hint on mismatch.
- This contract has no effect on ENGINE_VERSION or HASH_SCHEME. It references both but changes neither.
