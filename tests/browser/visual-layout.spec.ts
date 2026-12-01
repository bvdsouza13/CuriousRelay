import { expect, test, type Page } from "@playwright/test";
import { mkdir } from "node:fs/promises";

test("family screens reflow at phone and tablet sizes with visible primary targets", async ({
  page,
}) => {
  test.setTimeout(90000);
  const folder = `.local/design-review/${test.info().project.name}`;
  await mkdir(folder, { recursive: true });
  async function capture(page: Page, name: string) {
    for (const [device, width, height] of [
      ["phone", 390, 844],
      ["tablet-portrait", 810, 1080],
      ["tablet-landscape", 1080, 810],
    ] as const) {
      await page.setViewportSize({ width, height });
      if (name === "create-account" && width === 390) {
        expect(
          (await page.getByLabel("Your name", { exact: true }).boundingBox())
            ?.y,
        ).toBeLessThan(height / 2);
      }
      await expect
        .poll(() =>
          page.evaluate(
            () =>
              document.documentElement.scrollWidth -
              document.documentElement.clientWidth,
          ),
        )
        .toBeLessThanOrEqual(1);
      const smallest = await page
        .locator("main .btn:visible")
        .evaluateAll((buttons) =>
          Math.min(
            ...buttons.map((button) => button.getBoundingClientRect().height),
          ),
        );
      expect(smallest).toBeGreaterThanOrEqual(48);
      await page.screenshot({
        path: `${folder}/${name}-${device}.png`,
        fullPage: true,
        animations: "disabled",
      });
    }
  }
  // Isolated demo server is already provisioned. Expose the first-run entry for
  // layout inspection only. Account orchestration has separate real-service tests.
  await page.route("**/api/auth/options", (route) =>
    route.fulfill({
      json: {
        registration_mode: "local_first_run",
        actions: ["login", "setup"],
      },
    }),
  );
  await page.goto("/");
  await page.getByRole("button", { name: "Create parent account" }).click();
  await expect(
    page.getByRole("heading", { name: "Create your family space" }),
  ).toBeVisible();
  await capture(page, "create-account");
  await page.getByRole("button", { name: "Back to sign in" }).click();
  await page
    .getByLabel("Email address", { exact: true })
    .fill(process.env.RELAY_BROWSER_EMAIL!);
  await page
    .getByLabel("Password", { exact: true })
    .fill(process.env.RELAY_BROWSER_PASSWORD!);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Review inbox" }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Retry inbox" })).toHaveCount(
    0,
  );
  await expect(page.getByText("Opening your space…")).toHaveCount(0);
  await capture(page, "parent-overview");
  await page.getByRole("button", { name: "R River Open my space" }).click();
  await expect(
    page.getByRole("heading", { name: "Good to see you, River." }),
  ).toBeVisible();
  await expect(page.getByText("Opening your space…")).toHaveCount(0);
  await capture(page, "child-today");
  // Change only the visual preferences in this isolated page's signed-in
  // response. No child's stored profile or module permissions are changed.
  await page.route("**/api/me", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    const child = data.children.find(
      (p: { id: string }) => p.id === data.principal.child_id,
    );
    child.preferences = {
      ...child.preferences,
      text_size: "large",
      theme: "quiet",
    };
    await route.fulfill({ response, json: data });
  });
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Good to see you, River." }),
  ).toBeVisible();
  await expect(page.getByText("Opening your space…")).toHaveCount(0);
  await capture(page, "child-today-quiet-large");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.addStyleTag({ content: "html {font-size:200%}" });
  await expect
    .poll(() =>
      page.evaluate(
        () =>
          document.documentElement.scrollWidth -
          document.documentElement.clientWidth,
      ),
    )
    .toBeLessThanOrEqual(1);
  await page.screenshot({
    path: `${folder}/child-today-phone-double-text.png`,
    fullPage: true,
  });
});
