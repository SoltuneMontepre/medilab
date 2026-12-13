// Draws every view of ../workspace.dsl as a page of ../medilab-c4.drawio, or with --profile compact of ../medilab-c4-compact.drawio.
// Tries many ELK layouts per view on every CPU thread, measures each and keeps the best. export.mjs turns the pages into PNG files.
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadWorkspace } from './lib/model.mjs';
import { search } from './lib/search.mjs';
import { drawView, drawFile } from './lib/drawio.mjs';
import { PROFILES, shapeSizes } from './lib/shapes.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..');

const args = process.argv.slice(2);
const option = (name, fallback) => {
  const i = args.indexOf(name);
  return i >= 0 ? args[i + 1] : fallback;
};
const TRIES = Number(option('--tries', 5000));
const STEPS = Number(option('--steps', 400));
const PROFILE = PROFILES[option('--profile', 'structurizr')];
const OUTPUT = path.join(ROOT, PROFILE.file);

function exportWorkspace() {
  const out = fs.mkdtempSync(path.join(os.tmpdir(), 'c4-export-'));
  const mount = (p) => p.replace(/\\/g, '/');
  execFileSync('docker', ['run', '--rm', '-v', `${mount(ROOT)}:/ws:ro`, '-v', `${mount(out)}:/out`, 'structurizr/structurizr', 'export', '-w', '/ws/workspace.dsl', '-f', 'json', '-o', '/out'], { stdio: 'ignore' });
  return path.join(out, 'workspace.json');
}

const workspacePath = option('--workspace') || exportWorkspace();
const model = loadWorkspace(workspacePath);
model.profile = PROFILE;
model.sizes = shapeSizes(model);
const pages = [];
for (const [i, view] of model.views.entries()) {
  const started = Date.now();
  const best = await search(workspacePath, view.key, PROFILE.key, TRIES, STEPS);
  const m = best.metrics;
  console.log(
    `${view.key}: ${m.crossings} crossings, ${m.throughBox} through boxes, ${m.overlaps} overlaps, ${m.labelHits} label hits, ` +
      `${m.personEnds} person ends, ${m.intrusions} intrusions, ${m.borderFaults} border faults, ${Math.round(m.width)}x${Math.round(m.height)}, length ${Math.round(m.length)}, ${m.bends} bends ` +
      `(sampled best ${best.sampled.crossings} crossings, ${best.sampled.hard} faults; ${TRIES} tries + ${STEPS} climbing steps on ${best.threads} threads in ${Math.round((Date.now() - started) / 1000)}s, ${best.failures} failed, ${best.timeouts} timed out; variant ${JSON.stringify(best.variant)})`,
  );
  m.details.forEach((d) => console.log(`  ${d}`));
  pages.push(drawView(view, model, best.layout, i));
}
fs.writeFileSync(OUTPUT, drawFile(pages));
console.log(`wrote ${OUTPUT}`);
