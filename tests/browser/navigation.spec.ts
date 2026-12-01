import { parentTool } from "./parent-navigation";
import { expect, test } from "@playwright/test";

test("parent preview retains selected child across refresh and rejects unknown child links", async ({
  page,
}) => {
  await page.goto("/");
  await page
    .getByLabel("Email address", { exact: true })
    .fill(process.env.RELAY_BROWSER_EMAIL!);
  await page
    .getByLabel("Password", { exact: true })
    .fill(process.env.RELAY_BROWSER_PASSWORD!);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(/\/parent$/);
  const context = page.getByLabel("Selected child", { exact: true });
  await context.selectOption({ label: "River" });
  await page.getByRole("button", { name: "Preview child space" }).click();
  await expect(
    page.getByRole("heading", { name: "River’s Today preview" }),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "River’s Today preview" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Complete", exact: true }),
  ).toHaveCount(0);
  await page.goto("/parent/children/unknown-child");
  await expect(
    page.getByRole("heading", { name: "Child profile unavailable" }),
  ).toBeVisible();
});

test("Back preserves a profile draft when the parent stays in the editor", async ({
  page,
}) => {
  await page.goto("/");
  await page
    .getByLabel("Email address", { exact: true })
    .fill(process.env.RELAY_BROWSER_EMAIL!);
  await page
    .getByLabel("Password", { exact: true })
    .fill(process.env.RELAY_BROWSER_PASSWORD!);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Overview", exact: true }),
  ).toBeVisible();
  await parentTool(page, "Profiles");
  await page.getByRole("button", { name: "Edit profile" }).click();
  const draft = "Unsaved private draft";
  const name = page.getByLabel("Display name", { exact: true });
  await name.fill(draft);
  const dialog = page.waitForEvent("dialog").then(async (confirmation) => {
    expect(confirmation.type()).toBe("beforeunload");
    await confirmation.dismiss();
  });
  await Promise.all([dialog, page.evaluate(() => history.back())]);
  await expect(name).toHaveValue(draft);
  expect(page.url()).not.toContain(draft);
  expect(await page.evaluate(() => JSON.stringify(localStorage))).not.toContain(
    draft,
  );
  const left = page
    .waitForEvent("dialog")
    .then((confirmation) => confirmation.accept());
  await Promise.all([
    left,
    page
      .getByLabel("Selected child", { exact: true })
      .selectOption({ label: "Sky" }),
  ]);
  await expect(
    page.getByRole("heading", { name: "Sky", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Edit profile" }).click();
  await expect(page.getByLabel("Display name", { exact: true })).toHaveValue(
    "Sky",
  );
});

test("restricted parent navigation renders only its authorized sections", async ({
  page,
}) => {
  await page.goto("/");
  await page
    .getByLabel("Email address", { exact: true })
    .fill(process.env.RELAY_BROWSER_EMAIL!);
  await page
    .getByLabel("Password", { exact: true })
    .fill(process.env.RELAY_BROWSER_PASSWORD!);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(/\/parent$/);
  // The backend permission suite exercises actual limited memberships. Here the
  // same signed-in response is narrowed to isolate the presentation contract.
  await page.route("**/api/me", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.principal.permissions = ["journals:read"];
    data.principal.platform_operator = false;
    await route.fulfill({ response, json: data });
  });
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Overview", exact: true }),
  ).toBeVisible();
  await expect(page.locator(".nav-list a")).toHaveText([
    "Overview",
    "Children",
  ]);
  await page.goto("/parent/settings/developer");
  await expect(
    page.getByRole("heading", { name: "Section unavailable" }),
  ).toBeVisible();
});
