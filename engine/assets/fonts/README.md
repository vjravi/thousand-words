# Hash-strip font (part of ENGINE_VERSION)

| File | SHA-256 |
|---|---|
| `JetBrainsMono-Regular.ttf` | `a0bf60ef0f83c5ed4d7a75d45838548b1f6873372dfac88f71804491898d138f` |
| `OFL.txt` | `30f0c136e3c88e422d0791acd97238870f9054a9729bc34cf2ff0d4ed8cac4ad` |

- Font: JetBrains Mono Regular, version 2.304, unmodified (no subsetting or conversion, so the OFL
  Reserved Font Name clause does not apply).
- License: SIL Open Font License 1.1 (`OFL.txt`, copied from the same release archive).
- Source: official GitHub release
  <https://github.com/JetBrains/JetBrainsMono/releases/download/v2.304/JetBrainsMono-2.304.zip>
  (archive SHA-256 `6f6376c6ed2960ea8a963cd7387ec9d76e3f629125bc33d1fdcd7eb7012f7bbf`, downloaded
  2026-12-16). Extracted from `fonts/ttf/JetBrainsMono-Regular.ttf` and `OFL.txt`.
- The engine checks the TTF SHA-256 at `Engine.load()` and fails with `EngineError("assets_corrupt")`
  on mismatch (`tw_engine.pipeline.layout.FONT_SHA256`).

## Determinism notes
- Text is rasterized by the FreeType library **bundled in the Pillow wheel** (Pillow 13.0.0, pinned with
  hashes in `engine/requirements.lock`). FreeType's rasterizer is fixed-point, and the same Pillow release
  ships the same FreeType version for amd64 and arm64. Changing Pillow (and so FreeType) can change strip
  pixels, so it requires a new ENGINE_VERSION and new goldens.
- Layout uses Pillow's `Layout.BASIC` engine (no raqm/HarfBuzz/fribidi), at integer pixel positions, and the
  result is blended onto the paper color in integer math.
- Provisional typography: T-08 (ui-designer) may change the font, size or spacing. Any such change is an
  ENGINE_VERSION change.
- The fonts must also be listed in THIRD_PARTY.md (project-manager) and recorded in the ADR that releases
  the engine (G6).
