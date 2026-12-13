// Searches many ELK layouts of a view in parallel worker threads and keeps the best one.
import os from 'node:os';
import { Worker } from 'node:worker_threads';
import { mulberry32 } from './elk.mjs';
import { better } from './geometry.mjs';

const CHOICES = {
  direction: ['DOWN', 'DOWN', 'DOWN', 'RIGHT'],
  layering: ['NETWORK_SIMPLEX', 'LONGEST_PATH', 'COFFMAN_GRAHAM', 'MIN_WIDTH'],
  placement: ['BRANDES_KOEPF', 'NETWORK_SIMPLEX', 'LINEAR_SEGMENTS'],
  greedy: ['TWO_SIDED', 'ONE_SIDED', 'OFF'],
  cycles: ['GREEDY', 'DEPTH_FIRST'],
  modelOrder: ['NONE', 'NODES_AND_EDGES'],
  thoroughness: [7, 20, 50],
  highDegree: ['false', 'true'],
};

// The same list for the same count, so a build always finds the same layout.
export function variants(count) {
  const rand = mulberry32(20261213);
  const pick = (list) => list[Math.floor(rand() * list.length)];
  const list = [];
  for (let i = 0; i < count; i++) {
    const v = { index: i, seed: i + 1, shuffle: i > 0 };
    for (const [k, options] of Object.entries(CHOICES)) v[k] = i === 0 ? options[0] : pick(options);
    list.push(v);
  }
  return list;
}

// Better by the agreed order; on a tie the earlier variant wins.
export function wins(a, b) {
  if (better(a.metrics, b.metrics)) return true;
  if (better(b.metrics, a.metrics)) return false;
  return a.variant.index < b.variant.index;
}

// A variant that keeps ELK busy, or a layout whose lines take routing, longer than this is dropped; some option sets never finish.
const TIMEOUT_MS = 180000;

function keep(state, candidate) {
  if (!state.best || wins(candidate, state.best)) state.best = candidate;
}

// Runs one worker; a sampling worker is restarted past a variant that times out, a climbing one just stops.
function runWorker(data, state) {
  return new Promise((resolve, reject) => {
    let remaining = data.variants;
    const startWorker = () => {
      const worker = new Worker(new URL('./search-worker.mjs', import.meta.url), { workerData: { ...data, variants: remaining } });
      let current = null;
      let since = Date.now();
      const watchdog = setInterval(() => {
        if (current === null || Date.now() - since < TIMEOUT_MS) return;
        clearInterval(watchdog);
        worker.removeAllListeners();
        worker.terminate();
        state.timeouts++;
        remaining = data.mode === 'sample' ? remaining.filter((v) => v.index > current) : [];
        if (remaining.length) startWorker();
        else resolve();
      }, 1000);
      worker.on('message', (m) => {
        if (m.type === 'start') {
          current = m.index;
          since = Date.now();
        } else if (m.type === 'best') {
          keep(state, m.best);
        } else if (m.type === 'done') {
          clearInterval(watchdog);
          state.failures += m.failures;
          worker.terminate();
          resolve();
        }
      });
      worker.on('error', (e) => {
        clearInterval(watchdog);
        reject(e);
      });
    };
    startWorker();
  });
}

// Stage one samples `tries` variants across the threads; stage two climbs from each thread's best for `steps` steps.
export async function search(workspacePath, viewKey, profile, tries, steps, threads = os.availableParallelism()) {
  const all = variants(tries);
  const count = Math.min(threads, tries);
  const totals = { failures: 0, timeouts: 0 };
  const shares = Array.from({ length: count }, () => ({ best: null, failures: 0, timeouts: 0 }));
  await Promise.all(
    shares.map((share, w) => runWorker({ workspacePath, viewKey, profile, mode: 'sample', variants: all.filter((v) => v.index % count === w) }, share)),
  );
  const starts = shares.map((s) => s.best).filter(Boolean);
  const sampled = { best: null };
  starts.forEach((s) => keep(sampled, s));
  const climbs = starts.map(() => ({ best: null, failures: 0, timeouts: 0 }));
  if (steps > 0) {
    await Promise.all(
      starts.map((start, w) => runWorker({ workspacePath, viewKey, profile, mode: 'climb', start, steps, seed: 1000 + w, variants: [] }, climbs[w])),
    );
  }
  const final = { best: sampled.best };
  for (const s of [...shares, ...climbs]) {
    totals.failures += s.failures;
    totals.timeouts += s.timeouts;
    if (s.best) keep(final, s.best);
  }
  return { ...final.best, sampled: sampled.best.metrics, ...totals, threads: count };
}