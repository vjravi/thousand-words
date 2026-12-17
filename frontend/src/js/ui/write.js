// ui/write.js — step 01: textarea, counter, live fingerprint (8 groups), debounced SR summary, errors.
import { canonicalize, validate, sha256Hex, MAX_CODE_POINTS } from '../hash.js';
import * as store from '../state.js';
import { $, el, clear, fillGroups, announce, replay, copyText } from './dom.js';
import { advance } from './motion.js';

const ERR = {
  'too_long': (n) => `That's ${n} characters. The limit is 1000 — please shorten it by ${n - MAX_CODE_POINTS}.`,
  empty: () => 'Your message is empty once spaces and line breaks at the start and end are removed.',
  surrogate: () => 'Your message contains a broken character (often from a bad copy-paste). Please retype the last few characters you pasted.',
};

let debounceT = null;
let summaryT = null;
let seq = 0;
let lastErr = null;
let lastHash = null;

async function recompute() {
  const raw = $('msg').value;
  const my = ++seq;
  if (raw === '') {
    store.set({ msg: { raw: false, canon: null, error: null, hash: null, seq: my } });
    return;
  }
  const canon = canonicalize(raw);
  const error = validate(canon);
  let hash = null;
  if (error !== 'empty' && error !== 'surrogate') {
    hash = await sha256Hex(canon.text);
    if (my !== seq) return; // a newer keystroke won
  }
  store.set({ msg: { raw: true, canon, error, hash, seq: my } });
}

export function forceRecompute() {
  clearTimeout(debounceT);
  return recompute();
}

function scheduleSummary(s) {
  clearTimeout(summaryT);
  summaryT = setTimeout(() => {
    const cur = store.get();
    if (cur.msg.hash && !cur.msg.error && cur.msg.seq === s.msg.seq) {
      const h = cur.msg.hash;
      announce(`Fingerprint updated, starts ${h.slice(0, 4)}, ends ${h.slice(-4)}. ${cur.msg.canon.length} characters.`);
    }
  }, 1000);
}

export function render(s) {
  const m = s.msg;
  const n = m.canon ? m.canon.length : 0;
  $('count-n').textContent = String(n);
  const counter = $('msg-count');
  counter.classList.toggle('is-near', n >= 900 && n <= MAX_CODE_POINTS);
  counter.classList.toggle('is-over', n > MAX_CODE_POINTS);
  $('msg').setAttribute('aria-invalid', m.error ? 'true' : 'false');

  const st = $('msg-status');
  st.className = 'msg-status';
  st.textContent = '';
  if (m.error) {
    st.classList.add('is-error');
    st.textContent = ERR[m.error](n);
    if (lastErr !== m.error) announce(st.textContent, true);
  } else if (n >= 900) {
    st.classList.add('is-info');
    st.textContent = `${MAX_CODE_POINTS - n} characters left.`;
  } else if (n > 0 && n < 20) {
    st.classList.add('is-info');
    st.textContent = "Short messages are easy to guess from the printed fingerprint. That's fine if it isn't a secret.";
  }
  lastErr = m.error;

  const fp = $('fp-value');
  if (m.hash) {
    fillGroups(fp, m.hash);
    fp.classList.toggle('is-invalid', !!m.error);
    if (m.error) fp.append(el('span', { className: 'fp-badge', text: '(not valid)' }));
    if (m.hash !== lastHash) {
      replay(fp, 'flash');
      scheduleSummary(s);
    }
  } else {
    fp.classList.remove('is-invalid');
    clear(fp).append(el('span', {
      className: 'fp-empty',
      text: m.error ? 'No fingerprint — fix the message above.' : 'Your fingerprint will appear here as you type.',
    }));
  }
  lastHash = m.hash;
  $('btn-copy-fp').disabled = !store.isValid(s);
}

export function init() {
  const msg = $('msg');
  msg.addEventListener('input', () => {
    clearTimeout(debounceT);
    debounceT = setTimeout(recompute, 80);
  });
  $('spell').addEventListener('change', (e) => {
    msg.spellcheck = e.target.checked;
    $('spell-note').textContent = e.target.checked
      ? 'Some browsers send text to an online spelling service when this is on.'
      : 'Spell check is off, so no text is sent to a spelling service.';
  });
  $('btn-clear').addEventListener('click', () => {
    if (!msg.value) return;
    if (!window.confirm("Clear your message? This can't be undone.")) return;
    msg.value = '';
    forceRecompute();
    msg.focus();
  });
  $('btn-copy-fp').addEventListener('click', (e) => {
    const h = store.get().msg.hash;
    if (h) copyText(h, e.currentTarget);
  });
  $('btn-continue').addEventListener('click', () => advance('styles'));
  // The browser may restore the field on reload; pick that up (memory only).
  if (msg.value) forceRecompute();
}
