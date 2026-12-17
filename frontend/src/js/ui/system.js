// ui/system.js — GET /api/v0/info at load and while the model downloads (every 2 s), engine-unreachable
// banner with retry, worker-starting banner, template index (OQ-17), footer links and engine version.
import * as store from '../state.js';
import { api } from '../api.js';
import { $, setBar, announce } from './dom.js';
import { parseTemplateIndex } from './samples.js';

let pollT = null;
let templatesFor = null;
let wasDownloading = false;

function safeExternal(url) {
  // Only absolute https links or same-origin paths; never javascript: or data:.
  if (typeof url !== 'string') return null;
  if (/^\/(?!\/)[A-Za-z0-9._~/-]*$/.test(url)) return url;
  try {
    const u = new URL(url);
    return u.protocol === 'https:' ? u.href : null;
  } catch (e) {
    return null;
  }
}

function setLink(id, url) {
  const a = $(id);
  const href = safeExternal(url);
  a.hidden = !href;
  if (href) {
    a.href = href;
    if (/^https:/.test(href)) { a.rel = 'noopener noreferrer'; a.target = '_blank'; }
  }
}

async function loadTemplates(info) {
  const ev = info.engine_version;
  if (templatesFor === ev) return;
  templatesFor = ev;
  let idx = info.templates ? parseTemplateIndex(info.templates) : null;
  if (!idx) idx = parseTemplateIndex(await api.templateIndex(ev));
  if (idx && (Object.keys(idx.styles).length || idx.hero.length || idx.pair)) store.set({ templates: idx });
}

export async function refreshInfo() {
  clearTimeout(pollT);
  pollT = null;
  try {
    const info = await api.info();
    store.set({ info, infoError: null });
    loadTemplates(info);
    const w = info.weights && info.weights.state;
    if (w && w !== 'ready') {
      wasDownloading = true;
      pollT = setTimeout(refreshInfo, 2000);
    } else if (wasDownloading) {
      wasDownloading = false;
      announce('Model download finished.');
    }
    if (info.worker && info.worker.state === 'starting' && !pollT) pollT = setTimeout(refreshInfo, 3000);
  } catch (e) {
    store.set({ infoError: e.code || 'network' });
    pollT = setTimeout(refreshInfo, 5000); // keep trying quietly; the banner offers "Try again"
  }
}

export function render(s) {
  $('banner-offline').hidden = !s.infoError;
  const info = s.info;
  const w = info && info.weights;
  const downloading = !!(w && w.state && w.state !== 'ready');
  $('banner-firstrun').hidden = !downloading;
  if (downloading) {
    const pct = Math.round((typeof w.progress === 'number' ? w.progress : 0) * 100);
    const txt = w.state === 'error'
      ? 'The art model download failed. Check your internet connection and restart "docker compose up".'
      : w.state === 'verifying'
        ? 'First run: checking the art model download. This happens once.'
        : `First run: downloading the art model (${pct} %). This happens once.`;
    $('firstrun-text').textContent = txt;
    setBar($('firstrun-bar'), $('firstrun-fill'), pct / 100, `${pct} %`);
  }
  $('banner-worker').hidden = !(info && info.worker && (info.worker.state === 'starting' || info.worker.state === 'restarting'));
  const ev = store.engineVersion(s);
  $('footer-engine').textContent = ev || '—';
  const links = (info && info.links) || {};
  setLink('link-source', links.source);
  setLink('link-license', links.model_license);
  const support = safeExternal(links.support) || null;
  const sup = $('support');
  if (support) {
    sup.href = support;
    sup.rel = 'noopener noreferrer';
    sup.target = '_blank';
  }
}

export function init() {
  $('btn-retry-info').addEventListener('click', refreshInfo);
  refreshInfo();
}
