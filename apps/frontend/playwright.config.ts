import { defineConfig, devices } from "@playwright/test";

const BACKEND_PORT = 8765;
const BACKEND = `http://127.0.0.1:${BACKEND_PORT}`;

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  forbidOnly: !!process.env.CI,
  retries: 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: { baseURL: "http://127.0.0.1:5173", trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      // The real backend app with fake tool sources and a scripted model: no API key, no credit.
      command: "uv run python -m tests.gui.server",
      cwd: "../..",
      env: { GUI_TEST_PORT: String(BACKEND_PORT) },
      url: `${BACKEND}/api/health`,
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
    },
    {
      command: "npm run dev -- --host 127.0.0.1 --port 5173 --strictPort",
      env: { GUI_BACKEND_URL: BACKEND },
      url: "http://127.0.0.1:5173",
      reuseExistingServer: !process.env.CI,
      timeout: 60_000,
    },
  ],
});
