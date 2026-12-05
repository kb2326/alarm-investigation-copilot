// Render docs/architecture-diagram.svg to docs/architecture-diagram.png at 2x, on white.
// Run with `npm run diagram` (needs the Playwright Chromium from `npx playwright install chromium`).
import { readFile, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const docs = new URL("../../../docs/", import.meta.url);
const svg = await readFile(new URL("architecture-diagram.svg", docs), "utf-8");

const browser = await chromium.launch();
try {
  const page = await browser.newPage({
    viewport: { width: 1110, height: 640 },
    deviceScaleFactor: 2,
  });
  await page.setContent(
    `<!doctype html><html><body style="margin:0;background:#fff">${svg}</body></html>`,
  );
  const png = await page.locator("svg").screenshot({ type: "png" });
  const out = new URL("architecture-diagram.png", docs);
  await writeFile(out, png);
  console.log(`wrote ${fileURLToPath(out)}`);
} finally {
  await browser.close();
}
