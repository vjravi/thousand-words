// ui/jobs.js polling/cancel logic and try.js flip rule, with fake api + zero-delay sleep.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { runJob, errorCopy } from '../src/js/ui/jobs.js';

const HASH = 'a'.repeat(64);
const ID = 'f'.repeat(32);

function fakeApi(states) {
  const log = [];
  let i = 0;
  return {
    log,
    createJob: async (b) => { log.push(['create', b]); return { id: ID, ...states[i++] }; },
    getJob: async (id) => { log.push(['get', id]); return { id: ID, ...states[Math.min(i++, states.length - 1)] }; },
    cancelJob: async (id) => { log.push(['cancel', id]); return { id, state: 'cancelling' }; },
  };
}

const run = (api, extra = {}) => new Promise((resolve) => {
  const updates = [];
  const delays = [];
  const h = runJob({
    kind: 'preview', hash: HASH, styleId: 'nebula', engine: '1.0.0', api,
    sleep: async (ms) => { delays.push(ms); },
    onUpdate: (j) => updates.push(j.state),
    onDone: (j) => resolve({ ok: j, updates, delays, h }),
    onError: (e) => resolve({ err: e, updates, delays, h }),
    ...extra,
  });
});

test('polls until succeeded with contract intervals', async () => {
  const api = fakeApi([{ state: 'queued', queue_position: 5 }, { state: 'queued', queue_position: 2 }, { state: 'running' }, { state: 'succeeded', files: [] }]);
  const r = await run(api);
  assert.ok(r.ok);
  assert.deepEqual(r.updates, ['queued', 'queued', 'running', 'succeeded']);
  assert.deepEqual(r.delays, [5000, 3000, 1000]);
  assert.deepEqual(Object.keys(api.log[0][1]).sort(), ['engine_version', 'kind', 'message_hash', 'style_id']);
});

test('failed job surfaces its error code', async () => {
  const r = await run(fakeApi([{ state: 'running' }, { state: 'failed', error: { code: 'out_of_memory' } }]));
  assert.equal(r.err.code, 'out_of_memory');
  assert.match(errorCopy(r.err), /ran out of memory/);
});

test('cancel sends DELETE and reports cancelled', async () => {
  const api = fakeApi([{ state: 'running' }]);
  let handle;
  const done = new Promise((resolve) => {
    handle = runJob({
      kind: 'print', hash: HASH, styleId: 'nebula', engine: '1.0.0', api,
      sleep: () => new Promise((r) => setTimeout(r, 5)),
      onUpdate: () => {}, onDone: () => resolve('done'), onError: (e) => resolve(e.code),
    });
  });
  await new Promise((r) => setTimeout(r, 2));
  await handle.cancel();
  assert.equal(await done, 'cancelled');
  assert.ok(api.log.some(([k]) => k === 'cancel'));
});

test('error copy covers contract codes', () => {
  assert.match(errorCopy({ code: 'network' }), /docker compose up/);
  assert.match(errorCopy('cancelled'), /Nothing was saved/);
  assert.match(errorCopy({ code: 'rate_limited', retryAfterS: 600 }), /10 min/);
  assert.match(errorCopy('something_new'), /Something went wrong/);
});
