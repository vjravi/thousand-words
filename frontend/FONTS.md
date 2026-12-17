# Self-hosted UI fonts (frontend/src/assets/fonts/)

UI fonts only (ADR-0006 D2). The hash-strip font on prints belongs to the engine (T-08), not to this list.
All three families are SIL Open Font License 1.1. The WOFF2 files are the **upstream release files,
byte-for-byte unmodified** (no subsetting, no conversion), so the OFL Reserved Font Name clause does not
apply. Each family folder carries its license text as `OFL.txt`. No Google Fonts / CDN requests are made.

Downloaded 2026-12-16 from the official GitHub releases.

| Family | Version | Release archive (SHA-256 of the zip) | File in archive → file here | SHA-256 |
|---|---|---|---|---|
| Inter | v4.1 | https://github.com/rsms/inter/releases/download/v4.1/Inter-4.1.zip (`9883fdd4a49d4fb66bd8177ba6625ef9a64aa45899767dde3d36aa425756b11e`) | `web/InterVariable.woff2` → `inter/InterVariable.woff2` | `693b77d4f32ee9b8bfc995589b5fad5e99adf2832738661f5402f9978429a8e3` |
| | | | `LICENSE.txt` → `inter/OFL.txt` (renamed only; contents unchanged, it is the OFL 1.1 text) | `262481e844521b326f5ecd053e59b98c8b2da78c8ee1bdbb6e8174305e54935a` |
| Space Grotesk | 2.0.0 | https://github.com/floriankarsten/space-grotesk/releases/download/2.0.0/SpaceGrotesk-2.0.0.zip (`53b415577d4139248555300710bea0d268c7a5be67b93de53b716a9736cabffd`) | `SpaceGrotesk-2.0.0/woff2/static/SpaceGrotesk-Bold.woff2` → `space-grotesk/SpaceGrotesk-Bold.woff2` | `06d705cebbab916f0c0fe82b6c6f4cae06aa07fd6f5ee078421206040326ef63` |
| | | | `SpaceGrotesk-2.0.0/woff2/static/SpaceGrotesk-Medium.woff2` → `space-grotesk/SpaceGrotesk-Medium.woff2` | `f20a85be4c8a74ddad94d46fcce503666498855e5a87755d75cd728d801bbe58` |
| | | | `SpaceGrotesk-2.0.0/OFL.txt` → `space-grotesk/OFL.txt` | `564ce565c371c5e5bbf286006565a7c9aa55a9f56e7ca58d56e05d649dd61a72` |
| JetBrains Mono | 2.304 | https://github.com/JetBrains/JetBrainsMono/releases/download/v2.304/JetBrainsMono-2.304.zip (`6f6376c6ed2960ea8a963cd7387ec9d76e3f629125bc33d1fdcd7eb7012f7bbf`) | `fonts/webfonts/JetBrainsMono-Regular.woff2` → `jetbrains-mono/JetBrainsMono-Regular.woff2` | `a9cb1cd82332b23a47e3a1239d25d13c86d16c4220695e34b243effa999f45f2` |
| | | | `fonts/webfonts/JetBrainsMono-Medium.woff2` → `jetbrains-mono/JetBrainsMono-Medium.woff2` | `086c48dfbea9ddaff1320f7e09399b8e2924e88ce67453721255db3bdbb5a353` |
| | | | `OFL.txt` → `jetbrains-mono/OFL.txt` | `30f0c136e3c88e422d0791acd97238870f9054a9729bc34cf2ff0d4ed8cac4ad` |

Verify: `cd frontend/src/assets/fonts && shasum -a 256 */*` and compare. `build.py` checks these hashes and
refuses to build if a font file differs from this table (see `FONT_SHA256` in build.py).

To update a font: download the new official release, copy files unmodified, update this table and
`FONT_SHA256` in build.py, and update THIRD_PARTY.md (project-manager).
