// Writes the picture of each state diagram of readme.md into final/, named after its "## Figure" heading.
// Mermaid draws these blocks with curved or overlapping lines, so the build lays each one out itself with
// ELK: lines at right angles, every label inside its frame, and one start and one end dot for each lifecycle.
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync, readdirSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { writePicture } from "../sequence-diagram/picture.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const CHAR_WIDTH = 7.6;
const LINE_HEIGHT = 18;
const LABEL_LINE = 24;
const STATE_HEIGHT = 40;
const DOT = 24;
const MARGIN = 12;
const CLEARANCE = 10;
const SIDE_RUN = 30;
const PORT_SIDES = { left: "WEST", right: "EAST", top: "NORTH", bottom: "SOUTH" };
const LAYOUT = {
  "elk.algorithm": "layered",
  "elk.direction": "DOWN",
  "elk.edgeRouting": "ORTHOGONAL",
  "elk.spacing.nodeNode": "44",
  "elk.spacing.edgeNode": "26",
  "elk.spacing.edgeEdge": "22",
  "elk.spacing.edgeLabel": "8",
  "elk.layered.spacing.nodeNodeBetweenLayers": "26",
  "elk.layered.spacing.edgeNodeBetweenLayers": "22",
  "elk.layered.spacing.edgeEdgeBetweenLayers": "20",
  "elk.layered.nodePlacement.strategy": "NETWORK_SIMPLEX",
  "elk.layered.cycleBreaking.strategy": "MODEL_ORDER",
};

function loadElk() {
  const folder = join(tmpdir(), "medilab-elkjs");
  if (!existsSync(join(folder, "node_modules", "elkjs"))) {
    execFileSync("npm", ["install", "--no-audit", "--no-fund", "--prefix", folder, "elkjs@0.9.3"], { stdio: "inherit", shell: true });
  }
  const Elk = createRequire(join(folder, "index.js"))("elkjs");
  return new Elk();
}

function wrap(text) {
  const lines = [""];
  for (const word of text.split(" ")) {
    const line = lines[lines.length - 1];
    if (line && (line + " " + word).length > LABEL_LINE) lines.push(word);
    else lines[lines.length - 1] = line ? line + " " + word : word;
  }
  return lines;
}

/** Read a Mermaid flowchart block of states: frames, states, start and end dots and labelled arrows. */
function parse(block, sides = new Map()) {
  const root = { id: "root", children: [], edges: [], layoutOptions: { ...LAYOUT, "elk.padding": `[top=${MARGIN},left=${MARGIN},bottom=${MARGIN},right=${MARGIN}]` } };
  const known = new Map();
  let frame = root;
  const node = (id, declaration) => {
    const kind = /:::start/.test(declaration) ? "start" : /:::stop/.test(declaration) ? "stop" : "state";
    if (known.has(id)) return known.get(id);
    const label = kind === "state" ? declaration.match(/\(([^()]+)\)/)[1] : "";
    // One port on each dot: arrows leave the start dot, and reach the end dot, as one line.
    const port = kind === "start" ? { id: `${id}-out`, x: DOT / 2, y: DOT } : { id: `${id}-in`, x: DOT / 2, y: 0 };
    const made = kind === "state"
      ? { id, kind, label, width: Math.max(120, label.length * CHAR_WIDTH + 36), height: STATE_HEIGHT }
      : { id, kind, width: DOT, height: DOT, ports: [{ ...port, width: 0, height: 0 }],
        layoutOptions: { "elk.portConstraints": "FIXED_POS", "elk.layered.layering.layerConstraint": kind === "start" ? "FIRST" : "LAST" } };
    known.set(id, made);
    frame.children.push(made);
    return made;
  };
  for (const line of block.split("\n").map((text) => text.trim())) {
    const opened = line.match(/^subgraph (\w+) \["(.+)"\]$/);
    const arrow = line.match(/^(\w+)(\S*(?: \S*\))?(?::::\w+)?) -->(?:\|([^|]+)\|)? (\w+)(.*)$/);
    if (opened) {
      frame = { id: opened[1], title: opened[2], children: [], edges: [], layoutOptions: { ...LAYOUT, "elk.padding": "[top=46,left=26,bottom=26,right=26]" } };
      root.children.push(frame);
    } else if (line === "end") {
      frame = root;
    } else if (arrow) {
      const [, from, fromDeclaration, text, to, toDeclaration] = arrow;
      const source = node(from, fromDeclaration);
      const target = node(to, toDeclaration);
      const lines = text ? wrap(text) : [];
      const id = `e${frame.edges.length}-${frame.id}`;
      // In the second layout, a line meets a state on the side the first layout brought it to.
      const sidePort = (state, side, name) => {
        state.layoutOptions = { "elk.portConstraints": "FIXED_SIDE" };
        (state.ports ??= []).push({ id: name, width: 0, height: 0, layoutOptions: { "elk.port.side": PORT_SIDES[side] } });
        return name;
      };
      const chosen = sides.get(id) ?? {};
      frame.edges.push({
        id,
        sources: [source.kind === "start" ? `${source.id}-out` : chosen.source ? sidePort(source, chosen.source, `${id}-from`) : source.id],
        targets: [target.kind === "stop" ? `${target.id}-in` : chosen.target ? sidePort(target, chosen.target, `${id}-to`) : target.id],
        labels: text ? [{ id: `l${frame.edges.length}-${frame.id}`, text, lines, width: Math.max(...lines.map((part) => part.length)) * CHAR_WIDTH + 12, height: lines.length * LINE_HEIGHT + 4, layoutOptions: { "elk.edgeLabels.inline": "true" } }] : [],
      });
    }
  }
  return root;
}

/** How many times one of the lines runs through the label of another line or crosses another line. */
function clashes(lines) {
  const stretches = lines.flatMap(([edge, points]) => points.slice(1).map((point, index) => ({
    edge, left: Math.min(point.x, points[index].x), right: Math.max(point.x, points[index].x),
    top: Math.min(point.y, points[index].y), bottom: Math.max(point.y, points[index].y),
  })));
  let count = 0;
  for (const [edge] of lines) {
    for (const label of edge.labels ?? []) {
      count += stretches.filter((stretch) => stretch.edge !== edge && stretch.left < label.x + label.width && stretch.right > label.x
        && stretch.top < label.y + label.height && stretch.bottom > label.y).length;
    }
  }
  for (const flat of stretches.filter((stretch) => stretch.top === stretch.bottom)) {
    count += stretches.filter((upright) => upright.edge !== flat.edge && upright.left === upright.right
      && upright.left > flat.left && upright.left < flat.right && flat.top > upright.top && flat.top < upright.bottom).length;
  }
  return count;
}

/** The clashes of a whole layout. */
function conflicts(container) {
  return clashes([...routed(container)]) + (container.children ?? []).filter((child) => child.children).reduce((sum, child) => sum + conflicts(child), 0);
}

/** The lines of a frame. Where a line would sidestep just before the state it leaves or reaches, it runs
 * straight on instead: into the side of the state if it comes from beside it, otherwise into the middle of
 * the state, which moves under the line. Each change is made only when nothing stands in the way. */
function route(container) {
  const states = (container.children ?? []).filter((child) => child.kind === "state");
  const lines = new Map((container.edges ?? []).map((edge) => {
    const section = edge.sections[0];
    return [edge, [section.startPoint, ...(section.bendPoints ?? []), section.endPoint].map(({ x, y }) => ({ x, y }))];
  }));
  const nodes = (container.children ?? []).filter((child) => !child.children);
  // The state or dot an end of an edge lies on, named itself or by one of its ports.
  const nodeOf = (edge, end) => nodes.find((node) => node.id === edge[`${end}s`][0] || node.ports?.some((port) => port.id === edge[`${end}s`][0]));
  const stateOf = (edge, end) => states.find((state) => state === nodeOf(edge, end));
  const taken = new Set();
  const moved = new Set();
  const overlaps = (box, x1, y1, x2, y2) => x1 < box.right && x2 > box.left && y1 < box.bottom && y2 > box.top;
  const around = (from, to, margin = CLEARANCE) => ({
    left: Math.min(from.x, to.x) - margin, right: Math.max(from.x, to.x) + margin,
    top: Math.min(from.y, to.y) - margin, bottom: Math.max(from.y, to.y) + margin,
  });
  // Whether the box touches no state or dot but the exempt ones, and no label or line of the other edges.
  const free = (box, exempt, ignored) => !nodes.some((other) => !exempt.includes(other) && overlaps(box, other.x, other.y, other.x + other.width, other.y + other.height))
    && ![...lines].some(([other, points]) => !ignored.includes(other) && (
      (other.labels ?? []).some((label) => overlaps(box, label.x, label.y, label.x + label.width, label.y + label.height))
      || points.some((point, index) => index && overlaps(box, Math.min(point.x, points[index - 1].x), Math.min(point.y, points[index - 1].y),
        Math.max(point.x, points[index - 1].x), Math.max(point.y, points[index - 1].y)))));
  const labelsOn = (edge, from, to) => (edge.labels ?? []).filter((label) => overlaps(around(from, to, 0), label.x, label.y, label.x + label.width, label.y + label.height));
  // Move the state sideways so the line of the edge meets its middle. The ends of the other lines on it move
  // with it, and so does any state or dot that a straight line ties it to.
  const slide = (edge, state, by) => {
    const group = new Set([state]);
    const shifted = new Set();
    const involved = new Set([edge]);
    const pending = [state];
    while (pending.length) {
      const node = pending.pop();
      for (const [other, points] of lines) {
        if (other === edge) continue;
        const last = points.length - 1;
        const ends = [];
        if (nodeOf(other, "source") === node) ends.push([points[0], points[1], nodeOf(other, "target")]);
        if (nodeOf(other, "target") === node) ends.push([points[last], points[last - 1], nodeOf(other, "source")]);
        for (const [end, next, far] of ends) {
          involved.add(other);
          shifted.add(end);
          if (end.x !== next.x) continue;
          for (const item of [next, ...labelsOn(other, end, next)]) shifted.add(item);
          if (points.length === 2) {
            if (!group.has(far)) pending.push(far);
            group.add(far);
            continue;
          }
          // Lines that run along the same stretch, as on the way to the end dot, move with it and stay joined.
          for (const [line, path] of lines) {
            if (line === edge || line === other) continue;
            for (let index = 1; index < path.length; index++) {
              const [from, to] = [path[index - 1], path[index]];
              const along = from.x === end.x && to.x === end.x && Math.min(from.y, to.y) < Math.max(end.y, next.y) && Math.max(from.y, to.y) > Math.min(end.y, next.y);
              if (!along) continue;
              if (index === 1 || index === path.length - 1) return false;
              shifted.add(from).add(to);
              involved.add(line);
            }
          }
        }
      }
    }
    for (const node of group) {
      const box = { left: node.x + by - CLEARANCE, right: node.x + by + node.width + CLEARANCE, top: node.y, bottom: node.y + node.height };
      if (box.left < 0 || box.right > container.width || !free(box, [...group], [...involved])) return false;
    }
    // Give the move up when it makes lines clash that did not before.
    const before = clashes([...lines]);
    for (const item of [...group, ...shifted]) item.x += by;
    if (clashes([...lines]) <= before) return true;
    for (const item of [...group, ...shifted]) item.x -= by;
    return false;
  };
  // The end of a line as it leaves or reaches a state: on the state, a short step away, then across to `turn`.
  const straighten = (edge, end, points) => {
    const state = stateOf(edge, end);
    const id = state?.id;
    if (!state || points.length < 3) return;
    const [on, step, turn, beyond] = points;
    // The stretch to drop must not be the one that carries the label of the line.
    if (on.x !== step.x || step.y !== turn.y || labelsOn(edge, on, step).length || labelsOn(edge, step, turn).length) return;
    const rest = beyond && beyond.x === turn.x ? 3 : 2;
    // A line counts as coming from beside the state only when it runs clear of it.
    const outside = turn.x < state.x - SIDE_RUN ? "left" : turn.x > state.x + state.width + SIDE_RUN ? "right" : "";
    if (!outside) {
      const direct = { x: turn.x, y: on.y };
      if (!free(around(turn, direct), [state], [edge])) return;
      const centred = !moved.has(id) && slide(edge, state, turn.x - on.x);
      if (centred) moved.add(id);
      if (centred || (turn.x > state.x + CLEARANCE && turn.x < state.x + state.width - CLEARANCE)) points.splice(0, rest, direct);
      return;
    }
    if (taken.has(id + outside)) return;
    const middle = state.y + state.height / 2;
    const side = { x: outside === "left" ? state.x : state.x + state.width, y: middle };
    const corner = { x: turn.x, y: middle };
    if (!free(around(turn, corner), [state], [edge]) || !free(around(corner, side), [state], [edge])) return;
    taken.add(id + outside);
    points.splice(0, rest, side, corner);
  };
  for (const [edge, points] of lines) {
    straighten(edge, "source", points);
    points.reverse();
    straighten(edge, "target", points);
    points.reverse();
  }
  // Two steps of a staircase become one corner where the way is clear.
  const within = (from, to, by) => {
    const pull = (value, other) => value + Math.sign(other - value) * Math.min(by, Math.abs(other - value) / 2);
    return around({ x: pull(from.x, to.x), y: pull(from.y, to.y) }, { x: pull(to.x, from.x), y: pull(to.y, from.y) });
  };
  const flatten = (edge, points) => {
    const own = [nodeOf(edge, "source"), nodeOf(edge, "target")];
    for (let index = 0; index + 4 < points.length; index++) {
      const [a, b, c, d, e] = points.slice(index, index + 5);
      const upright = a.x === b.x && b.y === c.y && c.x === d.x && d.y === e.y;
      const level = a.y === b.y && b.x === c.x && c.y === d.y && d.x === e.x;
      if ((!upright && !level) || labelsOn(edge, b, c).length || labelsOn(edge, c, d).length) continue;
      const corner = upright ? { x: a.x, y: e.y } : { x: e.x, y: a.y };
      const stretches = [within(a, corner, CLEARANCE + 1), within(corner, e, CLEARANCE + 1)];
      const through = own.some((node) => stretches.some((box) => overlaps({ left: box.left + CLEARANCE, right: box.right - CLEARANCE, top: box.top + CLEARANCE, bottom: box.bottom - CLEARANCE },
        node.x, node.y, node.x + node.width, node.y + node.height)));
      if (through || stretches.some((box) => !free(box, own, [edge]))) continue;
      const before = clashes([...lines]);
      points.splice(index + 1, 3, corner);
      if (clashes([...lines]) > before) points.splice(index + 1, 1, b, c, d);
    }
  };
  for (const [edge, points] of lines) flatten(edge, points);
  return lines;
}

/** The lines of a frame, routed once. */
function routed(container) {
  return (container.lines ??= route(container));
}

function draw(graph) {
  const parts = [];
  const escape = (text) => text.replace(/&/g, "&amp;").replace(/</g, "&lt;");
  const frameOf = (container, dx, dy) => {
    const lines = routed(container);
    for (const child of container.children ?? []) {
      const x = dx + child.x, y = dy + child.y;
      if (child.children) {
        parts.push(`<rect x="${x}" y="${y}" width="${child.width}" height="${child.height}" class="frame"/>`,
          `<text x="${x + child.width / 2}" y="${y + 24}" class="title">${escape(child.title)}</text>`);
        frameOf(child, x, y);
      } else if (child.kind === "state") {
        parts.push(`<rect x="${x}" y="${y}" width="${child.width}" height="${child.height}" rx="5" class="state"/>`,
          `<text x="${x + child.width / 2}" y="${y + child.height / 2 + 5}">${escape(child.label)}</text>`);
      } else {
        const cx = x + DOT / 2, cy = y + DOT / 2;
        parts.push(child.kind === "start" ? `<circle cx="${cx}" cy="${cy}" r="${DOT / 2 - 1}"/>`
          : `<circle cx="${cx}" cy="${cy}" r="${DOT / 2 - 1}" class="state"/><circle cx="${cx}" cy="${cy}" r="${DOT / 2 - 5}"/>`);
      }
    }
    for (const [edge, line] of lines) {
      const points = line.map((point) => ({ x: dx + point.x, y: dy + point.y }));
      parts.push(`<polyline points="${points.map((point) => `${point.x},${point.y}`).join(" ")}" class="line"/>`);
      for (const label of edge.labels ?? []) {
        const x = dx + label.x, y = dy + label.y;
        parts.push(`<rect x="${x}" y="${y}" width="${label.width}" height="${label.height}" fill="#fff"/>`,
          ...label.lines.map((text, index) => `<text x="${x + label.width / 2}" y="${y + 15 + index * LINE_HEIGHT}">${escape(text)}</text>`));
      }
    }
  };
  frameOf(graph, 0, 0);
  const width = Math.ceil(graph.width), height = Math.ceil(graph.height);
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" font-family="Arial, Helvetica, sans-serif" font-size="14" text-anchor="middle">
<defs><marker id="arrow" markerWidth="12" markerHeight="12" refX="10" refY="5" orient="auto" markerUnits="userSpaceOnUse"><path d="M0,0 L10,5 L0,10 z"/></marker></defs>
<style>.frame,.state{fill:#fff;stroke:#000;stroke-width:1.3}.line{fill:none;stroke:#000;stroke-width:1.3;marker-end:url(#arrow)}.title{font-weight:bold}</style>
${parts.join("\n")}
</svg>`;
  return { svg, width, height };
}

/** The side of its state on which each end of each line lies after a first layout, by edge. */
function sidesOf(container, sides = new Map()) {
  const states = (container.children ?? []).filter((child) => child.kind === "state");
  const sideOf = (id, point) => {
    const state = states.find((candidate) => candidate.id === id);
    if (!state) return undefined;
    return point.x === state.x ? "left" : point.x === state.x + state.width ? "right" : point.y === state.y ? "top" : "bottom";
  };
  for (const [edge, points] of routed(container)) {
    sides.set(edge.id, { source: sideOf(edge.sources[0], points[0]), target: sideOf(edge.targets[0], points[points.length - 1]) });
  }
  for (const child of container.children ?? []) if (child.children) sidesOf(child, sides);
  return sides;
}

const readme = readFileSync(join(here, "readme.md"), "utf8");
const figures = [...readme.matchAll(/^## (Figure .+)\n+```mermaid\n([\s\S]*?)```/gm)];
const elk = loadElk();
for (const old of readdirSync(join(here, "final"))) rmSync(join(here, "final", old));
for (const [, name, block] of figures) {
  // Lay out twice: the first layout shows on which side each line meets a state, and the second keeps those sides
  // while it centres the lines on them. Keep the second unless it makes more lines cross or run through labels.
  const first = await elk.layout(parse(block));
  const second = await elk.layout(parse(block, sidesOf(first)));
  const { svg, width, height } = draw(conflicts(second) <= conflicts(first) ? second : first);
  writePicture(svg, width, height, join(here, "final", `${name}.png`));
}
