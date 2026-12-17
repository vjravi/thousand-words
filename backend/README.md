# backend/ (owner: backend-engineer)
Local HTTP server + CLI wrapping the engine (receives message_hash + style_id only; binds to 127.0.0.1).
Dockerfile and docker-compose for the app. No payments, accounts, or cloud services (ADR-0007).

## Run
    docker compose up --build        # from the repo root, then open http://localhost:7860

## Develop
    python3.12 -m venv .venv && . .venv/bin/activate
    for l in ../engine/requirements.lock ../engine/requirements-test.lock requirements.lock requirements-dev.lock; do
      pip install --require-hashes -r $l; done
    pip install --no-deps ../engine .
    python -m pytest -p no:cacheprovider

## CLI
    printf '%s' "your message" | tw hash        # message only via stdin, never argv
    tw preview / tw render --hash <hex>          # see `tw --help`

API: `/api/v0/{health,info,jobs}` — see docs/architecture/api-contract.md. Hand-off: docs/reviews/backend-handoff.md.
