import { expect, test, type Page } from "@playwright/test";
import { parentTool } from "./parent-navigation";

async function approve(page: Page, title: string) {
  await expect(
    page.getByRole("heading", { name: `Review ${title}` }),
  ).toBeVisible();
  await page
    .getByLabel("Review note")
    .fill("Checked the exact text, suitability and source.");
  await page.getByRole("button", { name: "Approve exact version" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Content approved." }),
  ).toBeVisible();
}

test("reviewed grade filters, learning supports and external practice use their own flows", async ({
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
  await page
    .getByRole("button", { name: "Reading library", exact: true })
    .click();

  const strategy = `Preview the title ${testInfo.project.name}`;
  await page
    .getByLabel("Reading content kind")
    .selectOption("reading_strategy");
  await page.getByLabel("Title", { exact: true }).fill(strategy);
  await page
    .getByRole("textbox", { name: "Guidance", exact: true })
    .fill("Read the title and guess what the passage might describe.");
  await page.getByRole("checkbox", { name: "Recall" }).check();
  await page.getByRole("button", { name: "Save reading draft" }).click();
  await approve(page, strategy);

  const title = `A new bridge ${testInfo.project.name}`;
  await page.getByRole("button", { name: "New reading draft" }).click();
  await page.getByLabel("Reading content kind").selectOption("passage");
  await page.getByLabel("Title", { exact: true }).fill(title);
  await page
    .getByLabel("Passage text")
    .fill("Nora compared two bridge designs. She used the stronger arch.");
  await page.getByLabel("Grade from").selectOption("12");
  await page.getByLabel("Grade through").selectOption("12");
  await page.getByLabel("Suitable age from").fill("15");
  await page.getByLabel("Suitable age through").fill("18");
  await page
    .getByRole("combobox", { name: "Challenge", exact: true })
    .selectOption("2");
  await page
    .getByLabel("Accessibility estimate")
    .fill("Short sentences with familiar words");
  await page.getByLabel("Reading level", { exact: true }).fill("Approachable");
  await page.getByRole("checkbox", { name: strategy }).check();
  await page.getByLabel("Question prompt").fill("Which design did Nora use?");
  await page.getByLabel("Answer options").fill("An arch\nA flat deck");
  await page.getByRole("checkbox", { name: "An arch", exact: true }).check();
  await page
    .getByLabel("Review rubric")
    .fill("The second sentence names the stronger arch.");
  await page.getByRole("button", { name: "Save reading draft" }).click();
  await approve(page, title);

  const ixlTitle = `Grade 12 IXL ${testInfo.project.name}`;
  await page.getByRole("button", { name: "New reading draft" }).click();
  await page
    .getByLabel("Reading content kind")
    .selectOption("external_resource");
  await page.getByLabel("Title", { exact: true }).fill(ixlTitle);
  await page.getByLabel("IXL URL").fill("https://www.ixl.com/ela/grade-12");
  await page
    .getByLabel("Access note")
    .fill("Some exercises require an IXL account.");
  await page.getByLabel("Grade from").selectOption("12");
  await page.getByLabel("Grade through").selectOption("12");
  await page.getByLabel("Link review status").selectOption("reviewed");
  await page.getByLabel("Link checked on").fill("2026-12-01");
  await page.getByRole("button", { name: "Save reading draft" }).click();
  await approve(page, ixlTitle);

  await parentTool(page, "Family space");
  await page.getByRole("button", { name: "R River Open my space" }).click();
  await page.getByRole("button", { name: /Reading Coach/ }).click();
  await page.getByLabel("Grade level").selectOption("12");
  await page.getByLabel("Maximum challenge").selectOption("1");
  await page.getByRole("button", { name: "Find passages" }).click();
  await expect(
    page.getByText("No passages match these choices yet"),
  ).toBeVisible();
  await page.getByLabel("Maximum challenge").selectOption("2");
  await page.getByRole("button", { name: "Find passages" }).click();
  const card = page
    .getByRole("article")
    .filter({ has: page.getByRole("heading", { name: title }) });
  await expect(card).toBeVisible();

  const external = page
    .getByRole("article")
    .filter({ has: page.getByRole("heading", { name: ixlTitle }) });
  await expect(
    external.getByText("Some exercises require an IXL account."),
  ).toBeVisible();
  const link = external.getByRole("link", { name: "Open IXL" });
  await expect(link).toHaveAttribute("target", "_blank");
  const walletBefore = await (await page.request.get("/api/wallet")).json();
  const redirect = await page.request.get((await link.getAttribute("href"))!, {
    maxRedirects: 0,
  });
  expect(redirect.status()).toBe(303);
  expect(redirect.headers()["location"]).toBe(
    "https://www.ixl.com/ela/grade-12",
  );
  expect(await (await page.request.get("/api/wallet")).json()).toEqual(
    walletBefore,
  );

  await page.getByRole("radio", { name: /Independent check/ }).check();
  await card.getByRole("button", { name: "Read this passage" }).click();
  await expect(page.getByRole("heading", { name: title })).toBeVisible();
  await expect(page.getByRole("button", { name: strategy })).toHaveCount(0);
  await page.getByRole("button", { name: "End without completing" }).click();

  await page.getByRole("radio", { name: /Learning together/ }).check();
  await card.getByRole("button", { name: "Read this passage" }).click();
  await expect(
    page.getByText("Read the title and guess what the passage might describe."),
  ).toHaveCount(0);
  await page.getByRole("button", { name: strategy }).click();
  await expect(
    page.getByText("Read the title and guess what the passage might describe."),
  ).toBeVisible();
});
