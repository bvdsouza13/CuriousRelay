import { test, expect } from "@playwright/test";

test("guided diary retains a failed save and shows only a chosen highlight", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Email address", { exact: true }).fill(process.env.RELAY_BROWSER_EMAIL!);
  await page.getByLabel("Password", { exact: true }).fill(process.env.RELAY_BROWSER_PASSWORD!);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("button", { name: "R River Open my space" }).click();
  await expect(page.getByRole("heading", { name: "Good to see you, River." })).toBeVisible();
  const open = page.getByRole("button", { name: "Open navigation", exact: true });
  if (await open.isVisible()) await open.click();
  await page.getByRole("button", { name: "My Space", exact: true }).click();
  await page.getByRole("button", { name: "Guide me through my day" }).click();
  await expect(page.getByRole("heading", { name: "My day, one thought at a time" })).toBeVisible();
  const thought = `A journal highlight ${test.info().project.name}`;
  const editor = page.getByLabel("Your words", { exact: true });
  const save = page.getByRole("button", { name: "Save entry", exact: true });
  const savedCount = async () => {
    const response = await page.request.get("/api/journal");
    expect(response.ok()).toBeTruthy();
    const journal = await response.json();
    return journal.entries.filter((entry: { text: string }) => entry.text === thought).length;
  };
  await page.route("**/api/journal/drafts/*/save", route => route.fulfill({
    status: 503, json: { detail: "Save is temporarily unavailable." },
  }), { times: 1 });
  await editor.fill(thought);
  await save.click();
  await expect(page.getByRole("alert").filter({ hasText: "Save is temporarily unavailable." })).toBeVisible();
  await expect(editor).toHaveValue(thought);
  expect(await savedCount()).toBe(0);
  await save.click();
  await expect(page.getByLabel("Guided journal sections")).toContainText("Saved");
  await expect.poll(savedCount).toBe(1);
  await expect(page.getByRole("heading", { name: "My Week", exact: true })).toBeVisible();
  const entry = page.locator("article.entry").filter({ hasText: thought });
  await entry.getByRole("button", { name: "Choose as a weekly highlight" }).click();
  await expect(page.getByLabel("My selected highlights")).toContainText(thought);
  await page.getByLabel("My selected highlights").getByRole("button", { name: "Remove highlight" }).click();
  await expect(page.getByLabel("My selected highlights")).not.toContainText(thought);
});
