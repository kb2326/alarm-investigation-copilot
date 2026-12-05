import path from "node:path";
import { defineConfig, devices } from "@playwright/test";

// scripted (default): the free test backend, like the e2e config. compose: the running Docker stack.
const TARGET = process.env.DEMO_TARGET ?? "scripted";
const BACKEND_PORT = 8765;
const BACKEND = `http://127.0.0.1:${BACKEND_PORT}`;
const GUI_PORT = process.env.GUI_PORT ?? "8081";
const VIEWPORT = { width: 1440, height: 900 };

export default defineConfig({
  testDir: ".",
  testMatch: "demo.spec.ts",
  outputDir: path.resolve(import.meta.dirname, "../../../var/demo/pw-output"),
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 20 * 60_000,
  reporter: "list",
  use: {
    baseURL: TARGET === "compose" ? `http://127.0.0.1:${GUI_PORT}` : "http://127.0.0.1:5173",
    viewport: VIEWPORT, // the spec creates its own context and records the video itself
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], viewport: VIEWPORT } }],
  webServer:
    TARGET === "compose"
      ? undefined
      : [
          {
            command: "uv run python -m tests.gui.server",
            cwd: "../../..",
            env: { GUI_TEST_PORT: String(BACKEND_PORT) },
            url: `${BACKEND}/api/health`,
            reuseExistingServer: true,
            timeout: 120_000,
          },
          {
            command: "npm run dev -- --host 127.0.0.1 --port 5173 --strictPort",
            cwd: "..",
            env: { GUI_BACKEND_URL: BACKEND },
            url: "http://127.0.0.1:5173",
            reuseExistingServer: true,
            timeout: 60_000,
          },
        ],
});
