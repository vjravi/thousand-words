# Roadmap (open source, local-first, Docker — ADR-0007)

| Phase | Goal | Exit criteria | Status |
|---|---|---|---|
| 0 Setup | Folder structure, guardrails, agents | Scaffold reviewed by owner | ✅ done (2026-12-16) |
| 1 Design | Specs + spikes answer open questions | ADR-0005/0006 accepted; hashing-spec frozen; UI spec approved; license chosen; **owner approval** | ⏳ in progress |
| 2 Engine | Deterministic engine v1 + goldens + CLI | Goldens byte-exact in Docker in CI; 8 styles approved | ⛔ blocked on 1 |
| 3 Local app | Single page + local server in Docker | `docker compose up` → full flow works offline | ⛔ |
| 4 Open-source launch | Public repo, CI, GHCR image, Pages demo site, videos, donation links | README, CONTRIBUTING, LICENSE, THIRD_PARTY; reviewer pass; owner go | ⛔ |
| 5 Live demo | Hugging Face Docker Space (free CPU) running the official image | Rate-limited queue, hash-only to server, $0, owner go | ⛔ |

Coding (outside `spikes/`) starts only when Phase 1 is marked approved here by the owner.
