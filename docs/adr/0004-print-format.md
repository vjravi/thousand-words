# ADR-0004: Square print, 300 dpi, hash in margin strip

- Status: Accepted (owner, 2026-12-16); sheet size decided (OQ-1), strip typography open (T-08)

## Decision
Square art at 8×8" (2400 px) and 10×10" (3000 px) at 300 dpi, both downsampled from one 3072 px master.
Sheets fit standard paper: 8×8" art on 8×10" (2400×3000 px), 10×10" art on 10×12" (3000×3600 px).
Users print the files themselves. The bottom margin strip carries the full SHA-256, style id and engine version, baked into the print file.

## Consequences
- Generator output (512–768 px) needs 4–6× upscaling.
- Strip font must be vendored and licensed; strip rendering is part of ENGINE_VERSION.
