// ui/text.js — display helpers for the confirm step (not part of hashing): which characters are
// invisible, and how to show spaces / line breaks / invisible characters visibly.

// Invisible / formatting / bidi characters worth flagging. ZWJ (U+200D) and variation selectors are
// excluded: they are a normal part of emoji sequences.
const INVISIBLE = /[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b\u200c\u200e\u200f\u2028\u2029\u202a-\u202e\u2060-\u2064\u2066-\u206f\u3164\ufeff\uffa0]/u;
// Visible-but-unusual spaces: shown as codes when "Show spaces" is on, not counted as invisible.
const ODD_SPACE = /[\u00a0\u1680\u2000-\u200a\u202f\u205f\u3000]/u;

export function isInvisible(ch) {
  return INVISIBLE.test(ch);
}

export function countInvisible(text) {
  let n = 0;
  for (const ch of text) if (INVISIBLE.test(ch)) n++;
  return n;
}

export function codeLabel(ch) {
  return '[U+' + ch.codePointAt(0).toString(16).toUpperCase().padStart(4, '0') + ']';
}

/** Tokens for the exact-message box: [{t: 'text'|'ws'|'inv', s}]. Rendered with textContent only. */
export function tokens(text, showWs) {
  const out = [];
  let buf = '';
  const flush = () => { if (buf) { out.push({ t: 'text', s: buf }); buf = ''; } };
  for (const ch of text) {
    if (INVISIBLE.test(ch)) { flush(); out.push({ t: 'inv', s: codeLabel(ch) }); continue; }
    if (!showWs) { buf += ch; continue; }
    if (ch === ' ') { flush(); out.push({ t: 'ws', s: '·' }); }
    else if (ch === '\t') { flush(); out.push({ t: 'ws', s: '→' }); buf += '\t'; }
    else if (ch === '\n') { flush(); out.push({ t: 'ws', s: '↵' }); buf += '\n'; }
    else if (ODD_SPACE.test(ch)) { flush(); out.push({ t: 'inv', s: codeLabel(ch) }); }
    else buf += ch;
  }
  flush();
  return out;
}

export function hasEmojiOrMarks(text) {
  try {
    return /\p{Extended_Pictographic}|\p{M}/u.test(text);
  } catch (e) {
    return false;
  }
}
