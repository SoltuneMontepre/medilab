// The shapes and text of Structurizr, read from the SVG it draws, for any element width and height.
import { wrap, linesWidth } from './text.mjs';

export const FONT = 'Tahoma';
export const LINE_HEIGHT = 1.2;
export const RELATIONSHIP_LABEL_WIDTH = 200;
export const BOUNDARY_FONT_SIZE = 24;

// How big a drawing is: element width and shape details (scale), element text (font), the room between text and
// shape edge (pad), relationship labels and titles (text), and the room between elements (spacing).
// structurizr matches Structurizr's sizes; compact draws narrower elements, as tall as their text needs, closer together,
// and routes its lines again after ELK (route.mjs).
export const PROFILES = {
  structurizr: { key: 'structurizr', file: 'medilab-c4.drawio', suffix: '', scale: 1, font: 1, pad: 28, text: 1, spacing: 1 },
  compact: { key: 'compact', file: 'medilab-c4-compact.drawio', suffix: '-compact', scale: 0.6, font: 0.75, pad: 12, text: 0.75, spacing: 0.6, straighten: true },
};

// Structurizr's sizes: the width scales with the profile, the height is at least this much scaled.
const BASE_SIZES = {
  Person: [400, 400],
  WebBrowser: [450, 302],
  Window: [450, 302],
  MobileDevicePortrait: [300, 450],
};

function baseSize(shape) {
  return BASE_SIZES[shape] || [450, 300];
}

// The parts of a shape `w` wide and `h` high, k scaling its fixed details, and the area its text is centred in.
// A part fills with the background ('bg') or its darker shade ('dark'); `base` is the shape the cell itself draws.
export function geometry(shape, w, h, k) {
  if (shape === 'Person') {
    const top = 0.4 * w;
    return {
      base: 'none',
      parts: [
        { name: 'body', kind: 'rect', x: 0, y: top, w, h: h - top, r: 0.175 * w, fill: 'bg', stroke: 'dark' },
        { name: 'head', kind: 'ellipse', x: 0.2778 * w, y: 0, w: 0.4444 * w, h: 0.4444 * w, fill: 'bg', stroke: 'dark' },
        { name: 'arm1', kind: 'vline', x: 0.2 * w, y: top + 0.2667 * w, h: h - top - 0.2667 * w, stroke: 'dark', width: 1 },
        { name: 'arm2', kind: 'vline', x: 0.8 * w, y: top + 0.2667 * w, h: h - top - 0.2667 * w, stroke: 'dark', width: 1 },
      ],
      area: [0, top, w, h - top],
    };
  }
  if (shape === 'WebBrowser' || shape === 'Window') {
    const parts = [{ name: 'panel', kind: 'rect', x: 2 * k, y: 40 * k, w: w - 4 * k, h: h - 42 * k, r: 10 * k, fill: 'bg' }];
    [20, 50, 80].forEach((cx, i) => parts.push({ name: `button${i + 1}`, kind: 'ellipse', x: (cx - 10) * k, y: 10 * k, w: 20 * k, h: 20 * k, fill: 'bg' }));
    if (shape === 'WebBrowser') parts.push({ name: 'url', kind: 'rect', x: 100 * k, y: 10 * k, w: w - 110 * k, h: 20 * k, r: 10 * k, fill: 'bg' });
    return { base: 'device', r: 10 * k, parts, area: [2 * k, 40 * k, w - 4 * k, h - 42 * k] };
  }
  if (shape === 'MobileDevicePortrait') {
    return {
      base: 'device',
      r: 20 * k,
      parts: [
        { name: 'display', kind: 'rect', x: 10 * k, y: 40 * k, w: w - 20 * k, h: h - 80 * k, r: 5 * k, fill: 'bg' },
        { name: 'button', kind: 'ellipse', x: w / 2 - 10 * k, y: h - 30 * k, w: 20 * k, h: 20 * k, fill: 'bg' },
        { name: 'speaker', kind: 'hline', x: w / 2 - 25 * k, y: 20 * k, w: 50 * k, stroke: 'bg', width: 2 * k },
      ],
      area: [10 * k, 40 * k, w - 20 * k, h - 80 * k],
    };
  }
  if (shape === 'Folder') {
    return {
      base: 'none',
      parts: [
        { name: 'tab', kind: 'rect', x: 10 * k, y: 0, w: 150 * k, h: 75 * k, r: 10 * k, fill: 'bg', stroke: 'dark' },
        { name: 'body', kind: 'rect', x: 0, y: 37.5 * k, w, h: h - 37.5 * k, r: 5 * k, fill: 'bg', stroke: 'dark' },
      ],
      area: [0, 37.5 * k, w, h - 37.5 * k],
    };
  }
  if (shape === 'Cylinder') return { base: 'cylinder', size: 30 * k, parts: [], area: [0, 30 * k, w, h - 30 * k] };
  return { base: 'box', parts: [], area: [0, 0, w, h] };
}

// Darker shade Structurizr uses for strokes: each channel times 0.9.
export function darker(hex) {
  const n = hex.replace('#', '');
  const c = [0, 2, 4].map((i) => Math.floor(parseInt(n.slice(i, i + 2), 16) * 0.9));
  return `#${c.map((v) => v.toString(16).padStart(2, '0')).join('')}`;
}

// Name, metadata and description of an element, wrapped to the shape's width; the gaps are Structurizr's.
export function elementText(element, profile) {
  const size = element.style.fontSize * profile.font;
  const width = baseSize(element.style.shape)[0] * profile.scale - 2 * profile.pad;
  const t = {
    nameSize: size * 1.4,
    metaSize: size * 0.7,
    descSize: size,
    metaGap: 1.84 * profile.font,
    descGap: 11.92 * profile.font,
    name: wrap(element.name, size * 1.4, width, true),
    meta: wrap(element.metadata, size * 0.7, width),
    desc: wrap(element.description, size, width),
  };
  t.height =
    t.name.length * t.nameSize * LINE_HEIGHT +
    (t.meta.length ? t.metaGap + t.meta.length * t.metaSize * LINE_HEIGHT : 0) +
    (t.desc.length ? t.descGap + t.desc.length * t.descSize * LINE_HEIGHT : 0);
  return t;
}

// One size per shape for the whole model: the scaled width, and the height the longest text of that shape needs.
export function shapeSizes(model) {
  const p = model.profile;
  const sizes = {};
  for (const e of model.elements.values()) {
    const shape = e.style.shape;
    const [bw, bh] = baseSize(shape);
    const w = bw * p.scale;
    const g = geometry(shape, w, 1000, p.scale);
    const needed = elementText(e, p).height + 2 * p.pad + (1000 - g.area[3]);
    sizes[shape] = [w, Math.max(sizes[shape]?.[1] || 0, bh * p.scale, Math.ceil(needed))];
  }
  return sizes;
}

export function relationshipText(relationship, style, text = 1) {
  const size = style.fontSize * text;
  const desc = wrap(relationship.description, size, RELATIONSHIP_LABEL_WIDTH * text);
  const tech = relationship.technology ? [`[${relationship.technology}]`] : [];
  const techSize = size * 0.7;
  const width = Math.max(linesWidth(desc, size), linesWidth(tech, techSize)) + 8;
  const height = desc.length * size * LINE_HEIGHT + (tech.length ? 6 + techSize * LINE_HEIGHT : 0) + 4;
  return { size, techSize, desc, tech, width, height };
}
