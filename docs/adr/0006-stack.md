# ADR-0006: Stack, job model, API, Docker layout, repo layout, CI and HF Space

- Status: Accepted with owner amendments (2026-12-16):
  - No Hugging Face Space in v1 (Docker/Gradio Spaces need HF PRO, $9/mo) — D7 parked.
  - OQ-8: Apple Silicon (linux/arm64) MUST reproduce amd64 output byte-for-byte; "non-canonical on Mac" is
    rejected. Model/runtime choice (ADR-0005) must satisfy this; the repo carries a platform-reproducibility note.
  - OQ-9: PNG (canonical) + byte-reproducible PDF — yes. OQ-13: Apache-2.0; no Stability Community License models.
  - Local port 7860.
  - **No GitHub Pages** (owner, 2026-12-16): drop the `static` frontend build target, the Pages workflow and
    the Pages deploy. Only the `server` build (local app) ships; template images go in the README/Release.
- Date: 2026-12-16
- Deciders: owner, architect (T-04)
- Related: ADR-0001 (CPU diffusion), ADR-0002 (hash only), ADR-0004 (print), ADR-0005 (model, pending),
  ADR-0007 (local-first), determinism.md, hashing-spec.md, api-contract.md, ui-spec.md (v2 + OQ-17)

Naming: the product is "Thousand Words" (working name, OQ-15); older docs say "Hashprint". Package and
command names below (`tw`, `tw_engine`, `tw_server`, `TW_*`) are placeholders and get renamed with OQ-15.
The frozen domain-separation string `hashprint/hp1/...` in hashing-spec does **not** change with the name.

## Context
Settled constraints (owner, 2026-12-16): open source, local-first, distributed as one Docker image on GHCR
(`docker compose up`, open localhost); a static GitHub Pages demo site with no rendering; a free Hugging Face
Docker Space running the same image. CPU diffusion (model in ADR-0005). Preview = one base diffusion render of
the chosen style, cached by `render_key`; print = the same base upscaled 4× plus sheet layout and hash strip.
Style grid and hero images are pre-rendered templates per ENGINE_VERSION. Hashing happens in the browser; the
server only ever receives `message_hash` + `style_id`. Local server binds 127.0.0.1. No payments or accounts,
and no paid services.

The diffusion stack (PyTorch, diffusers, Real-ESRGAN-style upscalers) is Python. Renders take tens of seconds
to minutes (NFR-3), so the UI needs an async job model with progress and cancellation. The one image must run
in three places: a user's laptop (amd64 or Apple Silicon), CI, and an HF Space (2 vCPU / 16 GB, x86_64).

### Facts checked for this ADR (all on 2026-12-16)
| Fact | Source |
|---|---|
| HF CPU Basic: 2 vCPU, 16 GB RAM, 50 GB **non-persistent** disk, free hourly | https://huggingface.co/docs/hub/spaces-overview , https://huggingface.co/docs/hub/spaces-gpus |
| **"creating a new Space that runs on compute (Gradio or Docker) requires a paid plan"** (PRO for personal accounts). Static Spaces stay free. Free accounts can still host up to 2 Gradio Spaces on ZeroGPU | same two pages |
| HF PRO costs $9/month | https://huggingface.co/pricing |
| Free CPU Basic Spaces sleep after 48 h without use and restart when someone visits | https://huggingface.co/docs/hub/spaces-gpus#sleep-time |
| Docker Space: default `app_port` 7860, container runs as **UID 1000**, disk is lost on restart, `/data` is not available at build time. Outbound traffic only on ports 80/443/8080 | https://huggingface.co/docs/hub/spaces-sdks-docker , spaces-overview#networking |
| The platform sets `OMP_NUM_THREADS` and `CPU_CORES`. A Space variable named `OMP_NUM_THREADS` stops the Space from starting | spaces-overview#built-in-environment-variables |
| GitHub standard runners are "free and unlimited on public repositories". ubuntu x64 and arm64 (`ubuntu-24.04-arm`) both have 4 CPU, 16 GB RAM, 14 GB SSD | https://docs.github.com/en/actions/reference/runners/github-hosted-runners |
| Actions: 6 h per job, 10 GB cache per repo, 20 concurrent jobs on the Free plan | https://docs.github.com/en/actions/reference/limits |
| GHCR: "Container image storage and bandwidth for the Container registry is currently free" (with at least one month's notice before any change) | https://docs.github.com/en/billing/concepts/product-billing/github-packages |
| Pages: site ≤ 1 GB, soft limit 100 GB/month bandwidth, deploy timeout 10 min. The limits page doesn't mention custom response headers, so CSP must go in a `<meta>` tag | https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits |
| Space Grotesk, Inter and JetBrains Mono are all SIL OFL 1.1 | https://github.com/floriankarsten/space-grotesk , https://github.com/rsms/inter/blob/master/LICENSE.txt , https://github.com/JetBrains/JetBrainsMono |
| OFL 1.1: fonts "may be bundled, redistributed and/or sold with any software". Copyright notice and license must go with them. A changed font (subset or format conversion) may not use a Reserved Font Name | https://openfontlicense.org/open-font-license-official-text/ |
| Starlette and Uvicorn are BSD-3-Clause | https://raw.githubusercontent.com/encode/starlette/master/LICENSE.md , https://pypi.org/project/uvicorn/ |
| CreativeML OpenRAIL-M (2022-08-22): use restrictions (para 5 / Attachment A) must be passed on to anyone who gets the Model. "Complementary Material" (source code) is exempt from that flow-down. Licensor claims no rights in Output | https://raw.githubusercontent.com/CompVis/stable-diffusion/main/LICENSE |
| CreativeML OpenRAIL++-M (2022-11-24): same structure; para 4 "does not apply to the use of Complementary Material"; hosting as SaaS is allowed with the restrictions passed on. The primary HF copy returned 401, so this was checked against a third-party copy | https://open.windriver.com/info/uni-license-list/licenses/bigscience-open-rail-m2.html |
| Stability AI Community License (updated 2024-07-05): commercial use only below **US$1M annual revenue**, commercial users must register, "Powered by Stability AI" notice required, outputs may not be used to train foundation models | https://stability.ai/community-license-agreement |
| `huggingface.co/stabilityai/stable-diffusion-2-1` returns 401, and HF forum users report the SD 2.x repos were removed | https://discuss.huggingface.co/t/error-404-https-huggingface-co-stabilityai-stable-diffusion-2/170425 |

## Decision

### D1 — Engine and server: Python 3.12, Starlette + Uvicorn, one worker subprocess
- **Language:** Python 3.12 for both the engine and the server. The diffusion and upscaler ecosystem is Python,
  and one runtime keeps the image small. The browser implements only hashing (JS); the Python engine holds the
  reference implementation.
- **HTTP:** Starlette (routing, StaticFiles, TestClient) on Uvicorn (both BSD-3). There is no FastAPI or
  pydantic: the API has five endpoints and hand-written strict validation is clearer. This is a reversible
  choice. FastAPI would be acceptable later because the API contract, not the framework, is the commitment.
- **Process model:** one server process (asyncio) plus **one long-lived render worker subprocess**
  (`multiprocessing` with the `spawn` start method). The worker loads the model once and renders one job at a
  time. The server talks to it through a pipe.
  - Why a subprocess and not a thread: if the kernel OOM-kills the worker (likely on 8–16 GB machines), the
    server survives. It reports `out_of_memory` (UI copy C-82) instead of the whole container dying (C-80), then
    respawns the worker. It also allows a hard kill if cooperative cancellation hangs, and it gives the
    deterministic engine a clean process state (thread pools, RNG, flags) separate from the server.
- **Job queue:** an in-memory FIFO, **one job running at a time** in every mode. Jobs are not persisted: a
  container restart drops the queue, but cached outputs on disk remain. Identical requests are deduplicated:
  if a job with the same `(kind, render_key)` is queued or running, the server returns that job. If the
  outputs are already cached, it returns a `succeeded` job at once.
- **Job kinds:** `preview` produces the base image (diffusion at native resolution) and caches it under
  `render_key`. `print` reuses the cached base, or renders it first if missing (same pixels either way, because
  the base is deterministic), then upscales, lays out the sheets and encodes them.
- **Progress:** the client **polls** `GET /api/v0/jobs/{id}`: every 1 s while running, every 3–5 s while
  queued. The job reports `stage`, `step/steps` and `queue_position`. Polling was chosen over SSE because it
  passes the HF reverse proxy without buffering problems, has no long-lived connections to count against rate
  limits, and needs no reconnect logic. SSE can be added later without breaking v0.
- **Cancellation:** `DELETE /api/v0/jobs/{id}`. A queued job is removed at once. A running job gets a cancel
  flag that the engine checks at every diffusion step (scheduler step callback) and between upscaler tiles.
  The job ends as `cancelled` within one step. If the worker hasn't stopped after 30 s, the server kills and
  respawns it. Partial outputs are deleted; a finished base stays cached. In Space mode, a job whose client
  has stopped polling for 180 s is cancelled as abandoned. The 180 s allows for background-tab timer
  throttling. Local mode never auto-cancels.
- **CLI (FR-9):** `tw serve | render | preview | hash | verify | verify-engine | fetch-weights | templates | prune`,
  using the same engine. **A message is read only from stdin or an interactive prompt, never from argv**,
  because argv appears in `ps`, shell history and container logs (G1).

### D2 — Frontend: plain HTML/CSS/JS (ES modules), no framework, a stdlib build script
- **No framework, no bundler, no npm runtime dependencies.** It is one page with about 17 states. Vanilla ES
  modules and the DOM are enough, give the smallest attack and supply-chain surface for a privacy-critical text
  field, and load without a toolchain (contributors can open `dist/static/index.html`). The canvas design
  (`docs/design/canvas/Main.dc.html`) is a visual reference only and is re-implemented, not copied.
- **Modules:** `hash.js` (hp1 canonicalization + Web Crypto SHA-256 only; shared with the tests),
  `api.js` (the only module that does network calls; it can send only `{message_hash, style_id,
  engine_version, kind}`), `state.js`, `ui/*.js`.
- **Build:** `frontend/build.py` (Python stdlib, deterministic) turns `frontend/src` into two outputs from one
  source:
  - `dist/server/`: baked into the Docker image and served by the server in both `local` and `space` mode.
    The page asks for the mode at runtime via `GET /api/v0/info`.
  - `dist/static/`: the GitHub Pages demo site. Rendering is replaced by the "Run it yourself" / gallery
    variant (ui-spec §4), and site-only pages (gallery, install, verify) are added.
  
  The build writes `<meta name="tw-variant" content="server|static">`, copies `styles.json` and the template
  image index generated from the current engine manifest, fingerprints asset file names (content hash) for
  caching, and adds the CSP. Pages has no custom headers, so the static variant uses a `<meta>` CSP with
  `connect-src 'none'`. The server sends CSP as a header, including `frame-ancestors 'none'`.
- **Fonts:** self-host Space Grotesk, Inter and JetBrains Mono (all OFL-1.1, verified above). Use the
  **upstream-released WOFF2 files unmodified**: we do not subset or convert, so the Reserved Font Name clause
  never applies. Ship each `OFL.txt` next to the fonts, list them in THIRD_PARTY.md with source URL, version and
  SHA-256, and use `font-display: swap`. No Google Fonts or CDN requests (G1/G10). These are **UI fonts only**.
  The hash-strip font is part of ENGINE_VERSION, is vendored under `engine/` and is chosen in T-08 (JetBrains
  Mono is an eligible candidate).
- **Tooling:** Node is a dev/test-only dependency (unit tests of `hash.js` against `tests/vectors/hp1.json`,
  Playwright e2e and a11y checks). It is never needed to build or run the app.

### D3 — API contract v0
Full contract: [docs/architecture/api-contract.md](../architecture/api-contract.md). In summary:
- `GET /api/v0/info`, `POST /api/v0/jobs`, `GET /api/v0/jobs/{id}`, `DELETE /api/v0/jobs/{id}`,
  `GET /api/v0/jobs/{id}/files/{name}`, `GET /api/v0/health`, plus static assets and `/templates/...`.
- Job states are `queued → running → succeeded | failed | cancelled` (with a transient `cancelling`).
  Errors use one JSON shape with a stable `code`. 429 and 503 responses carry `Retry-After`.
- **Privacy by schema:** request bodies are at most 1 KiB, `Content-Type: application/json` is required, and
  **unknown fields are rejected** (400). A client that accidentally adds a `message` field fails loudly instead
  of leaking quietly. `message_hash` must match `^[0-9a-f]{64}$`.
- `engine_version` in the request is an assertion. If it differs from the server's engine, the server returns
  409, so the UI never shows a render from a different engine than the one it displayed.
- Rate-limit hooks are a no-op locally and active when `TW_MODE=space` (see D7).
- Local hardening: `Host` header allow-list (`localhost`, `127.0.0.1`, `[::1]` + port) against DNS rebinding.
  No CORS headers, so cross-origin POSTs fail the preflight. `Cache-Control: no-store` on the page. Uvicorn
  access log is off, and the app logs no request bodies or client IPs.

### D4 — Docker layout
- **Base image:** official `python:3.12-slim` (Debian), **pinned by digest** in the Dockerfile
  (`FROM python:3.12-slim-<codename>@sha256:…`) for both `linux/amd64` and `linux/arm64`. The digest is
  recorded in the engine manifest. Debian packages are installed from `snapshot.debian.org` at a pinned
  timestamp, or avoided entirely: the runtime needs only libc, and fonts are vendored.
- **Multi-stage build:** a `builder` stage creates `/opt/venv` with
  `pip install --require-hashes --no-deps -r engine/requirements.lock -r backend/requirements.lock`.
  Torch comes from the official CPU wheel index. Both locks are generated with `uv pip compile
  --generate-hashes`. The `runtime` stage copies the venv, `tw_engine`, `tw_server`, `frontend/dist/server`
  and `templates/<ENGINE_VERSION>/`. **No weights in the GHCR image.** Expected size is about 2–3 GB
  (torch CPU); S-1 measures it.
- **Two lock files:** `engine/requirements.lock` covers everything that can touch pixels (torch, diffusers,
  numpy, Pillow, zlib via Pillow, the upscaler, safetensors…). `backend/requirements.lock` covers the server
  only (starlette, uvicorn, anyio…). CI fails if the backend lock would change any version in the engine lock.
  A server dependency bump therefore does **not** force a new ENGINE_VERSION.
- **Engine fingerprint:** CI computes `engine_fingerprint = SHA-256(engine source tree + engine lock + base
  image digest + arch + env flags)` and compares it with the current manifest. A mismatch on a release fails
  the build until ENGINE_VERSION is bumped. An app release (UI or server fix) may ship with the same
  ENGINE_VERSION only if this fingerprint is unchanged. The canonical identity is therefore the **engine
  manifest plus base digest**, which golden tests prove, not the outer app image digest.
- **Non-root:** user `user`, **UID/GID 1000** (matches the HF Space requirement), `WORKDIR /home/user/app`.
  Every `COPY` uses `--chown`. No `chown -R` layers.
- **Threads:** the thread count is a property of ENGINE_VERSION (`threads` in the manifest; default proposal
  4, confirmed by S-1/T-02 because it may affect reduction order and therefore bytes). The image sets
  `TW_THREADS`. Before importing torch, the worker **overwrites** `OMP_NUM_THREADS`, `MKL_NUM_THREADS`,
  `OPENBLAS_NUM_THREADS` and `NUMEXPR_NUM_THREADS` with it and calls `torch.set_num_threads(N)` and
  `torch.set_num_interop_threads(1)`. The value never comes from the host CPU count. HF sets its own
  `OMP_NUM_THREADS`, which is why the worker overrides inside the process instead of trusting the
  environment. Also set as image ENV: `MKL_CBWR=COMPATIBLE` and the oneDNN ISA cap from determinism.md
  (values from T-02). Running 4 threads on HF's 2 vCPUs oversubscribes and is slower, but stays
  byte-identical.
- **Port:** the app listens on `0.0.0.0:7860` *inside* the container (7860 is the HF default, so the image needs
  no change there). Locally, compose publishes **`127.0.0.1:7860:7860`**, so nothing outside the machine can
  reach it (G10). The URL users open is `http://localhost:7860`.
- **Weights cache:** a named volume `tw-weights` → `/home/user/.cache/tw/weights`. On first start the server
  comes up immediately, `/api/v0/info` reports `weights.state = downloading` with progress (UI state S16 /
  C-86), and the worker downloads each file listed in the manifest to `*.part`. It verifies **SHA-256 against
  the manifest**, then renames atomically. A mismatch deletes the file and reports `weights_corrupt`. The worker
  re-checks SHA-256 at every load (G2). The manifest lists **several source URLs per file** (official repo at a
  pinned commit, then mirrors); **identity is the SHA-256, not the URL**. This matters because the SD 2.x
  repos have disappeared from HF (see facts table). `tw fetch-weights --from DIR` supports offline or manual
  installs.
- **Outputs:** bind mount `./output` → `/output`. Files are content-addressed:
  `/output/<ENGINE_VERSION>/<render_key[0:16]>/{base.png, screen.png, sheet-8x10.png, sheet-10x12.png, …}`.
  Download names are friendly (`tw_<hash8>_<style>_<engine>_8x10.png`, set via Content-Disposition). If the
  host UID isn't 1000, Linux users may hit permission errors on `./output`. The server checks writability at
  startup and prints a fix (`user: "${UID}:${GID}"` override in compose). Docker Desktop (macOS/Windows) is
  not affected.
- **First-run self-check:** after weights are verified, the worker runs one golden render (`verify-engine
  --quick`, 1 preview golden) **in the background at lowest priority**. User jobs go first. The result is cached
  per (image digest, CPU model) in the weights volume. Until it passes, outputs are marked
  `canonical: unknown` in API and file metadata. If it fails, they are marked `canonical: false` and never
  claimed as canonical (determinism.md). The strip itself is unchanged.
- **Compose file shape** (root `compose.yaml`, owner backend-engineer):
  ```yaml
  services:
    app:
      image: ghcr.io/<owner>/<repo>:engine-<ENGINE_VERSION>@sha256:<digest>
      # platform: linux/amd64     # ← only if OQ-8 resolves to "Apple Silicon runs amd64 under Rosetta"
      ports: ["127.0.0.1:7860:7860"]
      environment: { TW_MODE: local }
      volumes:
        - tw-weights:/home/user/.cache/tw/weights
        - ./output:/output
      init: true
      stop_grace_period: 30s
  volumes:
    tw-weights: {}
  ```
- **Multi-arch (OQ-8), recommendation:** **linux/amd64 is the only canonical target for v1.** The image is
  also published for linux/arm64 (built natively on the free `ubuntu-24.04-arm` runner, no QEMU), because a
  slow or blocked first experience on Apple Silicon would hurt adoption more than a label does. T-02 decides
  between:
  - (a) amd64 under Docker Desktop's Rosetta emulation reproduces the amd64 goldens byte-exactly within NFR-3.
    Then compose pins `platform: linux/amd64` and Macs are canonical; arm64 stays as a fallback.
  - (b) native arm64 is self-consistent across Apple M-series and Graviton but differs from amd64. Then arm64
    outputs are labelled **non-canonical** (metadata and UI note "made on Apple Silicon — reproducible on this
    kind of machine; the reference image is made on x86_64"). We do **not** keep a second golden set as
    "canonical", because "same message ⇒ same image" must mean one image.
  - (c) neither works. Then arm64 is non-canonical preview-only, and the docs recommend amd64 hardware for
    final prints.
  
  The engine manifest has `goldens` keyed by platform (`linux/amd64` required, `linux/arm64` optional and
  informational) so CI can track arm64 drift either way.

### D5 — Repository and package layout
```
compose.yaml                     backend-engineer — what users run
engine/                          ml-engineer
  pyproject.toml                 package tw_engine (src layout)
  requirements.lock              pixel-affecting deps, hashed
  src/tw_engine/
    hashing.py                   hp1 reference: canonicalize, message_hash, render_key, seeds
    styles/                      style templates + vocab (part of ENGINE_VERSION)
    pipeline/                    diffuse (base), upscale, layout (strip), encode (PNG/PDF)
    weights.py  manifest.py  verify.py
  assets/fonts/                  strip font(s) + OFL, checksummed (T-08)
  versions/<ENGINE_VERSION>.json immutable manifests, one per released engine, never edited
backend/                         backend-engineer
  pyproject.toml                 package tw_server; console script `tw`
  requirements.lock              server-only deps, hashed
  src/tw_server/  app.py  api.py  jobs.py  worker.py  ratelimit.py  cleanup.py  cli.py  config.py
frontend/                        frontend-engineer
  src/  index.html  css/  js/  assets/fonts/ (+ OFL.txt each)
  site/                          static-demo-only pages (gallery, install, verify)
  build.py                       → dist/server, dist/static
tests/                           tester (golden/ owned by ml-engineer)
  vectors/hp1.json  golden/<ENGINE_VERSION>.json  unit/  js/  integration/  e2e/  privacy/
infra/                           backend-engineer
  docker/Dockerfile              build context = repo root
  space/README.md.tmpl  space/Dockerfile.tmpl   HF Space repo contents (generated)
  scripts/                       engine-fingerprint, lock check, template packaging
.github/workflows/               backend-engineer (CI config lives here because GitHub requires it)
THIRD_PARTY.md  LICENSE  NOTICE  MODEL_LICENSES/   repo root, owner project-manager / architect
```
- **Engine versions:** `ENGINE_VERSION` is semver-like (`1.0.0`). Released versions are reproduced from their
  **git tag `engine-<ver>` + the retained GHCR image** (never deleted). The repo head holds code for the current
  engine only, plus manifests for all versions. The manifest records: version, hash_scheme, base image digest
  per arch, engine lock SHA-256, engine fingerprint, threads, env flags, weights `[{name, sha256, bytes,
  license, urls[]}]`, scheduler config, steps, guidance, native resolution, upscaler + tiling, resize filter,
  strip font SHA-256 and layout constants, encoder settings, style ids + template SHA-256, goldens per platform,
  template list. Exact schema: follow-up task (architect, after ADR-0005).
- **Template images (OQ-17):** produced by `tw templates` in the canonical amd64 container during the release
  workflow, from demo hashes (`"hashprint demo 1".."4"` × each style, plus the "one character" demo pair).
  Their SHA-256s go into the manifest, so they double as goldens. **They are not committed to git**. They are
  attached to the GitHub Release `engine-<ver>`, and both the Docker build and the Pages build download and
  hash-verify them. Display derivatives (downscaled for the grid) are made by `frontend/build.py`; these are
  UI assets and not part of ENGINE_VERSION. Expected size is about 50 images per engine version, a few MB
  as display derivatives.
- **Golden expectations** (`tests/golden/<ver>.json`) hold hashes only. Reference PNGs live as release assets
  for visual diffing when a test fails.

### D6 — CI on GitHub Actions (free standard runners, public repo)
All workflows default to `permissions: contents: read`; jobs that need more request it explicitly. Agents
write these configs, but only the owner publishes (G8).

| Workflow | Trigger | Runner | What it does |
|---|---|---|---|
| `ci.yml` | PR, push to main | `ubuntu-24.04` | Lint, Python unit tests, JS unit tests (`hash.js` vs `tests/vectors/hp1.json`), Python vs JS cross-impl vectors, lock-overlap check, frontend build, privacy-leak tests (tests/privacy: no message in requests/logs/storage, unknown-field rejection), Playwright e2e against the server with a **stub engine** (no weights) |
| `engine.yml` | PR/push touching `engine/**`, `infra/docker/**`, either lock, or `tests/golden/**` | `ubuntu-24.04` (amd64) | Build the image, restore weights from `actions/cache` (key = weights SHA-256s; about 5 GB of the 10 GB cap; downloaded and SHA-checked on a cache miss), **run the golden subset inside the built image** (≥ 3 (hash, style) pairs through the full pipeline + engine-fingerprint check). Required status check. Free-disk step first, because the runner SSD is 14 GB. On failure, uploads the diff images as a short-lived artifact |
| `engine-arm64.yml` | same paths, non-blocking | `ubuntu-24.04-arm` | Native arm64 build. Self-consistency (render twice, compare) plus comparison with the amd64 goldens. Informational until OQ-8 is decided |
| `release.yml` | `workflow_dispatch` only, environment `release` with **owner as required reviewer** | amd64 + arm64 | Full golden set + `tw templates`. Pushes the multi-arch image to GHCR as `engine-<ver>` and `app-<semver>`, with **build provenance attestation** (`actions/attest-build-provenance`, G7). Creates the GitHub Release with templates + reference PNGs. `packages: write`, `attestations: write`, `id-token: write` on this job only |
| `pages.yml` | `workflow_dispatch` (owner) | `ubuntu-24.04` | `frontend/build.py --variant static`, fetch and verify templates from the Release, deploy with `actions/deploy-pages`. `pages: write`, `id-token: write` |
| `space-sync.yml` | `workflow_dispatch`, environment `hf-space` (owner reviewer) | `ubuntu-24.04` | Renders `infra/space/*.tmpl` with the released image digest and pushes to the Space repo with a **fine-grained HF token scoped to that one Space** (environment secret `HF_TOKEN`) |

Time budget: the golden subset is about 3 full renders (≈ 3–10 min each on 4 vCPU, S-1 confirms). A full
release run of about 50 template renders fits well within the 6 h job limit. No paid runners and no
self-hosted runners.

### D7 — Hugging Face Space
**Blocking finding:** HF docs (checked 2026-12-16) say creating a Docker or Gradio Space "requires a paid plan"
(PRO, $9/month for a personal account). The CPU Basic hardware is free, but the plan isn't. A free live demo as
described in ADR-0007 / OQ-14 / FR-11 is therefore **not possible at $0** under current HF terms. This needs an
owner decision (Q1). Recommendation: **keep the design below and ship v1 without the Space** (Pages + videos
cover the demo; FR-11 already says the project must work without it). Turn the Space on only if the owner
approves $9/month (cost-model update by project-manager) or HF changes terms. Nothing else in this ADR depends
on the Space.

Design, if and when it is turned on:
- **Image:** the Space repo contains only `README.md` (`sdk: docker`, `app_port: 7860`, license and
  model-license notice) and a Dockerfile `FROM ghcr.io/<owner>/<repo>:engine-<ver>@sha256:<digest>` (the
  same image as local, pinned by digest), plus one step: `RUN tw fetch-weights --verify` (weights from the
  manifest URLs, SHA-256-checked). The weights are **baked in at Space build time**, so a wake-up doesn't need
  a 5 GB download. They can't go in `/data`, which isn't available at build and is paid. OpenRAIL-family
  licenses permit this redistribution if the license and use restrictions go with it. ADR-0005 must confirm
  for the chosen weights.
- **Mode:** `TW_MODE=space` turns on the rate limits, queue cap, TTL cleanup, abandonment cancel and HF
  variant copy. The Space must not set a variable named `OMP_NUM_THREADS` (reserved: it stops the Space). Our
  `TW_THREADS` is used instead (D4).
- **Queue:** 1 running job, **at most 5 waiting**. Beyond that, `503 queue_full` with `Retry-After` (C-85).
  At most 1 active job per client IP. Hard cap of 15 min per job → `failed: timeout`.
- **Per-IP rate limit (in memory, token bucket):** default **6 previews/hour and 2 print jobs/hour** per IP
  (env-tunable). Cache hits don't count. Over the limit → `429 rate_limited` + `Retry-After` (C-84). The client
  IP comes from the first `X-Forwarded-For` entry, which is trusted **only** in `space` mode. It is kept only as
  an HMAC with a per-process random salt, in memory, never logged, and dropped after 1 h idle.
- **Print files on the Space:** enabled by default (`TW_SPACE_PRINT=1`) but switchable off if S-1 shows the
  2-vCPU upscale is too slow (then the Space is preview-only and step 5 shows "Run it yourself"). Owner
  question Q-4 in the T-06 hand-off.
- **Retention (OQ-10):** outputs are deleted **1 h after the job finishes** (sweeper every 5 min), well under
  the 30-day maximum. The Space disk is wiped on every restart or sleep anyway. No persistent storage is
  attached.
- **Sleep and cold start:** the Space sleeps after 48 h without use. On wake: container start + model load from
  the baked weights (S-1 measures, expected < 1–2 min). While the worker is loading, `/api/v0/info` reports
  `worker.state = starting` and the UI shows C-94. The background self-check (D4) runs after user jobs.
- **Privacy:** the page is served from the Space itself, so hashing stays in the browser. Only `{kind,
  message_hash, style_id, engine_version}` is sent. HF's own proxy logs are outside our control; they see
  IPs and URLs, and URLs never contain the message (they don't contain the hash either: job ids are random).
- **Use restrictions:** the Space README and page footer link the model license and its use restrictions
  (OpenRAIL para 4 requires passing them on to users of a hosted service).

### D8 — Open questions resolved or recommended
- **OQ-4 (re-download): confirm OBSOLETE.** Local files belong to the user in `./output`, and anything can be
  re-rendered byte-identically from message + style + engine. The Space keeps files for 1 h only and promises
  no re-download; the UI says "download now, or re-make it any time".
- **OQ-9 (format): PNG is canonical, plus a PDF wrapper; sRGB only.**
  - PNG: 8-bit RGB, no alpha. `pHYs` = 11811 px/m (300 dpi). `sRGB` chunk (perceptual intent) plus the
    PNG-spec fallback `gAMA`/`cHRM` values, and no ICC profile. Fixed `tEXt` keys (`tw:message_hash`,
    `tw:style`, `tw:engine`, `tw:hash_scheme`, `tw:canonical`). No `tIME`. Fixed zlib level and filter
    strategy, with the zlib build pinned through the engine lock. The PNG is what goldens and `verify` compare.
  - PDF: one page of exactly 8×10 in / 10×12 in with the **same pixels** embedded losslessly (Flate). Fixed
    `/CreationDate`, `/ModDate`, `/ID` and `/Producer` (or omitted), and a deterministic object order. Also
    golden-hashed. Why both: print dialogs often ignore PNG dpi and "fit to page", while a PDF carries the
    physical page size, so "Actual size" printing is far more reliable for home users. The PNG stays the
    archival and verifiable artefact.
  - Downloads: per sheet, PNG + PDF, plus `screen.png` (the ui-spec mentions 1024 px; final size is set in
    T-08). No CMYK (home printers expect sRGB; CMYK conversion is printer-specific). Encoder settings are part
    of ENGINE_VERSION.
- **OQ-11 (trim set): keep the explicit 8-character set** of hashing-spec §1.3 (TAB, LF, VT, FF, CR, SPACE,
  NBSP, BOM) and do **not** use all `White_Space` characters. Reasons: it is short and easy to implement
  identically in JS and Python with no Unicode-version dependency, which matters because White_Space
  membership is a property table. Other leading or trailing invisible characters (U+2028, U+3000, U+200B…)
  stay in the message, and the confirm step makes them visible as `[U+…]` boxes (ui-spec C-33). The user is
  told rather than silently corrected. T-05 records this when freezing hp1. (Not an ENGINE_VERSION change; it
  is part of HASH_SCHEME `hp1` before freeze.)
- **OQ-13 (project license): recommend Apache-2.0** for code (the default). Compatibility:
  - CreativeML OpenRAIL-M and OpenRAIL++-M govern the **Model**. Our code is "Complementary Material" or an
    independent work and does not contain or ship the weights; they are downloaded at runtime. Apache-2.0 code
    is therefore compatible. Our obligation is to **pass the use restrictions on** to users: ship the model
    license text in the image (`/licenses/`) and repo (`MODEL_LICENSES/`), and link it from the README, the
    page footer and the Space. Where weights are redistributed (the Space image), the license goes with them.
  - Stability AI Community License (SD-Turbo, SDXL-Turbo): compatible with Apache-2.0 code, but it would
    impose on every user a **US$1M revenue cap, registration for commercial use, and a "Powered by Stability
    AI" notice**. That conflicts with "any user may use the output" (NFR-6, G6). **Recommendation for ADR-0005:
    prefer permissively licensed or OpenRAIL-family weights. Pick an SCL model only with explicit owner sign-off
    on those pass-through terms.**
  - Apache-2.0 over MIT for its explicit patent grant and NOTICE mechanism, which suit attribution to the many
    third-party components. Over GPL-3.0 because copyleft adds friction for the Docker image and for
    contributors without protecting anything we care about. Fonts (OFL-1.1) and BSD/Apache Python
    dependencies are all compatible with Apache-2.0 distribution.
  - Final call: T-11 (architect + project-manager), owner approves.

## Consequences (incl. effect on ENGINE_VERSION / HASH_SCHEME / cost / privacy)
- **ENGINE_VERSION:** no pixel change in itself (no engine exists yet). It **defines what ENGINE_VERSION
  covers** in practice: base image digest, engine lock, thread count, ISA/MKL flags, the strip font, and the PNG
  and PDF encoders all go into the manifest and the engine fingerprint. Server, UI and server-dependency
  changes do *not* bump it. A PDF encoder change *does*. The first version (`1.0.0`) is cut after ADR-0005,
  T-07 and T-08.
- **HASH_SCHEME:** unchanged (`hp1`). The recommendation to keep the explicit trim set is folded into T-05
  before the freeze.
- **Cost:** $0/month for GitHub (Actions standard runners on a public repo, GHCR, Pages, all verified).
  **The HF Docker Space now costs $9/month (PRO)**, which breaks the $0 target. It stays off unless the owner
  approves. The cost model needs an update (project-manager, T-09).
- **Privacy:** strengthened. The schema rejects unknown fields, bodies are capped, the CLI never takes the
  message in argv, access logs are off, job ids are random (URLs carry neither message nor hash), IPs on the
  Space are kept only as salted HMACs in memory, Space outputs are kept for 1 h, and a Host allow-list plus
  127.0.0.1 publishing protect the local server.
- **Determinism:** the thread count is pinned in the manifest and enforced in-process, independent of the host.
  The first-run self-check labels non-canonical machines. Only amd64 is canonical until T-02 / OQ-8.
- **Operational:** users download about 2–3 GB of image plus about 5 GB of weights on first run. The UI
  works during the download. Old engines are reproducible via retained images and git tags.
- **Ownership impacts (tasks filed via hand-off):** backend-engineer (server, worker, Dockerfile, compose,
  workflows), frontend-engineer (build.py, variants, fonts), ml-engineer (manifest fields, cancel hooks,
  encoders, templates command), tester (privacy and stub-engine e2e), project-manager (cost model: HF PRO;
  THIRD_PARTY/NOTICE).

## Alternatives considered
- **FastAPI** (OpenAPI for free, but pulls in pydantic and more dependencies for 5 endpoints); **stdlib
  `http.server`** (no async, so polling during a render and static file handling would need hand-rolled code);
  **Node/Go server + Python worker** (two runtimes in one image for no gain).
- **Render in a thread** instead of a subprocess: simpler, but one OOM kills the whole app and hung
  cancellations can't be forced.
- **SSE or WebSocket progress:** nicer, but proxy buffering on HF and connection accounting complicate rate
  limiting. Polling is enough at 1 Hz.
- **Persistent job queue (SQLite/Redis):** unnecessary. Renders are deterministic and cheap to redo, and
  queued jobs can be resubmitted.
- **Frontend framework (Svelte/Preact/React + Vite):** a build toolchain and npm supply chain around a
  privacy-critical text field, for a single page. Rejected for v1.
- **Weights baked into the GHCR image:** a much larger image (7–10 GB) on every pull, redistribution of weights
  under our registry, and a re-download of everything on every app release. Rejected; baking is used only in
  the Space build.
- **Separate canonical goldens per arch:** would mean two different "true" images for the same message.
  Rejected; arm64 is canonical only if it matches amd64 byte-for-byte.
- **HF Gradio Space on ZeroGPU (free):** GPU output can't be the CPU canonical base, and it is not the same
  image. At most it could be a labelled non-canonical teaser. Not recommended.
- **GPL-3.0 / MIT** for the project license: see D8.
