# Hashing & seed-derivation spec — HASH_SCHEME `hp1` (DRAFT — freezes on approval)

## 1. Canonicalization of the message
Input: the message as typed (a Unicode string).
1. Line endings: replace every `\r\n` and lone `\r` with `\n`.
2. Unicode normalization: NFC.
3. Trim: remove leading and trailing characters from **this explicit set only** (do not rely on language
   built-ins — JS `trim()` and Python `strip()` use different sets):
   `U+0009 U+000A U+000B U+000C U+000D U+0020 U+00A0 U+FEFF`
   (Open: include all `White_Space` property chars? — architect to confirm.)
4. Case, inner whitespace, punctuation, emoji: preserved exactly.
5. Encode as UTF-8 (no BOM).
6. Reject: empty result; length over max (OQ-5); unpaired surrogates.

Risk: NFC tables differ slightly across Unicode versions (JS engine vs Python). Pin the Unicode version used
by the reference implementation and add cross-implementation test vectors (incl. emoji, combining marks,
CJK, RTL, ZWJ sequences).

## 2. Message hash
`message_hash = SHA-256(canonical_utf8_bytes)` → 64 lowercase hex chars. This is the value printed on the image.

## 3. Render key and sub-seeds (domain-separated)
```
render_key = SHA-256( "hashprint/hp1/render" || 0x00 || message_hash_bytes(32) || 0x00 || style_id_utf8 || 0x00 || engine_version_utf8 )
seed_diffusion = uint64_big_endian(SHA-256("seed/diffusion" || 0x00 || render_key)[0:8])
seed_params    = SHA-256("seed/params"    || 0x00 || render_key)   # bytes drive palette/composition choices in the style's prompt space
```
- Hash bytes select prompt-template slots (palette, texture, composition words) from a **fixed, versioned**
  vocabulary per style. Never the message text.
- Any change to this section = new HASH_SCHEME id + ADR.

## 4. Test vectors
To be produced by the ml/back-end implementation and reviewed: ≥ 20 vectors (input → canonical bytes hex →
message_hash → render_key → seed_diffusion) committed to `tests/vectors/hp1.json` and run in both the
browser implementation and the reference implementation.
