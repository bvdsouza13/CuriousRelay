import { defineConfig, devices } from "@playwright/test";
import { randomBytes } from "node:crypto";

// Narrated product walkthrough. Uses the same isolated, synthetic services as
// the browser suite (embedded PostgreSQL in a temporary folder, ports 3100/8100),
// so it never reads or writes a real family's data.
//
//   npm run demo:record   → headless run, records .local/demo/curious-relay-walkthrough.mp4
//   npm run demo:present  → visible browser, slower pace, pauses at each chapter
process.env.RELAY_BROWSER_EMAIL ||= "parent@relay.example";
process.env.RELAY_BROWSER_PASSWORD ||= randomBytes(32).toString("base64url");
const present = process.env.DEMO_PRESENT === "1";

export default defineConfig({
  testDir: "./demo",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 15 * 60_000,
  expect: { timeout: 20_000 },
  reporter: [["list"]],
  outputDir: ".local/demo-results",
  use: {
    baseURL: "http://127.0.0.1:3100",
    viewport: { width: 1280, height: 800 },
    video: present ? "off" : { mode: "on", size: { width: 1280, height: 800 } },
    trace: "retain-on-failure",
    launchOptions: { slowMo: present ? 200 : 120 },
  },
  projects: [
    {
      name: "demo",
      use: {
        ...devices["Desktop Chrome"],
        viewport: { width: 1280, height: 800 },
        deviceScaleFactor: 1,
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
        RELAY_NEXT_DIST_DIR: ".next/demo",
        NEXT_TELEMETRY_DISABLED: "1",
      },
    },
  ],
});
