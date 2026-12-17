# T-04 hand-off — ADR-0006 stack (architect)

Status: ready for review (backlog T-04 → `review`). ADR-0006 is **Proposed**; only the owner can accept it.

## What changed
- `docs/adr/0006-stack.md` (new): D1 Python 3.12 + Starlette/Uvicorn, one render-worker subprocess,
  in-memory FIFO with one job at a time, polling, cooperative cancel with a hard-kill fallback. D2 plain
  HTML/CSS/JS with a stdlib `build.py` producing two outputs (`server`, `static`), and self-hosted OFL fonts
  unmodified. D3 API summary. D4 Docker: digest-pinned `python:3.12-slim`, two hashed lock files, engine
  fingerprint, UID 1000, threads pinned in-process, port 7860 published on 127.0.0.1, weights volume with
  SHA-256 and multi-source URLs, first-run self-check, compose shape, multi-arch / OQ-8 options. D5 repo
  layout, engine manifests, templates as release assets. D6 GitHub Actions workflows and permissions.
  D7 HF Space design (and the paid-plan finding). D8 OQ-4/9/11/13.
- `docs/architecture/api-contract.md` (new): API v0. Endpoints, JSON shapes, job state machine, error
  codes mapped to UI copy ids, file naming, headers/CSP, rate-limit settings table.
- `docs/architecture/system-overview.md`: rewritten to match ADR-0006.
- `docs/architecture/model-selection.md`: notes on SD 2.x repo removal, Stability Community License terms, and
  HF limits.
- `docs/architecture/determinism.md`: notes on in-process thread pinning, engine fingerprint, and OQ-8 options.
- `docs/project/backlog.md`: T-04 → review.

## How to verify
- Every external fact in the ADR's facts table has a URL, checked 2026-12-16. Spot-check the HF paid-plan line
  at https://huggingface.co/docs/hub/spaces-overview#hardware-resources.
- Cross-check the API error codes against ui-spec copy ids (C-80..C-95).
- Reviewer: check D3/api-contract §0 against G1, D4 against G2/G10, D6 against G7/G8, D7 against G7/G8/OQ-10.

## Findings that need attention
1. **The HF Docker Space is no longer free to create.** It needs PRO at $9/month. This conflicts with
   ADR-0007 / OQ-14 / FR-11 / cost model. The ADR recommends shipping v1 without the Space; the design stays
   ready.
2. **The official SD 2.x HF repos are gone** (401/404). This affects T-03/ADR-0005 candidates and the
   "download from official source" wording in ADR-0007.
3. **Stability Community License** models would pass a US$1M revenue cap on to users. Not recommended without
   owner sign-off.
4. The UI spec's "Screen image 1024×1024" and preview size ("~512 px") need reconciling with the generator's
   native resolution (ADR-0005) and T-08.
5. The backlog has no row yet for the engine-manifest schema or the stub engine for e2e. Suggested below.

## Tasks for the orchestrator / project-manager to file (outside architect's area)
- backend-engineer: implement `tw_server` per api-contract v0 (worker subprocess, queue, cancel, Host
  allow-list, no access log), Dockerfile + `compose.yaml` + workflows per D4/D6, Space templates per D7.
- frontend-engineer: `build.py` with two variants, `hash.js`/`api.js` split, self-hosted fonts + OFL files,
  CSP meta for static, PDF download buttons (OQ-9).
- ml-engineer: cancel hooks (step callback, tile loop), PNG/PDF deterministic encoders (OQ-9 settings),
  `templates` command, manifest fields in D5, `TW_THREADS` in-process pinning. T-02 must test Rosetta-amd64 vs
  native-arm64 (OQ-8) and whether the thread count affects bytes.
- tester (T-10): privacy suite (unknown-field rejection, no message in argv/logs/storage/URLs), stub-engine
  e2e, Python↔JS vectors.
- project-manager (T-09/T-11): cost model (HF PRO $9/mo or no Space), THIRD_PARTY.md / NOTICE /
  MODEL_LICENSES, update the "free HF Space" wording in brief / requirements / ADR-0007 once the owner decides.
- architect (new): engine manifest JSON schema after ADR-0005. Freeze the trim set in T-05 (OQ-11).

## Unblocked
- T-05 (hashing-spec freeze) can proceed with the OQ-11 recommendation.
- T-09 (cost) has verified GitHub/HF facts to start from.
- T-10 (test strategy) has the API contract and CI shape.
- T-15 (HF Space plan) is mostly covered by D7. It only needs S-1 timings and the owner's paid-plan decision.
- T-11 (license) has the OQ-13 recommendation. It still depends on T-03 for the final model license.
- Implementation tasks above are unblocked for planning only. No production code until Phase 1 is approved.

## Questions for the owner
1. HF Space: pay $9/month for PRO, drop the live demo for v1 (recommended), or try a non-canonical free
   alternative?
2. OQ-8: if Apple Silicon can't reproduce amd64 bytes, is "non-canonical on Mac, labelled" acceptable, or must
   Mac users run the amd64 image under Rosetta (slower)?
3. OQ-9: OK to offer both PNG (canonical) and PDF (for reliable "actual size" printing)?
4. OQ-13: Apache-2.0 for the code, and avoid Stability Community License models unless you sign off?
5. Port 7860 for the local URL (same as HF), or a more distinctive port?
