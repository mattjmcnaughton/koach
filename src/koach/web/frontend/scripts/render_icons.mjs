// Renders the Home Screen PNGs from public/icons/icon.svg: node scripts/render_icons.mjs
// Uses Playwright's Chromium; set PW_CHROMIUM_PATH to use another Chromium binary.
import { readFileSync } from "node:fs";
import { chromium } from "@playwright/test";

const dir = new URL("../public/icons/", import.meta.url);
const svg = readFileSync(new URL("icon.svg", dir), "utf8");
const outputs = [
  ["apple-touch-icon.png", 180],
  ["icon-192.png", 192],
  ["icon-512.png", 512],
  ["icon-maskable-512.png", 512],
];

const browser = await chromium.launch({ executablePath: process.env.PW_CHROMIUM_PATH });
for (const [name, size] of outputs) {
  const page = await browser.newPage({ viewport: { width: size, height: size } });
  await page.setContent(
    `<style>html,body{margin:0}svg{display:block;width:100vw;height:100vh}</style>${svg}`,
  );
  await page.screenshot({ path: new URL(name, dir).pathname, omitBackground: false });
  await page.close();
}
await browser.close();
