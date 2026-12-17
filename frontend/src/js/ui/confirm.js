// ui/confirm.js — step 04: exact normalized message, show-whitespace toggle, notices, summary,
// checkbox (reset on any change), and the "Make print files" button states.
import * as store from '../state.js';
import { $, el, clear, fillGroups, announce } from './dom.js';
import { tokens, countInvisible, hasEmojiOrMarks } from './text.js';
import { reveal } from './motion.js';
import { styleName } from './styles.js';
import { engineBlocker } from './preview.js';

let autoWsFor = null;
let startPrint = () => {};

export function setStartPrint(fn) { startPrint = fn; }

function renderExact(s) {
  const text = s.msg.canon.text;
  const inv = countInvisible(text);
  const showWs = $('show-ws');
  // Auto-on once per message hash when invisible characters exist.
  if (inv && autoWsFor !== s.msg.hash) { showWs.checked = true; autoWsFor = s.msg.hash; }
  const box = clear($('exact'));
  for (const t of tokens(text, showWs.checked)) {
    if (t.t === 'text') box.append(document.createTextNode(t.s));
    else box.append(el('span', { className: t.t, 'aria-hidden': t.t === 'ws' ? 'true' : null, text: t.s }));
  }

  const ul = clear($('notices'));
  const note = (txt, warn) => ul.append(el('li', { className: warn ? 'is-warn' : null, text: txt }));
  const i = s.msg.canon.info;
  const trimmed = i.trimmedLead + i.trimmedTrail;
  if (trimmed) note(`We removed ${trimmed} space(s) or line break(s) from the start or end. These don't count.`);
  if (i.lineEndings) note("Line breaks were converted to a standard form. This doesn't change how your message looks.");
  if (i.nfcChanged) note('Some characters were converted to their standard Unicode form. They look the same.');
  if (inv) note(`Your message contains ${inv} invisible character(s), shown as [U+…]. They change the fingerprint. Remove them if you didn't mean to add them.`, true);
  if (hasEmojiOrMarks(text)) note('Emoji and accented letters are kept exactly. On another device they may look slightly different but the fingerprint is the same.');

  $('sum-style').textContent = `${styleName(s.styleId)} (${s.styleId})`;
  $('sum-count').textContent = String(s.msg.canon.length);
  $('sum-start').textContent = s.msg.hash.slice(0, 8);
  fillGroups($('sum-fp'), s.msg.hash);
  const ev = store.engineVersion(s);
  $('sum-engine').textContent = ev ? `${ev} · hp1` : '— · hp1';
}

export function render(s) {
  const valid = store.isValid(s);
  const ready = valid && !!s.styleId;
  const key = store.renderKey(s);

  // Any change to message or style after ticking → untick + C-38.
  if (s.confirmed && s.confirmedKey !== key) {
    $('confirm-ok').checked = false;
    store.set({ confirmed: false, confirmedKey: null, confirmReset: true });
    announce('You changed your message or style, so please check and confirm again.');
    return; // re-rendered on the next tick
  }
  $('confirm-reset').hidden = !s.confirmReset;
  $('confirm-needs').hidden = ready;
  $('confirm-body').hidden = !ready;
  if (ready) renderExact(s);

  const p = s.print;
  const printing = p.status === 'running';
  const filesReady = p.status === 'done' && p.key === key;
  const blocker = engineBlocker(s);
  let label = 'Make print files';
  let reason = '';
  if (!s.msg.raw || s.msg.error === 'empty') { label = 'Write a message first'; reason = 'Write a message and choose a style first.'; }
  else if (s.msg.error) { label = 'Fix your message first'; reason = 'Fix your message first.'; }
  else if (!s.styleId) { label = 'Choose a style first'; reason = 'Choose a style first.'; }
  else if (printing) { label = 'Making print files…'; reason = 'Print files are being made — see step 05.'; }
  else if (filesReady) { label = 'Print files ready ↓'; reason = ''; }
  else if (!s.confirmed) { label = 'Tick the box above to continue'; reason = 'Tick the box above to continue.'; }
  else if (blocker) { reason = blocker; }
  const b = $('btn-make');
  b.textContent = label;
  b.disabled = !!reason;
  $('make-reason').textContent = reason;
}

export function init() {
  $('show-ws').addEventListener('change', () => render(store.get()));
  $('confirm-ok').addEventListener('change', (e) => {
    const s = store.get();
    const on = e.target.checked;
    store.set({ confirmed: on, confirmedKey: on ? store.renderKey(s) : null, confirmReset: on ? false : s.confirmReset });
    if (on) setTimeout(() => reveal($('btn-make')), 120);
  });
  $('btn-make').addEventListener('click', () => {
    const s = store.get();
    if (s.print.status === 'done' && s.print.key === store.renderKey(s)) {
      reveal($('files'), 'start');
      $('done-h').focus({ preventScroll: true });
      return;
    }
    startPrint();
  });
}
