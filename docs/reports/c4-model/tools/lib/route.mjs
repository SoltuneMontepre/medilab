// Routes the lines of a laid-out view again from scratch, for profiles that straighten their lines. Each end of a
// line takes a side of its box; the ends on one side sit evenly spread along it, a single end in the middle, ordered
// by where their lines lead. Each line then follows the cheapest path through a grid of the free space, where bends
// and crossings cost far more than length, so no line bends more often than it must. Lines are then ripped up
// and routed again, and their ends try the other sides of their boxes, while that lowers the total cost.
import { segments, cross, segmentHitsRect, rectsOverlap, measure } from './geometry.mjs';

// Room between a line and a box it passes, also the stub a line leaves a box with.
const CLEAR = 30;
// Nearest two grid lines, so parallel lines never run closer.
const MIN_SEP = 14;
// Most extra grid lines in one gap between boxes, each a lane a line can take.
const MAX_LANES = 8;
// Nearest a line runs along a boundary's border, and where the grid has lines on either side of a border.
const BORDER_GAP = 24;
const BORDER_LANE = 40;
// Room around a label in which no other line runs.
export const LABEL_CLEAR = 16;
// A tiny cost for running far from the goal across the direction of travel makes lines bend near their goal, so the
// lines into one side nest: the line from farther away takes the lane nearer the box.
// A crossing costs two bends: a line goes round another only if that saves bending more than twice.
const COST = { cross: 4000, bend: 2000, away: 0.01 };
// A person's sides have a body only below this fraction of its width; its top only in the middle.
const PERSON_BODY = 0.575;

const SIDES = ['top', 'bottom', 'left', 'right'];
// Directions east, west, south, north; the outward direction of each side.
const STEP = [
  [1, 0],
  [-1, 0],
  [0, 1],
  [0, -1],
];
const OUT = { right: 0, left: 1, bottom: 2, top: 3 };
const OPPOSITE = [1, 0, 3, 2];

function sideOf(p, r) {
  const d = [
    ['top', Math.abs(p.y - r.y)],
    ['bottom', Math.abs(p.y - (r.y + r.h))],
    ['left', Math.abs(p.x - r.x)],
    ['right', Math.abs(p.x - (r.x + r.w))],
  ];
  return d.sort((a, b) => a[1] - b[1])[0][0];
}

// The stretch of a side that line ends may use.
function span(r, side, person) {
  if (side === 'top' || side === 'bottom') return { lo: r.x, hi: r.x + r.w, at: side === 'top' ? r.y : r.y + r.h, horizontal: true };
  return { lo: person ? r.y + PERSON_BODY * r.w : r.y, hi: r.y + r.h, at: side === 'left' ? r.x : r.x + r.w, horizontal: false };
}

class State {
  constructor(layout, model, view) {
    this.layout = layout;
    this.model = model;
    this.view = view;
    this.ids = Object.keys(layout.edges);
    this.rels = Object.fromEntries(this.ids.map((id) => [id, model.relationships.get(id)]));
    this.person = Object.fromEntries(Object.keys(layout.nodes).map((id) => [id, model.elements.get(id).style.shape === 'Person']));
    this.sides = {};
    for (const id of this.ids) {
      const pts = layout.edges[id].points;
      const rel = this.rels[id];
      this.sides[`${id}:s`] = sideOf(pts[0], layout.nodes[rel.sourceId]);
      this.sides[`${id}:t`] = sideOf(pts[pts.length - 1], layout.nodes[rel.destinationId]);
    }
    this.ports = {};
  }

  nodeOf(end) {
    const [id, which] = end.split(':');
    return which === 's' ? this.rels[id].sourceId : this.rels[id].destinationId;
  }

  otherOf(end) {
    const [id, which] = end.split(':');
    return `${id}:${which === 's' ? 't' : 's'}`;
  }
}

// Spreads the ends on each side evenly, ordered by the position of the other end. False if a side cannot take them.
function assignPorts(st) {
  const groups = new Map();
  for (const end of Object.keys(st.sides)) {
    const key = `${st.nodeOf(end)}|${st.sides[end]}`;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(end);
  }
  const ports = {};
  for (const [key, ends] of groups) {
    const [nid, side] = key.split('|');
    const r = st.layout.nodes[nid];
    if (st.person[nid] && side === 'top' && ends.length > 1) return false;
    const s = span(r, side, st.person[nid]);
    const toward = (end) => {
      const o = st.otherOf(end);
      const p = st.ports[o];
      const n = st.layout.nodes[st.nodeOf(o)];
      const c = p || { x: n.x + n.w / 2, y: n.y + n.h / 2 };
      return s.horizontal ? c.x : c.y;
    };
    ends.sort((a, b) => toward(a) - toward(b) || a.localeCompare(b));
    const k = ends.length;
    ends.forEach((end, i) => {
      const v = s.lo + ((s.hi - s.lo) * (i + 1)) / (k + 1);
      ports[end] = s.horizontal ? { x: v, y: s.at, side } : { x: s.at, y: v, side };
    });
  }
  st.ports = ports;
  return true;
}

function borderLines(rect) {
  return [
    { y: rect.y, x1: rect.x, x2: rect.x + rect.w, horizontal: true },
    { y: rect.y + rect.h, x1: rect.x, x2: rect.x + rect.w, horizontal: true },
    { x: rect.x, y1: rect.y, y2: rect.y + rect.h, horizontal: false },
    { x: rect.x + rect.w, y1: rect.y, y2: rect.y + rect.h, horizontal: false },
  ];
}

// Grid lines through the free space: around every box, through every line end and its stub, beside every border,
// and lanes between them, never closer than MIN_SEP except where two line ends need their own lines.
function coordinates(values) {
  values.sort((a, b) => a.v - b.v || b.prio - a.prio);
  const kept = [];
  for (const c of values) {
    const close = kept.filter((k) => Math.abs(k.v - c.v) < MIN_SEP);
    if (!close.length) kept.push(c);
    else if (c.prio === 3) {
      if (close.some((k) => k.prio === 3 && Math.abs(k.v - c.v) < 0.5)) continue;
      close.filter((k) => k.prio < 3).forEach((k) => kept.splice(kept.indexOf(k), 1));
      kept.push(c);
    } else if (close.every((k) => k.prio < c.prio)) {
      close.forEach((k) => kept.splice(kept.indexOf(k), 1));
      kept.push(c);
    }
  }
  kept.sort((a, b) => a.v - b.v);
  const out = [];
  for (let i = 0; i < kept.length; i++) {
    out.push(kept[i].v);
    if (i + 1 < kept.length) {
      const gap = kept[i + 1].v - kept[i].v;
      const lanes = Math.max(0, Math.min(MAX_LANES, Math.floor(gap / (2 * MIN_SEP)) - 1));
      for (let k = 1; k <= lanes; k++) out.push(kept[i].v + (gap * k) / (lanes + 1));
    }
  }
  return out;
}

class Grid {
  constructor(st) {
    const xs = [];
    const ys = [];
    const nodes = Object.values(st.layout.nodes);
    for (const r of nodes) {
      xs.push({ v: r.x - CLEAR, prio: 1 }, { v: r.x + r.w + CLEAR, prio: 1 });
      ys.push({ v: r.y - CLEAR, prio: 1 }, { v: r.y + r.h + CLEAR, prio: 1 });
    }
    for (const p of Object.values(st.ports)) {
      const out = STEP[OUT[p.side]];
      xs.push({ v: p.x, prio: 3 }, { v: p.x + out[0] * CLEAR, prio: 2 });
      ys.push({ v: p.y, prio: 3 }, { v: p.y + out[1] * CLEAR, prio: 2 });
    }
    this.bounds = Object.entries(st.layout.boundaries).map(([id, rect]) => ({ id, rect, own: new Set(st.layout.members[id]) }));
    const t = st.model.profile.text;
    this.names = this.bounds.map((b) => ({ x: b.rect.x, y: b.rect.y + b.rect.h - 80 * t, w: 360 * t, h: 80 * t }));
    for (const { rect } of this.bounds) {
      for (const v of [rect.x, rect.x + rect.w]) xs.push({ v: v - BORDER_LANE, prio: 1 }, { v: v + BORDER_LANE, prio: 1 });
      for (const v of [rect.y, rect.y + rect.h]) ys.push({ v: v - BORDER_LANE, prio: 1 }, { v: v + BORDER_LANE, prio: 1 });
    }
    // Lines stay within the boxes and boundaries: none goes round the outside of the whole view, above its top row.
    const all = [...nodes, ...this.bounds.map((b) => b.rect)];
    const minX = Math.min(...all.map((r) => r.x));
    const maxX = Math.max(...all.map((r) => r.x + r.w));
    const minY = Math.min(...all.map((r) => r.y));
    const maxY = Math.max(...all.map((r) => r.y + r.h));
    const within = (lo, hi) => (c) => c.prio > 1 || (c.v >= lo - 0.5 && c.v <= hi + 0.5);
    this.xs = coordinates(xs.filter(within(minX, maxX)));
    this.ys = coordinates(ys.filter(within(minY, maxY)));
    this.nx = this.xs.length;
    this.ny = this.ys.length;
    const n = this.nx * this.ny;
    this.blocked = new Uint8Array(n);
    this.hBan = new Uint8Array(n);
    this.vBan = new Uint8Array(n);
    this.hBorder = new Array(n);
    this.vBorder = new Array(n);
    for (let j = 0; j < this.ny; j++) {
      for (let i = 0; i < this.nx; i++) {
        const x = this.xs[i];
        const y = this.ys[j];
        const p = j * this.nx + i;
        if (nodes.some((r) => x > r.x - CLEAR + 1 && x < r.x + r.w + CLEAR - 1 && y > r.y - CLEAR + 1 && y < r.y + r.h + CLEAR - 1)) this.blocked[p] = 1;
        if (this.names.some((r) => x >= r.x - 1 && x <= r.x + r.w + 1 && y >= r.y - 1 && y <= r.y + r.h + 1)) this.blocked[p] = 1;
        if (i + 1 < this.nx) {
          const x2 = this.xs[i + 1];
          const crossed = [];
          this.bounds.forEach((b, k) => {
            for (const line of borderLines(b.rect)) {
              if (line.horizontal && Math.abs(y - line.y) < BORDER_GAP && Math.min(x2, line.x2) - Math.max(x, line.x1) > 0) this.hBan[p] = 1;
              if (!line.horizontal && line.x > x && line.x < x2 && y > line.y1 && y < line.y2) crossed.push(k);
            }
          });
          this.hBorder[p] = crossed;
        }
        if (j + 1 < this.ny) {
          const y2 = this.ys[j + 1];
          const crossed = [];
          this.bounds.forEach((b, k) => {
            for (const line of borderLines(b.rect)) {
              if (!line.horizontal && Math.abs(x - line.x) < BORDER_GAP && Math.min(y2, line.y2) - Math.max(y, line.y1) > 0) this.vBan[p] = 1;
              if (line.horizontal && line.y > y && line.y < y2 && x > line.x1 && x < line.x2) crossed.push(k);
            }
          });
          this.vBorder[p] = crossed;
        }
      }
    }
    this.hOcc = new Uint16Array(n);
    this.vOcc = new Uint16Array(n);
    this.passH = new Uint16Array(n);
    this.passV = new Uint16Array(n);
    this.used = new Uint16Array(n);
    this.paths = {};
    this.ports = { ...st.ports };
    this.reserved = new Map();
    this.reserve(Object.keys(this.ports));
  }

  // Each port's stub, from the box out to CLEAR, belongs to its own line: no other line passes or bends on it.
  reserve(ends) {
    for (const end of ends) {
      const p = this.ports[end];
      const id = end.split(':')[0];
      const [dx, dy] = STEP[OUT[p.side]];
      let i = this.xs.findIndex((v) => Math.abs(v - p.x) < 0.01);
      let j = this.ys.findIndex((v) => Math.abs(v - p.y) < 0.01);
      while (i >= 0 && j >= 0 && i < this.nx && j < this.ny) {
        this.reserved.set(j * this.nx + i, id);
        if (Math.abs(this.xs[i] - p.x) + Math.abs(this.ys[j] - p.y) >= CLEAR - 0.01) break;
        i += dx;
        j += dy;
      }
    }
  }

  unreserve(ids) {
    for (const [p, owner] of [...this.reserved]) if (ids.includes(owner)) this.reserved.delete(p);
  }

  index(x, y) {
    const i = this.xs.findIndex((v) => Math.abs(v - x) < 0.01);
    const j = this.ys.findIndex((v) => Math.abs(v - y) < 0.01);
    return i < 0 || j < 0 ? -1 : j * this.nx + i;
  }

  // Marks or clears (sign -1) the grid used by a path of point indices.
  mark(path, sign) {
    for (let k = 0; k < path.length; k++) {
      const p = path[k];
      if (k + 1 < path.length) {
        const q = path[k + 1];
        if (Math.abs(q - p) === 1) this.hOcc[Math.min(p, q)] += sign;
        else this.vOcc[Math.min(p, q)] += sign;
      }
      const straight = k > 0 && k + 1 < path.length && path[k + 1] - p === p - path[k - 1];
      if (!straight) this.used[p] += sign;
      else if (Math.abs(path[k + 1] - p) === 1) this.passH[p] += sign;
      else this.passV[p] += sign;
    }
  }
}

// A binary heap of [priority, value].
class Heap {
  constructor() {
    this.items = [];
  }

  push(f, v) {
    const a = this.items;
    a.push([f, v]);
    let i = a.length - 1;
    while (i > 0) {
      const parent = (i - 1) >> 1;
      if (a[parent][0] <= a[i][0]) break;
      [a[parent], a[i]] = [a[i], a[parent]];
      i = parent;
    }
  }

  pop() {
    const a = this.items;
    const top = a[0];
    const last = a.pop();
    if (a.length) {
      a[0] = last;
      let i = 0;
      for (;;) {
        const l = 2 * i + 1;
        const r = l + 1;
        let m = i;
        if (l < a.length && a[l][0] < a[m][0]) m = l;
        if (r < a.length && a[r][0] < a[m][0]) m = r;
        if (m === i) break;
        [a[m], a[i]] = [a[i], a[m]];
        i = m;
      }
    }
    return top;
  }

  get size() {
    return this.items.length;
  }
}

// The cheapest path for edge `id` between its two ports, as point indices, or null.
function findPath(st, grid, id) {
  const rel = st.rels[id];
  const ps = grid.ports[`${id}:s`];
  const pt = grid.ports[`${id}:t`];
  const start = grid.index(ps.x, ps.y);
  const goal = grid.index(pt.x, pt.y);
  if (start < 0 || goal < 0) return null;
  const startDir = OUT[ps.side];
  const goalDir = OPPOSITE[OUT[pt.side]];
  const { nx, ny, xs, ys } = grid;
  // The stub points inside each end's own box margin may be used by this edge.
  const allowed = new Set([start, goal]);
  for (const [p, side, nid] of [[start, ps.side, rel.sourceId], [goal, pt.side, rel.destinationId]]) {
    const [dx, dy] = STEP[OUT[side]];
    let i = p % nx;
    let j = Math.floor(p / nx);
    const r = st.layout.nodes[nid];
    for (;;) {
      i += dx;
      j += dy;
      if (i < 0 || j < 0 || i >= nx || j >= ny) break;
      const x = xs[i];
      const y = ys[j];
      if (!(x > r.x - CLEAR + 1 && x < r.x + r.w + CLEAR - 1 && y > r.y - CLEAR + 1 && y < r.y + r.h + CLEAR - 1)) break;
      allowed.add(j * nx + i);
    }
  }
  const expected = grid.bounds.map((b) => (b.own.has(rel.sourceId) !== b.own.has(rel.destinationId) ? 1 : 0));
  const gi = goal % nx;
  const gj = Math.floor(goal / nx);
  const h = (p) => Math.abs(xs[p % nx] - xs[gi]) + Math.abs(ys[Math.floor(p / nx)] - ys[gj]);
  const g = new Float64Array(nx * ny * 4).fill(Infinity);
  const from = new Int32Array(nx * ny * 4).fill(-1);
  const heap = new Heap();
  const s0 = start * 4 + startDir;
  g[s0] = 0;
  heap.push(h(start), s0);
  while (heap.size) {
    const [f, s] = heap.pop();
    const p = s >> 2;
    const d = s & 3;
    if (f - h(p) > g[s] + 1e-6) continue;
    if (p === goal) {
      const path = [];
      for (let c = s; c >= 0; c = from[c]) path.push(c >> 2);
      return path.reverse();
    }
    const i = p % nx;
    const j = Math.floor(p / nx);
    for (let nd = 0; nd < 4; nd++) {
      if (nd === OPPOSITE[d]) continue;
      if (p === start && nd !== startDir) continue;
      const ni = i + STEP[nd][0];
      const nj = j + STEP[nd][1];
      if (ni < 0 || nj < 0 || ni >= nx || nj >= ny) continue;
      const q = nj * nx + ni;
      if (q === goal && nd !== goalDir) continue;
      if (grid.blocked[q] && !allowed.has(q)) continue;
      if (grid.used[q] && q !== goal) continue;
      const owner = grid.reserved.get(q);
      if (owner !== undefined && owner !== id) continue;
      const horizontal = nd < 2;
      const e = horizontal ? Math.min(p, q) : Math.min(p, q);
      if (horizontal ? grid.hOcc[e] || grid.hBan[e] : grid.vOcc[e] || grid.vBan[e]) continue;
      const run = horizontal ? Math.abs(xs[ni] - xs[i]) : Math.abs(ys[nj] - ys[j]);
      let cost = run * (1 + COST.away * (horizontal ? Math.abs(ys[j] - ys[gj]) : Math.abs(xs[i] - xs[gi])) / 1000);
      if (nd !== d) cost += COST.bend;
      if (horizontal ? grid.passV[q] : grid.passH[q]) cost += COST.cross;
      const borders = horizontal ? grid.hBorder[e] : grid.vBorder[e];
      if (borders && borders.some((k) => !expected[k])) continue;
      if (borders) cost += borders.length * COST.cross * 10;
      const ns = q * 4 + nd;
      if (g[s] + cost < g[ns]) {
        g[ns] = g[s] + cost;
        from[ns] = s;
        heap.push(g[ns] + h(q), ns);
      }
    }
  }
  return null;
}

function pathPoints(grid, path) {
  const pts = [];
  for (let k = 0; k < path.length; k++) {
    const straight = k > 0 && k + 1 < path.length && path[k + 1] - path[k] === path[k] - path[k - 1];
    if (!straight) pts.push({ x: grid.xs[path[k] % grid.nx], y: grid.ys[Math.floor(path[k] / grid.nx)] });
  }
  return pts;
}

// Routes every edge, the longest first, then rips each up and routes it again with the others in place passes times.
function routeAll(st, passes = 2) {
  if (!assignPorts(st)) return null;
  const grid = new Grid(st);
  const reach = (id) => {
    const a = st.ports[`${id}:s`];
    const b = st.ports[`${id}:t`];
    return Math.abs(a.x - b.x) + Math.abs(a.y - b.y);
  };
  const order = [...st.ids].sort((a, b) => reach(b) - reach(a));
  for (const id of order) {
    const path = findPath(st, grid, id);
    if (!path) return null;
    grid.paths[id] = path;
    grid.mark(path, 1);
  }
  for (let pass = 0; pass < passes; pass++) {
    for (const id of order) {
      grid.mark(grid.paths[id], -1);
      const path = findPath(st, grid, id) || grid.paths[id];
      grid.paths[id] = path;
      grid.mark(path, 1);
    }
  }
  return grid;
}

function totalCost(grid) {
  const lines = Object.fromEntries(Object.entries(grid.paths).map(([id, path]) => [id, segments(pathPoints(grid, path))]));
  const ids = Object.keys(lines);
  let cost = 0;
  for (let a = 0; a < ids.length; a++) {
    const sa = lines[ids[a]];
    cost += Math.max(0, sa.length - 1) * COST.bend;
    for (const s of sa) cost += Math.abs(s.a.x - s.b.x) + Math.abs(s.a.y - s.b.y);
    for (let b = a + 1; b < ids.length; b++) for (const s of sa) for (const t of lines[ids[b]]) if (cross(s, t)) cost += COST.cross;
  }
  return cost;
}

// A free place for each label on its own line: away from boxes, other labels, boundary names and borders, and with
// LABEL_CLEAR of room to any other line, so it is plain which line it names.
function placeLabels(layout, model) {
  const t = model.profile.text;
  const bounds = Object.values(layout.boundaries).map((rect) => ({
    name: { x: rect.x, y: rect.y + rect.h - 80 * t, w: 360 * t, h: 80 * t },
    borders: [
      { a: { x: rect.x, y: rect.y }, b: { x: rect.x + rect.w, y: rect.y }, vertical: false },
      { a: { x: rect.x, y: rect.y + rect.h }, b: { x: rect.x + rect.w, y: rect.y + rect.h }, vertical: false },
      { a: { x: rect.x, y: rect.y }, b: { x: rect.x, y: rect.y + rect.h }, vertical: true },
      { a: { x: rect.x + rect.w, y: rect.y }, b: { x: rect.x + rect.w, y: rect.y + rect.h }, vertical: true },
    ],
  }));
  const segs = Object.fromEntries(Object.entries(layout.edges).map(([id, e]) => [id, segments(e.points)]));
  const placed = {};
  const ids = Object.keys(layout.edges).sort((a, b) => layout.edges[a].label.w - layout.edges[b].label.w);
  for (const id of ids) {
    const { w, h } = layout.edges[id].label;
    // Lines under a label count once each; boxes, other labels and boundary names or borders rule a place out.
    const hits = (r) => {
      if (Object.values(layout.nodes).some((n) => rectsOverlap(r, n))) return Infinity;
      if (Object.values(placed).some((l) => rectsOverlap(r, l))) return Infinity;
      if (bounds.some((b) => rectsOverlap(r, b.name) || b.borders.some((line) => segmentHitsRect(line, r)))) return Infinity;
      const room = { x: r.x - LABEL_CLEAR, y: r.y - LABEL_CLEAR, w: r.w + 2 * LABEL_CLEAR, h: r.h + 2 * LABEL_CLEAR };
      return Object.entries(segs).filter(([oid, ss]) => oid !== id && ss.some((s) => segmentHitsRect(s, room))).length;
    };
    let best = null;
    let fewest = Infinity;
    const bySize = [...segs[id]].sort((a, b) => Math.abs(b.a.x - b.b.x) + Math.abs(b.a.y - b.b.y) - (Math.abs(a.a.x - a.b.x) + Math.abs(a.a.y - a.b.y)));
    for (const s of bySize) {
      const half = s.vertical ? h / 2 : w / 2;
      const lo = (s.vertical ? Math.min(s.a.y, s.b.y) : Math.min(s.a.x, s.b.x)) + half + 10;
      const hi = (s.vertical ? Math.max(s.a.y, s.b.y) : Math.max(s.a.x, s.b.x)) - half - 10;
      const mid = (lo + hi) / 2;
      const at = (v) => (s.vertical ? { x: s.a.x - w / 2, y: v - h / 2, w, h } : { x: v - w / 2, y: s.a.y - h / 2, w, h });
      if (!best) best = at(mid);
      if (hi < lo) continue;
      const tries = [mid];
      for (let d = 10; d <= (hi - lo) / 2; d += 10) tries.push(mid - d, mid + d);
      for (const r of tries.map(at)) {
        const n = hits(r);
        if (n < fewest) {
          fewest = n;
          best = r;
        }
        if (n === 0) break;
      }
      if (fewest === 0) break;
    }
    placed[id] = best;
  }
  for (const id of ids) layout.edges[id] = { ...layout.edges[id], label: placed[id] };
}

function render(st, grid) {
  const edges = {};
  for (const id of st.ids) edges[id] = { points: pathPoints(grid, grid.paths[id]), label: st.layout.edges[id].label };
  const layout = { ...st.layout, edges };
  placeLabels(layout, st.model);
  return layout;
}

// Swaps neighbouring ends on one side and routes their two lines again, keeping each swap that lowers the total cost.
// The swapped ends keep the same places on the side, so the grid stays as it is.
function swapPorts(st, grid) {
  let cost = totalCost(grid);
  const groups = new Map();
  for (const [end, p] of Object.entries(grid.ports)) {
    const key = `${st.nodeOf(end)}|${p.side}`;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(end);
  }
  for (let pass = 0; pass < 2; pass++) {
    let improved = false;
    for (const ends of groups.values()) {
      const along = (e) => (grid.ports[e].side === 'top' || grid.ports[e].side === 'bottom' ? grid.ports[e].x : grid.ports[e].y);
      ends.sort((a, b) => along(a) - along(b));
      for (let k = 0; k + 1 < ends.length; k++) {
        const [a, b] = [ends[k], ends[k + 1]];
        const ids = [a.split(':')[0], b.split(':')[0]];
        const old = { pa: grid.ports[a], pb: grid.ports[b], paths: ids.map((id) => grid.paths[id]) };
        const swap = (pa, pb) => {
          grid.ports[a] = pa;
          grid.ports[b] = pb;
          grid.unreserve(ids);
          grid.reserve(Object.keys(grid.ports).filter((e) => ids.includes(e.split(':')[0])));
        };
        ids.forEach((id) => grid.mark(grid.paths[id], -1));
        swap({ ...old.pb, side: old.pa.side }, { ...old.pa, side: old.pb.side });
        const fresh = [];
        for (const id of ids) {
          const path = findPath(st, grid, id);
          if (!path) break;
          grid.paths[id] = path;
          grid.mark(path, 1);
          fresh.push(id);
        }
        if (fresh.length === ids.length && totalCost(grid) < cost) {
          cost = totalCost(grid);
          [ends[k], ends[k + 1]] = [b, a];
          improved = true;
          continue;
        }
        fresh.forEach((id) => grid.mark(grid.paths[id], -1));
        swap(old.pa, old.pb);
        ids.forEach((id, i) => {
          grid.paths[id] = old.paths[i];
          grid.mark(old.paths[i], 1);
        });
      }
    }
    if (!improved) break;
  }
}

// The sides of an end's box that face the box at the other end.
function facing(st, end) {
  const r = st.layout.nodes[st.nodeOf(end)];
  const o = st.layout.nodes[st.nodeOf(st.otherOf(end))];
  const out = [];
  if (o.y + o.h <= r.y) out.push('top');
  if (o.y >= r.y + r.h) out.push('bottom');
  if (o.x + o.w <= r.x) out.push('left');
  if (o.x >= r.x + r.w) out.push('right');
  return out;
}

export function reroute(layout, model, view) {
  const st = new State(layout, model, view);
  for (const end of Object.keys(st.sides)) {
    if (st.person[st.nodeOf(end)] && st.sides[end] === 'top') st.sides[end] = 'bottom';
  }
  assignPorts(st);
  let grid = routeAll(st);
  if (!grid) return null;
  let cost = totalCost(grid);
  // An end of a line that bends twice or more tries the sides of its box that face the other end; the change stays
  // when the total cost drops.
  for (let pass = 0; pass < 2; pass++) {
    let improved = false;
    for (const end of Object.keys(st.sides)) {
      const [id] = end.split(':');
      if (pathPoints(grid, grid.paths[id]).length < 4) continue;
      const was = st.sides[end];
      for (const side of facing(st, end)) {
        if (side === was) continue;
        st.sides[end] = side;
        const keep = st.ports;
        const trial = routeAll(st, 1);
        const trialCost = trial ? totalCost(trial) : Infinity;
        if (trialCost < cost) {
          grid = trial;
          cost = trialCost;
          improved = true;
          break;
        }
        st.sides[end] = was;
        st.ports = keep;
      }
      if (st.sides[end] === was) assignPorts(st);
    }
    if (!improved) break;
  }
  assignPorts(st);
  const final = routeAll(st, 3);
  if (final && totalCost(final) < cost) grid = final;
  swapPorts(st, grid);
  const out = render(st, grid);
  return { layout: out, metrics: measure(out, model, view) };
}
