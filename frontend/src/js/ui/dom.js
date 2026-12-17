// ui/dom.js — tiny DOM helpers. All user text goes in via textContent, never innerHTML.

export const $ = (id) => document.getElementById(id);

export function el(tag, props = {}, children = []) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v == null || v === false) continue;
    if (k === 'text') n.textContent = v;
    else if (k === 'className') n.className = v;
    else if (k === 'dataset') Object.assign(n.dataset, v);
    else n.setAttribute(k, v === true ? '' : String(v));
  }
  for (const c of [].concat(children)) if (c != null) n.append(c);
  return n;
}

export function clear(node) {
  while (node.firstChild) node.removeChild(node.firstChild);
  return node;
}

/** Fills `node` with the 64-hex hash as 8 groups of 8 (wraps cleanly by group). */
export function fillGroups(node, hex) {
  clear(node);
  const groups = hex.match(/.{8}/g) || [];
  for (const g of groups) node.append(el('span', { className: 'g', text: g }));
}

export function hashLines(hex) {
  const g = hex.match(/.{8}/g) || [];
  return [g.slice(0, 4).join(' '), g.slice(4).join(' ')];
}

export const reduceMotion = () =>
  !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);

let politeT = null;
/** Screen-reader announcement. Never pass the message text here. */
export function announce(text, assertive = false) {
  const node = $(assertive ? 'live-assert' : 'live-polite');
  if (!node) return;
  clearTimeout(politeT);
  node.textContent = '';
  politeT = setTimeout(() => { node.textContent = text; }, 40);
}

/** Restarts a CSS animation class. */
export function replay(node, cls) {
  node.classList.remove(cls);
  void node.offsetWidth; // reflow so the animation restarts
  node.classList.add(cls);
}

export function setBar(bar, fill, frac, text) {
  const pct = Math.max(0, Math.min(100, Math.round(frac * 100)));
  fill.style.transform = `scaleX(${pct / 100})`; // CSSOM, allowed by style-src 'self'
  bar.setAttribute('aria-valuenow', String(pct));
  if (text) bar.setAttribute('aria-valuetext', text);
}

export async function copyText(text, btn) {
  try {
    await navigator.clipboard.writeText(text);
    const orig = btn.textContent;
    btn.textContent = 'Copied';
    announce('Copied');
    setTimeout(() => { btn.textContent = orig; }, 1500);
  } catch (e) {
    announce('Copy failed. Select the text and copy it manually.');
  }
}
