// ui/art.js — "Sample" placeholder art, drawn as SVG in the browser while the pre-rendered template
// images (OQ-17) don't exist yet. Seeded ONLY from fixed demo hashes (catalog DEMO_MESSAGE / DEMO_PAIR),
// never from the user's message. Every use is labelled "Sample" in the UI.
// Re-implementation of the canvas stand-in generator (docs/design/canvas/Main.dc.html), built with DOM APIs.

const NS = 'http://www.w3.org/2000/svg';
const W = 80;
const H = 100;

function rngFrom(hex, id) {
  let seed = 0x9e3779b9;
  for (let i = 0; i < 64; i += 8) seed = Math.imul(seed ^ parseInt(hex.slice(i, i + 8), 16), 0x85ebca6b);
  for (let i = 0; i < id.length; i++) seed = Math.imul(seed ^ id.charCodeAt(i), 0x27d4eb2d);
  let st = seed >>> 0;
  return () => {
    st = (st + 0x6d2b79f5) | 0;
    let t = Math.imul(st ^ (st >>> 15), 1 | st);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const f = (n) => Math.round(n * 10) / 10;
const circ = (x, y, r) => `M${f(x - r)} ${f(y)}a${f(r)} ${f(r)} 0 1 0 ${f(2 * r)} 0a${f(r)} ${f(r)} 0 1 0 ${f(-2 * r)} 0Z`;
const rect = (x, y, w, h) => `M${f(x)} ${f(y)}h${f(w)}v${f(h)}h${f(-w)}Z`;
const poly = (ps) => 'M' + ps.map((p) => f(p[0]) + ' ' + f(p[1])).join('L') + 'Z';

function spline(p, closed) {
  const n = p.length;
  const at = closed ? (i) => p[((i % n) + n) % n] : (i) => p[Math.max(0, Math.min(n - 1, i))];
  let d = `M${f(p[0][0])} ${f(p[0][1])}`;
  const end = closed ? n : n - 1;
  for (let i = 0; i < end; i++) {
    const p0 = at(i - 1), p1 = at(i), p2 = at(i + 1), p3 = at(i + 2);
    d += `C${f(p1[0] + (p2[0] - p0[0]) / 6)} ${f(p1[1] + (p2[1] - p0[1]) / 6)} ${f(p2[0] - (p3[0] - p1[0]) / 6)} ${f(p2[1] - (p3[1] - p1[1]) / 6)} ${f(p2[0])} ${f(p2[1])}`;
  }
  return closed ? d + 'Z' : d;
}

function shapes(id, hex, pal) {
  const r = rngFrom(hex, id);
  const [c1, c2, c3, bg] = pal;
  const cols = [c1, c2, c3];
  const pick = (a) => a[Math.floor(r() * a.length)];
  const S = [];
  const fill = (d, color, op) => S.push({ d, fill: color, op });
  const line = (d, color, sw, op) => S.push({ d, stroke: color, sw, op });
  const blob = (cx, cy, rad, amp, n) => {
    const a1 = r() * 6.28, a2 = r() * 6.28, a3 = r() * 6.28, p = [];
    for (let k = 0; k < n; k++) {
      const a = (k / n) * Math.PI * 2;
      const rr = rad * (1 + amp * (0.6 * Math.sin(2 * a + a1) + 0.4 * Math.sin(3 * a + a2) + 0.25 * Math.sin(5 * a + a3)));
      p.push([cx + Math.cos(a) * rr, cy + Math.sin(a) * rr]);
    }
    return spline(p, true);
  };
  const grid = (cx, cy, jit) => {
    const pts = [];
    for (let j = 0; j <= cy; j++) {
      const row = [];
      for (let i = 0; i <= cx; i++) {
        const ex = i === 0 || i === cx, ey = j === 0 || j === cy;
        row.push([(i / cx) * W + (ex ? 0 : (r() - 0.5) * 2 * jit * W / cx), (j / cy) * H + (ey ? 0 : (r() - 0.5) * 2 * jit * H / cy)]);
      }
      pts.push(row);
    }
    return pts;
  };

  switch (id) {
    case 'flow-field': {
      const k1 = 1 + r() * 3, k2 = 1 + r() * 3, p1 = r() * 6.28, p2 = r() * 6.28, sw = r() * 3;
      for (let i = 0; i < 90; i++) {
        let x = r() * W, y = r() * H; const p = [[x, y]];
        for (let s = 0; s < 16; s++) {
          const a = (Math.sin((x / W) * k1 * 3 + p1) + Math.cos((y / H) * k2 * 3 + p2)) * Math.PI * 0.6 + sw;
          x += Math.cos(a) * 2.2; y += Math.sin(a) * 2.2; p.push([x, y]);
        }
        line(spline(p, false), pick(cols), 0.35 + r() * 0.9, 0.55 + r() * 0.4);
      }
      break;
    }
    case 'color-field': {
      const m = 7, gap = 4, n = 2 + Math.floor(r() * 2), ws = []; let tot = 0;
      for (let i = 0; i < n; i++) { const v = 0.5 + r(); ws.push(v); tot += v; }
      let y = m; const avail = H - 2 * m - (n - 1) * gap;
      for (let i = 0; i < n; i++) {
        const h = (ws[i] / tot) * avail, c = cols[i % 3];
        for (let L = 0; L < 4; L++) {
          const p = [], j = 1.3;
          for (let x = m; x < W - m; x += 5) p.push([x + (r() - 0.5) * j, y + (r() - 0.5) * j]);
          for (let yy = y; yy < y + h; yy += 5) p.push([W - m + (r() - 0.5) * j, yy + (r() - 0.5) * j]);
          for (let x = W - m; x > m; x -= 5) p.push([x + (r() - 0.5) * j, y + h + (r() - 0.5) * j]);
          for (let yy = y + h; yy > y; yy -= 5) p.push([m + (r() - 0.5) * j, yy + (r() - 0.5) * j]);
          fill(spline(p, true), c, 0.32);
        }
        y += h + gap;
      }
      break;
    }
    case 'marbling': {
      const A1 = 3 + r() * 6, f1 = 0.05 + r() * 0.1, A2 = 1 + r() * 4, f2 = 0.12 + r() * 0.15, q1 = r() * 6.28, q2 = r() * 6.28, comb = r() * 8;
      const tones = [c1, c2, c3, bg, bg];
      for (let i = 0; i < 16; i++) {
        const base = -10 + (i * (H + 20)) / 16, p = [];
        for (let x = -6; x <= 86; x += 2.5) p.push([x, base + A1 * Math.sin(x * f1 + q1 + i * 0.3) + A2 * Math.sin(x * f2 + q2 + i * 0.7) + comb * Math.sin((base / H) * 6.28 + x * 0.08)]);
        S.push({ d: spline(p, false) + 'L86 115L-6 115Z', fill: pick(tones), stroke: bg, sw: 0.4, op: 1 });
      }
      break;
    }
    case 'ink-bloom': {
      const n = 3 + Math.floor(r() * 3);
      for (let c = 0; c < n; c++) {
        const cx = 10 + r() * 60, cy = 10 + r() * 80, R = 10 + r() * 18, col = pick(cols);
        for (let j = 0; j < 8; j++) fill(blob(cx + (r() - 0.5) * 2, cy + (r() - 0.5) * 2, R * (1 - j * 0.08), 0.3, 14), col, 0.13);
        line(blob(cx, cy, R * 1.06, 0.3, 14), col, 0.25, 0.6);
      }
      break;
    }
    case 'watercolor-wash': {
      for (let w = 0; w < 6; w++) {
        const cx = r() * W, cy = r() * H, R = 14 + r() * 16, col = pick(cols);
        for (let L = 0; L < 6; L++) fill(blob(cx, cy, R * (0.8 + r() * 0.3), 0.35, 16), col, 0.12);
      }
      break;
    }
    case 'geometric': {
      const s = 20, tones = [c1, c2, c3, bg];
      for (let j = 0; j < 5; j++) for (let i = 0; i < 4; i++) {
        const x = i * s, y = j * s, b = pick(tones); let c = pick(tones);
        if (c === b) c = tones[(tones.indexOf(b) + 1) % 4];
        fill(rect(x, y, s, s), b, 1);
        const m = Math.floor(r() * 4);
        if (m === 0) fill(circ(x + s / 2, y + s / 2, s * 0.38), c, 1);
        else if (m === 1) fill(`M${x} ${y + s}A${s / 2} ${s / 2} 0 0 1 ${x + s} ${y + s}Z`, c, 1);
        else if (m === 2) fill(`M${x} ${y}L${x + s} ${y}L${x} ${y + s}Z`, c, 1);
        else for (let k = 0; k < 3; k++) fill(rect(x, y + 2 + k * 6.5, s, 3.2), c, 1);
      }
      break;
    }
    case 'topographic': {
      const n = 2 + Math.floor(r() * 2);
      for (let c = 0; c < n; c++) {
        const cx = 10 + r() * 60, cy = 12 + r() * 76, q1 = r() * 6.28, q2 = r() * 6.28;
        for (let k = 12; k >= 0; k--) {
          const base = 2.5 + k * 3.6, p = [];
          for (let t = 0; t < 30; t++) {
            const a = (t / 30) * 6.28, rr = base * (1 + 0.22 * Math.sin(2 * a + q1 + k * 0.12) + 0.12 * Math.sin(3 * a + q2));
            p.push([cx + Math.cos(a) * rr, cy + Math.sin(a) * rr]);
          }
          if (k === 0) fill(spline(p, true), c2, 0.7);
          line(spline(p, true), k % 5 === 0 ? c3 : c1, k % 5 === 0 ? 0.7 : 0.3, 0.8);
        }
      }
      break;
    }
    case 'stained-glass': {
      const g = grid(5, 6, 0.35), tones = [c1, c2, c3, '#E9D8A6'];
      for (let j = 0; j < 6; j++) for (let i = 0; i < 5; i++) {
        S.push({ d: poly([g[j][i], g[j][i + 1], g[j + 1][i + 1], g[j + 1][i]]), fill: pick(tones), stroke: '#1A1A1A', sw: 1.1, op: 0.95 });
      }
      break;
    }
    case 'nebula': {
      const fr = 0.6 + r() * 1.2, ph = r() * 6.28;
      for (let i = 0; i < 40; i++) { const t = r(); fill(circ(t * W, H / 2 + Math.sin(t * 6.28 * fr + ph) * 25 + (r() - 0.5) * 22, 6 + r() * 16), pick(cols), 0.07 + r() * 0.08); }
      for (let i = 0; i < 90; i++) fill(circ(r() * W, r() * H, 0.12 + r() * 0.38), '#FFFFFF', 0.35 + r() * 0.65);
      break;
    }
    case 'crystalline': {
      const g = grid(4, 5, 0.4);
      for (let j = 0; j < 5; j++) for (let i = 0; i < 4; i++) {
        const a = g[j][i], b = g[j][i + 1], c = g[j + 1][i + 1], d = g[j + 1][i];
        const tris = r() < 0.5 ? [[a, b, c], [a, c, d]] : [[a, b, d], [b, c, d]];
        tris.forEach((t) => S.push({ d: poly(t), fill: pick(cols), stroke: '#FFFFFF', sw: 0.35, op: 0.35 + r() * 0.55 }));
      }
      break;
    }
    case 'textile': {
      let y = 0; while (y < H) { const h = 1.5 + r() * 7; if (r() < 0.7) fill(rect(0, y, W, h), pick(cols), 0.5); y += h; }
      let x = 0; while (x < W) { const w = 1.5 + r() * 7; if (r() < 0.7) fill(rect(x, 0, w, H), pick(cols), 0.4); x += w; }
      break;
    }
    default: {
      const A = 4 + r() * 8, fq = 0.04 + r() * 0.06, ph = r() * 6.28, B = 1 + r() * 4, f2 = 0.1 + r() * 0.1, ph2 = r() * 6.28;
      for (let i = 0; i < 26; i++) {
        const base = -10 + (i * (H + 20)) / 26, p = [];
        for (let x = -10; x <= 90; x += 5) p.push([x, base + A * Math.sin(x * fq + ph + i * 0.25) + B * Math.sin(x * f2 + ph2)]);
        line(spline(p, false), cols[i % 3], 5 + r() * 6, 0.35);
      }
    }
  }
  return S;
}

/**
 * Returns an <svg> element (80×100 viewBox, i.e. art + strip proportions of the canvas) drawn from a DEMO
 * hash. `square` crops to an 80×80 viewBox for square frames.
 */
export function sampleSvg(styleId, demoHex, pal, { square = false } = {}) {
  const svg = document.createElementNS(NS, 'svg');
  svg.setAttribute('viewBox', square ? '0 0 80 80' : `0 0 ${W} ${H}`);
  svg.setAttribute('preserveAspectRatio', 'xMidYMid slice');
  svg.setAttribute('aria-hidden', 'true');
  svg.setAttribute('focusable', 'false');
  const bgRect = document.createElementNS(NS, 'rect');
  bgRect.setAttribute('width', String(W));
  bgRect.setAttribute('height', String(H));
  bgRect.setAttribute('fill', pal[3]);
  svg.appendChild(bgRect);
  const g = document.createElementNS(NS, 'g');
  g.setAttribute('stroke-linecap', 'round');
  g.setAttribute('stroke-linejoin', 'round');
  for (const s of shapes(styleId, demoHex, pal)) {
    const p = document.createElementNS(NS, 'path');
    p.setAttribute('d', s.d);
    p.setAttribute('fill', s.fill || 'none');
    if (s.stroke) {
      p.setAttribute('stroke', s.stroke);
      p.setAttribute('stroke-width', String(f(s.sw * 100) / 100));
    }
    p.setAttribute('opacity', String(Math.round(s.op * 100) / 100));
    g.appendChild(p);
  }
  svg.appendChild(g);
  return svg;
}
