// Turns a drawing into a picture with a Chromium browser, for the builds of the report's diagrams.
import { execFileSync } from "node:child_process";
import { existsSync, mkdtempSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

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

/** Write the SVG, with a script to run on it if any, as a PNG of the given size in CSS pixels. */
export function writePicture(svg, width, height, target, script = "") {
  const work = mkdtempSync(join(tmpdir(), "picture-"));
  try {
    const page = join(work, "page.html");
    writeFileSync(page, `<!doctype html><body style="margin:0;background:#fff">${svg}<script>${script}</script></body>`);
    const browser = findBrowser();
    execFileSync(browser, ["--headless=new", "--disable-gpu", "--hide-scrollbars", `--force-device-scale-factor=${SCALE}`,
      `--window-size=${width},${height}`, `--screenshot=${target}`, pathToFileURL(page).href], { stdio: "ignore" });
    if (!existsSync(target)) throw new Error(`${browser} wrote no picture; set BROWSER to another Chromium browser.`);
    console.log(`${target}\t${width * SCALE}\t${height * SCALE}`);
  } finally {
    rmSync(work, { recursive: true, force: true });
  }
}
