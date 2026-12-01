import { expect, test } from "@playwright/test";
import { parentTool } from "./parent-navigation";

test("parent edits a proposal and applies one zero-point routine for the selected child", async ({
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
  await parentTool(page, "Routines & goals");
  const unique = `Afternoon practice ${test.info().project.name}`;
  await page.getByLabel("Title", { exact: true }).fill(unique + " source");
  await page.getByRole("button", { name: "Save family item" }).click();
  await expect(page.getByText("Your family item was saved.")).toBeVisible();
  await page
    .getByLabel("What would you like help with?")
    .fill("Prepare an afternoon routine");
  await page.getByRole("button", { name: "Prepare suggestion" }).click();
  await page.getByLabel("Suggestion title", { exact: true }).fill(unique);
  const weekdays = page.getByRole("group", {
    name: "Suggested routine weekdays",
  });
  for (const check of await weekdays.getByRole("checkbox").all())
    await check.uncheck();
  await weekdays.getByLabel("Tuesday").check();
  await weekdays.getByLabel("Thursday").check();
  await page.getByText("Source reference", { exact: true }).click();
  await expect(page.locator(".source-reference")).toBeVisible();
  await page.getByRole("button", { name: "Apply reviewed suggestion" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Suggestion added" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Apply reviewed suggestion" }),
  ).toHaveCount(0);
  const rows = (
    await (await page.request.get("/api/caregiver/items?kind=routine")).json()
  ).items.filter((item: { title: string }) => item.title === unique);
  expect(rows).toHaveLength(1);
  expect(rows[0].points).toBe(0);
  expect(rows[0].weekdays).toEqual([1, 3]);
  expect(rows[0].child_id).toBe(
    await page.getByLabel("Selected child", { exact: true }).inputValue(),
  );
});
