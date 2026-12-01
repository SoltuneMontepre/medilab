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
function parse(block) {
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
      frame.edges.push({
        id: `e${frame.edges.length}-${frame.id}`,
        sources: [source.kind === "start" ? `${source.id}-out` : source.id],
        targets: [target.kind === "stop" ? `${target.id}-in` : target.id],
        labels: text ? [{ id: `l${frame.edges.length}-${frame.id}`, text, lines, width: Math.max(...lines.map((part) => part.length)) * CHAR_WIDTH + 12, height: lines.length * LINE_HEIGHT + 4, layoutOptions: { "elk.edgeLabels.inline": "true" } }] : [],
      });
    }
  }
  return root;
}

/** The lines of a frame. Where a line would sidestep just before the state it leaves or reaches, it runs
 * straight on instead, into the side of the state if it comes from beside it, when nothing stands in the way. */
function route(container) {
  const states = (container.children ?? []).filter((child) => child.kind === "state");
  const lines = new Map((container.edges ?? []).map((edge) => {
    const section = edge.sections[0];
    return [edge, [section.startPoint, ...(section.bendPoints ?? []), section.endPoint].map(({ x, y }) => ({ x, y }))];
  }));
  const taken = new Set();
  const free = (edge, state, from, to) => {
    const left = Math.min(from.x, to.x) - CLEARANCE, right = Math.max(from.x, to.x) + CLEARANCE;
    const top = Math.min(from.y, to.y) - CLEARANCE, bottom = Math.max(from.y, to.y) + CLEARANCE;
    const hits = (x1, y1, x2, y2) => x1 < right && x2 > left && y1 < bottom && y2 > top;
    return !states.some((other) => other !== state && hits(other.x, other.y, other.x + other.width, other.y + other.height))
      && ![...lines].some(([other, points]) => other !== edge && (
        (other.labels ?? []).some((label) => hits(label.x, label.y, label.x + label.width, label.y + label.height))
        || points.some((point, index) => index && hits(Math.min(point.x, points[index - 1].x), Math.min(point.y, points[index - 1].y),
          Math.max(point.x, points[index - 1].x), Math.max(point.y, points[index - 1].y)))));
  };
  // The end of a line as it leaves or reaches a state: on the state, a short step away, then across to `turn`.
  const straighten = (edge, id, points) => {
    const state = states.find((candidate) => candidate.id === id);
    if (!state || points.length < 3) return;
    const [on, step, turn, beyond] = points;
    const outside = turn.x < state.x ? "left" : turn.x > state.x + state.width ? "right" : "";
    if (on.x !== step.x || step.y !== turn.y) return;
    // The stretch to drop must not be the one that carries the label of the line.
    const labelled = (from, to) => (edge.labels ?? []).some((label) => label.x < Math.max(from.x, to.x) && label.x + label.width > Math.min(from.x, to.x)
      && label.y < Math.max(from.y, to.y) && label.y + label.height > Math.min(from.y, to.y));
    if (labelled(on, step) || labelled(step, turn)) return;
    const rest = beyond && beyond.x === turn.x ? 3 : 2;
    if (!outside) {
      // The line already runs above or below the state: drop the sidestep and meet the state where it is.
      const direct = { x: turn.x, y: on.y };
      const inside = turn.x > state.x + CLEARANCE && turn.x < state.x + state.width - CLEARANCE;
      if (inside && free(edge, state, turn, direct)) points.splice(0, rest, direct);
      return;
    }
    if (taken.has(id + outside)) return;
    const middle = state.y + state.height / 2;
    const side = { x: outside === "left" ? state.x : state.x + state.width, y: middle };
    const corner = { x: turn.x, y: middle };
    if (!free(edge, state, turn, corner) || !free(edge, state, corner, side)) return;
    taken.add(id + outside);
    points.splice(0, rest, side, corner);
  };
  for (const [edge, points] of lines) {
    straighten(edge, edge.sources[0], points);
    points.reverse();
    straighten(edge, edge.targets[0], points);
    points.reverse();
  }
  return lines;
}

function draw(graph) {
  const parts = [];
  const escape = (text) => text.replace(/&/g, "&amp;").replace(/</g, "&lt;");
  const frameOf = (container, dx, dy) => {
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
    for (const [edge, line] of route(container)) {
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

const readme = readFileSync(join(here, "readme.md"), "utf8");
const figures = [...readme.matchAll(/^## (Figure .+)\n+```mermaid\n([\s\S]*?)```/gm)];
const elk = loadElk();
for (const old of readdirSync(join(here, "final"))) rmSync(join(here, "final", old));
for (const [, name, block] of figures) {
  const { svg, width, height } = draw(await elk.layout(parse(block)));
  writePicture(svg, width, height, join(here, "final", `${name}.png`));
}
