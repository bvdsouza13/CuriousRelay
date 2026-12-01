import { expect, test, type Page } from "@playwright/test";
import { parentTool } from "./parent-navigation";

async function helpSpace(page: Page) {
  const space = page.getByRole("button", { name: "My Space", exact: true });
  const open = page.getByRole("button", {
    name: "Open navigation",
    exact: true,
  });
  await space.or(open).first().waitFor({ state: "visible" });
  if (await open.isVisible()) await open.click();
  await space.click();
  await page.getByRole("tab", { name: "Help & Talk", exact: true }).click();
}

test("reviewed social stories and private conversation cards support optional practice", async ({
  page,
}, testInfo) => {
  page.setDefaultTimeout(10_000);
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
  await parentTool(page, "Catalog studio");

  const story = `A changed meeting place ${testInfo.project.name}`;
  await page
    .getByRole("button", { name: "Social stories", exact: true })
    .click();
  await page
    .getByRole("textbox", { name: "Story title", exact: true })
    .fill(story);
  await page
    .getByRole("textbox", { name: "Situation", exact: true })
    .fill("The group has moved to a quieter room.");
  await page
    .getByRole("textbox", { name: "Example", exact: true })
    .fill("Someone can point you to the new room.");
  await page
    .getByRole("textbox", { name: "Choice 1 label" })
    .fill("Ask where to go");
  await page
    .getByRole("textbox", { name: "Choice 1 reflection" })
    .fill("Asking can give you a clearer next step.");
  await page
    .getByRole("textbox", { name: "Choice 2 label" })
    .fill("Pause for a moment");
  await page
    .getByRole("textbox", { name: "Choice 2 reflection" })
    .fill("A pause can give you time to get ready.");
  await page.getByRole("button", { name: "Save story draft" }).click();
  await expect(
    page.getByRole("heading", { name: `Review ${story}` }),
  ).toBeVisible();
  await page
    .getByRole("textbox", { name: "Story review note" })
    .fill("Reviewed the exact wording and choices.");
  await page.getByRole("button", { name: "Approve story version" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Story approved." }),
  ).toBeVisible();

  await page.getByRole("button", { name: "Help cards", exact: true }).click();
  await page
    .getByRole("combobox", { name: "Card owner" })
    .selectOption({ label: "River" });
  const help = `Ask for thinking time ${testInfo.project.name}`;
  await page
    .getByRole("textbox", { name: "Card label", exact: true })
    .fill(help);
  await page
    .getByRole("textbox", { name: "Words for another child" })
    .fill("Could you give me a moment?");
  await page
    .getByRole("textbox", { name: "Words for an adult" })
    .fill("Could I have another minute?");
  await page
    .getByRole("textbox", { name: /Optional contexts/ })
    .fill("group work");
  await page.getByRole("button", { name: "Save card draft" }).click();
  const helpCard = page
    .getByRole("article")
    .filter({ has: page.getByRole("heading", { name: help, exact: true }) });
  await helpCard.getByRole("button", { name: "Approve card" }).click();
  await expect(helpCard.getByText("Approved", { exact: true })).toBeVisible();

  const person = `Aunt Jo ${testInfo.project.name}`;
  await page
    .getByRole("button", { name: "Relationship cards", exact: true })
    .click();
  await page
    .getByRole("textbox", { name: "Card label", exact: true })
    .fill(person);
  await page
    .getByRole("textbox", { name: /Shared interests/ })
    .fill("gardening");
  await page.getByRole("button", { name: "Save card draft" }).click();
  const relationship = page
    .getByRole("article")
    .filter({ has: page.getByRole("heading", { name: person, exact: true }) });
  await relationship.getByRole("button", { name: "Approve card" }).click();
  await expect(
    relationship.getByText("Approved", { exact: true }),
  ).toBeVisible();

  await parentTool(page, "Family space");
  await page.getByRole("button", { name: "R River Open my space" }).click();
  await helpSpace(page);
  await page.getByRole("button", { name: story, exact: true }).click();
  await expect(
    page.getByText("Asking can give you a clearer next step."),
  ).toHaveCount(0);
  await page.getByRole("button", { name: "Ask where to go" }).click();
  await expect(
    page.getByText("Asking can give you a clearer next step."),
  ).toBeVisible();
  await page.getByRole("button", { name: "Pause story" }).click();
  await page.getByRole("button", { name: `Continue ${story}` }).click();
  await expect(
    page.getByText("Asking can give you a clearer next step."),
  ).toBeVisible();
  await page.getByRole("button", { name: "Skip story" }).click();
  await expect(page.getByText("Story skipped.", { exact: true })).toBeVisible();

  await page.getByRole("button", { name: help, exact: true }).click();
  await page
    .getByRole("combobox", { name: "Who are you asking?" })
    .selectOption("adult");
  await page
    .getByRole("combobox", { name: "Context (optional)" })
    .selectOption("group work");
  await page.getByRole("button", { name: "Draft my words" }).click();
  const words = page.getByRole("textbox", { name: "My help phrase" });
  await expect(words).toHaveValue(/Could I have another minute\?/);
  await words.fill("Could I have one more minute, please?");
  const before = (await (await page.request.get("/api/communication")).json())
    .phrases.length;
  await page.getByRole("button", { name: "Show my words" }).click();
  await expect(
    page
      .getByRole("status")
      .filter({ hasText: "Could I have one more minute, please?" }),
  ).toBeVisible();
  expect(
    (await (await page.request.get("/api/communication")).json()).phrases,
  ).toHaveLength(before);
  await page.getByRole("button", { name: "Save my help phrase" }).click();
  await expect(
    page.getByText("Help phrase saved.", { exact: true }),
  ).toBeVisible();

  await page
    .getByRole("combobox", { name: "Practice with" })
    .selectOption({ label: person });
  await page
    .getByRole("combobox", { name: "Shared interest" })
    .selectOption("gardening");
  await page.getByRole("button", { name: "Skip this step" }).click();
  await expect(
    page.getByRole("heading", { name: "Listen", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Skip this step" }).click();
  await expect(
    page.getByRole("heading", { name: "Share", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Use as my starter" }).click();
  await expect(
    page.getByRole("textbox", { name: /conversation starter/i }),
  ).toHaveValue(/gardening/);
});
