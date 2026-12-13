// Measures and wraps text in Tahoma, the font Structurizr draws with, so lines break where Structurizr breaks them.
import fs from 'node:fs';
import opentype from 'opentype.js';

const FONT_DIRS = [
  process.env.C4_FONT_DIR,
  'C:/Windows/Fonts',
  '/System/Library/Fonts/Supplemental',
  '/usr/share/fonts/truetype/msttcorefonts',
].filter(Boolean);

function loadFont(names) {
  for (const dir of FONT_DIRS) {
    for (const name of names) {
      const path = `${dir}/${name}`;
      if (fs.existsSync(path)) {
        const buf = fs.readFileSync(path);
        return opentype.parse(buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength));
      }
    }
  }
  throw new Error(`Tahoma not found in ${FONT_DIRS.join(', ')}; set C4_FONT_DIR`);
}

const regular = loadFont(['tahoma.ttf', 'Tahoma.ttf']);
const bold = loadFont(['tahomabd.ttf', 'Tahoma Bold.ttf']);

export function textWidth(text, size, isBold = false) {
  return (isBold ? bold : regular).getAdvanceWidth(text, size, { kerning: false });
}

// Greedy word wrap, the way JointJS breakText fills each line before starting the next.
export function wrap(text, size, maxWidth, isBold = false) {
  if (!text) return [];
  const lines = [];
  let line = '';
  for (const word of text.split(/\s+/)) {
    const candidate = line ? `${line} ${word}` : word;
    if (line && textWidth(candidate, size, isBold) > maxWidth) {
      lines.push(line);
      line = word;
    } else {
      line = candidate;
    }
  }
  if (line) lines.push(line);
  return lines;
}

export function linesWidth(lines, size, isBold = false) {
  return Math.max(0, ...lines.map((l) => textWidth(l, size, isBold)));
}
