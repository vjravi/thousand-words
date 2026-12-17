# Roadmap (open source, local-first, Docker — ADR-0007)

| Phase | Goal | Exit criteria | Status |
|---|---|---|---|
| 0 Setup | Folder structure, guardrails, agents | Scaffold reviewed by owner | ✅ done (2026-12-16) |
| 1 Design | Specs + spikes answer open questions | ADR-0006 accepted; UI design approved; license chosen | ✅ owner approved build start 2026-12-16 (ADR-0005 model choice still pending S-1) |
| 2 Engine | Deterministic engine v1 + goldens + CLI | Goldens byte-exact in Docker in CI; 8 styles approved | ⛔ blocked on 1 |
| 3 Local app | Single page + local server in Docker | `docker compose up` → full flow works offline | ⛔ |
| 4 Open-source launch | Public repo, CI, GHCR image, README with videos + gallery, donation links (no GitHub Pages) | README, CONTRIBUTING, LICENSE, THIRD_PARTY; reviewer pass; owner go | ⛔ |
| 6 Project page | GitHub Pages project page with the video demo, gallery, install guide; plus a card on the owner's personal website linking to the repo | v1 complete + video recorded; owner deploys | ⛔ after 4 |
| 5 (parked) Live demo | Hosted demo — needs a paid plan; revisit after launch | Owner approves a cost | ⏸ |

Coding approved by the owner on 2026-12-16. Model-independent parts start now; the generator waits for ADR-0005.
