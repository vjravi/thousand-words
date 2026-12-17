// api.js — the ONLY module that performs network requests (ADR-0006 D2, G1).
// A job request can carry exactly four fields: kind, message_hash, style_id, engine_version.
// Any other field (e.g. "message") is refused here, before anything is sent; the server rejects it too.
// Nothing in this module ever receives the message text.

export const API_BASE = '/api/v0';
export const ALLOWED_JOB_FIELDS = Object.freeze(['kind', 'message_hash', 'style_id', 'engine_version']);
export const KINDS = Object.freeze(['preview', 'print']);

const HASH_RE = /^[0-9a-f]{64}$/;
const STYLE_RE = /^[a-z0-9][a-z0-9-]{0,63}$/;
const ENGINE_RE = /^[0-9A-Za-z][0-9A-Za-z.+-]{0,31}$/;
const JOB_ID_RE = /^[0-9a-f]{32}$/;
const FILE_NAME_RE = /^[a-z0-9][a-z0-9.-]{0,63}$/;
const TEMPLATE_PATH_RE = /^[A-Za-z0-9_-][A-Za-z0-9._/-]{0,199}$/;

export class ApiError extends Error {
  constructor(code, message, { status = 0, retryAfterS = null } = {}) {
    super(message || code);
    this.name = 'ApiError';
    this.code = code; // contract error code, or 'network' / 'bad_response' / 'client_rejected'
    this.status = status;
    this.retryAfterS = retryAfterS;
  }
}

/**
 * Builds the job request body. Throws ApiError('client_rejected') if the input has any field other than
 * the four allowed ones, or a field fails validation. Returns a new object with only those four keys.
 */
export function buildJobBody(input) {
  if (!input || typeof input !== 'object' || Array.isArray(input)) {
    throw new ApiError('client_rejected', 'job request must be an object');
  }
  const keys = Object.keys(input);
  const extra = keys.filter((k) => !ALLOWED_JOB_FIELDS.includes(k));
  if (extra.length) {
    // Never echo values; field names only.
    throw new ApiError('client_rejected', 'refusing to send unknown field(s): ' + extra.join(', '));
  }
  const { kind, message_hash, style_id, engine_version } = input;
  if (!KINDS.includes(kind)) throw new ApiError('client_rejected', 'bad kind');
  if (typeof message_hash !== 'string' || !HASH_RE.test(message_hash)) throw new ApiError('client_rejected', 'bad message_hash');
  if (typeof style_id !== 'string' || !STYLE_RE.test(style_id)) throw new ApiError('client_rejected', 'bad style_id');
  if (typeof engine_version !== 'string' || !ENGINE_RE.test(engine_version)) throw new ApiError('client_rejected', 'bad engine_version');
  return { kind, message_hash, style_id, engine_version };
}

export function isJobId(id) {
  return typeof id === 'string' && JOB_ID_RE.test(id);
}

/** Validates a server-provided file URL: must be this job's file route, nothing else. */
export function fileUrl(jobId, file) {
  if (!isJobId(jobId) || !file || typeof file.name !== 'string' || !FILE_NAME_RE.test(file.name)) return null;
  const expected = `${API_BASE}/jobs/${jobId}/files/${file.name}`;
  if (file.url != null && file.url !== expected) return null;
  return expected;
}

/** URL of a pre-rendered template image (OQ-17). Static, contains no user data. */
export function templateUrl(engineVersion, path) {
  if (typeof engineVersion !== 'string' || !ENGINE_RE.test(engineVersion)) return null;
  if (typeof path !== 'string' || !TEMPLATE_PATH_RE.test(path) || path.includes('..') || path.includes('//')) return null;
  return `/templates/${engineVersion}/${path}`;
}

function retryAfter(res, body) {
  const b = body && body.error && Number.isFinite(body.error.retry_after_s) ? body.error.retry_after_s : null;
  if (b != null) return b;
  const h = res.headers && res.headers.get ? Number(res.headers.get('Retry-After')) : NaN;
  return Number.isFinite(h) ? h : null;
}

/** Creates an API client. `fetchImpl` is injectable for tests. */
export function createApi(fetchImpl = (...a) => globalThis.fetch(...a)) {
  async function request(method, path, body) {
    const init = {
      method,
      cache: 'no-store',
      credentials: 'same-origin',
      referrerPolicy: 'no-referrer',
      headers: { Accept: 'application/json' },
    };
    if (body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(body);
    }
    let res;
    try {
      res = await fetchImpl(API_BASE + path, init);
    } catch (e) {
      throw new ApiError('network', 'engine unreachable');
    }
    let data = null;
    try { data = await res.json(); } catch (e) { data = null; }
    if (!res.ok) {
      const err = data && data.error ? data.error : {};
      throw new ApiError(typeof err.code === 'string' ? err.code : 'internal',
        typeof err.message === 'string' ? err.message : 'HTTP ' + res.status,
        { status: res.status, retryAfterS: retryAfter(res, data) });
    }
    if (!data || typeof data !== 'object') throw new ApiError('bad_response', 'invalid JSON', { status: res.status });
    return data;
  }

  return {
    info: () => request('GET', '/info'),
    health: () => request('GET', '/health'),
    /** Starts (or joins) a job. Only the four allowed fields can ever be sent. */
    createJob: async (input) => {
      const body = buildJobBody(input); // rejects before any network activity
      return request('POST', '/jobs', body);
    },
    getJob: (id) => {
      if (!isJobId(id)) return Promise.reject(new ApiError('client_rejected', 'bad job id'));
      return request('GET', '/jobs/' + id);
    },
    cancelJob: (id) => {
      if (!isJobId(id)) return Promise.reject(new ApiError('client_rejected', 'bad job id'));
      return request('DELETE', '/jobs/' + id);
    },
    /** Optional template index at /templates/<ver>/index.json. Returns null if absent. */
    templateIndex: async (engineVersion) => {
      const url = templateUrl(engineVersion, 'index.json');
      if (!url) return null;
      try {
        const res = await fetchImpl(url, { method: 'GET', cache: 'no-store', credentials: 'same-origin', referrerPolicy: 'no-referrer' });
        if (!res.ok) return null;
        const data = await res.json();
        return data && typeof data === 'object' ? data : null;
      } catch (e) {
        return null;
      }
    },
  };
}

export const api = createApi();
