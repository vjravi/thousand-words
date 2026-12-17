# Guardrails

These apply to every human and every agent. A reviewer must block any change that violates them.

## G1 — Message privacy
- The raw message exists only in the browser and in memory inside the hashing step.
- **Preferred**: hash in the browser (Web Crypto SHA-256) and send only the hash to the server. The server
  never sees the message. (Normalization must be implemented identically client-side and in the reference
  implementation — see hashing-spec.)
- Never log, persist, cache, or transmit the message: no request-body logging, no analytics events with the
  text, no error-tracker breadcrumbs, no query strings.
- The message text is **never** used in a diffusion prompt. Only hash bytes drive generation.
- Known limitation (must be shown to users): the hash is public and printed. Short or common messages
  ("I love you") can be recovered by guessing. See open question OQ-6.

## G2 — Determinism
- The canonical render environment is a single pinned target (container image digest + CPU architecture +
  thread count + deterministic flags). Images rendered elsewhere (e.g. a Mac with MPS) are non-canonical
  previews and must never be delivered or stored as the product.
- Everything that can change pixels is versioned under one `ENGINE_VERSION`:
  model weights (SHA-256 checked at load), scheduler + config, step count, guidance, resolution, prompt
  templates per style, seed derivation, upscaler + weights, resize filter, color profile, layout/fonts of the
  hash strip, PNG/TIFF/PDF encoder settings and metadata.
- Dependencies pinned with hashes (lock file). Base image pinned by digest.
- Golden-image tests (exact byte or pixel hash match) gate every merge touching `engine/`.
- An engine version, once released, is never modified — only superseded. Its container is retained.

## G3 — Hashing spec is frozen
After approval, `docs/architecture/hashing-spec.md` changes only via a new ADR and a new `HASH_SCHEME` id.
Old schemes keep working.

## G4 — Content
- Styles are abstract only. Prompts and negative prompts per style must exclude people, faces, bodies, text,
  letters, logos, watermarks, signatures, animals, recognizable objects.
- Run an automated post-check (e.g. a safety/NSFW classifier) on gallery/golden outputs and in CI; if it fails, the style's prompt
  space must be fixed — never silently re-roll the seed (that would break determinism).

## G5 — No payments in the codebase (ADR-0007)
- Support is via external donation links only. No payment processing, credits, accounts or paywalls.
- Nothing in the product may be gated behind a donation.

## G6 — Licensing
- Every model/weights file: license permits commercial use of outputs, license text + source URL + SHA-256
  recorded in an ADR. Same for fonts used in the hash strip.

## G7 — Security & secrets
- No secrets, keys, or `.env` files in the repo. Use a secrets manager / env injection.
- CI tokens least-privilege; container images signed/attested when published.
- Rate-limit any publicly reachable render endpoint (hosted demo).

## G8 — Cost & cloud
- Target running cost ≈ $0/month. Anything that adds a recurring cost needs owner approval and a cost-model update.
- No agent creates, modifies or deletes cloud resources, publishes packages/images, or makes purchases without
  explicit owner approval.
- Any hosted demo must be rate-limited and must not be required for the project to work.
- **GitHub Pages only in roadmap phase 6** (owner, 2026-12-16): a project page after v1 + video demo. Until the
  owner starts phase 6, do not create, enable or deploy Pages or add a Pages workflow. The owner deploys it.

## G10 — Open-source hygiene
- Every file is compatible with the project license (OQ-13). Third-party code/assets listed in THIRD_PARTY.md.
- Never commit model weights or large binaries; download from official sources with SHA-256 verification.
- Model licenses: record any use restrictions that must be passed on to users (e.g. OpenRAIL) in docs and the README.
- Reproducibility is public: anyone can run `verify-engine` and the golden tests.
- Local server binds to 127.0.0.1 by default.

## G9 — Process
- Build phase (approved 2026-12-16): production code only against accepted ADRs; spike code is never imported.
- Each agent edits only its owned paths (see agent-workflow.md). Reviewer and tester do not fix code they
  review; they file findings/tasks.
- Decisions that are expensive to reverse get an ADR in `docs/adr/`.
