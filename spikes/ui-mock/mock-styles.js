/* Thousand Words — T-06 mock: 12 candidate styles (docs/design/styles.md) as SVG PLACEHOLDERS.
   Deterministic from hash bytes. These are NOT the real engine — just distinct abstract stand-ins.
   Output uses presentation attributes only (no inline style), built from numbers we generate. */
(function () {
  'use strict';
  var TW = (window.TW = window.TW || {});

  var LIST = [
    { id: 'flow-field', name: 'Flow Field', desc: 'Fine lines following an invisible current' },
    { id: 'color-field', name: 'Color Field', desc: 'Large soft-edged blocks of colour' },
    { id: 'marbling', name: 'Marbling', desc: 'Swirls of ink on water' },
    { id: 'ink-bloom', name: 'Ink Bloom', desc: 'Ink diffusing in water' },
    { id: 'watercolor-wash', name: 'Watercolor Wash', desc: 'Layered translucent washes' },
    { id: 'geometric', name: 'Geometric', desc: 'Bold flat circles, arcs and grids' },
    { id: 'topographic', name: 'Topographic', desc: 'Contour lines like a terrain map' },
    { id: 'stained-glass', name: 'Stained Glass', desc: 'Lead-lined cells of luminous colour' },
    { id: 'nebula', name: 'Nebula', desc: 'Soft cosmic dust and glow' },
    { id: 'crystalline', name: 'Crystalline', desc: 'Faceted shards and refractions' },
    { id: 'textile', name: 'Textile', desc: 'Woven abstract pattern' },
    { id: 'iridescent', name: 'Iridescent', desc: 'Oil-slick, holographic gradients' }
  ];

  var uid = 0;

  function rng(bytes, salt) {
    var a = ((bytes[0] << 24) | (bytes[1] << 16) | (bytes[2] << 8) | bytes[3]) >>> 0;
    for (var i = 0; i < salt.length; i++) a = Math.imul(a ^ salt.charCodeAt(i), 2654435761) >>> 0;
    a ^= ((bytes[4] << 24) | (bytes[5] << 16) | (bytes[6] << 8) | bytes[7]) >>> 0;
    return function () { // mulberry32
      a = (a + 0x6D2B79F5) >>> 0;
      var t = a;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function f(n) { return Math.round(n * 100) / 100; }
  function hsl(h, s, l, a) { return 'hsl(' + f(((h % 360) + 360) % 360) + ' ' + f(s) + '% ' + f(l) + '%' + (a != null ? ' / ' + a : '') + ')'; }
  function palette(r, n, sat, lit) {
    var base = r() * 360, spread = 25 + r() * 120, out = [];
    for (var i = 0; i < n; i++) out.push(hsl(base + spread * i + r() * 15, sat + r() * 15, lit + (r() - .5) * 20));
    return out;
  }
  function pick(r, arr) { return arr[Math.floor(r() * arr.length)]; }
  function blur(id, sd) { return '<filter id="' + id + '" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="' + sd + '"/></filter>'; }
  function rect(fill) { return '<rect width="100" height="100" fill="' + fill + '"/>'; }

  var G = {};

  G['flow-field'] = function (r, id) {
    var p = palette(r, 4, 55, 40), f1 = .03 + r() * .06, f2 = .03 + r() * .06, k = 1 + r() * 2, s = rect(hsl(40, 30, 95));
    for (var i = 0; i < 70; i++) {
      var x = r() * 100, y = r() * 100, d = 'M' + f(x) + ' ' + f(y);
      for (var j = 0; j < 22; j++) {
        var a = (Math.sin(x * f1) + Math.cos(y * f2)) * k;
        x += Math.cos(a) * 2; y += Math.sin(a) * 2; d += 'L' + f(x) + ' ' + f(y);
      }
      s += '<path d="' + d + '" fill="none" stroke="' + pick(r, p) + '" stroke-width=".5" stroke-opacity=".85"/>';
    }
    return s;
  };

  G['color-field'] = function (r, id) {
    var p = palette(r, 4, 50, 55), s = '<defs>' + blur(id + 'b', 2.2) + '</defs>' + rect(p[0]) + '<g filter="url(#' + id + 'b)">';
    var y = 8, n = 2 + Math.floor(r() * 2);
    for (var i = 0; i < n; i++) {
      var h = (84 - 4 * (n - 1)) / n * (.7 + r() * .6);
      s += '<rect x="8" y="' + f(y) + '" width="84" height="' + f(h) + '" rx="2" fill="' + p[i + 1] + '" opacity=".92"/>';
      y += h + 4;
    }
    return s + '</g>';
  };

  G['marbling'] = function (r, id) {
    var p = palette(r, 5, 60, 50), fr = .05 + r() * .08, amp = 6 + r() * 12, s = rect(p[0]);
    for (var i = 0; i < 16; i++) {
      var base = -10 + i * 7.5, ph = r() * 6, d = 'M0 ' + f(base);
      for (var x = 0; x <= 100; x += 4) d += 'L' + x + ' ' + f(base + Math.sin(x * fr + ph + i * .4) * amp + Math.sin(x * fr * 3 + i) * amp * .3);
      s += '<path d="' + d + 'L100 110L0 110Z" fill="' + p[i % p.length] + '" stroke="' + hsl(0, 0, 97, .6) + '" stroke-width=".4"/>';
    }
    return s;
  };

  G['ink-bloom'] = function (r, id) {
    var p = palette(r, 3, 70, 35), s = '<defs>' + blur(id + 'b', 3);
    p.forEach(function (c, i) { s += '<radialGradient id="' + id + 'g' + i + '"><stop offset="0" stop-color="' + c + '"/><stop offset="1" stop-color="' + c + '" stop-opacity="0"/></radialGradient>'; });
    s += '</defs>' + rect(hsl(45, 25, 96)) + '<g filter="url(#' + id + 'b)">';
    for (var i = 0; i < 9; i++) s += '<circle cx="' + f(15 + r() * 70) + '" cy="' + f(15 + r() * 70) + '" r="' + f(10 + r() * 25) + '" fill="url(#' + id + 'g' + (i % 3) + ')" opacity=".8"/>';
    return s + '</g>';
  };

  G['watercolor-wash'] = function (r, id) {
    var p = palette(r, 4, 55, 60), s = '<defs>' + blur(id + 'b', 1.6) + '</defs>' + rect(hsl(40, 30, 96)) + '<g filter="url(#' + id + 'b)">';
    for (var i = 0; i < 10; i++) s += '<ellipse cx="' + f(r() * 100) + '" cy="' + f(r() * 100) + '" rx="' + f(18 + r() * 30) + '" ry="' + f(10 + r() * 20) + '" transform="rotate(' + f(r() * 180) + ' 50 50)" fill="' + pick(r, p) + '" opacity=".35"/>';
    return s + '</g>';
  };

  G['geometric'] = function (r, id) {
    var p = palette(r, 4, 65, 50), s = rect(hsl(40, 25, 93)), c = 25;
    for (var gx = 0; gx < 4; gx++) for (var gy = 0; gy < 4; gy++) {
      var x = gx * c, y = gy * c, t = Math.floor(r() * 4), col = pick(r, p);
      if (t === 0) s += '<circle cx="' + (x + 12.5) + '" cy="' + (y + 12.5) + '" r="10" fill="' + col + '"/>';
      else if (t === 1) s += '<path d="M' + x + ' ' + y + 'h25a25 25 0 0 1 -25 25z" fill="' + col + '"/>';
      else if (t === 2) s += '<rect x="' + (x + 3) + '" y="' + (y + 3) + '" width="19" height="19" fill="' + col + '"/>';
      else s += '<path d="M' + x + ' ' + (y + 25) + 'a12.5 12.5 0 0 1 25 0z" fill="' + col + '"/>';
    }
    return s;
  };

  G['topographic'] = function (r, id) {
    var p = palette(r, 2, 45, 35), s = rect(hsl(35, 30, 94)), cx = 30 + r() * 40, cy = 30 + r() * 40, k = 3 + Math.floor(r() * 3), ph = r() * 6;
    for (var rr = 4; rr < 90; rr += 3.5) {
      var d = '';
      for (var a = 0; a <= 64; a++) {
        var t = a / 64 * Math.PI * 2, rad = rr * (1 + .18 * Math.sin(k * t + ph + rr * .05));
        d += (a ? 'L' : 'M') + f(cx + Math.cos(t) * rad) + ' ' + f(cy + Math.sin(t) * rad);
      }
      s += '<path d="' + d + 'Z" fill="none" stroke="' + p[(rr / 3.5) % 4 < 1 ? 0 : 1] + '" stroke-width="' + ((rr / 3.5) % 4 < 1 ? .7 : .35) + '"/>';
    }
    return s;
  };

  G['stained-glass'] = function (r, id) {
    var p = palette(r, 5, 70, 52), n = 6, pt = [], s = rect('#1a1a1a');
    for (var i = 0; i <= n; i++) { pt[i] = []; for (var j = 0; j <= n; j++) {
      var e = i === 0 || i === n || j === 0 || j === n;
      pt[i][j] = [i * 100 / n + (e ? 0 : (r() - .5) * 10), j * 100 / n + (e ? 0 : (r() - .5) * 10)];
    } }
    for (i = 0; i < n; i++) for (j = 0; j < n; j++) {
      var q = [pt[i][j], pt[i + 1][j], pt[i + 1][j + 1], pt[i][j + 1]].map(function (v) { return f(v[0]) + ',' + f(v[1]); }).join(' ');
      s += '<polygon points="' + q + '" fill="' + pick(r, p) + '" stroke="#1a1a1a" stroke-width="1.3" stroke-linejoin="round"/>';
    }
    return s;
  };

  G['nebula'] = function (r, id) {
    var p = palette(r, 3, 75, 55), s = '<defs>' + blur(id + 'b', 7);
    p.forEach(function (c, i) { s += '<radialGradient id="' + id + 'g' + i + '"><stop offset="0" stop-color="' + c + '"/><stop offset="1" stop-color="' + c + '" stop-opacity="0"/></radialGradient>'; });
    s += '</defs>' + rect(hsl(240, 40, 6)) + '<g filter="url(#' + id + 'b)">';
    for (var i = 0; i < 8; i++) s += '<ellipse cx="' + f(10 + r() * 80) + '" cy="' + f(10 + r() * 80) + '" rx="' + f(15 + r() * 30) + '" ry="' + f(10 + r() * 20) + '" fill="url(#' + id + 'g' + (i % 3) + ')" opacity=".9"/>';
    return s + '</g>';
  };

  G['crystalline'] = function (r, id) {
    var p = palette(r, 4, 45, 60), s = rect(p[0]);
    for (var i = 0; i < 34; i++) {
      var x = r() * 100, y = r() * 100, sz = 10 + r() * 30, a = r() * 6.28, pts = [];
      for (var k = 0; k < 3; k++) pts.push(f(x + Math.cos(a + k * 2.1 + r() * .5) * sz) + ',' + f(y + Math.sin(a + k * 2.1 + r() * .5) * sz));
      s += '<polygon points="' + pts.join(' ') + '" fill="' + pick(r, p) + '" opacity=".6" stroke="' + hsl(0, 0, 100, .5) + '" stroke-width=".3"/>';
    }
    return s;
  };

  G['textile'] = function (r, id) {
    var p = palette(r, 4, 50, 45), s = rect(p[0]), x = 0;
    while (x < 100) { var w = 2 + r() * 9; s += '<rect x="' + f(x) + '" y="0" width="' + f(w) + '" height="100" fill="' + pick(r, p) + '" opacity=".55"/>'; x += w + r() * 3; }
    var y = 0;
    while (y < 100) { var h = 2 + r() * 9; s += '<rect x="0" y="' + f(y) + '" width="100" height="' + f(h) + '" fill="' + pick(r, p) + '" opacity=".45"/>'; y += h + r() * 3; }
    for (var i = 0; i < 100; i += 2) s += '<line x1="' + i + '" y1="0" x2="' + i + '" y2="100" stroke="' + hsl(0, 0, 100, .12) + '" stroke-width=".5"/>';
    return s;
  };

  G['iridescent'] = function (r, id) {
    var h = r() * 360, span = 120 + r() * 200, s = '<defs><linearGradient id="' + id + 'l" x1="0" y1="0" x2="1" y2="1">';
    for (var i = 0; i <= 6; i++) s += '<stop offset="' + f(i / 6) + '" stop-color="' + hsl(h + span * i / 6, 70, 70) + '"/>';
    s += '</linearGradient></defs><rect width="100" height="100" fill="url(#' + id + 'l)"/>';
    var fr = .05 + r() * .08;
    for (var k = 0; k < 18; k++) {
      var d = 'M0 ' + f(k * 6);
      for (var x = 0; x <= 100; x += 5) d += 'L' + x + ' ' + f(k * 6 + Math.sin(x * fr + k * .6) * 6);
      s += '<path d="' + d + '" fill="none" stroke="' + hsl(h + k * 20, 80, 85, .5) + '" stroke-width="1.6"/>';
    }
    return s;
  };

  function svg(styleId, bytes, label) {
    var id = 'tw' + (++uid) + '-', r = rng(bytes, styleId);
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" preserveAspectRatio="xMidYMid slice" focusable="false" ' +
      (label ? 'role="img" aria-label="' + label.replace(/[<>&"]/g, '') + '"' : 'aria-hidden="true"') + '>' + G[styleId](r, id) + '</svg>';
  }

  TW.styles = { list: LIST, svg: svg, byId: function (id) { return LIST.filter(function (s) { return s.id === id; })[0]; } };
})();
