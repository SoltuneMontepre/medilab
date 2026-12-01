// Writes the picture of each diagram of readme.md into final/, named after its "## Figure" heading.
// Mermaid stops an arrow short of the bar it points at, starts a bar level with its first arrow and
// writes labels across lifelines, so each drawing is corrected before a browser turns it into a picture.
import { execFileSync } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

// The folder to build: the one given, or the sequence diagrams.
const here = process.argv[2] ? resolve(process.argv[2]) : dirname(fileURLToPath(import.meta.url));
const ARROW_GAP = 4;
const BAR_MARGIN = 6;
const LABEL_GAP = 12;
// Run in the page: draws every label last, on a white box, which clears the lifelines and bars it crosses.
const CLEAR_LABELS = `const labels = new Set([...document.querySelectorAll(".messageText,.loopText,.sectionTitle")].map((part) => part.closest("text")));
for (const label of labels) {
  const box = label.getBBox();
  const back = document.createElementNS("http://www.w3.org/2000/svg", "rect");
  for (const [name, value] of [["x", box.x - 3], ["y", box.y], ["width", box.width + 6], ["height", box.height], ["fill", "#fff"]]) back.setAttribute(name, value);
  label.ownerSVGElement.append(back, label);
}`;
const SCALE = 2;

function findBrowser() {
  const candidates = [
    process.env.BROWSER,
    "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "/usr/bin/chromium",
    "/usr/bin/google-chrome",
  ];
  const cache = join(homedir(), ".cache", "puppeteer", "chrome");
  if (existsSync(cache)) {
    for (const version of readdirSync(cache)) {
      for (const folder of readdirSync(join(cache, version))) {
        candidates.push(join(cache, version, folder, "chrome.exe"), join(cache, version, folder, "chrome"));
      }
    }
  }
  const found = candidates.find((path) => path && existsSync(path));
  if (!found) throw new Error("No Chromium browser found; set BROWSER to its path.");
  return found;
}

function correct(svg) {
  // Lengthen each arrow so its head touches the lifeline or bar it points at.
  svg = svg.replace(/<line x1="([\d.]+)" y1="([\d.]+)" x2="([\d.]+)"([^>]*class="messageLine)/g, (_, x1, y1, x2, rest) => {
    const end = Number(x2) + (Number(x2) > Number(x1) ? ARROW_GAP : -ARROW_GAP);
    return `<line x1="${x1}" y1="${y1}" x2="${end}"${rest}`;
  });
  // Let each bar start above its first arrow and end below its last one.
  svg = svg.replace(/<rect x="([\d.]+)" y="([\d.]+)"([^>]*?) height="([\d.]+)"([^>]*class="activation)/g, (_, x, y, mid, height, rest) =>
    `<rect x="${x}" y="${Number(y) - BAR_MARGIN}"${mid} height="${Number(height) + 2 * BAR_MARGIN}"${rest}`);
  // Start the label of a message to itself beside the lifeline instead of across it.
  svg = svg.replace(/<text x="([\d.]+)"([^>]*?) text-anchor="middle"([^>]*class="messageText"[^>]*>[^<]*<\/text><path d="M ([\d.]+),)/g,
    (_, x, before, rest, loopStart) => `<text x="${Number(loopStart) + LABEL_GAP}"${before} text-anchor="start"${rest}`);
  // Square the rounded corners of the lines of a state diagram.
  svg = svg.replace(/(<path d=")([^"]*)("[^>]*flowchart-link)/g, (_, open, path, rest) => open + path.replace(/Q([-\d.]+),([-\d.]+) [-\d.]+,[-\d.]+/g, "L$1,$2") + rest);
  const [, , , width, height] = svg.match(/viewBox="([-\d.]+) ([-\d.]+) ([\d.]+) ([\d.]+)"/).map(Number);
  svg = svg.replace(/<svg /, `<svg width="${width}" height="${height}" `).replace(/(<svg [^>]*style=")/, "$1background:#fff;");
  return { svg, width: Math.ceil(width), height: Math.ceil(height) };
}

const names = [...readFileSync(join(here, "readme.md"), "utf8").matchAll(/^## (Figure .+)$/gm)].map((match) => match[1]);
const work = mkdtempSync(join(tmpdir(), "sequence-"));
const browser = findBrowser();
try {
  execFileSync("npx", ["-y", "@mermaid-js/mermaid-cli", "-i", "readme.md", "-o", join(work, "d.svg"), "-c", "mermaid.json", "-b", "white"],
    { cwd: here, stdio: "inherit", shell: true });
  for (const old of readdirSync(join(here, "final"))) rmSync(join(here, "final", old));
  names.forEach((name, index) => {
    const { svg, width, height } = correct(readFileSync(join(work, `d-${index + 1}.svg`), "utf8"));
    const page = join(work, `${index + 1}.html`);
    writeFileSync(page, `<!doctype html><body style="margin:0;background:#fff">${svg}<script>${CLEAR_LABELS}</script></body>`);
    execFileSync(browser, ["--headless=new", "--disable-gpu", "--hide-scrollbars", `--force-device-scale-factor=${SCALE}`,
      `--window-size=${width},${height}`, `--screenshot=${join(here, "final", `${name}.png`)}`, pathToFileURL(page).href], { stdio: "ignore" });
    console.log(`${name}.png\t${width * SCALE}\t${height * SCALE}`);
  });
} finally {
  rmSync(work, { recursive: true, force: true });
}
