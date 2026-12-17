// state.js — one in-memory store for the page. Nothing here is persisted (no localStorage,
// sessionStorage, IndexedDB, cookies, URL). The canonical message lives only in `msg.canon.text`.

const initial = () => ({
  // System
  info: null,          // GET /api/v0/info response
  infoError: null,     // ApiError code while the engine can't be reached
  templates: null,     // template index (OQ-17) or null → placeholders
  crypto: true,        // S17

  // Step 1 — message (memory only)
  msg: { raw: false, canon: null, error: null, hash: null, seq: 0 },

  // Step 2
  styleId: null,

  // Step 3
  preview: { status: 'idle', jobId: null, job: null, key: null, hash8: null, styleId: null, url: null, error: null, startedAt: 0 },

  // Step 4
  confirmed: false,
  confirmedKey: null,
  confirmReset: false,

  // Step 5
  print: { status: 'idle', jobId: null, job: null, key: null, hash8: null, styleId: null, files: [], error: null, startedAt: 0 },
});

let state = initial();
const subs = new Set();
let queued = false;

export function get() {
  return state;
}

/** Shallow-merges a patch (top-level keys) and notifies subscribers once per microtask. */
export function set(patch) {
  state = { ...state, ...patch };
  if (!queued) {
    queued = true;
    queueMicrotask(() => {
      queued = false;
      subs.forEach((fn) => fn(state));
    });
  }
}

export function subscribe(fn) {
  subs.add(fn);
  return () => subs.delete(fn);
}

// ---- derived helpers ----
export function isValid(s = state) {
  return !!s.msg.hash && !s.msg.error;
}

/** Identity of "what would be rendered": message hash + style + engine. */
export function renderKey(s = state) {
  if (!isValid(s) || !s.styleId) return null;
  return s.msg.hash + '|' + s.styleId + '|' + (s.info ? s.info.engine_version : '');
}

export function engineVersion(s = state) {
  return s.info && typeof s.info.engine_version === 'string' ? s.info.engine_version : null;
}

export function engineReady(s = state) {
  const i = s.info;
  if (!i) return false;
  const w = i.weights && i.weights.state;
  return (w === undefined || w === 'ready');
}

/** Test hook only. */
export function _reset() {
  state = initial();
}
