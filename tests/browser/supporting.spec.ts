import { parentTool } from "./parent-navigation";
import { test, expect, type Page } from "@playwright/test";

async function nav(page: Page, name: string) {
  const button = page.getByRole("button", { name, exact: true });
  const open=page.getByRole("button",{name:"Open navigation",exact:true});
  await button.or(open).first().waitFor({state:"visible"});
  if(await open.isVisible())await open.click();
  await button.click();
}
async function reauth(page: Page) {
  await nav(page, "Parent access");
  await page.getByLabel("Parent email").fill(process.env.RELAY_BROWSER_EMAIL!);
  await page
    .getByLabel("Parent password")
    .fill(process.env.RELAY_BROWSER_PASSWORD!);
  await page
    .getByRole("button", { name: "Open parent view", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Whose space are we opening?" }),
  ).toBeVisible();
}

test("caregiver personalization, private photos, communication and shared wishlist reservation", async ({
  page,
}) => {
  test.setTimeout(120_000);
  page.setDefaultTimeout(15_000);
  const name = `Family ${test.info().project.name}`;
  await page.goto("/");
  await page
    .getByLabel("Email address", { exact: true })
    .fill(process.env.RELAY_BROWSER_EMAIL!);
  await page
    .getByLabel("Password", { exact: true })
    .fill(process.env.RELAY_BROWSER_PASSWORD!);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await parentTool(page, "Profiles");
  await page.getByRole("button", { name: "Add a profile" }).click();
  await page.getByLabel("Display name", { exact: true }).fill(name);
  await page
    .getByLabel("Chosen interests", { exact: true })
    .fill("space, paper crafts");
  await page.getByLabel("Profile avatar").selectOption("rocket");
  await page.getByText("Names and order", { exact: true }).click();
  await page.getByLabel("My Space", { exact: true }).fill("Thoughts");
  for (let i = 0; i < 4; i++)
    await page
      .getByRole("button", { name: "Move up: My Goals", exact: true })
      .first()
      .click();
  await expect(page.getByLabel("Child navigation preview")).toContainText(
    "Thoughts",
  );
  await page
    .getByLabel("Allow optional journal photos", { exact: true })
    .check();
  await page.getByLabel("Keep journal photos for days").fill("7");
  await page.getByRole("button", { name: "Save profile", exact: true }).click();
  await parentTool(page, "Family space");
  await page
    .getByRole("button", { name: new RegExp(`${name} Open my space`) })
    .click();
  await expect(
    page.getByRole("heading", { name: `Good to see you, ${name}.` }),
  ).toBeVisible();
  await expect(page.locator(".nav-list .nav-item").first()).toHaveText(
    "My Goals",
  );
  await nav(page, "Thoughts");
  await page
    .getByLabel("Your words", { exact: true })
    .fill("I built a paper bridge.");
  await page.getByRole("button", { name: "Save entry", exact: true }).click();
  await page.getByLabel("Choose a photo", { exact: true }).setInputFiles({
    name: "synthetic.png",
    mimeType: "image/png",
    buffer: Buffer.from(
      "iVBORw0KGgoAAAANSUhEUgAAAAgAAAAICAIAAABLbSncAAAAFElEQVR4nGNkYPjPgA0wYRUdtBIAy0MBD1YkjLoAAAAASUVORK5CYII=",
      "base64",
    ),
  });
  await page
    .getByLabel(
      "I have permission to share this. I asked anyone pictured or recorded.",
    )
    .check();
  await page.getByRole("button", { name: "Upload with permission" }).click();
  await expect(page.getByRole("img", { name: "Journal photo" })).toBeVisible();
  const photoURL = await page
    .getByRole("img", { name: "Journal photo" })
    .getAttribute("src");
  expect((await page.request.get(photoURL!)).status()).toBe(200);
  await page.getByRole("tab", { name: "Help & Talk", exact: true }).click();
  await page.getByLabel("Words I am wondering about").fill("Break a leg!");
  await page.getByRole("button", { name: "Explore possible meanings" }).click();
  await expect(
    page.getByText(/These are possibilities, not facts/),
  ).toBeVisible();
  await page
    .getByRole("combobox", { name: "Choose an interest", exact: true })
    .selectOption("space");
  await page
    .getByLabel("My editable conversation starter")
    .fill("What would you like to see in space?");
  await page.getByRole("button", { name: "Save my starter" }).click();
  await expect(
    page.getByText("What would you like to see in space?", { exact: true }),
  ).toBeVisible();
  await nav(page, "My Goals");
  await page.getByLabel("Wish name").fill("Paper craft afternoon");
  await page.getByLabel("Why I would like this").fill("Make a bridge together");
  await page.getByRole("button", { name: "Add a wish" }).click();
  await expect(
    page.getByText("Waiting for caregiver reward review", { exact: true }),
  ).toBeVisible();
  await reauth(page);
  await parentTool(page, "Routines & goals");
  await page
    .getByLabel("Selected child", { exact: true })
    .selectOption({ label: name });
  await page.getByLabel("What would you like to add?").selectOption("reward");
  await page
    .getByLabel("Child profile", { exact: true })
    .selectOption({ label: name });
  await page.getByLabel("Title", { exact: true }).fill(`Craft reward ${name}`);
  await page.getByLabel("Points", { exact: true }).fill("5");
  await page.getByRole("button", { name: "Save family item" }).click();
  await expect(page.getByText("Your family item was saved.")).toBeVisible();
  await parentTool(page, "Practice & rewards");
  const wish = page.locator(".subtle-card").filter({
    has: page.getByRole("heading", {
      name: `Paper craft afternoon · ${name}`,
    }),
  });
  await wish
    .getByRole("combobox")
    .selectOption({ label: `Craft reward ${name} · 5 points` });
  await wish.getByRole("button", { name: "Approve reward connection" }).click();
  const correction = page.locator("form").filter({
    has: page.getByRole("heading", { name: "Correct a points entry" }),
  });
  await correction.getByLabel("Child profile").selectOption({ label: name });
  await correction.getByLabel("Points adjustment").fill("10");
  await correction
    .getByLabel("Reason for correction")
    .fill("Synthetic browser fixture adjustment");
  await correction
    .getByRole("button", { name: "Record points correction" })
    .click();
  await expect(correction.getByRole("status")).toContainText("Balance: 10");
  await parentTool(page, "Family space");
  await page
    .getByRole("button", { name: new RegExp(`${name} Open my space`) })
    .click();
  await nav(page, "My Goals");
  await page
    .getByRole("button", { name: "Request my wish", exact: true })
    .click();
  await expect(
    page.getByText("5 points available", { exact: true }),
  ).toBeVisible();
  expect((await (await page.request.get("/api/wallet")).json()).reserved).toBe(
    5,
  );
  await reauth(page);
  await page.getByRole("button", { name: "S Sky Open my space" }).click();
  await expect(
    page.getByRole("heading", { name: "Good to see you, Sky." }),
  ).toBeVisible();
  expect((await page.request.get(photoURL!)).status()).toBe(404);
});
