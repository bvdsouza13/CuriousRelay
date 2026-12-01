import { expect, test, type Locator, type Page } from "@playwright/test";

async function tabTo(page: Page, target: Locator) {
  await expect(target).toBeVisible();
  // macOS WebKit follows Safari's Option-Tab convention for all controls.
  // Plain Tab in that environment visits text inputs but skips native buttons.
  const key = process.platform === "darwin" && test.info().project.name.startsWith("webkit") ? "Alt+Tab" : "Tab";
  for (let step = 0; step < 100; step += 1) {
    if (await target.evaluate((element) => element === document.activeElement)) {
      await expect(target).toBeFocused();
      const outline = await target.evaluate((element) => {
        const style = getComputedStyle(element);
        return { width: parseFloat(style.outlineWidth), style: style.outlineStyle };
      });
      expect(outline.width).toBeGreaterThanOrEqual(2);
      expect(outline.style).not.toBe("none");
      return;
    }
    await page.keyboard.press(key);
  }
  throw new Error("The named control was not reachable using Tab.");
}

test("keyboard navigation reaches the guided journal and respects reduced motion", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  const email = page.getByLabel("Email address", { exact: true });
  await tabTo(page, email);
  await page.keyboard.type(process.env.RELAY_BROWSER_EMAIL!);
  await tabTo(page, page.getByLabel("Password", { exact: true }));
  await page.keyboard.type(process.env.RELAY_BROWSER_PASSWORD!);
  await tabTo(page, page.getByRole("button", { name: "Sign in", exact: true }));
  await page.keyboard.press("Enter");
  await tabTo(page, page.getByRole("button", { name: "R River Open my space" }));
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Good to see you, River." })).toBeVisible();
  await tabTo(page, page.getByRole("button", { name: "Open navigation", exact: true }));
  await page.keyboard.press("Enter");
  await tabTo(page, page.getByRole("button", { name: "My Space", exact: true }));
  await page.keyboard.press("Enter");
  const guide = page.getByRole("button", { name: "Guide me through my day" });
  await tabTo(page, guide);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "My day, one thought at a time" })).toBeVisible();
  await expect(page.getByLabel("Your words", { exact: true })).toBeVisible();
  const moving = await page.locator("main *, .sidebar, .topbar *").evaluateAll((elements) =>
    elements.filter((element) => {
      const style = getComputedStyle(element);
      return style.animationName !== "none" || style.transitionDuration.split(",").some((value) => parseFloat(value) > 0);
    }).length,
  );
  expect(moving).toBe(0);
});
