// Moves each side of each boundary a little in or out, keeping whatever the measurement likes best.
import { placeBoundaries } from './elk.mjs';
import { measure, better } from './geometry.mjs';

const OFFSETS = [0, 40, 80, 120, -30];
const SIDES = ['top', 'left', 'bottom', 'right'];

export function fitBoundaries(layout, model, view) {
  let extra = {};
  let best = { layout, metrics: measure(layout, model, view) };
  const ids = Object.keys(layout.boundaries);
  for (let pass = 0; pass < 2 && best.metrics.hard > 0; pass++) {
    for (const id of ids) {
      for (const side of SIDES) {
        for (const offset of OFFSETS) {
          const trial = { ...extra, [id]: { ...extra[id], [side]: offset } };
          const candidate = { ...layout, ...placeBoundaries(view, model, layout.nodes, trial) };
          const metrics = measure(candidate, model, view);
          if (better(metrics, best.metrics)) {
            best = { layout: candidate, metrics };
            extra = trial;
          }
        }
      }
    }
  }
  return best;
}
