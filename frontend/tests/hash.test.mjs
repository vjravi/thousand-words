// hash.js against the shared vectors (tests/vectors/hp1.json, owner: tester) plus frontend-local cases.
// Run: node --test frontend/tests/
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { canonicalize, validate, sha256Hex, canonicalBytes, messageHash, toHex, hasLoneSurrogate, MAX_CODE_POINTS } from '../src/js/hash.js';

const here = dirname(fileURLToPath(import.meta.url));
const VECTORS = resolve(here, '..', '..', 'tests', 'vectors', 'hp1.json');
const fromCps = (cps) => cps.map((c) => String.fromCodePoint(c)).join('');

test('shared hp1 vectors: canonical bytes, code-point count, message_hash, error code', { skip: !existsSync(VECTORS) && 'tests/vectors/hp1.json missing' }, async () => {
  const doc = JSON.parse(readFileSync(VECTORS, 'utf8'));
  assert.equal(doc.hash_scheme, 'hp1');
  assert.equal(doc.max_code_points, MAX_CODE_POINTS);
  assert.deepEqual([...doc.error_codes].sort(), ['empty', 'surrogate', 'too_long']);
  let n = 0;
  for (const v of doc.vectors) {
    const canon = canonicalize(fromCps(v.input_codepoints));
    const err = validate(canon);
    assert.equal(err, v.error, `${v.name}: error`);
    if (v.error === null) {
      assert.equal(toHex(canonicalBytes(canon.text)), v.canonical_utf8_hex, `${v.name}: canonical bytes`);
      assert.equal(canon.length, v.canonical_codepoint_count, `${v.name}: code points`);
      assert.equal(await sha256Hex(canon.text), v.message_hash, `${v.name}: message_hash`);
    }
    n++;
  }
  assert.ok(n >= 30, 'expected at least 30 vectors');
});

// ---- local cases (independent of the shared file) ----
const KNOWN = [
  ['hello', '2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824'],
  ['  hello\r\n', '2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824'], // trim + CRLF
  ['\ufeff\u00a0hello\t\u000b\u000c', '2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824'],
  ['hashprint demo 1', null],
];

test('known SHA-256 values and trim set', async () => {
  for (const [input, want] of KNOWN) {
    const r = await messageHash(input);
    assert.equal(r.error, null);
    if (want) assert.equal(r.hash, want, JSON.stringify(input));
    assert.match(r.hash, /^[0-9a-f]{64}$/);
  }
});

test('trim set is explicit: U+3000, U+2028, U+200B are NOT trimmed', () => {
  for (const ch of ['\u3000', '\u2028', '\u200b', '\u0085']) {
    const c = canonicalize(ch + 'a' + ch);
    assert.equal(c.length, 3, `U+${ch.codePointAt(0).toString(16)}`);
  }
});

test('line endings: CRLF and lone CR become LF, inner whitespace preserved', () => {
  const c = canonicalize('a\r\nb\rc\n\nd  e');
  assert.equal(c.text, 'a\nb\nc\n\nd  e');
  assert.equal(c.info.lineEndings, true);
});

test('NFC: decomposed é composes; info flags it', () => {
  const c = canonicalize('Café');
  assert.equal(c.text, 'Café');
  assert.equal(c.length, 4);
  assert.equal(c.info.nfcChanged, true);
  assert.equal(toHex(canonicalBytes(c.text)), '436166c3a9');
});

test('length counts code points, not UTF-16 units (emoji)', () => {
  const s = '\u{1F600}'.repeat(MAX_CODE_POINTS); // 2000 UTF-16 units
  const c = canonicalize(s);
  assert.equal(c.length, MAX_CODE_POINTS);
  assert.equal(validate(c), null);
  assert.equal(validate(canonicalize(s + 'a')), 'too_long');
});

test('errors: empty, whitespace-only, lone surrogates', async () => {
  assert.equal(validate(canonicalize('')), 'empty');
  assert.equal(validate(canonicalize(' \n\t\u00a0')), 'empty');
  assert.equal(validate(canonicalize('a\ud800')), 'surrogate');
  assert.equal(validate(canonicalize('\udc00a')), 'surrogate');
  assert.equal(validate(canonicalize('\ud800 ')), 'surrogate'); // surrogate wins over everything
  assert.equal(hasLoneSurrogate('😀'), false);
  assert.throws(() => canonicalBytes('x\ud800'));
  const r = await messageHash('x\ud800');
  assert.equal(r.hash, null);
});

test('too_long still yields a (greyed) hash for display', async () => {
  const r = await messageHash('a'.repeat(1001));
  assert.equal(r.error, 'too_long');
  assert.match(r.hash, /^[0-9a-f]{64}$/);
});

test('UTF-8 without BOM', () => {
  assert.equal(toHex(canonicalBytes('é')), 'c3a9');
  assert.equal(toHex(canonicalBytes('\ufeffa'.slice(1))), '61');
});
