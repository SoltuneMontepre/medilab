// Writes the picture of each class diagram into final/ from its draw.io file in drawio/, with draw.io.
// The draw.io files are finished by hand. With --drawio, the build first writes them anew from the Mermaid
// blocks of readme.md, replacing the ones there: it lays each block out with ELK, with lines at right angles.
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const CHAR_WIDTH = 6.7;
const HEADER = 30;
const ROW = 15;
const DIVIDER = 8;
const MARGIN = 20;
const LAYOUT = {
  "elk.algorithm": "layered",
  "elk.direction": "DOWN",
  "elk.edgeRouting": "ORTHOGONAL",
  "elk.padding": `[top=${MARGIN},left=${MARGIN},bottom=${MARGIN},right=${MARGIN}]`,
  "elk.spacing.nodeNode": "70",
  "elk.spacing.edgeNode": "30",
  "elk.spacing.edgeEdge": "24",
  "elk.spacing.edgeLabel": "6",
  "elk.layered.spacing.nodeNodeBetweenLayers": "44",
  "elk.layered.spacing.edgeNodeBetweenLayers": "30",
  "elk.layered.nodePlacement.strategy": "NETWORK_SIMPLEX",
  "elk.layered.considerModelOrder.strategy": "NODES_AND_EDGES",
};

function loadElk() {
  const folder = join(tmpdir(), "medilab-elkjs");
  if (!existsSync(join(folder, "node_modules", "elkjs"))) {
    execFileSync("npm", ["install", "--no-audit", "--no-fund", "--prefix", folder, "elkjs@0.9.3"], { stdio: "inherit", shell: true });
  }
  const Elk = createRequire(join(folder, "index.js"))("elkjs");
  return new Elk();
}

/** Read a Mermaid class diagram block: classes with fields and actions, and the relations between them. */
function parse(block) {
  const graph = { id: "root", children: [], edges: [], layoutOptions: LAYOUT };
  let current;
  for (const line of block.split("\n").map((text) => text.trim())) {
    const opened = line.match(/^class (\w+) \{$/);
    const relation = line.match(/^(\w+) "([^"]+)" (\*--|-->) "([^"]+)" (\w+) : (.+)$/);
    if (opened) {
      current = { id: opened[1], fields: [], actions: [] };
      graph.children.push(current);
    } else if (line === "}") {
      const rows = [current.id, ...current.fields, ...current.actions];
      current.width = Math.max(170, Math.ceil(Math.max(...rows.map((row) => row.length)) * CHAR_WIDTH + 24));
      current.height = HEADER + Math.max(1, current.fields.length) * ROW + 12 + DIVIDER + Math.max(1, current.actions.length) * ROW + 12;
      current = undefined;
    } else if (current && line) {
      (line.endsWith(")") ? current.actions : current.fields).push(line);
    } else if (relation) {
      const [, source, sourceCount, kind, targetCount, target, text] = relation;
      graph.edges.push({
        id: `r${graph.edges.length}`, sources: [source], targets: [target], kind, sourceCount, targetCount,
        labels: [{ id: `l${graph.edges.length}`, text, width: text.length * CHAR_WIDTH + 10, height: 18, layoutOptions: { "elk.edgeLabels.inline": "true" } }],
      });
    }
  }
  return graph;
}

/** Straighten each line that only sidesteps between two classes one above the other: a class with no other
 * line moves under the line, otherwise the line runs straight where both classes can take it. */
function straighten(graph) {
  const GAP = 30;
  const byId = new Map(graph.children.map((node) => [node.id, node]));
  const degree = (node) => graph.edges.filter((edge) => edge.sources[0] === node.id || edge.targets[0] === node.id).length;
  const clear = (node, x) => !graph.children.some((other) => other !== node && other.y < node.y + node.height && other.y + other.height > node.y
    && other.x < x + node.width + GAP && other.x + other.width > x - GAP);
  for (const edge of graph.edges) {
    const section = edge.sections[0];
    const points = [section.startPoint, ...(section.bendPoints ?? []), section.endPoint];
    // Two steps of a staircase become one corner where no class stands in the way.
    for (let index = 0; index + 3 < points.length; index++) {
      const [a, b, c, d] = points.slice(index, index + 4);
      if (a.y !== b.y || b.x !== c.x || c.y !== d.y || index + 4 >= points.length || d.x !== points[index + 4].x) continue;
      const corner = { x: d.x, y: a.y };
      const blocked = graph.children.some((node) => node.x - 10 < Math.max(a.x, corner.x) && node.x + node.width + 10 > Math.min(a.x, corner.x)
        && node.y - 10 < Math.max(corner.y, d.y) && node.y + node.height + 10 > Math.min(a.y, corner.y) && !(node.y >= d.y || node.y + node.height <= a.y - 1));
      if (blocked) continue;
      for (const label of edge.labels ?? []) if (Math.abs(label.x + label.width / 2 - b.x) < 2) label.x += d.x - b.x;
      points.splice(index + 1, 3, corner);
      section.bendPoints = points.slice(1, -1);
    }
    if (points.length !== 4 || points[0].x !== points[1].x || points[1].y !== points[2].y || points[2].x !== points[3].x) continue;
    const [from, to] = [points[0].x, points[3].x];
    const [source, target] = [byId.get(edge.sources[0]), byId.get(edge.targets[0])];
    const within = (node, x) => x > node.x + 15 && x < node.x + node.width - 15;
    let x;
    if (degree(target) === 1 && clear(target, target.x + from - to)) { target.x += from - to; x = from; }
    else if (degree(source) === 1 && clear(source, source.x + to - from)) { source.x += to - from; x = to; }
    else if (within(target, from)) x = from;
    else if (within(source, to)) x = to;
    else continue;
    for (const label of edge.labels ?? []) label.x += x - from;
    section.startPoint.x = section.endPoint.x = x;
    section.bendPoints = [];
  }
  return graph;
}

/** The layout as a draw.io file: every class and line as a cell that can be moved by hand. */
function drawio(graph, name) {
  const escape = (text) => String(text).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  const TEXT = "text;html=1;strokeColor=none;fillColor=none;align=left;verticalAlign=top;spacingLeft=6;spacingRight=6;spacingTop=2;overflow=hidden;rotatable=0;"
    + "points=[[0,0.5],[1,0.5]];portConstraint=eastwest;whiteSpace=wrap;fontSize=12;";
  const cells = [];
  for (const node of graph.children) {
    const fields = Math.max(1, node.fields.length) * ROW + 12, actions = Math.max(1, node.actions.length) * ROW + 12;
    cells.push(`<mxCell id="${node.id}" value="${node.id}" style="swimlane;fontStyle=1;align=center;verticalAlign=middle;childLayout=stackLayout;horizontal=1;startSize=${HEADER};`
      + `horizontalStack=0;resizeParent=1;resizeParentMax=0;resizeLast=0;collapsible=0;marginBottom=0;whiteSpace=wrap;html=1;fontSize=13;fillColor=#ffffff;strokeColor=#000000;" vertex="1" parent="1">`
      + `<mxGeometry x="${node.x}" y="${node.y}" width="${node.width}" height="${node.height}" as="geometry"/></mxCell>`,
    `<mxCell id="${node.id}-fields" value="${escape(node.fields.join("<br>"))}" style="${TEXT}" vertex="1" parent="${node.id}"><mxGeometry y="${HEADER}" width="${node.width}" height="${fields}" as="geometry"/></mxCell>`,
    `<mxCell id="${node.id}-line" value="" style="line;strokeWidth=1;fillColor=none;align=left;verticalAlign=middle;spacingTop=-1;spacingLeft=3;spacingRight=3;rotatable=0;labelPosition=right;points=[];portConstraint=eastwest;strokeColor=#000000;" vertex="1" parent="${node.id}">`
      + `<mxGeometry y="${HEADER + fields}" width="${node.width}" height="${DIVIDER}" as="geometry"/></mxCell>`,
    `<mxCell id="${node.id}-actions" value="${escape(node.actions.join("<br>"))}" style="${TEXT}" vertex="1" parent="${node.id}"><mxGeometry y="${HEADER + fields + DIVIDER}" width="${node.width}" height="${actions}" as="geometry"/></mxCell>`);
  }
  const byId = new Map(graph.children.map((node) => [node.id, node]));
  for (const edge of graph.edges) {
    const section = edge.sections[0];
    const points = [section.startPoint, ...(section.bendPoints ?? []), section.endPoint];
    const [source, target] = [byId.get(edge.sources[0]), byId.get(edge.targets[0])];
    const at = (node, point) => [(point.x - node.x) / node.width, (point.y - node.y) / node.height].map((value) => Math.round(value * 1000) / 1000);
    const [exitX, exitY] = at(source, points[0]);
    const [entryX, entryY] = at(target, points[points.length - 1]);
    const ends = edge.kind === "*--" ? "startArrow=diamondThin;startFill=1;startSize=14;endArrow=none;" : "startArrow=none;endArrow=open;endFill=0;endSize=10;";
    // The name of the relation sits where the layout put it, as a share of the way along the line.
    const lengths = points.slice(1).map((point, index) => Math.abs(point.x - points[index].x) + Math.abs(point.y - points[index].y));
    const total = lengths.reduce((sum, length) => sum + length, 0);
    const label = edge.labels[0];
    const centre = { x: label.x + label.width / 2, y: label.y + label.height / 2 };
    let along = 0, best = Infinity, walked = 0;
    points.slice(1).forEach((point, index) => {
      const from = points[index];
      const near = { x: Math.min(Math.max(centre.x, Math.min(from.x, point.x)), Math.max(from.x, point.x)), y: Math.min(Math.max(centre.y, Math.min(from.y, point.y)), Math.max(from.y, point.y)) };
      const distance = Math.abs(near.x - centre.x) + Math.abs(near.y - centre.y);
      if (distance < best) [best, along] = [distance, walked + Math.abs(near.x - from.x) + Math.abs(near.y - from.y)];
      walked += lengths[index];
    });
    const bends = points.slice(1, -1).map((point) => `<mxPoint x="${point.x}" y="${point.y}"/>`).join("");
    cells.push(`<mxCell id="${edge.id}" value="${escape(label.text)}" style="edgeStyle=orthogonalEdgeStyle;rounded=0;html=1;strokeColor=#000000;fontSize=12;labelBackgroundColor=#ffffff;${ends}`
      + `exitX=${exitX};exitY=${exitY};exitDx=0;exitDy=0;entryX=${entryX};entryY=${entryY};entryDx=0;entryDy=0;" edge="1" parent="1" source="${source.id}" target="${target.id}">`
      + `<mxGeometry x="${total ? Math.round((2 * along / total - 1) * 1000) / 1000 : 0}" relative="1" as="geometry">${bends ? `<Array as="points">${bends}</Array>` : ""}<mxPoint as="offset"/></mxGeometry></mxCell>`);
    // A count sits beside its end of the line, a little way along it.
    const count = (id, text, end, next, position) => {
      const upright = end.x === next.x;
      const step = upright ? { x: 20, y: Math.sign(next.y - end.y) * 13 } : { x: Math.sign(next.x - end.x) * 16, y: -11 };
      cells.push(`<mxCell id="${edge.id}-${id}" value="${escape(text)}" style="edgeLabel;resizable=0;html=1;align=center;verticalAlign=middle;fontSize=11;labelBackgroundColor=none;" connectable="0" vertex="1" parent="${edge.id}">`
        + `<mxGeometry x="${position}" relative="1" as="geometry"><mxPoint x="${step.x}" y="${step.y}" as="offset"/></mxGeometry></mxCell>`);
    };
    count("from", edge.sourceCount, points[0], points[1], -1);
    count("to", edge.targetCount, points[points.length - 1], points[points.length - 2], 1);
  }
  return `<mxfile host="app.diagrams.net"><diagram name="${escape(name)}" id="class"><mxGraphModel dx="0" dy="0" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="0" math="0" shadow="0">`
    + `<root><mxCell id="0"/><mxCell id="1" parent="0"/>${cells.join("")}</root></mxGraphModel></diagram></mxfile>\n`;
}

const drawings = join(here, "drawio");
if (process.argv.includes("--drawio")) {
  const readme = readFileSync(join(here, "readme.md"), "utf8").replace(/\r\n/g, "\n");
  const elk = loadElk();
  mkdirSync(drawings, { recursive: true });
  for (const [, name, block] of readme.matchAll(/^## (Figure .+)\n[^`]*?```mermaid\n([\s\S]*?)```/gm)) {
    const target = join(drawings, `${name}.drawio`);
    if (existsSync(target) && !process.argv.includes("--all")) continue;
    writeFileSync(target, drawio(straighten(await elk.layout(parse(block))), name));
  }
}

const program = [
  process.env.DRAWIO,
  join(process.env.LOCALAPPDATA ?? "", "Programs", "draw.io", "draw.io.exe"),
  "C:/Program Files/draw.io/draw.io.exe",
  "/Applications/draw.io.app/Contents/MacOS/draw.io",
  "/usr/bin/drawio",
].find((path) => path && existsSync(path));
if (!program) throw new Error("draw.io not found; set DRAWIO to its path.");
mkdirSync(join(here, "final"), { recursive: true });
for (const old of readdirSync(join(here, "final"))) rmSync(join(here, "final", old));
for (const drawing of readdirSync(drawings).filter((name) => name.endsWith(".drawio"))) {
  const picture = join(here, "final", drawing.replace(/\.drawio$/, ".png"));
  execFileSync(program, ["--export", "--format", "png", "--scale", "2", "--border", "10", "--output", picture, join(drawings, drawing)], { stdio: "ignore" });
  console.log(picture);
}
