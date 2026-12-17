// ui/preview.js — step 03: one base render of the chosen style (kind "preview"), with progress, queue,
// cancel, errors, and a stale overlay when the message or style changes afterwards.
import * as store from '../state.js';
import { fileUrl } from '../api.js';
import { $, el, clear, announce, hashLines } from './dom.js';
import { runJob, errorCopy } from './jobs.js';
import { advance } from './motion.js';
import { styleName } from './styles.js';

let handle = null;
let ticker = null;
let shownUrl = null;

/** Why the engine can't take a job right now (or null). Shared with step 04. */
export function engineBlocker(s) {
  if (s.infoError) return 'Waiting for the engine on your computer.';
  if (!s.info) return 'Connecting to the engine on your computer…';
  const w = s.info.weights && s.info.weights.state;
  if (w && w !== 'ready') return 'Waiting for the model download to finish.';
  return null;
}

function stageText(job) {
  if (!job) return '';
  if (job.state === 'queued') return job.queue_position ? `Waiting in line (number ${job.queue_position})…` : 'Waiting for the engine…';
  if (job.state === 'cancelling') return 'Cancelling…';
  if (job.stage === 'diffusing' && job.step && job.steps) return `Painting (step ${job.step} of ${job.steps})`;
  if (job.stage === 'encoding') return 'Saving the preview';
  return 'Preparing';
}

function start() {
  const s = store.get();
  if (!store.isValid(s) || !s.styleId || engineBlocker(s) || handle) return;
  const key = store.renderKey(s);
  const snap = { hash: s.msg.hash, styleId: s.styleId, engine: store.engineVersion(s) };
  store.set({ preview: { ...s.preview, status: 'running', job: null, startedAt: Date.now(), error: null, pendingKey: key, pendingHash8: snap.hash.slice(0, 8), pendingStyle: snap.styleId } });
  announce('Making a preview.');
  clearInterval(ticker);
  ticker = setInterval(() => render(store.get()), 1000);
  handle = runJob({
    kind: 'preview', hash: snap.hash, styleId: snap.styleId, engine: snap.engine,
    onUpdate: (job) => store.set({ preview: { ...store.get().preview, job } }),
    onDone: (job) => {
      handle = null;
      clearInterval(ticker);
      const file = (job.files || []).find((f) => f.name === 'base.png') || (job.files || [])[0];
      const url = file ? fileUrl(job.id, file) : null;
      if (!url) {
        store.set({ preview: { ...store.get().preview, status: 'error', error: { code: 'failed' } } });
        return;
      }
      store.set({ preview: { status: 'done', job, key, hash8: snap.hash.slice(0, 8), hash: snap.hash, styleId: snap.styleId, url: url + '?inline=1', error: null } });
      announce('Preview ready.');
      advance('confirm');
    },
    onError: (err) => {
      handle = null;
      clearInterval(ticker);
      const prev = store.get().preview;
      // Keep an earlier finished preview visible (it may become stale); show the error below.
      store.set({ preview: { ...prev, status: prev.url ? 'done' : 'error', error: { code: err.code, retryAfterS: err.retryAfterS } } });
      if (err.code === 'cancelled') { announce('Cancelled. Nothing was saved.'); $('btn-preview').focus(); }
      else setTimeout(() => $('preview-error').focus(), 0);
    },
  });
}

function showError(p) {
  const box = $('preview-error');
  if (!p.error) { box.hidden = true; return; }
  box.hidden = false;
  clear(box);
  const cancelled = p.error.code === 'cancelled';
  box.className = 'callout ' + (cancelled ? 'callout--warn' : 'callout--error');
  if (!cancelled) box.append(el('span', { className: 'callout__icon', 'aria-hidden': 'true', text: '!' }));
  box.append(el('span', { text: errorCopy(p.error) }));
  const retry = el('button', { type: 'button', className: 'btn btn--quiet btn--sm', text: 'Try again' });
  retry.addEventListener('click', () => {
    if (p.error.code === 'engine_mismatch') { window.location.reload(); return; }
    start();
  });
  box.append(retry);
}

export function render(s) {
  const p = s.preview;
  const ready = store.isValid(s) && !!s.styleId;
  const blocker = engineBlocker(s);
  const running = p.status === 'running';
  const done = !!p.url;
  const stale = done && p.key !== store.renderKey(s);

  // Frame contents
  $('preview-empty').hidden = running || done;
  $('preview-empty').textContent = ready ? 'Ready — make a preview to see your image.' : 'Write a message and choose a style to see a preview.';
  $('preview-loading').hidden = !running;
  $('preview-fig').setAttribute('aria-busy', running ? 'true' : 'false');
  if (running) {
    const secs = Math.floor((Date.now() - p.startedAt) / 1000);
    $('preview-status').textContent = `Making a quick preview… ${secs} s`;
    const q = $('preview-queue');
    q.hidden = !p.job;
    q.textContent = stageText(p.job);
  } else {
    $('preview-queue').hidden = true;
  }

  const img = $('preview-img');
  img.hidden = !done || running;
  if (done && p.url !== shownUrl) {
    shownUrl = p.url;
    img.src = p.url;
  }
  if (done) {
    const name = styleName(p.styleId);
    img.alt = `Preview of your image in the ${name} style`;
    const lines = hashLines(p.hash);
    const strip = clear($('preview-strip'));
    strip.append(lines[0], el('br'), lines[1], el('br'), `${p.styleId} · engine ${store.engineVersion(s) || '—'} · hp1`);
    $('preview-cap').textContent = `Low-resolution preview · ${p.hash8} · ${name}. The print file is sharper but the same picture.`;
  } else {
    clear($('preview-strip'));
    $('preview-cap').textContent = 'Low-resolution preview. The print file is sharper, but the same picture.';
  }
  $('preview-fig').classList.toggle('is-stale', stale && !running);
  $('preview-stale').hidden = !(stale && !running);

  // Button + reason
  const b = $('btn-preview');
  b.textContent = done ? 'Update preview' : 'Make a preview';
  let reason = '';
  if (!ready) reason = 'Write a message and choose a style to see a preview.';
  else if (blocker) reason = blocker;
  else if (running) reason = '';
  else if (done && !stale) reason = 'This preview is up to date.';
  b.disabled = !!reason || running;
  $('preview-reason').textContent = reason;
  $('btn-preview-cancel').hidden = !running;

  showError(running ? { error: null } : p);
}

export function init() {
  $('btn-preview').addEventListener('click', start);
  $('btn-preview-cancel').addEventListener('click', () => { if (handle) handle.cancel(); });
}
