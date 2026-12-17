# engine/ (owner: ml-engineer)
Deterministic pipeline: (message_hash, style_id, ENGINE_VERSION) → base image → 4× master → print sheets (PNG/PDF).
The message text never enters the engine. Only `tw_engine.hashing` (the hp1 reference) ever sees it.

**PLACEHOLDER generator:** until ADR-0005 picks the diffusion model, base images come from `StubGenerator`
(procedural, integer-only numpy). It is labelled `generator: "stub"` in the manifest and PNG metadata.

- `src/tw_engine/`: `hashing.py` (hp1), `styles/` (12 fixed templates), `api.py` (`Engine`), `manifest.py`,
  `pipeline/` (`generator.py`, `upscale.py`, `layout.py`, `encode.py`, `procedural.py`, `stub_styles.py`)
- `assets/fonts/`: hash-strip font (JetBrains Mono 2.304, OFL-1.1, checksummed). It ships in the wheel as `tw_engine._assets`.
- `versions/<ENGINE_VERSION>.json`: engine manifests. A released manifest is never edited. `0.1.0-dev` is unreleased.
- `requirements.lock` (pixel-affecting: numpy, Pillow), `requirements-test.lock`: pip `--require-hashes` locks
- `Dockerfile`: the pinned test/golden container (python:3.12-slim-bookworm by digest)
- `scripts/`: `fetch_wheels.py` (resumable and hash-verified wheel fetch for flaky networks),
  `make_goldens.py`, `gen_hp1_vectors.py`

## Run the tests (both architectures)
```sh
python3 engine/scripts/fetch_wheels.py /tmp/wheelhouse engine/requirements.lock engine/requirements-test.lock  # optional
for a in arm64 amd64; do
  docker build --platform linux/$a --build-context wheels=/tmp/wheelhouse -t tw-engine-test:$a engine
  docker run --rm --platform linux/$a -v "$PWD/tests/golden:/opt/tests/golden:ro" tw-engine-test:$a
done
```
See docs/architecture/determinism.md and docs/reviews/engine-core-handoff.md.
