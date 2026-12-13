// Lays a view out with ELK's layered algorithm: orthogonal edges, labels on the edges; boundaries are drawn around their members afterwards.
import ELK from 'elkjs/lib/elk.bundled.js';
import { boundariesOf } from './model.mjs';
import { relationshipText } from './shapes.mjs';

const elk = new ELK();

export const SPACING = {
  'elk.spacing.nodeNode': 120,
  'elk.layered.spacing.nodeNodeBetweenLayers': 200,
  'elk.spacing.edgeNode': 50,
  'elk.layered.spacing.edgeNodeBetweenLayers': 50,
  'elk.spacing.edgeEdge': 30,
  'elk.layered.spacing.edgeEdgeBetweenLayers': 30,
  'elk.spacing.edgeLabel': 8,
  'elk.spacing.labelLabel': 8,
};

// Room inside a boundary around its members; the bottom holds the boundary's name.
export const BOUNDARY_PADDING = { top: 60, left: 60, bottom: 120, right: 60 };

function shuffled(list, rand) {
  const a = [...list];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(rand() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

export function mulberry32(seed) {
  let t = seed >>> 0;
  return () => {
    t += 0x6d2b79f5;
    let r = Math.imul(t ^ (t >>> 15), 1 | t);
    r ^= r + Math.imul(r ^ (r >>> 7), 61 | r);
    return ((r ^ (r >>> 14)) >>> 0) / 4294967296;
  };
}

// The order nodes and edges are given to ELK in: an explicit one, or the view's order shuffled by the seed.
export function orderOf(view, variant) {
  if (variant.nodeOrder) return { nodes: variant.nodeOrder, edges: variant.edgeOrder };
  const rand = mulberry32(variant.seed);
  const order = (ids) => (variant.shuffle ? shuffled(ids, rand) : ids);
  const edges = order(view.relationshipIds);
  return { nodes: order(view.elementIds), edges };
}

export function buildGraph(view, model, variant) {
  const sequence = orderOf(view, variant);
  const boundaries = boundariesOf(view, model.elements);
  const inBoundary = new Set();
  const visit = (b) => {
    b.members.forEach((id) => inBoundary.add(id));
    b.children.forEach(visit);
  };
  boundaries.forEach(visit);

  const leaf = (id) => {
    const element = model.elements.get(id);
    const [width, height] = model.sizes[element.style.shape];
    // People stand in the first layer and external systems in the last, as C4 diagrams draw them.
    const layoutOptions = {};
    if (element.type === 'person') layoutOptions['elk.layered.layering.layerConstraint'] = 'FIRST';
    else if (!inBoundary.has(id) && id !== view.scopeId && element.type === 'softwareSystem') layoutOptions['elk.layered.layering.layerConstraint'] = 'LAST';
    return { id: `n${id}`, width, height, layoutOptions };
  };
  const edges = sequence.edges.map((rid) => {
    const r = model.relationships.get(rid);
    const t = relationshipText(r, model.relationshipStyle, model.profile.text);
    return {
      id: `r${rid}`,
      sources: [`n${r.sourceId}`],
      targets: [`n${r.destinationId}`],
      labels: [
        {
          id: `l${rid}`,
          text: rid,
          width: t.width + 12,
          height: t.height + 8,
          layoutOptions: { 'elk.edgeLabels.inline': 'true', 'elk.edgeLabels.placement': 'CENTER' },
        },
      ],
    };
  });

  return {
    id: 'root',
    layoutOptions: {
      'elk.algorithm': 'layered',
      'elk.direction': variant.direction,
      'elk.edgeRouting': 'ORTHOGONAL',
      'elk.edgeLabels.inline': 'true',
      'elk.edgeLabels.placement': 'CENTER',
      'elk.layered.layering.strategy': variant.layering,
      'elk.layered.nodePlacement.strategy': variant.placement,
      'elk.layered.nodePlacement.favorStraightEdges': 'true',
      'elk.layered.crossingMinimization.greedySwitch.type': variant.greedy,
      'elk.layered.cycleBreaking.strategy': variant.cycles,
      'elk.layered.considerModelOrder.strategy': variant.modelOrder,
      'elk.layered.thoroughness': String(variant.thoroughness),
      'elk.layered.highDegreeNodes.treatment': variant.highDegree,
      'elk.layered.unnecessaryBendpoints': 'false',
      'elk.randomSeed': String(variant.seed),
      'elk.padding': '[top=0,left=0,bottom=0,right=0]',
      'json.shapeCoords': 'ROOT',
      'json.edgeCoords': 'ROOT',
      ...Object.fromEntries(Object.entries(SPACING).map(([k, v]) => [k, v * model.profile.spacing])),
    },
    children: sequence.nodes.map(leaf),
    edges,
  };
}

// Draws each boundary around its members and the boundaries nested in it, inner ones first.
// `extra` widens a side of a boundary: extra[boundaryId][side] in pixels.
export function placeBoundaries(view, model, nodes, extra = {}) {
  const boundaries = {};
  const members = {};
  const place = (b) => {
    const ids = [...b.members];
    const rects = b.members.map((id) => nodes[id]);
    for (const child of b.children) {
      ids.push(...place(child));
      rects.push(boundaries[child.id]);
    }
    const e = extra[b.id] || {};
    const p = Object.fromEntries(Object.entries(BOUNDARY_PADDING).map(([side, v]) => [side, v * model.profile.spacing + (e[side] || 0)]));
    const x = Math.min(...rects.map((r) => r.x)) - p.left;
    const y = Math.min(...rects.map((r) => r.y)) - p.top;
    const right = Math.max(...rects.map((r) => r.x + r.w)) + p.right;
    const bottom = Math.max(...rects.map((r) => r.y + r.h)) + p.bottom;
    boundaries[b.id] = { x, y, w: right - x, h: bottom - y };
    members[b.id] = ids;
    return ids;
  };
  boundariesOf(view, model.elements).forEach(place);
  return { boundaries, members };
}

// Reads ELK's result as absolute rectangles, edge polylines and label rectangles.
export async function layout(view, model, variant) {
  const result = await elk.layout(buildGraph(view, model, variant));
  const nodes = {};
  for (const c of result.children) nodes[c.id.slice(1)] = { x: c.x, y: c.y, w: c.width, h: c.height };
  const edges = {};
  for (const e of result.edges) {
    const s = e.sections[0];
    const points = [s.startPoint, ...(s.bendPoints || []), s.endPoint].map((p) => ({ x: p.x, y: p.y }));
    const l = e.labels?.[0];
    edges[e.id.slice(1)] = { points, label: l ? { x: l.x, y: l.y, w: l.width, h: l.height } : null };
  }
  return { nodes, edges, direction: variant.direction, ...placeBoundaries(view, model, nodes) };
}