// Exports each page of ../medilab-c4.drawio (or with --profile compact of ../medilab-c4-compact.drawio), as it is now,
// hand edits included, to the PNG files of the report.
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { PROFILES } from './lib/shapes.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const args = process.argv.slice(2);
const PROFILE = PROFILES[args.includes('--profile') ? args[args.indexOf('--profile') + 1] : 'structurizr'];
const SOURCE = path.join(ROOT, PROFILE.file);
const DRAWIO = process.env.DRAWIO || 'C:/Program Files/draw.io/draw.io.exe';
const PNG_NAMES = {
  'C1-SystemContext': 'medilab-c1-context.png',
  'C2-Container': 'medilab-c2-container.png',
  'C3-OdooServerComponents': 'medilab-c3-odoo-components.png',
};
// draw.io leaves the rest of an image blank past about 32 million pixels, so larger pages are exported smaller.
const MAX_PIXELS = 30e6;

const xml = fs.readFileSync(SOURCE, 'utf8');
const pages = [...xml.matchAll(/<diagram name="([^"]+)"[^>]*>([\s\S]*?)<\/diagram>/g)];
pages.forEach(([, name, body], i) => {
  let right = 0;
  let bottom = 0;
  for (const cell of body.matchAll(/<mxCell [^>]*parent="1"[^>]*>\s*<mxGeometry x="([-\d.]+)" y="([-\d.]+)" width="([\d.]+)" height="([\d.]+)"/g)) {
    right = Math.max(right, Number(cell[1]) + Number(cell[3]));
    bottom = Math.max(bottom, Number(cell[2]) + Number(cell[4]));
  }
  const scale = Math.min(1, Math.sqrt(MAX_PIXELS / (right * bottom))).toFixed(2);
  const png = path.join(ROOT, (PNG_NAMES[name] || `${name}.png`).replace(/\.png$/, `${PROFILE.suffix}.png`));
  execFileSync(DRAWIO, ['--export', '--format', 'png', '--page-index', String(i + 1), '--scale', scale, '--border', '20', '--output', png, SOURCE], { stdio: 'ignore' });
  console.log(`wrote ${png} at scale ${scale}`);
});
