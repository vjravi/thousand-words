# Backlog

Format: `ID | task | owner agent | depends on | status (todo/doing/review/done) | refs`.
Agents pick only tasks assigned to their role, set status to `doing`, and hand off by setting `review`.

## Phase 1 — Design
| ID | Task | Owner | Depends | Status | Refs |
|---|---|---|---|---|---|
| T-01 | Spike S-1: benchmark candidate generators + upscalers on CPU in Docker (x86_64 and arm64, plus a 2-vCPU limit to mimic HF free tier): time for base render (preview) and upscale (final) separately, peak RAM, image size, quality grid | ml-engineer | — | review | model-selection.md, spikes/model-benchmark/REPORT.md, reviews/T-01-handoff.md |
| T-02 | Determinism probe: same seed across 10 runs, container restarts, ≥2 CPUs per arch, Mac Docker arm64 vs emulated x86 | ml-engineer | T-01 | review | determinism.md, spikes/model-benchmark/REPORT.md §4–5 |
| T-03 | ADR-0005 generator & upscaler (license must suit an OSS tool anyone runs) | architect | T-01, T-02 | todo | |
| T-04 | ADR-0006 stack: language, local server framework, Docker image layout, compose file, weights cache | architect | — | done (accepted with amendments) | adr/0006-stack.md, architecture/api-contract.md, system-overview.md, reviews/T-04-handoff.md |
| T-05 | Finalize hashing-spec hp1 + test-vector plan | architect | — | todo | hashing-spec.md |
| T-06 | UI spec v1: hi-fi static mock of local page + demo-site variant (in spikes/ui-mock/) | ui-designer | — | done (owner-approved canvas design) | ui-spec.md, reviews/T-06-handoff.md |
| T-07 | Style prompt templates + vocab slots for 12 candidates; pick 8 from S-1 grid | ml-engineer + ui-designer | T-01 | todo | styles.md |
| T-08 | Print layout spec: strip typography, open-licensed font, sheet sizes | ui-designer | — | todo | ADR-0004 |
| T-09 | Verify $0 cost plan: GitHub Actions/GHCR free-tier limits (no Pages, no HF Space), donation platform fees; update cost model | project-manager | — | todo | cost-model.md |
| T-10 | Test strategy: golden images in CI Docker, cross-impl hash vectors, privacy-leak tests, verify-engine | tester | T-05 | todo | tests/README.md |
| T-11 | OSS plan: license recommendation (OQ-13) vs model licenses, CONTRIBUTING, THIRD_PARTY, name check (OQ-15) | architect + project-manager | T-03 | todo | ADR-0007 |
| T-12 | Demo plan: video script/storyboard (write → style → preview → print → verify), gallery list | ui-designer | T-06 | todo | |
| T-15 | HF Space plan: free-tier limits, render time on 2 vCPU (from S-1), queue/rate-limit design, weights on boot vs baked, privacy (hash-only) | architect | T-01 | parked (no HF Space in v1) | system-overview.md |
| T-13 | Design review of all Phase 1 docs against guardrails | reviewer | T-03..T-12, T-15 | todo | guardrails.md |
| T-14 | Owner approval of Phase 1 | owner | T-13 | todo | roadmap.md |
