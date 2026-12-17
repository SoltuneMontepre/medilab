// Writes the picture of each swimlane diagram into final/ from its draw.io file in drawio/, with draw.io.
// Each picture is drawn as large as a Google Docs image allows, so it stays sharp when zoomed. A picture taller
// than a page gets white space at its sides, so the page fits it whole with its caption.
import { execFileSync } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const BORDER = 16;
const MAX_PIXELS = 23.5e6;
const MAX_SCALE = 5;
// Height over width of the space an image and its caption take on a page of the report.
const PAGE_RATIO = 640 / 487.3;

const program = [
  process.env.DRAWIO,
  join(process.env.LOCALAPPDATA ?? "", "Programs", "draw.io", "draw.io.exe"),
  "C:/Program Files/draw.io/draw.io.exe",
  "/Applications/draw.io.app/Contents/MacOS/draw.io",
  "/usr/bin/drawio",
].find((path) => path && existsSync(path));
if (!program) throw new Error("draw.io not found; set DRAWIO to its path.");

const drawings = join(here, "drawio");
const scratch = mkdtempSync(join(tmpdir(), "medilab-swimlane-"));
for (const old of readdirSync(join(here, "final"))) rmSync(join(here, "final", old));
for (const drawing of readdirSync(drawings).filter((name) => name.endsWith(".drawio"))) {
  let xml = readFileSync(join(drawings, drawing), "utf8");
  // The frame holds the lanes; its size is the size of the diagram.
  const frame = xml.match(/<mxCell id="f"[^>]*>\s*<mxGeometry([^>]*)>/);
  if (!frame) throw new Error(`${drawing} has no frame cell "f".`);
  const size = (name) => Number(frame[1].match(new RegExp(`${name}="([\\d.]+)"`))?.[1] ?? 0);
  const width = size("width") + 2 * BORDER;
  const height = size("height") + 2 * BORDER;
  const paddedWidth = Math.max(width, height / PAGE_RATIO);
  if (paddedWidth > width) {
    // An invisible box wider than the frame widens the picture by the same space on each side.
    const left = size("x") - (paddedWidth - width) / 2;
    const spacer =
      `<mxCell id="page-fit" value="" style="rounded=0;fillColor=none;strokeColor=none;" vertex="1" parent="1">` +
      `<mxGeometry x="${left}" y="${size("y")}" width="${paddedWidth - 2 * BORDER}" height="${height - 2 * BORDER}" as="geometry"/></mxCell>`;
    xml = xml.replace("</root>", `${spacer}</root>`);
  }
  const scale = Math.min(MAX_SCALE, Math.sqrt(MAX_PIXELS / (paddedWidth * height))) - 0.05;
  const source = join(scratch, drawing);
  writeFileSync(source, xml);
  const picture = join(here, "final", drawing.replace(/\.drawio$/, ".png"));
  execFileSync(program, ["--export", "--format", "png", "--scale", scale.toFixed(3), "--border", String(BORDER), "--output", picture, source], {
    stdio: "ignore",
  });
  console.log(picture);
}
rmSync(scratch, { recursive: true, force: true });
