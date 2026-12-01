import {parentTool} from "./parent-navigation";
import { test, expect } from "@playwright/test";

test("caregiver reviews scoped erasure and queues a private archive", async ({
  page,
}) => {
  page.setDefaultTimeout(15000);
  await page.goto("/");
  await page
    .getByLabel("Email address", { exact: true })
    .fill(process.env.RELAY_BROWSER_EMAIL!);
  await page
    .getByLabel("Password", { exact: true })
    .fill(process.env.RELAY_BROWSER_PASSWORD!);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Whose space are we opening?" }),
  ).toBeVisible();
  const csrf = (await (await page.request.get("/api/auth/csrf")).json())
    .csrf_token;
  const displayName = `Lifecycle fixture ${test.info().project.name}`;
  const created = await page.request.post("/api/children", {
    headers: { "x-csrftoken": csrf, Origin: "http://127.0.0.1:3100" },
    data: {
      display_name: displayName,
      age_range: "synthetic",
      reading_level: "synthetic",
    },
  });
  expect(created.status()).toBe(201);
  const profile = await created.json();
  await parentTool(page, "Data controls");
  await expect(
    page.getByRole("heading", { name: "Export and erase data" }),
  ).toBeVisible();
  await page
    .getByRole("combobox", { name: "Child profile", exact: true })
    .selectOption(profile.id);
  const exportResponse = page.waitForResponse(
    (response) =>
      response.url().endsWith("/api/lifecycle/exports") &&
      response.request().method() === "POST",
  );
  await page
    .getByRole("button", { name: "Create private export", exact: true })
    .click();
  expect((await exportResponse).status()).toBe(200);
  await expect(
    page.getByRole("heading", { name: "Private export: Queued", exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Preview erasure", exact: true })
    .click();
  const preview = page.getByRole("region", { name: "Review erasure preview" });
  await expect(
    preview.getByRole("heading", { name: "Review this erasure" }),
  ).toBeVisible();
  await expect(preview.getByText("Children: 1", { exact: true })).toBeVisible();
  const erase = preview.getByRole("button", {
    name: "Confirm erasure",
    exact: true,
  });
  await expect(erase).toBeDisabled();
  await preview
    .getByLabel("Erasure confirmation", { exact: true })
    .fill("ERASE wrong preview");
  await expect(erase).toBeDisabled();
  await page.screenshot({
    path: `.local/browser-results/lifecycle-${test.info().project.name}.png`,
    fullPage: true,
  });
  const confirmation = await preview.locator("strong").innerText();
  await preview
    .getByLabel("Erasure confirmation", { exact: true })
    .fill(confirmation);
  await erase.click();
  await expect(preview).toHaveCount(0);
  const children = await (await page.request.get("/api/children")).json();
  expect(
    children.some((child: { id: string }) => child.id === profile.id),
  ).toBe(false);
  expect(
    children.some(
      (child: { display_name: string }) => child.display_name === "River",
    ),
  ).toBe(true);
});
