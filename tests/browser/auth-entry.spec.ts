import { expect, test } from "@playwright/test";

test("new parent creation validates password confirmation and preserves input on service failure", async ({
  page,
}) => {
  await page.route("**/api/auth/options", (route) =>
    route.fulfill({
      json: {
        registration_mode: "local_first_run",
        actions: ["login", "setup"],
      },
    }),
  );
  await page.route("**/api/auth/setup", (route) =>
    route.fulfill({
      status: 503,
      json: { detail: "Please try again shortly." },
    }),
  );
  await page.goto("/");
  await page
    .getByRole("button", { name: "Create parent account", exact: true })
    .click();
  await page.getByLabel("Your name", { exact: true }).fill("Test Parent");
  await page.getByLabel("Family space name").fill("Rainbow Family");
  await page
    .getByLabel("Email address", { exact: true })
    .fill("new-parent@example.com");
  await page
    .getByLabel("Password", { exact: true })
    .fill("synthetic-long-passphrase");
  await page.getByLabel("Confirm password").fill("different-long-passphrase");
  await page.getByRole("button", { name: "Create my family space" }).click();
  await expect(page.locator(".notice[role=alert]")).toContainText(
    "Passwords do not match",
  );
  await page.getByLabel("Confirm password").fill("synthetic-long-passphrase");
  await page.getByRole("button", { name: "Create my family space" }).click();
  await expect(page.locator(".notice[role=alert]")).toContainText(
    "Please try again",
  );
  await expect(page.getByLabel("Family space name")).toHaveValue(
    "Rainbow Family",
  );
});

test("recovery retains its form when unavailable and verification tokens leave the address bar", async ({
  page,
}) => {
  await page.route("**/api/auth/options", (route) =>
    route.fulfill({
      json: {
        registration_mode: "hosted",
        actions: ["login", "register", "password_reset", "verify"],
      },
    }),
  );
  await page.goto("/?action=reset#token=synthetic-one-use-token");
  await expect(
    page.getByRole("heading", { name: "Choose a new password" }),
  ).toBeVisible();
  await expect(page).not.toHaveURL(/token=/);
  await page
    .getByLabel("Password", { exact: true })
    .fill("synthetic-long-passphrase");
  await page.getByLabel("Confirm password").fill("wrong-long-passphrase");
  await page.getByRole("button", { name: "Save new password" }).click();
  await expect(page.locator(".notice[role=alert]")).toContainText(
    "Passwords do not match",
  );
});

test("resuming setup keeps its saved child even when another sibling sorts first", async ({
  page,
}) => {
  await page.route("**/api/parent/overview**", (route) =>
    route.fulfill({ json: { tasks: [], counts: {}, total: 0 } }),
  );
  await page.route("**/api/caregiver/items?kind=routine", (route) =>
    route.fulfill({ json: { items: [] } }),
  );
  const child = (id: string, display_name: string) => ({
    id,
    display_name,
    age_range: "10–12",
    reading_level: "short paragraphs",
    interests: [],
    preferences: {},
    modules: { reading: true, soccer: true, journal: true },
  });
  await page.route("**/api/me", (route) =>
    route.fulfill({
      json: {
        principal: {
          role: "caregiver",
          caregiver_id: "parent",
          household_id: "family",
          child_id: null,
          demo: true,
          permissions: [
            "profiles:manage",
            "settings:manage",
            "child_mode:enter",
            "journals:read",
          ],
        },
        household: {
          id: "family",
          display_name: "Synthetic family",
          language: "en",
          timezone: "UTC",
          region: "US",
          currency: "USD",
        },
        children: [child("first", "Aspen"), child("selected", "Maple")],
      },
    }),
  );
  await page.route("**/api/onboarding", (route) =>
    route.fulfill({
      json: {
        step: "preferences",
        completed: false,
        preferences: { child_id: "selected" },
      },
    }),
  );
  await page.goto("/parent");
  await expect(
    page.getByRole("heading", { name: "A comfortable space for Maple" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "A comfortable space for Aspen" }),
  ).toHaveCount(0);
});
