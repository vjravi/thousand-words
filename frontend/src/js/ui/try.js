// ui/try.js — "One character changes everything": the user's message vs. the same message with its last
// character flipped. Both fingerprints and the N/64 count are live (in-browser hashing only); the two
// pictures are the pre-rendered demo pair (ui/samples.js), never made from the user's message.
import { canonicalize, sha256Hex } from '../hash.js';
import * as store from '../state.js';
import { $, el, clear, replay } from './dom.js';
import { DEMO_PAIR } from '../catalog.js';

let seq = 0;
let lastKey = null;

/** Flips the last code point the way the canvas does. Exported for tests. */
export function flipLast(text) {
  const cps = Array.from(text);
  const old = cps[cps.length - 1];
  let nw;
  if (old === '.') nw = '!';
  else if (old === '!') nw = '.';
  else if (old.toUpperCase() !== old && Array.from(old.toUpperCase()).length === 1) nw = old.toUpperCase();
  else if (old.toLowerCase() !== old && Array.from(old.toLowerCase()).length === 1) nw = old.toLowerCase();
  else nw = '.';
  return { prefix: cps.slice(0, -1).join(''), old, nw };
}

function tail(prefix) {
  const cps = Array.from(prefix);
  return cps.length > 34 ? '…' + cps.slice(-34).join('') : prefix;
}

function hashSpans(node, hex, other, cls) {
  clear(node);
  let diff = 0;
  let group = null;
  for (let k = 0; k < hex.length; k++) {
    if (k % 8 === 0) { group = el('span', { className: 'g' }); node.append(group); }
    const d = hex[k] !== other[k];
    if (d) diff++;
    group.append(el('span', { className: d ? cls : null, text: hex[k] }));
  }
  return diff;
}

export async function render(s) {
  const useUser = store.isValid(s);
  const key = useUser ? s.msg.hash : 'demo';
  if (key === lastKey) return;
  lastKey = key;
  const my = ++seq;

  let a;
  let parts;
  if (useUser) {
    a = s.msg.canon.text;
    parts = flipLast(a);
  } else {
    a = DEMO_PAIR[0];
    parts = { prefix: DEMO_PAIR[0].slice(0, -1), old: DEMO_PAIR[0].slice(-1), nw: DEMO_PAIR[1].slice(-1) };
  }
  const b = canonicalize(parts.prefix + parts.nw).text; // variant is canonicalized the same way
  const [ha, hb] = await Promise.all([useUser ? Promise.resolve(s.msg.hash) : sha256Hex(a), sha256Hex(b)]);
  if (my !== seq) return;

  $('av-label-a').textContent = useUser ? 'Your message ends' : 'Demo message (write yours above)';
  $('try-lead').textContent = useUser
    ? 'On the right is your message with its last character changed. That one change gives a new fingerprint and a different picture.'
    : 'Until you write something, this shows a demo message. On the right, its last character is changed: a new fingerprint and a different picture.';
  const pre = tail(parts.prefix);
  $('av-pre').textContent = pre;
  $('av-pre-b').textContent = pre;
  $('av-old').textContent = parts.old;
  $('av-new').textContent = parts.nw;
  hashSpans($('av-hash-a'), ha, hb, 'd-a');
  const n = hashSpans($('av-hash-b'), hb, ha, 'd-b');
  const num = $('av-count');
  num.textContent = `${n}/64`;
  replay(num, 'flash');
}
