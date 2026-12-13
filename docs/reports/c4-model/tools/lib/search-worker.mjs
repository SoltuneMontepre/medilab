// One worker thread of the search. In "sample" mode it lays out its share of the variants; in "climb" mode it
// starts from one variant and keeps swapping the order of nodes and edges, keeping each change that is no worse.
// A profile that straightens lines keeps the worker's best few layouts and routes their lines again at the end, as
// that takes seconds (route.mjs); otherwise every new best layout is reported at once, so a worker stopped for taking
// too long loses nothing.
import { parentPort, workerData } from 'node:worker_threads';
import { loadWorkspace } from './model.mjs';
import { PROFILES, shapeSizes } from './shapes.mjs';
import { layout, orderOf, mulberry32 } from './elk.mjs';
import { fitBoundaries } from './fit.mjs';
import { reroute } from './route.mjs';
import { wins } from './search.mjs';
import { better } from './geometry.mjs';

const KEEP = 4;

const { workspacePath, viewKey, mode } = workerData;
const model = loadWorkspace(workspacePath);
model.profile = PROFILES[workerData.profile];
model.sizes = shapeSizes(model);
const view = model.views.find((v) => v.key === viewKey);
const later = Boolean(model.profile.straighten);

async function evaluate(variant) {
  const l = await layout(view, model, variant);
  return { ...fitBoundaries(l, model, view), variant };
}

function swap(list, rand) {
  const a = [...list];
  const i = Math.floor(rand() * a.length);
  const j = Math.floor(rand() * a.length);
  [a[i], a[j]] = [a[j], a[i]];
  return a;
}

let best = null;
let failures = 0;
const top = [];
const report = (candidate) => {
  if (!best || wins(candidate, best)) {
    best = candidate;
    parentPort.postMessage({ type: 'best', best });
  }
};
const consider = (candidate) => {
  if (!later) return report(candidate);
  if (top.includes(candidate)) return;
  top.push(candidate);
  top.sort((a, b) => (wins(a, b) ? -1 : 1));
  top.length = Math.min(top.length, KEEP);
};

if (mode === 'sample') {
  for (const variant of workerData.variants) {
    parentPort.postMessage({ type: 'start', index: variant.index });
    try {
      consider(await evaluate(variant));
    } catch {
      failures++;
    }
  }
} else {
  const rand = mulberry32(workerData.seed);
  const start = workerData.start.variant;
  const order = orderOf(view, start);
  let current = await evaluate({ ...start, nodeOrder: order.nodes, edgeOrder: order.edges });
  consider(current);
  for (let step = 0; step < workerData.steps; step++) {
    parentPort.postMessage({ type: 'start', index: step });
    const v = current.variant;
    const next = { ...v };
    if (rand() < 0.5) next.nodeOrder = swap(v.nodeOrder, rand);
    else next.edgeOrder = swap(v.edgeOrder, rand);
    try {
      const candidate = await evaluate(next);
      if (!better(current.metrics, candidate.metrics)) current = candidate;
      consider(current);
    } catch {
      failures++;
    }
  }
}
for (const [i, candidate] of top.entries()) {
  parentPort.postMessage({ type: 'start', index: -1 - i });
  const routed = reroute(candidate.layout, model, view);
  if (routed) report({ ...routed, variant: candidate.variant });
}
parentPort.postMessage({ type: 'done', failures });
