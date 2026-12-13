// One worker thread of the search. In "sample" mode it lays out its share of the variants; in "climb" mode it
// starts from one variant and keeps swapping the order of nodes and edges, keeping each change that is no worse.
// It reports every new best layout, so a worker stopped for taking too long loses nothing.
import { parentPort, workerData } from 'node:worker_threads';
import { loadWorkspace } from './model.mjs';
import { layout, orderOf, mulberry32 } from './elk.mjs';
import { fitBoundaries } from './fit.mjs';
import { wins } from './search.mjs';
import { better } from './geometry.mjs';

const { workspacePath, viewKey, mode } = workerData;
const model = loadWorkspace(workspacePath);
const view = model.views.find((v) => v.key === viewKey);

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
const report = (candidate) => {
  if (!best || wins(candidate, best)) {
    best = candidate;
    parentPort.postMessage({ type: 'best', best });
  }
};

if (mode === 'sample') {
  for (const variant of workerData.variants) {
    parentPort.postMessage({ type: 'start', index: variant.index });
    try {
      report(await evaluate(variant));
    } catch {
      failures++;
    }
  }
} else {
  const rand = mulberry32(workerData.seed);
  const start = workerData.start;
  const order = orderOf(view, start.variant);
  let current = { ...start, variant: { ...start.variant, nodeOrder: order.nodes, edgeOrder: order.edges } };
  report(current);
  for (let step = 0; step < workerData.steps; step++) {
    parentPort.postMessage({ type: 'start', index: step });
    const v = current.variant;
    const next = { ...v, index: v.index };
    if (rand() < 0.5) next.nodeOrder = swap(v.nodeOrder, rand);
    else next.edgeOrder = swap(v.edgeOrder, rand);
    try {
      const candidate = await evaluate(next);
      if (!better(current.metrics, candidate.metrics)) current = candidate;
      report(current);
    } catch {
      failures++;
    }
  }
}
parentPort.postMessage({ type: 'done', failures });
