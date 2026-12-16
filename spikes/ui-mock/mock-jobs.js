/* Thousand Words — T-06 mock: FAKE preview/render jobs (timers only), HF queue, errors, sheet, downloads.
   Nothing here talks to a server. Art is placeholder SVG derived from the HASH bytes, never the message. */
(function () {
  'use strict';
  var TW = window.TW;
  function $(id) { return document.getElementById(id); }
  function S() { return TW.S; }
  function slow() { return $('mock-fast').checked ? 1 : 6; }
  function outcome() { return $('mock-outcome').value; }

  var ERRORS = {
    down: "Can't reach the engine on your computer. Is \"docker compose up\" still running?",
    fail: 'Something went wrong while making your image. Your message is still here. Try again — if it keeps failing, see Troubleshooting.',
    oom: 'Your computer ran out of memory. Close other apps and try again (8 GB free is recommended).',
    ratelimit: 'The free demo is limited to 5 images per hour. Try again in 12 min, or run it yourself — no limits.',
    busy: 'The free demo is busy right now. Try again soon, or run it yourself.'
  };

  // Runs a list of phases [{ms, tick(frac, elapsedS)}] with one 100 ms ticker. Returns {cancel()}.
  function runPhases(phases, done) {
    var i = 0, t0 = Date.now(), p0 = Date.now(), cancelled = false;
    var iv = setInterval(function () {
      if (cancelled) return clearInterval(iv);
      var ph = phases[i], frac = Math.min(1, (Date.now() - p0) / ph.ms);
      ph.tick(frac, Math.floor((Date.now() - t0) / 1000));
      if (frac >= 1) { i++; p0 = Date.now(); if (i >= phases.length) { clearInterval(iv); done(); } }
    }, 100);
    return { cancel: function () { cancelled = true; } };
  }

  var hfWoken = false;
  function hfPhases(el) {
    if (S().variant !== 'hf') return [];
    var out = [];
    if (!hfWoken) out.push({ ms: 1500 * slow(), tick: function (f) { el.hidden = false; el.textContent = 'Waking up the demo server… this can take a minute.'; if (f >= 1) hfWoken = true; } });
    [3, 2, 1].forEach(function (n) {
      out.push({ ms: 800 * slow(), tick: function (f) {
        el.hidden = false;
        var txt = "You're number " + n + ' in line · about ' + n + ' min. Run it yourself for no wait.';
        if (el.textContent !== txt) { el.textContent = txt; TW.announce("You're number " + n + ' in line.'); }
      } });
    });
    return out;
  }

  function showError(elId, kind, retry) {
    var el = $(elId); el.hidden = false; el.textContent = '';
    el.className = 'callout ' + (kind === 'cancel' ? 'callout--warn' : 'callout--error');
    el.appendChild(document.createTextNode(kind === 'cancel' ? 'Cancelled. Nothing was saved. ' : (ERRORS[kind] || ERRORS.fail) + ' '));
    var b = document.createElement('button'); b.type = 'button'; b.className = 'btn btn--quiet'; b.textContent = 'Try again';
    b.addEventListener('click', retry); el.appendChild(b);
    el.setAttribute('tabindex', '-1');
    return el;
  }

  // ---------------- preview ----------------
  var pJob = null;
  function startPreview() {
    var s = S(), snap = { key: s.key(), hash: s.hash, style: s.style, bytes: s.bytes };
    s.preview = { status: 'loading', key: snap.key };
    $('preview-error').hidden = true;
    var frame = $('preview-frame'); frame.textContent = '';
    var box = document.createElement('div'), sp = document.createElement('div'), p = document.createElement('p'), p2 = document.createElement('p');
    sp.className = 'spinner'; sp.setAttribute('aria-hidden', 'true');
    p.textContent = 'Making a quick preview… 0 s'; p2.className = 'hint hint--small'; p2.textContent = 'Usually under 30 seconds. (mock timer)';
    box.appendChild(sp); box.appendChild(p); box.appendChild(p2); frame.appendChild(box);
    $('preview-fig').setAttribute('aria-busy', 'true');
    $('btn-preview-cancel').hidden = false;
    TW.announce('Making a preview.');
    TW.refresh();
    var q = $('preview-queue');
    var phases = hfPhases(q).concat([{ ms: 2500 * slow(), tick: function (f, e) { q.hidden = true; p.textContent = 'Making a quick preview… ' + e + ' s'; } }]);
    pJob = runPhases(phases, function () {
      pJob = null; $('btn-preview-cancel').hidden = true; $('preview-fig').setAttribute('aria-busy', 'false');
      var oc = outcome();
      if (oc !== 'ok') { s.preview = { status: 'error', key: null }; resetFrame(); showError('preview-error', oc, startPreview); TW.refresh(); return; }
      var st = TW.styles.byId(snap.style);
      s.preview = { status: 'done', key: snap.key };
      frame.innerHTML = TW.styles.svg(snap.style, snap.bytes, 'Preview of your image in the ' + st.name + ' style (mock placeholder)');
      $('preview-cap').textContent = 'Low-resolution preview · ' + snap.hash.slice(0, 8) + ' · ' + st.name + '. The print file is sharper but the same picture. (Mock placeholder, not the real engine.)';
      TW.announce('Preview ready.');
      TW.refresh();
      TW.advance('step-confirm');
    });
  }
  function resetFrame() {
    var frame = $('preview-frame'); frame.textContent = '';
    var p = document.createElement('p'); p.className = 'preview__empty'; p.id = 'preview-empty'; frame.appendChild(p);
    $('preview-cap').textContent = '';
  }
  function cancelPreview() {
    if (pJob) pJob.cancel(); pJob = null;
    S().preview = { status: 'idle', key: null };
    $('btn-preview-cancel').hidden = true; $('preview-queue').hidden = true; $('preview-fig').setAttribute('aria-busy', 'false');
    resetFrame(); showError('preview-error', 'cancel', startPreview); TW.refresh(); $('btn-preview').focus();
  }

  function renderPreviewState() {
    var s = S(), ready = s.valid() && !!s.style, pv = s.preview, b = $('btn-preview'), why = $('preview-reason');
    var loading = pv.status === 'loading', done = pv.status === 'done', stale = done && pv.key !== s.key();
    b.textContent = done ? 'Update preview' : 'Make a preview';
    var reason = '';
    if (!ready) reason = 'Write a message and choose a style to see a preview.';
    else if (s.firstRun) reason = 'Waiting for the model download to finish.';
    else if (loading) reason = '';
    else if (done && !stale) reason = 'This preview is up to date.';
    b.disabled = !ready || s.firstRun || loading || (done && !stale);
    why.textContent = reason;
    $('preview-fig').classList.toggle('is-stale', stale);
    $('preview-stale').hidden = !stale;
    var empty = $('preview-empty');
    if (empty) empty.textContent = ready ? 'Ready — make a preview to see your image.' : 'Write a message and choose a style to see a preview.';
  }

  // ---------------- render ----------------
  var rJob = null;
  var STAGES = [
    { name: 'Preparing', w: .05 },
    { name: 'Painting', w: .55, steps: 30 },
    { name: 'Sharpening to 300 dpi', w: .25 },
    { name: 'Adding the fingerprint strip', w: .08 },
    { name: 'Saving files', w: .07 }
  ];
  function startRender() {
    var s = S(), snap = { key: s.key(), hash: s.hash, style: s.style, bytes: s.bytes };
    s.render = { status: 'running', key: snap.key };
    TW.advance('step-print');
    $('render-error').hidden = true; $('render-done').hidden = true; $('render-progress').hidden = false;
    var ol = $('stages'); ol.textContent = '';
    var lis = STAGES.map(function (st) { var li = document.createElement('li'); li.textContent = st.name; ol.appendChild(li); return li; });
    var bar = $('render-bar'), fill = $('render-fill'), el = $('render-elapsed'), q = $('render-queue');
    function set(pct, txt) { fill.style.width = pct + '%'; bar.setAttribute('aria-valuenow', Math.round(pct)); bar.setAttribute('aria-valuetext', txt); }
    set(0, 'Waiting');
    TW.refresh();
    var total = 7000 * slow(), acc = 0;
    var phases = hfPhases(q).concat(STAGES.map(function (st, i) {
      var start = acc; acc += st.w * 100;
      return { ms: total * st.w, tick: function (f, e) {
        q.hidden = true;
        lis.forEach(function (li, j) { li.className = j < i ? 'is-done' : j === i ? 'is-active' : ''; });
        if (!lis[i].dataset.said) { lis[i].dataset.said = '1'; TW.announce(st.name); }
        var label = st.steps ? 'Painting (step ' + Math.max(1, Math.ceil(f * st.steps)) + ' of ' + st.steps + ')' : st.name;
        lis[i].textContent = label;
        set(start + f * st.w * 100, label);
        el.textContent = e + ' s elapsed (mock timer)';
      } };
    }));
    rJob = runPhases(phases, function () {
      rJob = null; $('render-progress').hidden = true;
      var oc = outcome();
      if (oc !== 'ok') { s.render = { status: 'error', key: null }; showError('render-error', oc, startRender).focus(); TW.refresh(); return; }
      s.render = { status: 'done', key: snap.key, hash: snap.hash, style: snap.style, bytes: snap.bytes };
      showDone();
      TW.refresh();
      $('done-h').focus();
      TW.announce('Your print files are ready.');
    });
  }
  function cancelRender() {
    if (rJob) rJob.cancel(); rJob = null;
    S().render = { status: 'idle', key: null };
    $('render-progress').hidden = true;
    showError('render-error', 'cancel', startRender); TW.refresh(); $('btn-render').focus();
  }

  function stripLines(r) { return ['sha256 ' + r.hash, 'style ' + r.style + ' · engine 1.0.0 · hp1']; }
  function showDone() {
    var r = S().render, l = stripLines(r);
    $('render-done').hidden = false;
    $('sheet-art').innerHTML = TW.styles.svg(r.style, r.bytes, null);
    $('strip-1').textContent = l[0]; $('strip-2').textContent = l[1];
    $('zoom-1').textContent = l[0]; $('zoom-2').textContent = l[1];
  }
  function renderDoneStale() {
    var r = S().render, el = $('done-stale');
    var stale = r.status === 'done' && r.key !== S().key();
    el.hidden = !stale;
    if (stale) el.textContent = 'These files were made from your previous message (' + r.hash.slice(0, 8) + '…). Make print files again to use the current one.';
  }

  function setSheet(size) {
    $('sheet').setAttribute('data-size', size);
    $('sheet-8').setAttribute('aria-pressed', size === '8'); $('sheet-10').setAttribute('aria-pressed', size === '10');
    $('sheet-cap').textContent = (size === '8' ? '8×10 in sheet: 8×8 in art on top, 2 in strip below.' : '10×12 in sheet: 10×10 in art on top, 2 in strip below.') +
      ' The bottom strip carries the fingerprint, style and engine version, so anyone can verify the print.';
  }

  function download(kind) {
    var r = S().render; if (r.status !== 'done') return;
    var l = stripLines(r), w = kind === '10' ? 1000 : 800, h = kind === '10' ? 1200 : 1000, svg;
    if (kind === 'screen') svg = TW.styles.svg(r.style, r.bytes, null).replace('<svg ', '<svg width="1024" height="1024" ');
    else {
      var art = TW.styles.svg(r.style, r.bytes, null).replace('<svg ', '<svg x="0" y="0" width="' + w + '" height="' + w + '" ');
      var fs = kind === '10' ? 13.9 : 12.5, x = kind === '10' ? 50 : 50, mid = w + (h - w) / 2;
      svg = '<svg xmlns="http://www.w3.org/2000/svg" width="' + (w / 100) + 'in" height="' + (h / 100) + 'in" viewBox="0 0 ' + w + ' ' + h + '">' +
        '<rect width="' + w + '" height="' + h + '" fill="#fff"/>' + art +
        '<g font-family="monospace" font-size="' + fs + '" fill="#333"><text x="' + x + '" y="' + (mid - 4) + '">' + l[0] + '</text>' +
        '<text x="' + x + '" y="' + (mid + fs + 4) + '">' + l[1].replace(/·/g, '&#183;') + '</text></g>' +
        '<text x="' + (w - 10) + '" y="' + (h - 10) + '" font-family="sans-serif" font-size="10" fill="#999" text-anchor="end">MOCK PLACEHOLDER</text></svg>';
    }
    var url = URL.createObjectURL(new Blob([svg], { type: 'image/svg+xml' }));
    var a = document.createElement('a'); a.href = url;
    a.download = 'thousand-words-' + r.hash.slice(0, 8) + '-' + r.style + '-' + (kind === 'screen' ? 'screen' : kind === '10' ? '10x12' : '8x10') + '-MOCK.svg';
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  }

  // ---------------- first run (model download banner) ----------------
  var frIv = null;
  function firstRun(on) {
    clearInterval(frIv); S().firstRun = on; $('firstrun').hidden = !on;
    if (!on) return TW.refresh();
    var pct = 0; $('firstrun-pct').textContent = '0'; $('firstrun-bar').style.width = '0%';
    TW.refresh();
    frIv = setInterval(function () {
      pct = Math.min(100, pct + 2 / slow());
      $('firstrun-pct').textContent = Math.floor(pct); $('firstrun-bar').style.width = pct + '%';
      if (pct >= 100) { clearInterval(frIv); $('mock-firstrun').checked = false; S().firstRun = false; $('firstrun').hidden = true; TW.announce('Model download finished.'); TW.refresh(); }
    }, 100);
  }

  function init() {
    $('btn-preview').addEventListener('click', startPreview);
    $('btn-preview-cancel').addEventListener('click', cancelPreview);
    $('btn-render').addEventListener('click', startRender);
    $('btn-render-cancel').addEventListener('click', cancelRender);
    $('sheet-8').addEventListener('click', function () { setSheet('8'); });
    $('sheet-10').addEventListener('click', function () { setSheet('10'); });
    Array.prototype.forEach.call(document.querySelectorAll('[data-dl]'), function (b) { b.addEventListener('click', function () { download(b.getAttribute('data-dl')); }); });
    $('btn-again').addEventListener('click', function () { var w = $('step-write'); w.scrollIntoView(); $('msg').focus(); });
    $('mock-firstrun').addEventListener('change', function () { firstRun(this.checked); });
  }

  TW.jobs = { init: init, renderPreviewState: renderPreviewState, renderDoneStale: renderDoneStale };
})();
