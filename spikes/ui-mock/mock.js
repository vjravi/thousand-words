/* Thousand Words — T-06 mock: page controller (steps 1, 2, 4, verify, variants).
   Throwaway. Rules honoured: no network, no storage, message never in URL/DOM attributes/console. */
(function () {
  'use strict';
  var TW = window.TW, H = TW.hash;
  function $(id) { return document.getElementById(id); }

  var S = TW.S = {
    norm: null, err: null, hash: null, bytes: null, style: null, variant: 'local',
    confirmed: false, confirmedKey: null, firstRun: false,
    preview: { status: 'idle', key: null }, render: { status: 'idle', key: null, hash: null }
  };
  S.key = function () { return S.hash && S.style ? S.hash + '|' + S.style : null; };
  S.valid = function () { return !!S.hash && !S.err; };

  // ---------- live regions ----------
  function announce(msg, assertive) {
    var el = $(assertive ? 'live-assert' : 'live-polite');
    el.textContent = '';
    setTimeout(function () { el.textContent = msg; }, 30);
  }
  TW.announce = announce;

  function groups(hex) { return hex.match(/.{8}/g); }
  function fillGroups(el, hex) {
    el.textContent = '';
    groups(hex).forEach(function (g) { var s = document.createElement('span'); s.className = 'g'; s.textContent = g; el.appendChild(s); });
  }
  TW.fillGroups = fillGroups;

  // ---------- step 1: write ----------
  var seq = 0, debounce = null, announceT = null, lastErr = null;
  var ERR = {
    'too-long': function (n) { return "That's " + n + ' characters. The limit is 1000 — please shorten it by ' + (n - 1000) + '.'; },
    'empty': function () { return 'Your message is empty once spaces and line breaks at the start and end are removed.'; },
    'surrogate': function () { return 'Your message contains a broken character (often from a bad copy-paste). Please retype the last few characters you pasted.'; }
  };

  function onInput() {
    clearTimeout(debounce);
    debounce = setTimeout(recompute, 80);
  }

  function recompute() {
    var raw = $('msg').value, my = ++seq;
    if (!raw) { S.norm = null; S.err = null; S.hash = null; S.bytes = null; return refresh(); }
    S.norm = H.normalize(raw);
    S.err = H.validate(S.norm);
    if (S.err === 'surrogate' || S.err === 'empty') { S.hash = null; S.bytes = null; return refresh(); }
    H.sha256Hex(S.norm.text).then(function (hex) {
      if (my !== seq) return; // a newer keystroke won
      var changed = hex !== S.hash;
      S.hash = hex; S.bytes = H.hexToBytes(hex);
      refresh();
      if (changed) {
        var v = $('fp-value');
        v.classList.remove('flash'); void v.offsetWidth; v.classList.add('flash');
        clearTimeout(announceT);
        announceT = setTimeout(function () {
          if (S.valid()) announce('Fingerprint updated, starts ' + S.hash.slice(0, 4) + ', ends ' + S.hash.slice(-4) + '. ' + S.norm.length + ' characters.');
        }, 1000);
      }
    });
  }

  function renderWrite() {
    var n = S.norm ? S.norm.length : 0, c = $('msg-count'), st = $('msg-status'), fp = $('fp-value');
    $('count-n').textContent = n;
    c.classList.toggle('is-near', n >= 900 && n <= 1000);
    c.classList.toggle('is-over', n > 1000);
    $('msg').setAttribute('aria-invalid', S.err ? 'true' : 'false');
    st.className = 'msg-status'; st.textContent = '';
    if (S.err) {
      st.classList.add('is-error'); st.textContent = ERR[S.err](n);
      if (lastErr !== S.err) announce(st.textContent, true);
    } else if (n >= 900) {
      st.classList.add('is-info'); st.textContent = (1000 - n) + ' characters left.';
    } else if (n > 0 && n < 20) {
      st.classList.add('is-info'); st.textContent = "Short messages are easy to guess from the printed fingerprint. That's fine if it isn't a secret.";
    }
    lastErr = S.err;
    if (S.hash) { fillGroups(fp, S.hash); fp.classList.toggle('is-invalid', !!S.err); }
    else {
      fp.classList.remove('is-invalid'); fp.textContent = '';
      var m = document.createElement('span'); m.className = 'muted';
      m.textContent = S.err ? 'No fingerprint — fix the message above.' : 'Your fingerprint will appear here as you type.';
      fp.appendChild(m);
    }
    $('copy-fp').disabled = !S.valid();
  }

  // ---------- step 2: styles ----------
  function buildGrid(demoBytes) {
    var grid = $('style-grid');
    TW.styles.list.forEach(function (st) {
      var lab = document.createElement('label'); lab.className = 'card';
      var inp = document.createElement('input'); inp.type = 'radio'; inp.name = 'style'; inp.value = st.id;
      var th = document.createElement('span'); th.className = 'card__thumb';
      th.innerHTML = TW.styles.svg(st.id, demoBytes, null); // demo hash only, never the message
      var body = document.createElement('span'); body.className = 'card__body';
      var nm = document.createElement('span'); nm.className = 'card__name'; nm.textContent = st.name;
      var ds = document.createElement('span'); ds.className = 'card__desc'; ds.textContent = st.desc;
      var ph = document.createElement('span'); ph.className = 'badge badge--mock card__ph'; ph.textContent = 'Placeholder'; ph.setAttribute('aria-hidden', 'true');
      var tk = document.createElement('span'); tk.className = 'card__tick'; tk.textContent = '✓'; tk.setAttribute('aria-hidden', 'true');
      body.appendChild(nm); body.appendChild(ds);
      lab.appendChild(inp); lab.appendChild(th); lab.appendChild(body); lab.appendChild(ph); lab.appendChild(tk);
      inp.addEventListener('change', function () { S.style = st.id; refresh(); });
      lab.addEventListener('click', function (e) { if (e.detail > 0 && S.valid()) advance('step-preview'); });
      inp.addEventListener('keydown', function (e) { if (e.key === 'Enter' && S.valid()) { e.preventDefault(); advance('step-preview'); } });
      grid.appendChild(lab);
    });
  }

  // ---------- step 4: confirm ----------
  function renderConfirm() {
    var ready = S.valid() && !!S.style;
    $('confirm-needs').hidden = ready;
    $('confirm-body').hidden = !ready;
    var key = S.key();
    if (S.confirmed && S.confirmedKey !== key) {
      S.confirmed = false; $('confirm-ok').checked = false;
      $('confirm-reset').hidden = false;
      announce('You changed your message or style, so please check and confirm again.');
    }
    if (!ready) return;
    var inv = H.invisibles(S.norm.text);
    var showWs = $('show-ws');
    if (inv && !showWs.dataset.auto) { showWs.checked = true; showWs.dataset.auto = '1'; }
    var box = $('exact'); box.textContent = '';
    H.tokens(S.norm.text, showWs.checked).forEach(function (t) {
      if (t.t === 'text') box.appendChild(document.createTextNode(t.s));
      else { var sp = document.createElement('span'); sp.className = t.t; sp.textContent = t.s; if (t.t === 'ws') sp.setAttribute('aria-hidden', 'true'); box.appendChild(sp); }
    });
    var ul = $('notices'); ul.textContent = '';
    function note(txt, warn) { var li = document.createElement('li'); li.textContent = txt; if (warn) li.className = 'is-warn'; ul.appendChild(li); }
    var i = S.norm.info, trimmed = i.trimmedLead + i.trimmedTrail;
    if (trimmed) note('We removed ' + trimmed + ' space(s) or line break(s) from the start or end. These don\'t count.');
    if (i.lineEndings) note("Line breaks were converted to a standard form. This doesn't change how your message looks.");
    if (i.nfcChanged) note('Some characters were converted to their standard Unicode form. They look the same.');
    if (inv) note('Your message contains ' + inv + ' invisible character(s), shown as [U+…]. They change the fingerprint. Remove them if you didn\'t mean to add them.', true);
    if (H.hasEmojiOrMarks(S.norm.text)) note('Emoji and accented letters are kept exactly. On another device they may look slightly different but the fingerprint is the same.');
    fillGroups($('sum-fp'), S.hash);
    var st = TW.styles.byId(S.style);
    $('sum-style').textContent = st.name + ' (' + st.id + ')';
  }

  function renderRenderButton() {
    var b = $('btn-render'), why = $('render-reason'), busy = S.render.status === 'running';
    if (S.variant === 'site') {
      b.hidden = true; why.textContent = 'To make print files, run it yourself — see step 5.'; return;
    }
    b.hidden = false;
    var reason = '';
    if (!S.hash && !S.err) reason = 'Write a message first.';
    else if (S.err) reason = 'Fix your message first.';
    else if (!S.style) reason = 'Choose a style first.';
    else if (S.firstRun) reason = 'Waiting for the model download to finish.';
    else if (!S.confirmed) reason = 'Tick the box above to continue.';
    else if (busy) reason = 'Making print files…';
    b.disabled = !!reason;
    why.textContent = reason;
  }

  // ---------- verify ----------
  function renderVerify() {
    var v = $('verify-in').value.replace(/\s+/g, '').toLowerCase(), out = $('verify-out');
    out.className = 'msg-status'; out.textContent = '';
    if (!v) return;
    if (!/^[0-9a-f]{64}$/.test(v)) { out.classList.add('is-error'); out.textContent = 'A fingerprint is 64 characters, 0–9 and a–f.'; return; }
    if (!S.valid()) { out.classList.add('is-info'); out.textContent = 'Write the message in step 1 first, then compare.'; return; }
    if (v === S.hash) { out.classList.add('is-ok'); out.textContent = 'Match. This print was made from the message above.'; }
    else { out.classList.add('is-error'); out.textContent = 'No match. The message above makes a different fingerprint. Check every character, space and line break.'; }
  }

  // ---------- variants / theme ----------
  var PRIVACY = {
    local: 'Your message stays on this device. The art is made from its fingerprint by the engine running on your own computer.',
    site: 'Everything on this page runs in your browser. Nothing you type is sent anywhere.',
    hf: 'Your message stays in this browser tab. Only its fingerprint and your style choice are sent to the demo server.'
  };
  var BANNER = {
    site: 'Demo site: write a message and see its fingerprint. To make the art, run it yourself or try the live demo.',
    hf: 'Free live demo. It may be slow, queued or asleep. For the full experience, run it yourself.'
  };
  function applyVariant() {
    S.variant = $('mock-variant').value;
    $('privacy-note').textContent = PRIVACY[S.variant];
    var b = $('banner'); b.hidden = !BANNER[S.variant]; b.textContent = BANNER[S.variant] || '';
    var site = S.variant === 'site';
    $('preview-local').hidden = site; $('preview-site').hidden = !site;
    $('print-local').hidden = site; $('print-site').hidden = !site;
    refresh();
  }
  function applyTheme() {
    var t = $('mock-theme').value;
    if (t === 'auto') document.documentElement.removeAttribute('data-theme');
    else document.documentElement.setAttribute('data-theme', t);
  }

  // ---------- refresh everything derived from state ----------
  // ---------- step-to-step transition ----------
  var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  function advance(id) {
    var el = $(id); if (!el) return;
    setTimeout(function () {
      var r = el.getBoundingClientRect();
      var inView = r.top >= 0 && r.top < window.innerHeight * 0.5; // e.g. sticky preview on desktop
      if (!inView) el.scrollIntoView({ behavior: reduceMotion ? 'auto' : 'smooth', block: 'start' });
      if (!el.hasAttribute('tabindex')) el.setAttribute('tabindex', '-1');
      el.focus({ preventScroll: true }); // move screen-reader/keyboard context with the user
      el.classList.remove('is-arriving'); void el.offsetWidth; el.classList.add('is-arriving');
      setTimeout(function () { el.classList.remove('is-arriving'); }, 1800);
    }, reduceMotion ? 0 : 250); // small pause so the user sees their answer register
  }
  TW.advance = advance;

  function setupReveal() {
    if (reduceMotion || !('IntersectionObserver' in window)) return;
    document.documentElement.classList.add('js-reveal');
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add('is-visible'); io.unobserve(e.target); } });
    }, { threshold: 0.08 });
    Array.prototype.forEach.call(document.querySelectorAll('.step'), function (s) { io.observe(s); });
  }

  function refresh() {
    renderWrite();
    $('btn-next-style').disabled = !S.valid();
    TW.jobs.renderPreviewState();
    renderConfirm();
    renderRenderButton();
    TW.jobs.renderDoneStale();
    renderVerify();
  }
  TW.refresh = refresh;

  function copy(text, btn) {
    if (navigator.clipboard) navigator.clipboard.writeText(text).then(function () {
      var o = btn.textContent; btn.textContent = 'Copied'; announce('Copied');
      setTimeout(function () { btn.textContent = o; }, 1500);
    });
  }

  // ---------- init ----------
  function init() {
    if (!H.cryptoOk()) { $('nocrypto').hidden = false; $('msg').disabled = true; return; }
    $('msg').addEventListener('input', onInput);
    $('spell').addEventListener('change', function () { $('msg').spellcheck = this.checked; $('spell-hint').hidden = !this.checked; });
    $('clear').addEventListener('click', function () {
      if (!$('msg').value || !window.confirm("Clear your message? This can't be undone.")) return;
      $('msg').value = ''; recompute(); $('msg').focus();
    });
    $('copy-fp').addEventListener('click', function () { copy(S.hash, this); });
    $('copy-run').addEventListener('click', function () { copy('docker compose up', this); });
    $('show-ws').addEventListener('change', renderConfirm);
    $('confirm-ok').addEventListener('change', function () {
      S.confirmed = this.checked; S.confirmedKey = this.checked ? S.key() : null;
      if (this.checked) $('confirm-reset').hidden = true;
      renderRenderButton();
      if (this.checked) setTimeout(function () { $('btn-render').scrollIntoView({ behavior: reduceMotion ? 'auto' : 'smooth', block: 'center' }); }, 150);
    });
    $('verify-in').addEventListener('input', renderVerify);
    $('btn-next-style').addEventListener('click', function () { advance('step-style'); });
    $('mock-variant').addEventListener('change', applyVariant);
    $('mock-theme').addEventListener('change', applyTheme);
    TW.jobs.init();
    // Demo thumbnails: fixed demo hash (styles.md), never the user's message.
    H.sha256Hex('hashprint demo 1').then(function (hex) { buildGrid(H.hexToBytes(hex)); });
    applyVariant();
    setupReveal();
    if ($('msg').value) recompute(); // browser may restore the field on reload
  }
  init();
})();
