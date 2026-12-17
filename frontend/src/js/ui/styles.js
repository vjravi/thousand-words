// ui/styles.js — step 02: native radio group of style cards with sample thumbnails.
// Arrow keys move within the group without scrolling the page; a click/tap or Enter advances to 03.
import * as store from '../state.js';
import { mergeStyles } from '../catalog.js';
import { $, el, clear } from './dom.js';
import { styleArt } from './samples.js';
import { advance } from './motion.js';

let builtFor = null;
let styles = [];
let viaKeyboard = false;

export function currentStyles() {
  return styles;
}

export function styleName(id) {
  const s = styles.find((x) => x.id === id);
  return s ? s.name : id;
}

function build(s) {
  const grid = $('style-grid');
  styles = mergeStyles(s.info && s.info.styles);
  const engine = store.engineVersion(s);
  clear(grid);
  for (const st of styles) {
    const input = el('input', { type: 'radio', name: 'style', value: st.id, 'aria-describedby': `style-desc-${st.id}` });
    if (st.id === s.styleId) input.checked = true;
    const thumb = el('span', { className: 'style-card__thumb' }, [
      styleArt(st.id, { templates: s.templates, engine }),
      el('span', { className: 'tag tag--on-art', text: 'Sample', 'aria-hidden': 'true' }),
    ]);
    const card = el('label', { className: 'style-card' }, [
      input,
      thumb,
      el('span', { className: 'style-card__name', text: st.name }),
      el('span', { className: 'style-card__desc', id: `style-desc-${st.id}`, text: st.desc || '' }),
      el('span', { className: 'style-card__tick', 'aria-hidden': 'true', text: '✓' }),
    ]);
    // A pointer pick advances to 03; keyboard selection (arrows/space) does not jump the page.
    input.addEventListener('change', () => {
      store.set({ styleId: st.id });
      if (!viaKeyboard && store.isValid()) advance('preview');
    });
    input.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        if (!input.checked) { input.checked = true; store.set({ styleId: st.id }); }
        if (store.isValid()) advance('preview');
      }
    });
    grid.append(card);
  }
  // If the selected style isn't offered by this engine, clear it.
  if (s.styleId && !styles.some((x) => x.id === s.styleId)) store.set({ styleId: null });
}

export function render(s) {
  const key = JSON.stringify([s.info && s.info.styles, s.info && s.info.engine_version, !!s.templates]);
  if (key !== builtFor) {
    builtFor = key;
    build(s);
  }
}

export function init() {
  const grid = $('style-grid');
  grid.addEventListener('keydown', () => { viaKeyboard = true; }, true);
  grid.addEventListener('pointerdown', () => { viaKeyboard = false; }, true);
  render(store.get());
}
