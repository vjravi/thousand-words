// api.js: only the four allowed fields can ever be sent; anything else is refused before any request.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createApi, buildJobBody, ALLOWED_JOB_FIELDS, fileUrl, templateUrl, ApiError } from '../src/js/api.js';

const HASH = '2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824';
const GOOD = { kind: 'preview', message_hash: HASH, style_id: 'flow-field', engine_version: '1.0.0' };

function recorder(status = 202, body = { id: 'a'.repeat(32), state: 'queued' }) {
  const calls = [];
  const fetchImpl = async (url, init) => {
    calls.push({ url, init });
    return { ok: status < 400, status, headers: { get: () => null }, json: async () => body };
  };
  return { calls, api: createApi(fetchImpl) };
}

test('allowed fields are exactly the four from the contract', () => {
  assert.deepEqual([...ALLOWED_JOB_FIELDS].sort(), ['engine_version', 'kind', 'message_hash', 'style_id']);
});

test('createJob sends exactly the four fields as JSON', async () => {
  const { calls, api } = recorder();
  await api.createJob(GOOD);
  assert.equal(calls.length, 1);
  const { url, init } = calls[0];
  assert.equal(url, '/api/v0/jobs');
  assert.equal(init.method, 'POST');
  assert.equal(init.headers['Content-Type'], 'application/json');
  assert.equal(init.referrerPolicy, 'no-referrer');
  const sent = JSON.parse(init.body);
  assert.deepEqual(Object.keys(sent).sort(), ['engine_version', 'kind', 'message_hash', 'style_id']);
  assert.deepEqual(sent, GOOD);
  assert.ok(Buffer.byteLength(init.body) <= 1024);
});

test('any extra field (e.g. message) is rejected and NOTHING is sent', async () => {
  const extras = [
    { message: 'I love you' }, { text: 'x' }, { render_key: 'x' }, { raw: 'x' }, { __proto__x: 1 }, { message_hash2: HASH },
  ];
  for (const extra of extras) {
    const { calls, api } = recorder();
    await assert.rejects(() => api.createJob({ ...GOOD, ...extra }), (e) => e instanceof ApiError && e.code === 'client_rejected');
    assert.equal(calls.length, 0, `fetch must not be called for ${Object.keys(extra)}`);
  }
});

test('rejected error never echoes field values', () => {
  try {
    buildJobBody({ ...GOOD, message: 'secret words' });
    assert.fail('should throw');
  } catch (e) {
    assert.ok(!String(e.message).includes('secret'));
  }
});

test('invalid values are rejected before sending', async () => {
  const bad = [
    { message_hash: HASH.toUpperCase() }, { message_hash: HASH.slice(1) }, { message_hash: 'hello' },
    { kind: 'render' }, { style_id: 'Flow Field' }, { style_id: '../x' }, { engine_version: '' }, { engine_version: 'a b' },
  ];
  for (const b of bad) {
    const { calls, api } = recorder();
    await assert.rejects(() => api.createJob({ ...GOOD, ...b }));
    assert.equal(calls.length, 0);
  }
  for (const v of [null, [], 'str', 42]) assert.throws(() => buildJobBody(v));
  const missing = { ...GOOD };
  delete missing.engine_version;
  assert.throws(() => buildJobBody(missing));
});

test('getJob / cancelJob validate the job id; no user data in URLs', async () => {
  const { calls, api } = recorder(200, { id: 'b'.repeat(32), state: 'running' });
  await api.getJob('b'.repeat(32));
  await api.cancelJob('b'.repeat(32));
  assert.equal(calls[0].url, '/api/v0/jobs/' + 'b'.repeat(32));
  assert.equal(calls[1].init.method, 'DELETE');
  for (const c of calls) assert.ok(!c.url.includes('?'));
  await assert.rejects(() => api.getJob('../info'));
  await assert.rejects(() => api.cancelJob(HASH));
  assert.equal(calls.length, 2);
});

test('error responses map to contract codes with Retry-After', async () => {
  const fetchImpl = async () => ({ ok: false, status: 429, headers: { get: (h) => (h === 'Retry-After' ? '120' : null) },
    json: async () => ({ error: { code: 'rate_limited', message: 'x' } }) });
  const api = createApi(fetchImpl);
  await assert.rejects(() => api.createJob(GOOD), (e) => e.code === 'rate_limited' && e.status === 429 && e.retryAfterS === 120);
  const down = createApi(async () => { throw new TypeError('Failed to fetch'); });
  await assert.rejects(() => down.info(), (e) => e.code === 'network');
});

test('fileUrl accepts only this job\'s file route; templateUrl rejects traversal', () => {
  const id = 'c'.repeat(32);
  assert.equal(fileUrl(id, { name: 'base.png', url: `/api/v0/jobs/${id}/files/base.png` }), `/api/v0/jobs/${id}/files/base.png`);
  assert.equal(fileUrl(id, { name: 'base.png', url: 'https://evil.example/x.png' }), null);
  assert.equal(fileUrl(id, { name: '../x' }), null);
  assert.equal(templateUrl('1.0.0', 'styles/flow-field.png'), '/templates/1.0.0/styles/flow-field.png');
  assert.equal(templateUrl('1.0.0', '../secret'), null);
  assert.equal(templateUrl('1.0.0', '//evil.example/a.png'), null);
  assert.equal(templateUrl('../1', 'a.png'), null);
});
