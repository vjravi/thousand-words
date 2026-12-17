// hash.js — HASH_SCHEME hp1 canonicalization + SHA-256 (docs/architecture/hashing-spec.md).
// This module does exactly two things: canonicalize a message and hash it with Web Crypto.
// It never stores, logs or transmits anything. Shared with frontend/tests/hash.test.mjs.

export const HASH_SCHEME = 'hp1';
export const MAX_CODE_POINTS = 1000; // OQ-5: counted in code points after normalization

// hashing-spec §1.3: this explicit set only (NOT String.prototype.trim, which uses a different set).
const TRIM = new Set([0x09, 0x0a, 0x0b, 0x0c, 0x0d, 0x20, 0xa0, 0xfeff]);

/** True if the string contains an unpaired UTF-16 surrogate. */
export function hasLoneSurrogate(s) {
  for (let i = 0; i < s.length; i++) {
    const c = s.charCodeAt(i);
    if (c >= 0xd800 && c <= 0xdbff) {
      const d = i + 1 < s.length ? s.charCodeAt(i + 1) : 0;
      if (d >= 0xdc00 && d <= 0xdfff) { i++; continue; }
      return true;
    }
    if (c >= 0xdc00 && c <= 0xdfff) return true;
  }
  return false;
}

/**
 * hp1 canonicalization (§1 steps 1–4). Returns the canonical text, its length in code points and
 * what was changed (for the confirm step's notices). Validation (§1 step 6) is separate: see validate().
 */
export function canonicalize(raw) {
  if (typeof raw !== 'string') throw new TypeError('message must be a string');
  // 1. CRLF and lone CR -> LF
  const s1 = raw.replace(/\r\n?/g, '\n');
  // 2. NFC. (String.prototype.normalize leaves lone surrogates untouched; they are rejected in validate().)
  const s2 = s1.normalize('NFC');
  // 3. Trim the explicit set, by code point, from both ends.
  const cps = Array.from(s2);
  let a = 0;
  let b = cps.length;
  while (a < b && TRIM.has(cps[a].codePointAt(0))) a++;
  while (b > a && TRIM.has(cps[b - 1].codePointAt(0))) b--;
  const text = cps.slice(a, b).join('');
  return {
    text,
    length: b - a,
    info: {
      lineEndings: s1 !== raw,
      nfcChanged: s2 !== s1,
      trimmedLead: a,
      trimmedTrail: cps.length - b,
    },
  };
}

/** §1 step 6. Returns null when valid, else 'surrogate' | 'empty' | 'too_long'. */
export function validate(canon) {
  if (hasLoneSurrogate(canon.text)) return 'surrogate';
  if (canon.length === 0) return 'empty';
  if (canon.length > MAX_CODE_POINTS) return 'too_long';
  return null;
}

/** §1 step 5: UTF-8, no BOM. Throws on lone surrogates (TextEncoder would silently write U+FFFD). */
export function canonicalBytes(text) {
  if (hasLoneSurrogate(text)) throw new RangeError('unpaired surrogate');
  return new TextEncoder().encode(text);
}

export function toHex(buf) {
  const v = new Uint8Array(buf);
  let out = '';
  for (let i = 0; i < v.length; i++) out += v[i].toString(16).padStart(2, '0');
  return out;
}

function subtle() {
  const c = globalThis.crypto;
  return c && c.subtle ? c.subtle : null;
}

/** S17: Web Crypto available? (missing on very old browsers and on insecure origins). */
export function cryptoAvailable() {
  return !!subtle() && typeof TextEncoder === 'function';
}

/** SHA-256 of already-canonical text → 64 lowercase hex. */
export async function sha256Hex(text) {
  const s = subtle();
  if (!s) throw new Error('Web Crypto unavailable');
  return toHex(await s.digest('SHA-256', canonicalBytes(text)));
}

/**
 * Convenience: canonicalize + validate + hash. `hash` is computed for 'too_long' too (shown greyed as
 * "not valid"); it is null for 'empty' and 'surrogate'.
 */
export async function messageHash(raw) {
  const canon = canonicalize(raw);
  const error = validate(canon);
  const hash = error === 'empty' || error === 'surrogate' ? null : await sha256Hex(canon.text);
  return { canon, error, hash };
}
