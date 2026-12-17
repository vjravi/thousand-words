// E2E smoke test against the DEV mock server, driving headless Chromium over CDP (no npm deps).
// Run: node --test frontend/tests/e2e/smoke.test.mjs   (skips if no Chromium is found; set CHROME_BIN)
import { test, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createServer } from 'node:net';
import { findChrome, launch, evaluate, waitFor } from './cdp.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const MOCK = resolve(here, '..', '..', 'dev', 'mock_server.py');
const CHROME = findChrome();
const SECRET = 'Zebra lantern 4417, only for Maya';
const SECRET_PARTS = ['Zebra', 'lantern', '4417', 'Maya'];

let server;
let base;

const freePort = () => new Promise((res) => {
  const s = createServer();
  s.listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => res(p)); });
});

before(async () => {
  if (!CHROME) return;
  const port = await freePort();
  base = `http://localhost:${port}`;
  server = spawn('python3', ['-I', MOCK, '--port', String(port), '--speed', '8'], { stdio: ['ignore', 'pipe', 'inherit'] });
  await new Promise((res, rej) => {
    const t = setTimeout(() => rej(new Error('mock server did not start')), 20000);
    server.stdout.on('data', (d) => { if (String(d).includes('DEV mock server')) { clearTimeout(t); res(); } });
  });
});

after(() => { if (server) server.kill(); });

function watch(client) {
  const requests = [];
  const problems = [];
  client.on('Network.requestWillBeSent', (p) => requests.push({ url: p.request.url, method: p.request.method, body: p.request.postData || '' }));
  client.on('Runtime.exceptionThrown', (p) => problems.push('exception: ' + (p.exceptionDetails.exception?.description || p.exceptionDetails.text)));
  client.on('Runtime.consoleAPICalled', (p) => { if (p.type === 'error') problems.push('console.error: ' + JSON.stringify(p.args.map((a) => a.value))); });
  client.on('Log.entryAdded', (p) => { if (p.entry.level === 'error' && !/favicon|\/templates\/[^/]+\/index\.json$/.test(p.entry.url || '')) problems.push('log: ' + p.entry.text + ' ' + (p.entry.url || '')); });
  return { requests, problems };
}

test('full flow: write → style → preview → confirm → print files, with privacy checks', { skip: !CHROME && 'no Chromium found (set CHROME_BIN)', timeout: 90000 }, async () => {
  const { client, close } = await launch(CHROME);
  try {
    const w = watch(client);
    await client.send('Network.enable');
    await client.send('Runtime.enable');
    await client.send('Log.enable');
    await client.send('Page.enable');
    await client.send('Page.navigate', { url: base + '/' });
    await waitFor(client, `document.querySelectorAll('#style-grid .style-card').length === 12`);
    await waitFor(client, `document.getElementById('footer-engine').textContent === '0.0.0-mock'`);

    // 01 write (real key input via CDP)
    await evaluate(client, `document.getElementById('msg').focus()`);
    await client.send('Input.insertText', { text: '  ' + SECRET + '\n' });
    const want = createHash('sha256').update(SECRET, 'utf8').digest('hex');
    await waitFor(client, `document.querySelectorAll('#fp-value .g').length === 8`);
    assert.equal(await evaluate(client, `[...document.querySelectorAll('#fp-value .g')].map(g => g.textContent).join('')`), want);
    assert.equal(await evaluate(client, `document.getElementById('count-n').textContent`), String([...SECRET].length));
    await waitFor(client, `/^\\d+\\/64$/.test(document.getElementById('av-count').textContent)`);

    // 02 style
    await evaluate(client, `document.querySelector('#style-grid input[value="marbling"]').closest('label').click()`);
    await waitFor(client, `!document.getElementById('btn-preview').disabled`);

    // 03 preview
    await evaluate(client, `document.getElementById('btn-preview').click()`);
    await waitFor(client, `!document.getElementById('preview-loading').hidden`, 5000);
    await waitFor(client, `(() => { const i = document.getElementById('preview-img'); return !i.hidden && i.complete && i.naturalWidth > 0; })()`, 20000);
    assert.match(await evaluate(client, `document.getElementById('preview-cap').textContent`), new RegExp(want.slice(0, 8)));

    // 04 confirm
    assert.equal(await evaluate(client, `document.getElementById('exact').textContent`), SECRET);
    assert.ok(await evaluate(client, `document.getElementById('btn-make').disabled`));
    assert.match(await evaluate(client, `document.getElementById('notices').textContent`), /removed 3 space/);
    await evaluate(client, `document.getElementById('confirm-ok').click()`);
    await waitFor(client, `!document.getElementById('btn-make').disabled`);
    await evaluate(client, `document.getElementById('btn-make').click()`);

    // 05 print files
    await waitFor(client, `!document.getElementById('print-progress').hidden`, 5000);
    await waitFor(client, `!document.getElementById('print-done').hidden`, 30000);
    assert.equal(await evaluate(client, `document.activeElement && document.activeElement.id`), 'done-h');
    const links = await evaluate(client, `[...document.querySelectorAll('#downloads a')].map(a => [a.getAttribute('href'), a.getAttribute('download')])`);
    assert.equal(links.length, 5);
    for (const [href, name] of links) {
      assert.match(href, /^\/api\/v0\/jobs\/[0-9a-f]{32}\/files\/[a-z0-9.-]+$/);
      assert.match(name, /^tw_[0-9a-f]{8}_marbling_/);
      const status = await evaluate(client, `fetch(${JSON.stringify(href)}).then(r => r.status)`);
      assert.equal(status, 200);
    }
    assert.equal(await evaluate(client, `document.getElementById('btn-make').textContent`), 'Print files ready ↓');

    // An edit afterwards: confirmation resets, preview and files are labelled out of date.
    await evaluate(client, `document.getElementById('msg').focus()`);
    await client.send('Input.insertText', { text: '!' });
    await waitFor(client, `!document.getElementById('confirm-reset').hidden`);
    assert.equal(await evaluate(client, `document.getElementById('confirm-ok').checked`), false);
    assert.equal(await evaluate(client, `document.getElementById('preview-stale').hidden`), false);
    assert.equal(await evaluate(client, `document.getElementById('done-stale').hidden`), false);

    // Privacy: the message never leaves the page; nothing stored.
    assert.equal(await evaluate(client, `localStorage.length + sessionStorage.length`), 0);
    assert.equal(await evaluate(client, `document.cookie`), '');
    assert.ok(!(await evaluate(client, `location.href`)).includes('Zebra'));
    const origin = new URL(base).origin;
    for (const r of w.requests) {
      if (r.url.startsWith('data:') || r.url.startsWith('blob:')) continue;
      assert.equal(new URL(r.url).origin, origin, 'third-party request: ' + r.url);
      for (const part of SECRET_PARTS) {
        assert.ok(!decodeURIComponent(r.url).includes(part), 'message in URL: ' + r.url);
        assert.ok(!r.body.includes(part), 'message in request body');
      }
      if (r.method === 'POST') {
        assert.deepEqual(Object.keys(JSON.parse(r.body)).sort(), ['engine_version', 'kind', 'message_hash', 'style_id']);
      }
    }
    const posts = w.requests.filter((r) => r.method === 'POST').map((r) => JSON.parse(r.body).kind);
    assert.deepEqual(posts, ['preview', 'print']);
    assert.deepEqual(w.problems, [], 'console errors / CSP violations');
  } finally {
    close();
  }
});

test('errors, cancel and empty states', { skip: !CHROME && 'no Chromium found', timeout: 60000 }, async () => {
  const { client, close } = await launch(CHROME, { reducedMotion: true });
  try {
    await client.send('Page.navigate', { url: base + '/' });
    await waitFor(client, `document.querySelectorAll('#style-grid .style-card').length === 12`);
    assert.equal(await evaluate(client, `getComputedStyle(document.documentElement).scrollBehavior`), 'auto');
    // whitespace-only → C-07; too long → C-06 with aria-invalid
    await evaluate(client, `document.getElementById('msg').focus()`);
    await client.send('Input.insertText', { text: '   ' });
    await waitFor(client, `/empty once spaces/.test(document.getElementById('msg-status').textContent)`);
    await evaluate(client, `(() => { const m = document.getElementById('msg'); m.value = 'x'.repeat(1001); m.dispatchEvent(new Event('input')); })()`);
    await waitFor(client, `/limit is 1000/.test(document.getElementById('msg-status').textContent)`);
    assert.equal(await evaluate(client, `document.getElementById('msg').getAttribute('aria-invalid')`), 'true');
    assert.equal(await evaluate(client, `document.getElementById('btn-make').textContent`), 'Fix your message first');
    // valid again, cancel a preview
    await evaluate(client, `(() => { const m = document.getElementById('msg'); m.value = 'cancel me please'; m.dispatchEvent(new Event('input')); })()`);
    await evaluate(client, `document.querySelector('#style-grid input[value="nebula"]').closest('label').click()`);
    await waitFor(client, `!document.getElementById('btn-preview').disabled`);
    await evaluate(client, `document.getElementById('btn-preview').click()`);
    await waitFor(client, `!document.getElementById('btn-preview-cancel').hidden`);
    await evaluate(client, `document.getElementById('btn-preview-cancel').click()`);
    await waitFor(client, `/Cancelled/.test(document.getElementById('preview-error').textContent)`);
  } finally {
    close();
  }
});
