// Writes the picture of each page of business-processes.drawio into final/, with draw.io.
// A picture is named after its page.
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, readdirSync, rmSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const SCALE = 2;
const BORDER = 16;

const program = [
  process.env.DRAWIO,
  join(process.env.LOCALAPPDATA ?? "", "Programs", "draw.io", "draw.io.exe"),
  "C:/Program Files/draw.io/draw.io.exe",
  "/Applications/draw.io.app/Contents/MacOS/draw.io",
  "/usr/bin/drawio",
].find((path) => path && existsSync(path));
if (!program) throw new Error("draw.io not found; set DRAWIO to its path.");

const source = join(here, "business-processes.drawio");
const unescape = (text) => text.replace(/&quot;/g, '"').replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&");
const pages = [...readFileSync(source, "utf8").matchAll(/<diagram [^>]*name="([^"]*)"/g)].map((match) => unescape(match[1]));

const final = join(here, "final");
mkdirSync(final, { recursive: true });
for (const old of readdirSync(final)) rmSync(join(final, old));
pages.forEach((name, index) => {
  const picture = join(final, `${name.replace(/[:?]/g, "")}.png`);
  execFileSync(
    program,
    ["--export", "--format", "png", "--scale", String(SCALE), "--border", String(BORDER), "--page-index", String(index + 1), "--output", picture, source],
    { stdio: "ignore" },
  );
  console.log(picture);
});
