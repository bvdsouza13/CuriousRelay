import { defineConfig, devices } from "@playwright/test";
import { randomBytes } from "node:crypto";
process.env.RELAY_BROWSER_EMAIL ||= "browser@relay.example";
process.env.RELAY_BROWSER_PASSWORD ||= randomBytes(32).toString("base64url");
export default defineConfig({
  testDir: "./tests/browser",
  fullyParallel: false,
  workers: 1,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: [
    ["list"],
    ["html", { outputFolder: ".local/browser-report", open: "never" }],
  ],
  outputDir: ".local/browser-results",
  use: {
    baseURL: "http://127.0.0.1:3100",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    {
      name: "chromium-tablet",
      use: {
        ...devices["Desktop Chrome"],
        viewport: { width: 1024, height: 768 },
      },
    },
    {
      name: "webkit-tablet",
      use: {
        ...devices["iPad (gen 7)"],
        viewport: { width: 810, height: 1080 },
      },
    },
  ],
  webServer: [
    {
      command: ".venv/bin/python tests/browser/serve.py",
      url: "http://127.0.0.1:8100/health",
      timeout: 120_000,
      reuseExistingServer: false,
      gracefulShutdown: { signal: "SIGINT", timeout: 10_000 },
      env: {
        RELAY_BROWSER_EMAIL: process.env.RELAY_BROWSER_EMAIL,
        RELAY_BROWSER_PASSWORD: process.env.RELAY_BROWSER_PASSWORD,
        PYTHONPATH: "packages/domain:.",
      },
    },
    {
      command: "npm run dev --workspace @curious-relay/web -- --port 3100",
      url: "http://127.0.0.1:3100",
      timeout: 120_000,
      reuseExistingServer: false,
      gracefulShutdown: { signal: "SIGINT", timeout: 10_000 },
      env: {
        API_INTERNAL_URL: "http://127.0.0.1:8100",
        RELAY_NEXT_DIST_DIR: ".next/browser",
        NEXT_TELEMETRY_DISABLED: "1",
      },
    },
  ],
});
