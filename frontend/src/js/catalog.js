// catalog.js — the 12 candidate styles (docs/design/styles.md, canvas copy) and the palettes used only
// for the labelled "Sample" placeholder art. The server's /api/v0/info `styles` list is authoritative
// for which styles exist in the running engine; this catalog supplies order, descriptions and palettes.

export const STYLES = Object.freeze([
  { id: 'flow-field', name: 'Flow Field', desc: 'Fine lines on an invisible current', pal: ['#3B3FD8', '#7FB7FF', '#15172B', '#EEF3FF'] },
  { id: 'color-field', name: 'Color Field', desc: 'Large soft blocks of colour', pal: ['#3B3FD8', '#F0643C', '#15172B', '#FFE8D6'] },
  { id: 'marbling', name: 'Marbling', desc: 'Swirls of ink on water', pal: ['#1F7A8C', '#BFDBF7', '#022B3A', '#E1E5F2'] },
  { id: 'ink-bloom', name: 'Ink Bloom', desc: 'Ink diffusing in water', pal: ['#6C4AB6', '#E87EA1', '#15172B', '#FAF3F8'] },
  { id: 'watercolor-wash', name: 'Watercolor Wash', desc: 'Layered translucent washes', pal: ['#5B9BC8', '#F08A8A', '#5D7B9D', '#FAF0D7'] },
  { id: 'geometric', name: 'Geometric', desc: 'Bold flat shapes and arcs', pal: ['#F0643C', '#2B2D42', '#FFD166', '#F7F4EA'] },
  { id: 'topographic', name: 'Topographic', desc: 'Contour lines like a map', pal: ['#2A9D8F', '#E9C46A', '#264653', '#F1F6F1'] },
  { id: 'stained-glass', name: 'Stained Glass', desc: 'Luminous lead-lined cells', pal: ['#C1121F', '#003049', '#F4A261', '#1A1A1A'] },
  { id: 'nebula', name: 'Nebula', desc: 'Cosmic dust and glow', pal: ['#F72585', '#7B5CFF', '#4CC9F0', '#10102A'] },
  { id: 'crystalline', name: 'Crystalline', desc: 'Faceted shards, refractions', pal: ['#A0C4FF', '#BDB2FF', '#5A5FD8', '#F5F7FF'] },
  { id: 'textile', name: 'Textile', desc: 'Woven abstract texture', pal: ['#BC6C25', '#283618', '#DDA15E', '#FEFAE0'] },
  { id: 'iridescent', name: 'Iridescent', desc: 'Oil-slick gradients', pal: ['#5EE6F2', '#FF9CF0', '#7B61FF', '#F4FFF6'] },
]);

const BY_ID = new Map(STYLES.map((s) => [s.id, s]));

export function catalogStyle(id) {
  return BY_ID.get(id) || null;
}

/**
 * Merges the server's style list with the catalog. Server styles keep catalog order where known;
 * unknown server styles are appended with a neutral palette. Without server info, the full catalog is used.
 */
export function mergeStyles(serverStyles) {
  if (!Array.isArray(serverStyles) || serverStyles.length === 0) {
    return STYLES.map((s) => ({ ...s, available: null }));
  }
  const ids = new Set();
  const out = [];
  const valid = serverStyles.filter((s) => s && typeof s.id === 'string' && /^[a-z0-9][a-z0-9-]{0,63}$/.test(s.id));
  const serverById = new Map(valid.map((s) => [s.id, s]));
  for (const c of STYLES) {
    const s = serverById.get(c.id);
    if (s) {
      out.push({ ...c, name: typeof s.name === 'string' && s.name ? s.name : c.name, available: true });
      ids.add(c.id);
    }
  }
  for (const s of valid) {
    if (ids.has(s.id)) continue;
    out.push({ id: s.id, name: typeof s.name === 'string' && s.name ? s.name : s.id, desc: '', pal: ['#3B3FD8', '#F0643C', '#15172B', '#F4F3EF'], available: true });
  }
  return out;
}

// Fixed demo messages for samples (styles.md / ADR-0006 D5). Never the user's message.
export const DEMO_MESSAGE = 'hashprint demo 1';
export const DEMO_PAIR = Object.freeze(['hashprint demo 1', 'hashprint demo 2']); // differ in one character
