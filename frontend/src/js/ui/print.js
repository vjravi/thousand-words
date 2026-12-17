// ui/print.js — step 05: kind "print" job with named stages, progress, cancel, errors; then sheet preview
// and downloads (PNG 8×10, PNG 10×12, PDFs, screen image). Also the client-only "Verify a print".
import * as store from '../state.js';
import { fileUrl } from '../api.js';
import { $, el, clear, announce, setBar, hashLines } from './dom.js';
import { runJob, errorCopy } from './jobs.js';
import { advance } from './motion.js';
import { styleName } from './styles.js';
import { engineBlocker } from './preview.js';

const STAGES = [
  { id: 'preparing', label: 'Preparing' },
  { id: 'diffusing', label: 'Painting' },
  { id: 'upscaling', label: 'Sharpening to 300 dpi' },
  { id: 'layout', label: 'Adding the fingerprint strip' },
  { id: 'encoding', label: 'Saving files' },
];

const FILE_LABELS = {
  'sheet-8x10.png': ['8×10 in sheet', 'PNG'],
  'sheet-10x12.png': ['10×12 in sheet', 'PNG'],
  'sheet-8x10.pdf': ['8×10 in sheet', 'PDF'],
  'sheet-10x12.pdf': ['10×12 in sheet', 'PDF'],
  'screen.png': ['Screen image', 'PNG'],
};
const FILE_ORDER = Object.keys(FILE_LABELS);

let handle = null;
let ticker = null;
let saidStage = null;
let sheetSize = '8';

function stageLabel(st, job) {
  if (st.id === 'diffusing' && job && job.stage === 'diffusing' && job.step && job.steps) return `Painting (step ${job.step} of ${job.steps})`;
  return st.label;
}

export function start() {
  const s = store.get();
  if (handle || !s.confirmed || !store.isValid(s) || !s.styleId || engineBlocker(s)) return;
  const key = store.renderKey(s);
  const snap = { hash: s.msg.hash, styleId: s.styleId, engine: store.engineVersion(s) };
  saidStage = null;
  store.set({ print: { status: 'running', job: null, key, hash: snap.hash, hash8: snap.hash.slice(0, 8), styleId: snap.styleId, files: [], error: null, startedAt: Date.now() } });
  advance('files');
  announce('Making print files.');
  clearInterval(ticker);
  ticker = setInterval(() => render(store.get()), 1000);
  handle = runJob({
    kind: 'print', hash: snap.hash, styleId: snap.styleId, engine: snap.engine,
    onUpdate: (job) => store.set({ print: { ...store.get().print, job } }),
    onDone: (job) => {
      handle = null;
      clearInterval(ticker);
      const files = (job.files || [])
        .map((f) => ({ ...f, href: fileUrl(job.id, f) }))
        .filter((f) => f.href);
      store.set({ print: { ...store.get().print, status: 'done', job, files } });
      announce('Your print files are ready.');
      setTimeout(() => $('done-h').focus(), 0); // once, after completion (ui-spec §6)
    },
    onError: (err) => {
      handle = null;
      clearInterval(ticker);
      store.set({ print: { ...store.get().print, status: 'error', error: { code: err.code, retryAfterS: err.retryAfterS } } });
      setTimeout(() => $('print-error').focus(), 0);
    },
  });
}

function renderProgress(p) {
  const job = p.job;
  const ol = $('stages');
  const idx = job && job.state === 'running' ? STAGES.findIndex((x) => x.id === job.stage) : -1;
  clear(ol);
  STAGES.forEach((st, i) => {
    ol.append(el('li', { className: i < idx ? 'is-done' : i === idx ? 'is-active' : null, text: stageLabel(st, job) }));
  });
  if (idx >= 0 && saidStage !== STAGES[idx].id) { saidStage = STAGES[idx].id; announce(STAGES[idx].label); }
  const q = $('print-queue');
  if (job && job.state === 'queued') {
    q.hidden = false;
    q.textContent = job.queue_position ? `Waiting in line (number ${job.queue_position})…` : 'Waiting for the engine…';
  } else if (job && job.state === 'cancelling') {
    q.hidden = false;
    q.textContent = 'Cancelling…';
  } else q.hidden = true;
  const frac = job && typeof job.progress === 'number' ? job.progress : 0;
  const txt = idx >= 0 ? stageLabel(STAGES[idx], job) : 'Waiting';
  setBar($('print-bar'), $('print-fill'), frac, txt);
  const secs = Math.floor((Date.now() - p.startedAt) / 1000);
  const eta = job && typeof job.eta_s === 'number' ? ` · about ${Math.max(1, Math.round(job.eta_s))} s left` : '';
  $('print-elapsed').textContent = `${secs} s elapsed${eta}`;
}

function renderError(p) {
  const box = $('print-error');
  if (p.status !== 'error' || !p.error) { box.hidden = true; return; }
  box.hidden = false;
  clear(box);
  const cancelled = p.error.code === 'cancelled';
  box.className = 'callout ' + (cancelled ? 'callout--warn' : 'callout--error');
  if (!cancelled) box.append(el('span', { className: 'callout__icon', 'aria-hidden': 'true', text: '!' }));
  box.append(el('span', { text: errorCopy(p.error) }));
  const retry = el('button', { type: 'button', className: 'btn btn--quiet btn--sm', text: 'Try again' });
  retry.addEventListener('click', () => {
    if (p.error.code === 'engine_mismatch') { window.location.reload(); return; }
    const s = store.get();
    if (s.confirmed) start();
    else advance('confirm');
  });
  box.append(retry);
}

function fmtBytes(n) {
  if (!Number.isFinite(n)) return '';
  return n >= 1e6 ? `${(n / 1e6).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1e3))} KB`;
}

function renderDone(s) {
  const p = s.print;
  const name = styleName(p.styleId);
  $('done-summary').textContent = `${name}, fingerprint ${p.hash8}. 300 dpi files for any print shop or your own printer.`;
  const stale = p.key !== store.renderKey(s);
  const st = $('done-stale');
  st.hidden = !stale;
  if (stale) st.textContent = `These files were made from your previous message (${p.hash8}…). Make print files again to use the current one.`;

  const ul = clear($('downloads'));
  const files = [...p.files].sort((a, b) => FILE_ORDER.indexOf(a.name) - FILE_ORDER.indexOf(b.name));
  for (const f of files) {
    const [title, fmt] = FILE_LABELS[f.name] || [f.name, (f.format || '').toUpperCase()];
    const dims = f.width && f.height ? `${f.width}×${f.height} px` : '';
    const dpi = f.dpi && fmt === 'PNG' && f.name !== 'screen.png' ? `${f.dpi} dpi` : '';
    const meta = [fmt, dims, dpi, fmtBytes(f.bytes)].filter(Boolean).join(', ');
    const a = el('a', { className: 'btn btn--dark', href: f.href, download: f.download_name || f.name }, [
      `Download ${title}`, el('small', { text: meta }),
    ]);
    ul.append(el('li', {}, [a]));
  }

  const screen = p.files.find((f) => f.name === 'screen.png');
  const art = $('sheet-art');
  const want = screen ? screen.href + '?inline=1' : null;
  if (art.dataset.src !== (want || '')) {
    clear(art);
    art.dataset.src = want || '';
    if (want) art.append(el('img', { src: want, alt: '' }));
  }
  const lines = hashLines(p.hash);
  $('strip-1').textContent = `sha256 ${lines[0]} ${lines[1]}`;
  $('strip-2').textContent = `style ${p.styleId} · engine ${store.engineVersion(s) || '—'} · hp1`;
}

function setSheet(size) {
  sheetSize = size;
  $('sheet').dataset.size = size;
  $('sheet-8').setAttribute('aria-pressed', String(size === '8'));
  $('sheet-10').setAttribute('aria-pressed', String(size === '10'));
  $('sheet-cap').textContent = (size === '8'
    ? '8×10 in sheet: 8×8 in art on top, 2 in strip below.'
    : '10×12 in sheet: 10×10 in art on top, 2 in strip below.')
    + ' The bottom strip carries the fingerprint, style and engine version, so anyone can verify the print.';
}

function renderVerify(s) {
  const v = $('verify-in').value.replace(/\s+/g, '').toLowerCase();
  const out = $('verify-out');
  out.className = 'msg-status';
  out.textContent = '';
  if (!v) return;
  if (!/^[0-9a-f]{64}$/.test(v)) { out.classList.add('is-error'); out.textContent = 'A fingerprint is 64 characters, 0–9 and a–f.'; return; }
  if (!store.isValid(s)) { out.classList.add('is-info'); out.textContent = 'Write the message in step 01 first, then compare.'; return; }
  if (v === s.msg.hash) { out.classList.add('is-ok'); out.textContent = 'Match. This print was made from the message above.'; }
  else { out.classList.add('is-error'); out.textContent = 'No match. The message above makes a different fingerprint. Check every character, space and line break.'; }
}

export function render(s) {
  const p = s.print;
  const running = p.status === 'running';
  const done = p.status === 'done';
  $('files-locked').hidden = done;
  $('files-lead').textContent = done
    ? '300 dpi PNG and PDF for any print shop or your own printer. Download now, or re-make them any time.'
    : '300 dpi PNG and PDF for any print shop or your own printer. Confirm your message in step 04 to unlock them.';
  $('print-progress').hidden = !running;
  if (running) renderProgress(p);
  renderError(p);
  $('print-done').hidden = !done;
  if (done) renderDone(s);
  renderVerify(s);
}

export function init() {
  $('btn-print-cancel').addEventListener('click', () => { if (handle) handle.cancel(); });
  $('sheet-8').addEventListener('click', () => setSheet('8'));
  $('sheet-10').addEventListener('click', () => setSheet('10'));
  $('btn-again').addEventListener('click', () => {
    advance('write', { focus: false });
    $('msg').focus({ preventScroll: true });
  });
  $('verify-in').addEventListener('input', () => renderVerify(store.get()));
  setSheet(sheetSize);
}
