import { expect, test, type Page } from "@playwright/test";
import { parentTool } from "./parent-navigation";

async function nav(page: Page, name: string) {
  const button = page.getByRole("button", { name, exact: true });
  const open = page.getByRole("button", {
    name: "Open navigation",
    exact: true,
  });
  await button.or(open).first().waitFor({ state: "visible" });
  if (await open.isVisible()) await open.click();
  await button.click();
}

test("explore an approved build and record a categorized wish with a private image", async ({
  page,
}) => {
  const title = `A test rover ${test.info().project.name}`;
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
  const headers = { Origin: "http://127.0.0.1:3100", "x-csrftoken": csrf };
  const profileName = `Builder ${test.info().project.name}`;
  const profile = await page.request.post("/api/children", {
    headers,
    data: { display_name: profileName },
  });
  expect(profile.ok()).toBeTruthy();
  const draft = await page.request.post("/api/caregiver/catalog", {
    headers,
    data: {
      kind: "building_project",
      title,
      payload: {
        category: "space",
        description: "Build with paper.",
        materials: ["cardstock"],
        steps: ["Fold the paper chassis."],
      },
    },
  });
  expect(draft.ok(), await draft.text()).toBeTruthy();
  const project = await draft.json();
  const approved = await page.request.post(
    `/api/caregiver/catalog/${project.id}/publish`,
    {
      headers,
      data: {
        decision: "approved",
        reason: "Browser fixture reviewed.",
        payload_hash: project.payload_hash,
      },
    },
  );
  expect(approved.ok(), await approved.text()).toBeTruthy();

  await page.reload();
  await parentTool(page, "Family space");
  await page.getByRole("button", { name: new RegExp(profileName) }).click();
  await nav(page, "Explore");
  await page.getByRole("tab", { name: "Create & Build" }).click();
  const building = page.getByRole("region", { name: "Building collections" });
  await building.getByRole("button", { name: "Space", exact: true }).click();
  const card = building.getByRole("article").filter({ hasText: title });
  await expect(card.getByText("cardstock", { exact: true })).toBeVisible();
  await expect(
    card.getByText("Fold the paper chassis.", { exact: true }),
  ).toBeVisible();
  await building.getByRole("button", { name: "Robots", exact: true }).click();
  await expect(card).toHaveCount(0);

  await nav(page, "My Goals");
  await page.getByLabel("Wish name").fill(title);
  await page.getByLabel("Wish category").selectOption("space");
  await page
    .getByLabel("Product URL (optional)")
    .fill("https://shop.example/rover");
  await page.getByRole("button", { name: "Add a wish" }).click();
  const wish = page.getByRole("article").filter({ hasText: title });
  await expect(
    wish.getByText("https://shop.example/rover", { exact: true }),
  ).toBeVisible();
  await wish.getByText("Add or change illustration", { exact: true }).click();
  await wish.getByLabel("Wish illustration").setInputFiles({
    name: "paper-rover.png",
    mimeType: "image/png",
    buffer: Buffer.from(
      "iVBORw0KGgoAAAANSUhEUgAAAAgAAAAFCAIAAAD38zoCAAAAE0lEQVR4nGP8v5QBK2DCLkxVCQDNuQGu1W+B3wAAAABJRU5ErkJggg==",
      "base64",
    ),
  });
  await wish.getByLabel("I can use this illustration").check();
  await wish.getByRole("button", { name: "Save illustration" }).click();
  await expect(
    wish.getByText("Illustration waiting for review", { exact: true }),
  ).toBeVisible();
  await expect(wish.locator("img")).toHaveCount(0);
});
