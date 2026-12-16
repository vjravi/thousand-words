# ADR-0002: Store only the hash, never the message

- Status: Accepted (owner, 2026-12-16)

## Decision
The message is hashed in the browser and discarded. The local server (and the HF demo) only ever receives
message_hash + style_id, and stores only rendered images (demo: temporarily).

## Consequences
- We cannot recover a lost message for a user. Anyone with the message can re-render the image at any time.
- Logging, analytics, error tracking and demo-host logs must be audited for leakage (guardrail G1).
