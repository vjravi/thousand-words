# ADR-0003: Public, unkeyed SHA-256 of the normalized message

- Status: Accepted (owner, 2026-12-16)

## Decision
message_hash = SHA-256(canonical UTF-8 message), per hashing-spec `hp1`. No server secret.

## Consequences
- Anyone with the message can verify the printed hash. Good for authenticity.
- Short/common messages are guessable from the printed hash (dictionary attack). Must be disclosed in UI (OQ-6).
- If engine code + weights are public, others could regenerate images without paying. Accepted trade-off.
