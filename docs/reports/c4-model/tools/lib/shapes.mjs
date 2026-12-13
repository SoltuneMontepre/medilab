// The measurements of Structurizr's shapes and text, read from the SVG that Structurizr draws.
import { wrap, linesWidth } from './text.mjs';

export const FONT = 'Tahoma';
export const TEXT_PADDING = 28;
export const LINE_HEIGHT = 1.2;
export const RELATIONSHIP_LABEL_WIDTH = 200;
export const BOUNDARY_FONT_SIZE = 24;

const SIZES = {
  Person: [400, 400],
  WebBrowser: [450, 302],
  Window: [450, 302],
  MobileDevicePortrait: [300, 450],
};

// The part of each shape the name, metadata and description are centred in.
const TEXT_AREAS = {
  Person: [0, 160, 400, 240],
  WebBrowser: [2, 40, 446, 260],
  Window: [2, 40, 446, 260],
  MobileDevicePortrait: [10, 40, 280, 370],
  Cylinder: [0, 30, 450, 270],
  Folder: [0, 37.5, 450, 262.5],
};

export function sizeOf(shape) {
  return SIZES[shape] || [450, 300];
}

export function textAreaOf(shape) {
  const [w, h] = sizeOf(shape);
  return TEXT_AREAS[shape] || [0, 0, w, h];
}

// Darker shade Structurizr uses for strokes: each channel times 0.9.
export function darker(hex) {
  const n = hex.replace('#', '');
  const c = [0, 2, 4].map((i) => Math.floor(parseInt(n.slice(i, i + 2), 16) * 0.9));
  return `#${c.map((v) => v.toString(16).padStart(2, '0')).join('')}`;
}

export function elementText(element) {
  const size = element.style.fontSize;
  const [w] = sizeOf(element.style.shape);
  const width = w - 2 * TEXT_PADDING;
  return {
    nameSize: size * 1.4,
    metaSize: size * 0.7,
    descSize: size,
    name: wrap(element.name, size * 1.4, width, true),
    meta: wrap(element.metadata, size * 0.7, width),
    desc: wrap(element.description, size, width),
  };
}

export function relationshipText(relationship, style) {
  const size = style.fontSize;
  const desc = wrap(relationship.description, size, RELATIONSHIP_LABEL_WIDTH);
  const tech = relationship.technology ? [`[${relationship.technology}]`] : [];
  const techSize = size * 0.7;
  const width = Math.max(linesWidth(desc, size), linesWidth(tech, techSize)) + 8;
  const height = desc.length * size * LINE_HEIGHT + (tech.length ? 6 + techSize * LINE_HEIGHT : 0) + 4;
  return { size, techSize, desc, tech, width, height };
}
