// Cross-implementation hp1 vectors in JavaScript (node:test). Owner: tester (T-10).
// Refs: FR-1, FR-2, G1 (browser hashing), G3 (frozen spec), NFR-1.
//
// Run:  node --test tests/js/
//
// Three checks against tests/vectors/hp1.json (produced by tests/vectors/generate_hp1.py, Python 3.12):
//   1. An independent inline JS reference (Node ICU normalize + node:crypto) — always runs.
//   2. The product module frontend/src/js/hash.js — skipped if the file does not exist yet.
//   3. Unicode divergence probes — informational: reports which Unicode branch this runtime follows.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync, existsSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..', '..');
const doc = JSON.parse(readFileSync(resolve(root, 'tests/vectors/hp1.json'), 'utf8'));
const HASH_JS = resolve(root, 'frontend/src/js/hash.js');

const fromCps = (cps) => cps.map((c) => String.fromCodePoint(c)).join('');
const sha256 = (buf) => createHash('sha256').update(buf).digest();

// ---- 1. Independent reference (written from the spec, not from hash.js) --------------------------
const TRIM = new Set([0x09, 0x0a, 0x0b, 0x0c, 0x0d, 0x20, 0xa0, 0xfeff]);
function refCanonicalize(input) {
  for (let i = 0; i < input.length; i++) {
    const c = input.charCodeAt(i);
    if (c >= 0xd800 && c <= 0xdbff) {
      const d = input.charCodeAt(i + 1);
      if (d >= 0xdc00 && d <= 0xdfff) { i++; continue; }
      return { error: 'surrogate' };
    }
    if (c >= 0xdc00 && c <= 0xdfff) return { error: 'surrogate' };
  }
  const cps = [...input.replaceAll('\r\n', '\n').replaceAll('\r', '\n').normalize('NFC')];
  let a = 0, b = cps.length;
  while (a < b && TRIM.has(cps[a].codePointAt(0))) a++;
  while (b > a && TRIM.has(cps[b - 1].codePointAt(0))) b--;
  const n = b - a;
  if (n === 0) return { error: 'empty' };
  if (n > doc.max_code_points) return { error: 'too_long' };
  const bytes = Buffer.from(cps.slice(a, b).join(''), 'utf8');
  return { error: null, bytes, count: n };
}

const enc = (s) => Buffer.from(s, 'utf8');
function refRenderKey(msgHash, style, engine) {
  return sha256(Buffer.concat([enc('hashprint/hp1/render'), Buffer.from([0]), msgHash, Buffer.from([0]),
    enc(style), Buffer.from([0]), enc(engine)]));
}

test('hp1.json shape: >= 30 vectors, unique names, required fields', () => {
  assert.equal(doc.hash_scheme, 'hp1');
  assert.ok(doc.vectors.length >= 30);
  const names = new Set();
  for (const v of doc.vectors) {
    assert.ok(!names.has(v.name), `duplicate ${v.name}`);
    names.add(v.name);
    for (const k of ['name', 'input_codepoints', 'input_note', 'canonical_utf8_hex', 'message_hash', 'error']) {
      assert.ok(k in v, `${v.name} missing ${k}`);
    }
    assert.ok([null, 'empty', 'too_long', 'surrogate'].includes(v.error), v.name);
  }
});

test('independent JS reference matches every vector (FR-2, NFR-1)', () => {
  for (const v of doc.vectors) {
    const r = refCanonicalize(fromCps(v.input_codepoints));
    assert.equal(r.error, v.error, `${v.name}: error`);
    if (v.error !== null) continue;
    assert.equal(r.bytes.toString('hex'), v.canonical_utf8_hex, `${v.name}: canonical bytes`);
    assert.equal(r.count, v.canonical_codepoint_count, `${v.name}: code point count`);
    assert.equal(sha256(r.bytes).toString('hex'), v.message_hash, `${v.name}: message_hash`);
    if (v.render_key_hex) {
      const rk = refRenderKey(Buffer.from(v.message_hash, 'hex'), v.style_id, v.engine_version);
      assert.equal(rk.toString('hex'), v.render_key_hex, `${v.name}: render_key`);
      const sd = sha256(Buffer.concat([enc('seed/diffusion'), Buffer.from([0]), rk])).readBigUInt64BE(0);
      assert.equal(sd.toString(), v.seed_diffusion, `${v.name}: seed_diffusion`);
      const sp = sha256(Buffer.concat([enc('seed/params'), Buffer.from([0]), rk]));
      assert.equal(sp.toString('hex'), v.seed_params_hex, `${v.name}: seed_params`);
    }
  }
});

// ---- 2. Product module ------------------------------------------------------------------------------
// hash.js reports 'too-long'; the vectors use 'too_long'. Mapped here; see T-10 hand-off (naming issue).
const ERR = { 'too-long': 'too_long' };

test('frontend/src/js/hash.js matches every vector (FR-1, FR-2, G1)', { skip: !existsSync(HASH_JS) && 'hash.js not present yet' }, async () => {
  const h = await import(pathToFileURL(HASH_JS).href);
  for (const v of doc.vectors) {
    const input = fromCps(v.input_codepoints);
    const res = await h.messageHash(input);
    const err = res.error === null ? null : (ERR[res.error] ?? res.error);
    assert.equal(err, v.error, `${v.name}: error`);
    if (v.error !== null) continue;
    assert.equal(Buffer.from(h.canonicalBytes(res.canon.text)).toString('hex'), v.canonical_utf8_hex,
      `${v.name}: canonical bytes`);
    assert.equal(res.canon.length, v.canonical_codepoint_count, `${v.name}: length (code points)`);
    assert.equal(res.hash, v.message_hash, `${v.name}: message_hash`);
  }
});

// ---- 3. Unicode divergence probes (informational) ---------------------------------------------------
test('unicode divergence probes: report branch (informational, never fails on branch)', () => {
  const branches = [];
  for (const p of doc.unicode_divergence_probes) {
    const hex = Buffer.from(fromCps(p.input_codepoints).normalize('NFC'), 'utf8').toString('hex');
    const b = hex === p.unicode_15.canonical_utf8_hex ? 'unicode_15'
      : hex === p.unicode_16_plus.canonical_utf8_hex ? 'unicode_16_plus' : 'neither';
    assert.notEqual(b, 'neither', `${p.name}: NFC result matches neither known branch`);
    branches.push(`${p.name}=${b}`);
  }
  console.log(`# node ${process.version} unicode=${process.versions.unicode} icu=${process.versions.icu}: ${branches.join(' ')}`);
});
