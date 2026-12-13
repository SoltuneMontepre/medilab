// Writes draw.io pages that draw each element, boundary and relationship the way Structurizr draws it.
import { boundariesOf } from './model.mjs';
import { FONT, LINE_HEIGHT, BOUNDARY_FONT_SIZE, sizeOf, textAreaOf, darker, elementText, relationshipText } from './shapes.mjs';
import { textWidth } from './text.mjs';

const MARGIN = 40;
const TEXT_COLOR = '#444444';

function esc(s) {
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function style(map) {
  return Object.entries(map).map(([k, v]) => (v === '' ? k : `${k}=${v}`)).join(';') + ';';
}

function r2(v) {
  return Math.round(v * 100) / 100;
}

class Page {
  constructor(name, id) {
    this.name = name;
    this.id = id;
    this.cells = [];
  }

  vertex(id, value, st, parent, x, y, w, h) {
    this.cells.push(
      `<mxCell id="${id}" value="${esc(value)}" style="${style(st)}" vertex="1" parent="${parent}">` +
        `<mxGeometry x="${r2(x)}" y="${r2(y)}" width="${r2(w)}" height="${r2(h)}" as="geometry"/></mxCell>`,
    );
  }

  edge(id, value, st, source, target, points, label) {
    const pts = points.map((p) => `<mxPoint x="${r2(p.x)}" y="${r2(p.y)}"/>`).join('');
    const ends = [source ? `source="${source}"` : '', target ? `target="${target}"` : ''].join(' ');
    const loose = (p, as) => (p ? `<mxPoint x="${r2(p.x)}" y="${r2(p.y)}" as="${as}"/>` : '');
    this.cells.push(
      `<mxCell id="${id}" value="${esc(value)}" style="${style(st)}" edge="1" parent="1" ${ends}>` +
        `<mxGeometry x="${r2(label?.position ?? 0)}" relative="1" as="geometry">` +
        loose(label?.sourcePoint, 'sourcePoint') +
        loose(label?.targetPoint, 'targetPoint') +
        (pts ? `<Array as="points">${pts}</Array>` : '') +
        (label?.offset ? `<mxPoint x="${r2(label.offset.x)}" y="${r2(label.offset.y)}" as="offset"/>` : '') +
        `</mxGeometry></mxCell>`,
    );
  }

  xml() {
    return (
      `<diagram name="${esc(this.name)}" id="${this.id}"><mxGraphModel grid="1" gridSize="10" guides="1" tooltips="1" connect="1" ` +
      `arrows="1" fold="1" page="0" pageScale="1" background="#ffffff" math="0" shadow="0"><root>` +
      `<mxCell id="0"/><mxCell id="1" parent="0"/>${this.cells.join('')}</root></mxGraphModel></diagram>`
    );
  }
}

const lines = (list) => list.map(esc).join('<br>');

function elementLabel(t, s) {
  const parts = [`<div style="font-size:${r2(t.nameSize * s)}px;font-weight:bold;line-height:${LINE_HEIGHT}">${lines(t.name)}</div>`];
  if (t.meta.length) parts.push(`<div style="font-size:${r2(t.metaSize * s)}px;line-height:${LINE_HEIGHT};margin-top:${r2(1.84 * s)}px">${lines(t.meta)}</div>`);
  if (t.desc.length) parts.push(`<div style="font-size:${r2(t.descSize * s)}px;line-height:${LINE_HEIGHT};margin-top:${r2(11.92 * s)}px">${lines(t.desc)}</div>`);
  return parts.join('');
}

const TEXT_STYLE = (color) => ({
  text: '',
  html: 1,
  whiteSpace: 'nowrap',
  align: 'center',
  verticalAlign: 'middle',
  fontFamily: FONT,
  fontColor: color,
  fillColor: 'none',
  strokeColor: 'none',
  connectable: 0,
});

const PART = { connectable: 0, movable: 0, resizable: 0, rotatable: 0, deletable: 0, editable: 0 };

// Draws one element at (x, y) at scale s; the cell `id` is the one relationships attach to.
export function drawElement(page, id, element, x, y, label, s = 1) {
  const shape = element.style.shape;
  const bg = element.style.background;
  const dark = darker(bg);
  const color = element.style.color;
  const [w, h] = sizeOf(shape);
  const [tx, ty, tw, th] = textAreaOf(shape);
  const base = { html: 1, whiteSpace: 'nowrap', fontFamily: FONT, fontColor: color, strokeWidth: 2 * s };
  const fill = { fillColor: bg, strokeColor: dark, strokeWidth: 2 * s };
  const plain = { fillColor: bg, strokeColor: 'none' };
  const invisible = { ...base, rounded: 0, fillColor: 'none', strokeColor: 'none', pointerEvents: 1 };
  const part = (suffix, st, px, py, pw, ph, value = '') => page.vertex(`${id}-${suffix}`, value, { ...st, ...PART }, id, px * s, py * s, pw * s, ph * s);
  const text = () => page.vertex(`${id}-text`, label, { ...TEXT_STYLE(color), ...PART, editable: 1 }, id, tx * s, ty * s, tw * s, th * s);
  const rounded = (r) => ({ rounded: 1, absoluteArcSize: 1, arcSize: 2 * r * s });

  if (shape === 'Person') {
    page.vertex(id, '', invisible, '1', x, y, w * s, h * s);
    part('body', { ...rounded(70), ...fill }, 0, 160, 400, 240);
    part('head', { ellipse: '', ...fill }, 111.11, 0, 177.78, 177.78);
    part('arm1', { shape: 'line', direction: 'south', strokeColor: dark, strokeWidth: s }, 75, 266.67, 10, 133.33);
    part('arm2', { shape: 'line', direction: 'south', strokeColor: dark, strokeWidth: s }, 315, 266.67, 10, 133.33);
    text();
  } else if (shape === 'WebBrowser' || shape === 'Window') {
    page.vertex(id, '', { ...base, ...rounded(10), fillColor: dark, strokeColor: dark }, '1', x, y, w * s, h * s);
    part('panel', { ...rounded(10), ...plain }, 2, 40, 446, 260);
    [20, 50, 80].forEach((cx, i) => part(`button${i + 1}`, { ellipse: '', ...plain }, cx - 10, 10, 20, 20));
    if (shape === 'WebBrowser') part('url', { ...rounded(10), ...plain }, 100, 10, 340, 20);
    text();
  } else if (shape === 'MobileDevicePortrait') {
    page.vertex(id, '', { ...base, ...rounded(20), fillColor: dark, strokeColor: dark }, '1', x, y, w * s, h * s);
    part('display', { ...rounded(5), ...plain }, 10, 40, 280, 370);
    part('button', { ellipse: '', ...plain }, 140, 420, 20, 20);
    part('speaker', { shape: 'line', strokeColor: bg, strokeWidth: 2 * s }, 125, 15, 50, 10);
    text();
  } else if (shape === 'Folder') {
    page.vertex(id, '', invisible, '1', x, y, w * s, h * s);
    part('tab', { ...rounded(10), ...fill }, 10, 0, 150, 75);
    part('body', { ...rounded(5), ...fill }, 0, 37.5, 450, 262.5);
    text();
  } else if (shape === 'Cylinder') {
    page.vertex(id, label, { ...base, ...fill, shape: 'cylinder3', size: 30 * s, boundedLbl: 1, backgroundOutline: 1, verticalAlign: 'middle' }, '1', x, y, w * s, h * s);
  } else {
    page.vertex(id, label, { ...base, ...fill, rounded: 0, verticalAlign: 'middle' }, '1', x, y, w * s, h * s);
  }
}

function drawBoundary(page, element, rect) {
  const color = darker(element.style.background);
  const size = BOUNDARY_FONT_SIZE;
  const value =
    `<div style="font-size:${r2(size * 1.4)}px;font-weight:bold;line-height:${LINE_HEIGHT}">${esc(element.name)}</div>` +
    `<div style="font-size:${r2(size * 0.7)}px;line-height:${LINE_HEIGHT}">${esc(`[${element.type === 'container' ? 'Container' : 'Software System'}]`)}</div>`;
  page.vertex(`b${element.id}`, value, {
    rounded: 0,
    html: 1,
    whiteSpace: 'nowrap',
    fillColor: '#ffffff',
    strokeColor: color,
    strokeWidth: 2,
    fontFamily: FONT,
    fontColor: color,
    align: 'left',
    verticalAlign: 'bottom',
    spacingLeft: 15,
    spacingBottom: 8,
    connectable: 0,
  }, '1', rect.x, rect.y, rect.w, rect.h);
}

const EDGE_STYLE = (rs) => ({
  edgeStyle: 'none',
  rounded: 1,
  arcSize: 20,
  html: 1,
  dashed: 1,
  fixDash: 1,
  dashPattern: '8 8',
  strokeColor: rs.color,
  strokeWidth: rs.thickness,
  endArrow: 'block',
  endFill: 1,
  endSize: 8,
  fontFamily: FONT,
  fontColor: rs.color,
  fontSize: rs.fontSize,
  labelBackgroundColor: '#ffffff',
  jumpStyle: 'arc',
  jumpSize: 16,
});

function relationshipLabel(t) {
  let v = `<div style="font-size:${r2(t.size)}px;line-height:${LINE_HEIGHT}">${lines(t.desc)}</div>`;
  if (t.tech.length) v += `<div style="font-size:${r2(t.techSize)}px;line-height:${LINE_HEIGHT};margin-top:6px">${lines(t.tech)}</div>`;
  return v;
}

// Where along the polyline (-1 at the source, 1 at the target) the point nearest to `c` lies, and the offset from it.
function labelGeometry(points, c) {
  const segs = [];
  let total = 0;
  for (let i = 0; i < points.length - 1; i++) {
    const a = points[i];
    const b = points[i + 1];
    const len = Math.hypot(b.x - a.x, b.y - a.y);
    segs.push({ a, b, len, start: total });
    total += len;
  }
  let best = { d: Infinity };
  for (const s of segs) {
    if (!s.len) continue;
    const t = Math.max(0, Math.min(1, ((c.x - s.a.x) * (s.b.x - s.a.x) + (c.y - s.a.y) * (s.b.y - s.a.y)) / (s.len * s.len)));
    const p = { x: s.a.x + t * (s.b.x - s.a.x), y: s.a.y + t * (s.b.y - s.a.y) };
    const d = Math.hypot(c.x - p.x, c.y - p.y);
    if (d < best.d) best = { d, p, along: s.start + t * s.len };
  }
  return { position: (2 * best.along) / total - 1, offset: { x: c.x - best.p.x, y: c.y - best.p.y } };
}

function styleCombos(view, model) {
  const combos = new Map();
  for (const id of view.elementIds) {
    const e = model.elements.get(id);
    const key = `${e.style.shape}|${e.style.background}|${e.style.color}`;
    if (!combos.has(key)) combos.set(key, { element: e, tags: e.tags.filter((t) => t !== 'Element').join(', ') });
  }
  return [...combos.values()];
}

// Structurizr's key: one shape per element style on the page, named by its tags, and the relationship line.
function drawKey(page, view, model, right, top) {
  const s = 0.5;
  const items = styleCombos(view, model);
  const gap = 40;
  const widths = items.map((i) => sizeOf(i.element.style.shape)[0] * s);
  const lineWidth = 260;
  let x = right - (widths.reduce((a, b) => a + b, 0) + gap * items.length + lineWidth);
  items.forEach((item, i) => {
    const label = `<div style="font-size:14px;line-height:${LINE_HEIGHT}">${esc(item.tags)}</div>`;
    drawElement(page, `key${i}`, item.element, x, top, label, s);
    x += widths[i] + gap;
  });
  const y = top + 100;
  const rs = model.relationshipStyle;
  page.edge('key-relationship', `<div style="font-size:14px">Relationship</div>`, { ...EDGE_STYLE(rs), jumpStyle: 'none' }, null, null, [], {
    sourcePoint: { x, y },
    targetPoint: { x: x + lineWidth, y },
    position: 0,
  });
}

export function drawView(view, model, layout, index) {
  const page = new Page(view.key, `view-${index}`);
  const all = [...Object.values(layout.nodes), ...Object.values(layout.boundaries)];
  const pts = Object.values(layout.edges).flatMap((e) => e.points);
  const minX = Math.min(...all.map((r) => r.x), ...pts.map((p) => p.x));
  const minY = Math.min(...all.map((r) => r.y), ...pts.map((p) => p.y));
  const dx = MARGIN - minX;
  const dy = MARGIN - minY;
  const move = (r) => ({ ...r, x: r.x + dx, y: r.y + dy });
  const movePoint = (p) => ({ x: p.x + dx, y: p.y + dy });

  const drawBoundaries = (list) => {
    for (const b of list) {
      drawBoundary(page, model.elements.get(b.id), move(layout.boundaries[b.id]));
      drawBoundaries(b.children);
    }
  };
  drawBoundaries(boundariesOf(view, model.elements));

  const rs = model.relationshipStyle;
  for (const rid of view.relationshipIds) {
    const r = model.relationships.get(rid);
    const e = layout.edges[rid];
    const points = e.points.map(movePoint);
    const src = move(layout.nodes[r.sourceId]);
    const dst = move(layout.nodes[r.destinationId]);
    const first = points[0];
    const last = points[points.length - 1];
    const st = {
      ...EDGE_STYLE(rs),
      exitX: r2((first.x - src.x) / src.w),
      exitY: r2((first.y - src.y) / src.h),
      exitDx: 0,
      exitDy: 0,
      exitPerimeter: 0,
      entryX: r2((last.x - dst.x) / dst.w),
      entryY: r2((last.y - dst.y) / dst.h),
      entryDx: 0,
      entryDy: 0,
      entryPerimeter: 0,
    };
    const label = e.label ? labelGeometry(points, { x: e.label.x + dx + e.label.w / 2, y: e.label.y + dy + e.label.h / 2 }) : null;
    page.edge(`r${rid}`, relationshipLabel(relationshipText(r, rs)), st, `e${r.sourceId}`, `e${r.destinationId}`, points.slice(1, -1), label);
  }

  for (const id of view.elementIds) {
    const e = model.elements.get(id);
    const n = move(layout.nodes[id]);
    drawElement(page, `e${id}`, e, n.x, n.y, elementLabel(elementText(e), 1));
  }

  const right = Math.max(...all.map((r) => r.x + r.w), ...pts.map((p) => p.x)) + dx;
  const bottom = Math.max(...all.map((r) => r.y + r.h), ...pts.map((p) => p.y)) + dy;
  const top = bottom + 80;
  const titleWidth = Math.max(textWidth(view.title, 36), textWidth(view.description, 24)) + 20;
  page.vertex('title', `<div style="font-size:36px;line-height:${LINE_HEIGHT}">${esc(view.title)}</div><div style="font-size:24px;line-height:${LINE_HEIGHT}">${esc(view.description)}</div>`, {
    text: '', html: 1, whiteSpace: 'nowrap', align: 'left', verticalAlign: 'top', fontFamily: FONT, fontColor: TEXT_COLOR, fillColor: 'none', strokeColor: 'none',
  }, '1', MARGIN, top, titleWidth, 80);
  drawKey(page, view, model, right, top);
  return page.xml();
}

export function drawFile(pages) {
  return `<mxfile host="medilab-c4" type="device">${pages.join('')}</mxfile>\n`;
}
