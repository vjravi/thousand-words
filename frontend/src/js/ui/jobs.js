// ui/jobs.js — start / poll / cancel one job (api-contract §3–§6). Shared by preview (03) and print (05).
// Polling: 1 s while running/cancelling, 3 s while queued (5 s if queue_position > 3). Stops on terminal.
import { api as defaultApi } from '../api.js';

const TERMINAL = new Set(['succeeded', 'failed', 'cancelled']);

export const ERROR_COPY = {
  network: 'Can\'t reach the engine on your computer. Is "docker compose up" still running?',
  failed: 'Something went wrong while making your image. Your message is still here. Try again — if it keeps failing, see Troubleshooting.',
  out_of_memory: 'Your computer ran out of memory. Close other apps and try again (8 GB free is recommended).',
  cancelled: 'Cancelled. Nothing was saved.',
  queue_full: 'The engine is busy right now. Try again soon.',
  weights_not_ready: 'The art model is still downloading. Try again when the download has finished.',
  worker_starting: 'Starting the art engine… this can take a minute. Try again shortly.',
  engine_mismatch: 'The engine on your computer was updated. Reload the page to continue.',
};

export function rateLimitCopy(err) {
  const m = err && err.retryAfterS ? Math.max(1, Math.ceil(err.retryAfterS / 60)) : null;
  return m ? `Too many requests. Try again in ${m} min.` : 'Too many requests. Try again soon.';
}

/** Maps an ApiError code or job.error.code to user copy. */
export function errorCopy(codeOrErr) {
  const code = typeof codeOrErr === 'string' ? codeOrErr : codeOrErr && codeOrErr.code;
  if (code === 'rate_limited') return rateLimitCopy(typeof codeOrErr === 'object' ? codeOrErr : null);
  return ERROR_COPY[code] || ERROR_COPY.failed;
}

function pollDelay(job) {
  if (job.state === 'queued') return job.queue_position > 3 ? 5000 : 3000;
  return 1000;
}

/**
 * Starts a job. Callbacks: onUpdate(job), onDone(job), onError({code, message, retryAfterS}).
 * Returns { cancel() }. `api` and `sleep` are injectable for tests.
 */
export function runJob({ kind, hash, styleId, engine, onUpdate, onDone, onError, api = defaultApi, sleep }) {
  const wait = sleep || ((ms) => new Promise((r) => setTimeout(r, ms)));
  let stopped = false;
  let jobId = null;
  let netFails = 0;

  const finish = (job) => {
    if (stopped) return;
    stopped = true;
    if (job.state === 'succeeded') onDone(job);
    else if (job.state === 'cancelled') onError({ code: 'cancelled' });
    else onError({ code: (job.error && job.error.code) || 'failed' });
  };

  (async () => {
    let job;
    try {
      job = await api.createJob({ kind, message_hash: hash, style_id: styleId, engine_version: engine });
    } catch (e) {
      if (!stopped) { stopped = true; onError(e); }
      return;
    }
    jobId = job.id;
    if (stopped) { // cancelled while the request was in flight
      api.cancelJob(jobId).catch(() => {});
      return;
    }
    while (!stopped) {
      onUpdate(job);
      if (TERMINAL.has(job.state)) return finish(job);
      await wait(pollDelay(job));
      if (stopped) return;
      try {
        job = await api.getJob(jobId);
        netFails = 0;
      } catch (e) {
        if (e.code === 'network' && ++netFails < 4) continue; // brief blips: keep polling
        if (!stopped) { stopped = true; onError(e); }
        return;
      }
    }
  })();

  return {
    get id() { return jobId; },
    async cancel() {
      if (stopped) return;
      stopped = true;
      if (jobId) {
        try { await api.cancelJob(jobId); } catch (e) { /* the job ends on its own; nothing to show */ }
      }
      onError({ code: 'cancelled' });
    },
  };
}
