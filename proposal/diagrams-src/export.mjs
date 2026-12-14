// Renders .excalidraw scenes to PNG (2x, light, white background) through excalidraw.com in headless Chromium.
// Usage: node export.mjs <dir> [name ...]   (reads <dir>/<name>.excalidraw, writes <dir>/<name>.png)
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const { chromium } = require(path.resolve(import.meta.dirname, "../../web/node_modules/playwright"));

const dir = process.argv[2];
let names = process.argv.slice(3);
if (!names.length) names = fs.readdirSync(dir).filter((f) => f.endsWith(".excalidraw")).map((f) => f.replace(/\.excalidraw$/, ""));
const SHOT = process.env.SHOT;

const browser = await chromium.launch();
for (const name of names) {
  const sceneText = fs.readFileSync(path.join(dir, `${name}.excalidraw`), "utf8");
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 1000 } });
  const page = await ctx.newPage();
  await page.goto("https://excalidraw.com/", { waitUntil: "domcontentloaded" });
  await page.waitForSelector("canvas");
  await page.waitForTimeout(1500);
  await page.evaluate((text) => {
    const file = new File([text], "scene.excalidraw", { type: "application/vnd.excalidraw+json" });
    const dt = new DataTransfer();
    dt.items.add(file);
    const target = document.querySelector(".excalidraw-container") || document.querySelector(".excalidraw");
    for (const type of ["dragenter", "dragover", "drop"]) {
      target.dispatchEvent(new DragEvent(type, { dataTransfer: dt, bubbles: true, cancelable: true, clientX: 800, clientY: 500 }));
    }
  }, sceneText);
  await page.waitForTimeout(2000);
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(800);
  await page.keyboard.press("Escape");
  await page.keyboard.press("ControlOrMeta+Shift+e");
  await page.waitForTimeout(1200);
  if (SHOT) await page.screenshot({ path: SHOT });
  await page.click("text=2×");
  await page.waitForTimeout(800);
  await page.evaluate(() => {
    window.__png = null;
    navigator.clipboard.write = async (items) => {
      const blob = await items[0].getType("image/png");
      window.__png = await new Promise((r) => { const fr = new FileReader(); fr.onload = () => r(fr.result); fr.readAsDataURL(blob); });
    };
  });
  await page.click("text=Copy to clipboard");
  await page.waitForFunction(() => !!window.__png, undefined, { timeout: 20000 });
  const data = await page.evaluate(() => window.__png);
  fs.writeFileSync(path.join(dir, `${name}.png`), Buffer.from(data.split(",")[1], "base64"));
  console.log("wrote", name);
  await ctx.close();
}
await browser.close();
