# Cost model (owner: project-manager · status: ESTIMATE — verify free-tier terms before relying on them)

v1 is open source and local-first (ADR-0007). Users render on their own machines, so the project has no
per-image cost.

## Monthly running cost
| Item | Cost | Notes |
|---|---|---|
| GitHub repo, Issues, Discussions | $0 | Public repo |
| GitHub Actions CI | $0 | Free for public repos on standard runners; golden tests run here |
| GitHub Container Registry | $0 | Free for public images |
| GitHub Pages demo site | $0 | Static: videos, gallery, hash calculator |
| Demo videos | $0 | YouTube (unlisted/public) embedded, or small MP4/WebM in Pages (mind repo size) |
| Live demo (HF Spaces free CPU, Docker) | $0 | Decided. Sleeps when idle; slow on 2 vCPU; verify current free-tier limits |
| Custom domain (optional) | ~$1/mo (~$12/yr) | Pages works without one |
| **Total** | **$0 – $1 / month** | |

## Your one-off costs
- Your own laptop time/electricity for rendering the gallery and recording videos.
- Optional: a used/cheap machine is **not** needed — any 16 GB RAM laptop works.

## Donations
GitHub Sponsors (no platform fee on personal sponsorships at time of writing — verify), Buy Me a Coffee,
or Open Collective. Links only; nothing to build or secure.

## Things that would add cost (all out of scope for v1)
| Option | Rough cost |
|---|---|
| Paid always-on hosted demo (e.g. upgraded HF Space / small VM) | ~$10–50/mo |
| AWS Lambda hosted rendering | ≈ $0.01–0.03/image after free tier + ~$2–3/mo fixed |
| Card payments | 2.9% + $0.30 per charge |

## Work per message (OQ-17)
One diffusion render (preview/base) + one upscale (only if the user makes print files). Grid thumbnails are
static files, so they cost nothing per user. On the free HF Space this keeps each request to roughly one
preview render; S-1 measures whether that is ~30 s or several minutes on 2 vCPU.

## To measure in spike S-1
Render time and peak RAM on: a typical laptop CPU, a GitHub Actions runner (CI time limits), and the free
demo host (is a live demo usable at all?).
