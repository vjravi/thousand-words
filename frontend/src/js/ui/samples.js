// ui/samples.js — template images (OQ-17) for the style grid, hero prints and the "one character" pair.
// Source: `templates` in GET /api/v0/info, else /templates/<ENGINE_VERSION>/index.json (see frontend README).
// When neither exists (no engine release yet), labelled "Sample" SVG placeholders seeded from fixed demo
// hashes are shown. Nothing here is ever derived from the user's message.
import { templateUrl } from '../api.js';
import { sampleSvg } from './art.js';
import { el, clear, hashLines } from './dom.js';
import { catalogStyle } from '../catalog.js';

const HEX64 = /^[0-9a-f]{64}$/;

let demo = { hash: null, pairA: null, pairB: null };
export function setDemoHashes(d) { demo = { ...demo, ...d }; }
export function demoHashes() { return demo; }

/** Normalizes a template index object (from info.templates or index.json). Unknown shapes → null. */
export function parseTemplateIndex(raw) {
  if (!raw || typeof raw !== 'object') return null;
  const out = { styles: {}, hero: [], pair: null };
  if (raw.styles && typeof raw.styles === 'object') {
    for (const [id, v] of Object.entries(raw.styles)) {
      const file = typeof v === 'string' ? v : v && typeof v.file === 'string' ? v.file : null;
      if (file && /^[a-z0-9][a-z0-9-]{0,63}$/.test(id)) out.styles[id] = file;
    }
  }
  if (Array.isArray(raw.hero)) {
    for (const h of raw.hero.slice(0, 3)) {
      if (h && typeof h.file === 'string' && typeof h.style_id === 'string') {
        out.hero.push({ file: h.file, style_id: h.style_id, message_hash: HEX64.test(h.message_hash || '') ? h.message_hash : null });
      }
    }
  }
  const p = raw.pair;
  if (p && p.a && p.b && typeof p.a.file === 'string' && typeof p.b.file === 'string') {
    out.pair = { a: p.a.file, b: p.b.file };
  }
  return out;
}

function img(src, alt = '') {
  const i = el('img', { src, alt, loading: 'lazy', decoding: 'async' });
  return i;
}

/**
 * Returns a node for a style's sample art: the template image if indexed, else a placeholder SVG.
 * `engine` = engine version string (for the template URL).
 */
export function styleArt(styleId, { templates, engine, hex = demo.hash, square = false } = {}) {
  const file = templates && templates.styles[styleId];
  const url = file ? templateUrl(engine, file) : null;
  if (url) {
    const i = img(url);
    i.addEventListener('error', () => i.replaceWith(placeholder(styleId, hex, square)), { once: true });
    return i;
  }
  return placeholder(styleId, hex, square);
}

function placeholder(styleId, hex, square) {
  const s = catalogStyle(styleId);
  const pal = s ? s.pal : ['#3B3FD8', '#F0643C', '#15172B', '#F4F3EF'];
  return sampleSvg(styleId, hex || '0'.repeat(64), pal, { square });
}

/** Hero: a stack of three tilted sample prints; the front one follows the selected style. */
export function renderHero(container, { templates, engine, selected }) {
  clear(container);
  const front = selected || 'color-field';
  const backs = ['flow-field', 'nebula', 'geometric'].filter((x) => x !== front).slice(0, 2);
  const heroT = templates && templates.hero.length === 3 ? templates.hero : null;
  const items = heroT
    ? heroT.map((h) => ({ style: h.style_id, node: () => {
        const u = templateUrl(engine, h.file);
        return u ? img(u) : placeholder(h.style_id, demo.hash, false);
      }, hash: h.message_hash || demo.hash }))
    : [backs[0], backs[1], front].map((st) => ({ style: st, node: () => styleArt(st, { templates, engine }), hash: demo.hash }));

  items.forEach((it, i) => {
    const isFront = i === 2;
    const art = el('div', { className: 'print__art' }, [it.node()]);
    art.append(el('span', { className: 'tag tag--on-art', text: 'Sample' }));
    const fig = el('figure', { className: 'print ' + (isFront ? 'print--front' : 'print--back ' + (i === 0 ? 'print--b1' : 'print--b2')), 'aria-hidden': isFront ? null : 'true' }, [art]);
    if (isFront) {
      const lines = it.hash ? hashLines(it.hash) : ['', ''];
      const strip = el('p', { className: 'print__strip' });
      strip.append(lines[0], el('br'), lines[1], el('br'), `${it.style} · engine ${engine || '—'} · hp1`);
      fig.append(strip);
      const name = (catalogStyle(it.style) || { name: it.style }).name;
      art.setAttribute('role', 'img');
      art.setAttribute('aria-label', `Sample ${name} print made from a demo message`);
    }
    container.append(fig);
  });
}

/** The pre-rendered demo pair for "One character changes everything". */
export function renderPair(aBox, bBox, { templates, engine, styleId }) {
  const sid = styleId || 'color-field';
  const pair = templates && templates.pair;
  const make = (file, hex) => {
    const u = file ? templateUrl(engine, file) : null;
    const node = u ? img(u) : placeholder(sid, hex, false);
    if (u) node.addEventListener('error', () => node.replaceWith(placeholder(sid, hex, false)), { once: true });
    return node;
  };
  clear(aBox).append(make(pair && pair.a, demo.pairA), el('span', { className: 'tag tag--on-art', text: 'Sample' }));
  clear(bBox).append(make(pair && pair.b, demo.pairB), el('span', { className: 'tag tag--on-art', text: 'Sample' }));
}
