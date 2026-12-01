import { defineConfig } from "@playwright/test";
import accounts from "./playwright.accounts.config";

export default defineConfig({
  ...accounts,
  testDir: "./tests/browser-local-signup",
  outputDir: ".local/local-signup-results",
  reporter: [["list"], ["html", { outputFolder: ".local/local-signup-report", open: "never" }]],
  webServer: (Array.isArray(accounts.webServer) ? accounts.webServer : [accounts.webServer!]).map(server => ({
    ...server,
    env: { ...server.env, RELAY_ACCOUNT_FIXTURE_MODE: "local_signup" },
  })),
});
