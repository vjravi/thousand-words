// main.js — wires the page together. No analytics, no storage, no third-party requests.
import { cryptoAvailable, sha256Hex } from './hash.js';
import * as store from './state.js';
import { DEMO_MESSAGE, DEMO_PAIR } from './catalog.js';
import { $, copyText } from './ui/dom.js';
import { advance, setupReveal } from './ui/motion.js';
import { setDemoHashes, renderHero, renderPair } from './ui/samples.js';
import * as system from './ui/system.js';
import * as write from './ui/write.js';
import * as tryIt from './ui/try.js';
import * as styles from './ui/styles.js';
import * as preview from './ui/preview.js';
import * as confirm from './ui/confirm.js';
import * as print from './ui/print.js';

let samplesKey = null;

function renderSamples(s) {
  const key = JSON.stringify([s.styleId, !!s.templates, store.engineVersion(s)]);
  if (key === samplesKey) return;
  samplesKey = key;
  const opts = { templates: s.templates, engine: store.engineVersion(s) };
  renderHero($('hero-prints'), { ...opts, selected: s.styleId });
  renderPair($('av-art-a'), $('av-art-b'), { ...opts, styleId: s.styleId });
}

function renderAll(s) {
  system.render(s);
  write.render(s);
  tryIt.render(s);
  styles.render(s);
  renderSamples(s);
  preview.render(s);
  confirm.render(s);
  print.render(s);
}

async function boot() {
  if (!cryptoAvailable()) {
    // S17: nothing else works, and we never fall back to sending the message anywhere.
    $('banner-nocrypto').hidden = false;
    $('msg').disabled = true;
    store.set({ crypto: false });
    return;
  }
  // Samples are seeded from fixed demo messages only (never the user's).
  const [hash, pairA, pairB] = await Promise.all([sha256Hex(DEMO_MESSAGE), sha256Hex(DEMO_PAIR[0]), sha256Hex(DEMO_PAIR[1])]);
  setDemoHashes({ hash, pairA, pairB });

  store.subscribe(renderAll);
  confirm.setStartPrint(print.start);
  write.init();
  styles.init();
  preview.init();
  confirm.init();
  print.init();
  system.init();

  document.querySelectorAll('[data-advance="write"]').forEach((a) => a.addEventListener('click', (e) => {
    e.preventDefault();
    advance('write', { focus: false });
    $('msg').focus({ preventScroll: true });
  }));
  $('btn-copy-run').addEventListener('click', (e) => copyText('docker compose up', e.currentTarget));

  setupReveal();
  renderAll(store.get());
}

boot();
