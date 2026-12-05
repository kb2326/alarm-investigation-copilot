/// <reference types="vitest/config" />
import path from "node:path";
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

// GUI_BACKEND_URL is read from the process environment or the repo-root .env.
const repoRoot = path.resolve(__dirname, "../..");

export default defineConfig(({ mode }) => {
  const env = { ...loadEnv(mode, repoRoot, "GUI_"), ...process.env };
  return {
    plugins: [react()],
    server: {
      proxy: {
        "/api": env.GUI_BACKEND_URL ?? "http://localhost:8080",
      },
    },
    test: {
      environment: "jsdom",
      globals: true,
      setupFiles: ["./src/test-setup.ts"],
      include: ["src/**/*.test.{ts,tsx}", "demo/**/*.test.ts"],
    },
  };
});
