/* Thousand Words — T-06 mock: hashing-spec hp1 canonicalization + SHA-256 (Web Crypto).
   Throwaway spike code. The message never leaves this function's caller: no network, no storage. */
(function () {
  'use strict';
  var TW = (window.TW = window.TW || {});

  var MAX = 1000;
  // hashing-spec §1.3 explicit trim set (NOT String.prototype.trim)
  var TRIM = new Set(['\u0009', '\u000A', '\u000B', '\u000C', '\u000D', ' ', ' ', '﻿']);
  var LONE_SURROGATE = /[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(^|[^\uD800-\uDBFF])[\uDC00-\uDFFF]/;
  // Invisible / formatting / bidi characters worth flagging (ZWJ and emoji variation selectors excluded:
  // they are a normal part of emoji sequences).
  var INVISIBLE = /[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b\u200c\u200e\u200f\u2028\u2029\u202a-\u202e\u2060-\u2064\u2066-\u206f\u3164\ufeff\uffa0]/g;
  // Visible-but-unusual spaces: shown as codes when "Show spaces" is on, not counted as invisible.
  var ODD_SPACE = /[\u00a0\u1680\u2000-\u200a\u202f\u205f\u3000]/;

  function normalize(raw) {
    var info = { lineEndings: false, nfcChanged: false, trimmedLead: 0, trimmedTrail: 0 };
    var s = raw.replace(/\r\n?/g, '\n');
    if (s !== raw) info.lineEndings = true;
    var n = s.normalize('NFC');
    if (n !== s) info.nfcChanged = true;
    var chars = Array.from(n);
    var a = 0, b = chars.length;
    while (a < b && TRIM.has(chars[a])) a++;
    while (b > a && TRIM.has(chars[b - 1])) b--;
    info.trimmedLead = a;
    info.trimmedTrail = chars.length - b;
    var text = chars.slice(a, b).join('');
    return { text: text, length: b - a, info: info };
  }

  function validate(norm) {
    if (LONE_SURROGATE.test(norm.text)) return 'surrogate';
    if (norm.length === 0) return 'empty';
    if (norm.length > MAX) return 'too-long';
    return null;
  }

  function hex(buf) {
    var out = '', v = new Uint8Array(buf);
    for (var i = 0; i < v.length; i++) out += (v[i] < 16 ? '0' : '') + v[i].toString(16);
    return out;
  }

  function cryptoOk() { return !!(window.crypto && window.crypto.subtle && window.TextEncoder); }

  function sha256Hex(text) {
    // UTF-8, no BOM (TextEncoder never emits a BOM)
    return window.crypto.subtle.digest('SHA-256', new TextEncoder().encode(text)).then(hex);
  }

  function hexToBytes(h) {
    var out = new Uint8Array(h.length / 2);
    for (var i = 0; i < out.length; i++) out[i] = parseInt(h.substr(i * 2, 2), 16);
    return out;
  }

  function invisibles(text) {
    var m = text.match(INVISIBLE);
    return m ? m.length : 0;
  }

  function codeLabel(ch) {
    return '[U+' + ch.codePointAt(0).toString(16).toUpperCase().padStart(4, '0') + ']';
  }

  // Splits text into tokens for the "Show spaces and line breaks" view.
  // Returns [{t: 'text'|'ws'|'inv', s: string}] — rendered with textContent only (no innerHTML).
  function tokens(text, showWs) {
    var out = [];
    var buf = '';
    function flush() { if (buf) { out.push({ t: 'text', s: buf }); buf = ''; } }
    Array.from(text).forEach(function (ch) {
      INVISIBLE.lastIndex = 0;
      if (INVISIBLE.test(ch)) { flush(); out.push({ t: 'inv', s: codeLabel(ch) }); return; }
      if (!showWs) { buf += ch; return; }
      if (ch === ' ') { flush(); out.push({ t: 'ws', s: '·' }); }
      else if (ch === '\t') { flush(); out.push({ t: 'ws', s: '→' }); buf += '\t'; }
      else if (ch === '\n') { flush(); out.push({ t: 'ws', s: '↵' }); buf += '\n'; }
      else if (ODD_SPACE.test(ch)) { flush(); out.push({ t: 'inv', s: codeLabel(ch) }); }
      else buf += ch;
    });
    flush();
    return out;
  }

  function hasEmojiOrMarks(text) {
    try { return /\p{Extended_Pictographic}|\p{M}/u.test(text); } catch (e) { return false; }
  }

  TW.hash = {
    MAX: MAX, normalize: normalize, validate: validate, sha256Hex: sha256Hex, hexToBytes: hexToBytes,
    cryptoOk: cryptoOk, invisibles: invisibles, tokens: tokens, hasEmojiOrMarks: hasEmojiOrMarks
  };
})();
