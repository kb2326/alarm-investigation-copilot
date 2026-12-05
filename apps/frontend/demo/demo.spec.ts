import { execFileSync } from "node:child_process";
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { expect, test } from "@playwright/test";
import { caption, installCaptions } from "./captions";

const TARGET = process.env.DEMO_TARGET ?? "scripted";
const COMPOSE = TARGET === "compose";
const REPO_ROOT = path.resolve(import.meta.dirname, "../../..");
const OUT_DIR = path.join(REPO_ROOT, "var", "demo");
const VIEWPORT = { width: 1440, height: 900 };
const LONG_WAIT_S = 10;
// Slows every pause so a viewer can read the caption and the screen: a live cut runs 4 to 6 min.
const PACE = 1.6;
const RUN_TIMEOUT_MS = 5 * 60_000;

const ACCEPTANCE =
  "Investigate recurring high-severity alarms for Boiler Feed Pump 101 over the last 90 days, " +
  "identify likely contributing factors, retrieve the relevant operating procedure, and provide " +
  "recommended actions with source evidence.";
// The scripted launcher routes "tool error" to its degraded scenario; live it is a plain question.
const DEGRADED_QUESTION = COMPOSE
  ? "What are the recent high-severity alarms on Boiler Feed Pump 101, and what do they mean?"
  : "show tool error";

interface Mark {
  scene: number;
  start_s: number;
  end_s: number;
  kind: "wait" | "show";
}

function refuseUnlessConfirmed(): void {
  if (COMPOSE && process.env.DEMO_CONFIRM !== "1") {
    throw new Error("refusing a live take without DEMO_CONFIRM=1");
  }
}

test("demo refuses without DEMO_CONFIRM", () => {
  if (COMPOSE && process.env.DEMO_CONFIRM !== "1") {
    expect(refuseUnlessConfirmed).toThrow("refusing a live take without DEMO_CONFIRM=1");
    // Fail the run on purpose: a live target without confirmation must never look like success.
    refuseUnlessConfirmed();
  }
});

const DOCKER_TIMEOUT_MS = 90_000;
const compose = (...args: string[]) =>
  execFileSync("docker", ["compose", ...args], {
    cwd: REPO_ROOT,
    encoding: "utf-8",
    timeout: DOCKER_TIMEOUT_MS,
  });

async function waitUntilHealthy(service: string, timeoutMs = 180_000): Promise<void> {
  const id = compose("ps", "-q", service).trim();
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const status = execFileSync(
      "docker",
      ["inspect", "-f", "{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}", id],
      { encoding: "utf-8", timeout: DOCKER_TIMEOUT_MS },
    ).trim();
    if (status === "healthy") return;
    await new Promise((r) => setTimeout(r, 2000));
  }
  throw new Error(`${service} did not become healthy within ${timeoutMs / 1000} s`);
}

test("demo recording", async ({ browser }) => {
  refuseUnlessConfirmed();
  // A stale take must never be mistaken for this one.
  mkdirSync(OUT_DIR, { recursive: true });
  rmSync(path.join(OUT_DIR, "recording.webm"), { force: true });
  rmSync(path.join(OUT_DIR, "marks.json"), { force: true });
  // Recording starts with the context, so t0 is taken right before it is created.
  const t0 = Date.now();
  const context = await browser.newContext({
    baseURL: test.info().project.use.baseURL,
    viewport: VIEWPORT,
    recordVideo: { dir: path.join(OUT_DIR, "pw-output"), size: VIEWPORT },
  });
  const page = await context.newPage();
  const now = () => (Date.now() - t0) / 1000;
  const marks: Mark[] = [];
  let complete = false;
  let restartFailed = false;
  const pause = (ms: number) => page.waitForTimeout(ms * PACE);

  /** Run a block and record it as a mark. */
  async function mark(scene: number, kind: Mark["kind"], fn: () => Promise<void>): Promise<void> {
    const start_s = now();
    await fn();
    marks.push({ scene, start_s, end_s: now(), kind });
  }

  /** Wait for the live run, appending the speed-up note if it takes longer than 10 s. */
  async function waitForRun(scene: number, text: string, done: () => Promise<void>): Promise<void> {
    await mark(scene, "wait", async () => {
      const finished = done();
      const timer = setTimeout(() => {
        void caption(page, scene, `${text} (live Claude, sped up 4×)`);
      }, LONG_WAIT_S * 1000);
      try {
        await finished;
      } finally {
        clearTimeout(timer);
      }
    });
  }

  const drawer = page.getByRole("dialog", { name: "Trace" });
  const composer = page.getByLabel("Ask a follow-up");
  const answerHeading = page.getByRole("heading", { name: "What we saw" });
  const closeDrawer = async () => {
    if (await drawer.isVisible()) {
      await page.keyboard.press("Escape");
      if (await drawer.isVisible()) await page.locator("#trace-toggle").click();
      await expect(drawer).toBeHidden();
    }
  };

  try {
    await installCaptions(page);

    // Print the model before anything else; it is the first line of a live take's log.
    const baseURL = test.info().project.use.baseURL ?? "";
    const health = await page.request.get(`${baseURL}/api/health`);
    const llm = ((await health.json()) as { llm?: { provider: string; model: string } }).llm;
    console.log(`demo target ${TARGET}: model ${llm?.provider}/${llm?.model}`);

    // 1. Start screen.
    await mark(1, "show", async () => {
      await page.goto("/");
      await expect(page.getByRole("button", { name: /^Investigate / }).first()).toBeVisible();
      await caption(
        page,
        1,
        "Alarm list and service status. Alarm data is reached only through our MCP server",
      );
      await pause(8000);
    });

    // 2. Tool discovery.
    await mark(2, "show", async () => {
      await caption(page, 2, "MCP tool discovery: the tools were found at run time, with schemas");
      await page.locator("#trace-toggle").click();
      await page.getByRole("tab", { name: "Tools" }).click();
      await expect(page.getByText("list_alarms").first()).toBeVisible();
      await pause(6000);
      await drawer.getByText("list_alarms").first().scrollIntoViewIfNeeded();
      await pause(6000);
      await closeDrawer();
    });

    // 3. The acceptance question, typed in chat.
    await mark(3, "show", async () => {
      await caption(page, 3, "The required scenario: Boiler Feed Pump 101, last 90 days");
      await pause(1500);
      await composer.click();
      await composer.pressSequentially(ACCEPTANCE, { delay: 20 });
      await pause(1500);
      await page.getByRole("button", { name: "Send" }).click();
      await caption(page, 3, "The copilot plans, calls MCP tools, then searches the procedures");
    });
    await waitForRun(3, "Working on the investigation", () =>
      expect(answerHeading).toBeVisible({ timeout: RUN_TIMEOUT_MS }),
    );

    // 4. The answer card.
    await mark(4, "show", async () => {
      await caption(page, 4, "Grounded answer: causes, actions, conflicts and procedures");
      await answerHeading.scrollIntoViewIfNeeded();
      await pause(7000);
      await page.mouse.wheel(0, 500);
      await pause(7000);
      await page.mouse.wheel(0, 500);
      await pause(6000);
    });

    // 5. RAG citation, then the MCP execution trace with raw records.
    await mark(5, "show", async () => {
      const procedure = page
        .getByRole("button", { name: /^\[D\d+\]/ })
        .or(page.getByRole("button", { name: /MM-BFP-010/ }))
        .first();
      await procedure.scrollIntoViewIfNeeded();
      await caption(page, 5, "RAG citation: a procedure chip opens the source passage");
      await pause(2500);
      await procedure.click();
      await expect(drawer.getByRole("tab", { name: "Sources" })).toHaveAttribute(
        "aria-selected",
        "true",
      );
      await pause(9000);
      await closeDrawer();
      const evidence = page.getByRole("button", { name: /^\[E\d+\]/ }).first();
      await evidence.scrollIntoViewIfNeeded();
      await caption(
        page,
        5,
        "MCP execution trace: request, response and the raw Alarm API records",
      );
      await pause(2500);
      await evidence.click();
      await expect(
        drawer.getByRole("heading", { name: "Raw upstream records" }).first(),
      ).toBeVisible();
      await pause(8000);
      await drawer
        .getByRole("heading", { name: "Raw upstream records" })
        .first()
        .scrollIntoViewIfNeeded();
      await pause(9000);
      await closeDrawer();
    });

    // 6. The operator path: one click, no typing.
    if (process.env.DEMO_SKIP_INVESTIGATE !== "1") {
      await mark(6, "show", async () => {
        await page.getByRole("button", { name: "New investigation" }).click();
        const rows = page.getByRole("button", { name: /^Investigate / });
        await caption(page, 6, "Operators don't type during an alarm: one click on Investigate");
        await pause(4000);
        await rows.nth((await rows.count()) > 1 ? 1 : 0).click();
      });
      await waitForRun(6, "One click, same planner", () =>
        expect(answerHeading).toBeVisible({ timeout: RUN_TIMEOUT_MS }),
      );
      await mark(6, "show", async () => {
        await caption(page, 6, "Same cited answer from one click");
        await pause(8000);
      });
    }

    // 7. Degraded: the MCP server goes away, the answer says what is missing.
    try {
      await mark(7, "show", async () => {
        await page.getByRole("button", { name: "New investigation" }).click();
        if (COMPOSE) {
          await caption(page, 7, "Failure handling: stopping the MCP server");
          await pause(2500);
        }
      });
      if (COMPOSE) {
        // A separate, sequential mark: marks must never overlap or footage plays twice.
        await mark(7, "wait", async () => {
          compose("stop", "mcp-server");
        });
      }
      await mark(7, "show", async () => {
        if (COMPOSE) await page.reload();
        await caption(page, 7, "Failure handling: MCP is down, so the answer is partial");
        await pause(3000);
        await composer.click();
        await composer.pressSequentially(DEGRADED_QUESTION, { delay: 40 });
        await page.getByRole("button", { name: "Send" }).click();
      });
      await waitForRun(7, "Retrying the failed tool", () =>
        expect(page.getByText(/Partial answer/)).toBeVisible({ timeout: RUN_TIMEOUT_MS }),
      );
      await mark(7, "show", async () => {
        await caption(page, 7, "The answer is partial and names the gap instead of guessing");
        await pause(8000);
        await page
          .getByRole("button", { name: /^Trace \(/ })
          .first()
          .click();
        await pause(8000);
        await closeDrawer();
      });
    } finally {
      if (COMPOSE) {
        // Always bring the MCP server back, but never let a restart problem hide the real error.
        try {
          await mark(7, "wait", async () => {
            compose("start", "mcp-server");
            await waitUntilHealthy("mcp-server");
          });
        } catch (restartError) {
          console.error(`could not restart mcp-server: ${String(restartError)}`);
          restartFailed = true;
        }
      }
    }
    if (restartFailed) throw new Error("mcp-server did not come back healthy; take is invalid");

    // 8. End card.
    await mark(8, "show", async () => {
      await page.goto(
        `${pathToFileURL(path.join(import.meta.dirname, "title.html")).href}?card=end`,
      );
      await caption(page, 8, "Every answer is cited and traced. Thank you");
      await pause(7000);
    });
    complete = true;
  } finally {
    mkdirSync(OUT_DIR, { recursive: true });
    writeFileSync(
      path.join(OUT_DIR, "marks.json"),
      JSON.stringify({ complete, target: TARGET, marks }, null, 2),
    );
    const video = page.video();
    await context.close();
    if (video) await video.saveAs(path.join(OUT_DIR, "recording.webm"));
  }
  expect(complete).toBe(true);
});
