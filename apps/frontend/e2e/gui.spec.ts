import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const SHOTS = "../../docs/evidence/screenshots";
const ROW = "Investigate BFP-101 Discharge Pressure Low";

async function start(page: Page) {
  await page.goto("/");
  await expect(page.getByRole("button", { name: ROW })).toBeVisible();
}

async function investigate(page: Page) {
  await page.getByRole("button", { name: ROW }).click();
  await expect(page.getByRole("heading", { name: "What we saw" })).toBeVisible({
    timeout: 30_000,
  });
}

test("investigate shows progress then a cited answer", async ({ page }) => {
  await start(page);
  // The scripted model answers instantly, so watch the DOM for the transient plan line.
  await page.evaluate(() => {
    const w = window as unknown as { sawPlan: boolean };
    w.sawPlan = false;
    new MutationObserver(() => {
      if (document.body.innerText.includes("Plan:")) w.sawPlan = true;
    }).observe(document.body, { childList: true, subtree: true, characterData: true });
  });
  await page.getByRole("button", { name: ROW }).click();
  await expect(page.getByRole("heading", { name: "What we saw" })).toBeVisible({
    timeout: 30_000,
  });
  expect(await page.evaluate(() => (window as unknown as { sawPlan: boolean }).sawPlan)).toBe(true);
  await expect(page.getByText("Conflict", { exact: true }).first()).toBeVisible();
  await expect(page.getByRole("button", { name: /^Trace \(/ }).first()).toBeVisible();
});

test("chip opens the drawer at its step with raw request and response", async ({ page }) => {
  await start(page);
  await investigate(page);
  await page
    .getByRole("button", { name: /^\[E\d+\]/ })
    .first()
    .click();
  const drawer = page.getByRole("dialog", { name: "Trace" });
  await expect(drawer).toBeVisible();
  await expect(drawer.locator("button[aria-expanded='true']").first()).toBeVisible();
  await expect(drawer.getByRole("heading", { name: "Request" }).first()).toBeVisible();
  await expect(drawer.getByRole("heading", { name: "Response" }).first()).toBeVisible();
  await expect(drawer.getByRole("heading", { name: "Raw upstream records" }).first()).toBeVisible();
});

test("procedure opens Sources at that document", async ({ page }) => {
  await start(page);
  await investigate(page);
  await page.getByRole("button", { name: /MM-BFP-010/ }).click();
  const drawer = page.getByRole("dialog", { name: "Trace" });
  await expect(drawer.getByRole("tab", { name: "Sources" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await expect(drawer.getByText(/MM-BFP-010/).first()).toBeVisible();
});

test("follow-up in the same conversation cites the earlier run", async ({ page }) => {
  await start(page);
  await investigate(page);
  await page.getByLabel("Ask a follow-up").fill("follow up: which procedure?");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByRole("article", { name: "Investigation answer" })).toHaveCount(2, {
    timeout: 30_000,
  });
  const second = page.getByRole("article", { name: "Investigation answer" }).nth(1);
  await second
    .getByRole("button", { name: /^\[E1\]/ })
    .first()
    .click();
  const drawer = page.getByRole("dialog", { name: "Trace" });
  await expect(drawer).toBeVisible();
  const run1 = drawer.getByRole("region", { name: "Run 1" });
  await expect(run1).toBeVisible();
  const hit = run1.locator('[data-highlight="true"]');
  await expect(hit).toHaveCount(1);
  await expect(hit).toBeVisible();
  await expect(hit.locator("[aria-expanded='true']").first()).toBeVisible();
  await expect(run1.locator(":focus")).toHaveCount(1);
});

test("tool error shows retries and a partial answer", async ({ page }) => {
  await start(page);
  await page.getByRole("button", { name: "New investigation" }).click();
  await page.getByLabel("Ask a follow-up").fill("show tool error");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText(/Partial answer/)).toBeVisible({ timeout: 30_000 });
  await expect(page.getByLabel(/failed step/)).toBeVisible();
  await page
    .getByRole("button", { name: /^Trace \(/ })
    .first()
    .click();
  await expect(page.getByRole("dialog", { name: "Trace" }).getByText(/⟳.?3/).first()).toBeVisible();
});

test("tools tab lists discovered tools", async ({ page }) => {
  await start(page);
  await page.locator("#trace-toggle").click();
  await page.getByRole("tab", { name: "Tools" }).click();
  await expect(page.getByText("list_alarms").first()).toBeVisible();
  await expect(page.getByText("search_assets").first()).toBeVisible();
});

test("narrow layout has no sideways scroll", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 780 });
  await page.goto("/");
  await expect(page.getByRole("tab", { name: "Alarms" })).toBeVisible();
  await expect(page.getByRole("tab", { name: "Investigation" })).toBeVisible();
  await page.getByRole("tab", { name: "Alarms" }).click();
  await page.getByRole("button", { name: ROW }).click();
  await expect(page.getByRole("heading", { name: "What we saw" })).toBeVisible({
    timeout: 30_000,
  });
  const width = () => page.evaluate(() => document.documentElement.scrollWidth);
  expect(await width()).toBeLessThanOrEqual(360);
  await page.locator("#trace-toggle").click();
  await expect(page.getByRole("dialog", { name: "Trace" })).toBeVisible();
  expect(await width()).toBeLessThanOrEqual(360);
});

test("no serious accessibility violations", async ({ page }) => {
  const serious = async () =>
    (await new AxeBuilder({ page }).analyze()).violations
      .filter((v) => v.impact === "serious" || v.impact === "critical")
      .map((v) => ({ id: v.id, impact: v.impact, nodes: v.nodes.map((n) => n.target) }));
  await start(page);
  expect(await serious()).toEqual([]);
  await investigate(page);
  expect(await serious()).toEqual([]);
  await page.locator("#trace-toggle").click();
  await expect(page.getByRole("dialog", { name: "Trace" })).toBeVisible();
  expect(await serious()).toEqual([]);
  await page.setViewportSize({ width: 360, height: 780 });
  await page.goto("/");
  await expect(page.getByRole("tab", { name: "Alarms" })).toBeVisible();
  expect(await serious()).toEqual([]);
});

/** Height of a chip's real hit area: the pill plus the ::before that extends it. */
async function chipHitHeight(page: Page): Promise<number> {
  return page
    .getByRole("button", { name: /^\[E\d+\]/ })
    .first()
    .evaluate((el) => {
      const pill = el.getBoundingClientRect().height;
      const before = parseFloat(getComputedStyle(el, "::before").height);
      return Math.max(pill, before);
    });
}

test("chip hit area is 32px on wide and 44px on narrow", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await start(page);
  await investigate(page);
  expect(await chipHitHeight(page)).toBeGreaterThanOrEqual(32);
  await page.setViewportSize({ width: 360, height: 780 });
  await expect.poll(() => chipHitHeight(page)).toBeGreaterThanOrEqual(44);
});

// Rewrites the committed PNGs, so it only runs on request: `npm run shots`.
test("screenshots", async ({ page }) => {
  test.skip(!process.env.SHOTS, "set SHOTS=1 (npm run shots) to refresh the screenshots");
  await page.setViewportSize({ width: 1440, height: 900 });
  await start(page);
  await page.screenshot({ path: `${SHOTS}/gui-start.png` });
  await investigate(page);
  await page.screenshot({ path: `${SHOTS}/gui-answer.png` });
  await page
    .getByRole("button", { name: /^\[E\d+\]/ })
    .first()
    .click();
  await expect(page.getByRole("dialog", { name: "Trace" })).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/gui-drawer.png` });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page.getByRole("tab", { name: "Alarms" }).click();
  await page.getByRole("button", { name: ROW }).click();
  await expect(page.getByRole("heading", { name: "What we saw" })).toBeVisible({
    timeout: 30_000,
  });
  await page.screenshot({ path: `${SHOTS}/gui-narrow-answer.png` });
});
