import { defineConfig, devices } from "@playwright/test";
import { randomBytes } from "node:crypto";
process.env.RELAY_MAIL_FIXTURE_KEY ||= randomBytes(32).toString("hex");
export default defineConfig({
  testDir: "./tests/browser-accounts", fullyParallel: false, workers: 1, timeout: 90_000,
  expect: { timeout: 10_000 }, reporter: [["list"], ["html", { outputFolder: ".local/accounts-report", open: "never" }]],
  outputDir: ".local/accounts-results",
  use: { baseURL: "http://127.0.0.1:3101", trace: "retain-on-failure", screenshot: "only-on-failure" },
  projects: [{ name: "chromium-tablet", use: { ...devices["Desktop Chrome"], viewport: { width: 1024, height: 768 } } }, { name: "webkit-tablet", use: { ...devices["iPad (gen 7)"], viewport: { width: 810, height: 1080 } } }],
  webServer: [
    { command: ".venv/bin/python tests/browser-accounts/serve.py", url: "http://127.0.0.1:8101/health", timeout: 120_000, reuseExistingServer: false, gracefulShutdown: { signal: "SIGINT", timeout: 10_000 }, env: { RELAY_MAIL_FIXTURE_KEY: process.env.RELAY_MAIL_FIXTURE_KEY, PYTHONPATH: "packages/domain:." } },
    { command: "npm run dev --workspace @curious-relay/web -- --port 3101", url: "http://127.0.0.1:3101", timeout: 120_000, reuseExistingServer: false, gracefulShutdown: { signal: "SIGINT", timeout: 10_000 }, env: { API_INTERNAL_URL: "http://127.0.0.1:8101", RELAY_NEXT_DIST_DIR: ".next/accounts", NEXT_TELEMETRY_DISABLED: "1" } },
  ],
});
