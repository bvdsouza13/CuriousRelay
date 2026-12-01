import {parentTool} from "./parent-navigation";
import { test, expect, type Page } from "@playwright/test";
test.beforeEach(async ({ page }) => page.setDefaultTimeout(15000));

async function login(page: Page) {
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
}
async function nav(page: Page, name: string) {
  const button = page.getByRole("button", { name, exact: true });
  const open=page.getByRole("button",{name:"Open navigation",exact:true});
  await button.or(open).first().waitFor({state:"visible"});
  if(await open.isVisible())await open.click();
  await button.click();
}

test("coach defaults, pause and resume, recorded assistance and source evidence", async ({
  page,
}) => {
  await login(page);
  await parentTool(page, "Coach preferences");
  await page
    .getByRole("combobox", { name: "Selected child", exact: true })
    .selectOption({ label: "River" });
  await page
    .getByRole("combobox", { name: "Starting skill", exact: true })
    .selectOption("recall");
  await page.getByLabel("Maximum reading challenge").fill("3");
  await page.getByRole("button", { name: "Save coach choices" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Coach choices saved." }),
  ).toBeVisible();
  await parentTool(page, "Family space");
  await page.getByRole("button", { name: "R River Open my space" }).click();
  await page.getByRole("button", { name: /Reading Coach/ }).click();
  await page
    .getByRole("button", { name: "Use caregiver reading choices" })
    .click();
  await expect(
    page.getByRole("combobox", { name: "Reading skill", exact: true }),
  ).toHaveValue("recall");
  await page.getByRole("button", { name: "Read this passage" }).first().click();
  await expect(page.getByText("Question 1 of 3")).toBeVisible();
  const title = await page.locator(".page-heading h1").textContent();
  await page
    .getByRole("button", { name: "Someone is reading with me" })
    .click();
  await expect(page.getByText(/Read-aloud support recorded/)).toBeVisible();
  await page
    .getByText("Where the coaching ideas come from", { exact: true })
    .click();
  await page
    .getByRole("button", { name: "Explore demonstration sources" })
    .click();
  await expect(
    page.getByRole("status").filter({ hasText: "Demonstration sources" }),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Open source" }).first(),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Pause reading", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: `Continue ${title}`, exact: true }).last(),
  ).toBeVisible();
  const active = await (await page.request.get("/api/reading/sessions")).json();
  expect(
    active.items.some(
      (r: { status: string; passage: { title: string } }) =>
        r.status === "paused" && r.passage.title === title,
    ),
  ).toBe(true);
  await page
    .getByRole("button", { name: `Continue ${title}`, exact: true })
    .last()
    .click();
  await expect(page.getByText("Question 1 of 3")).toBeVisible();
  await page.getByRole("button", { name: "End without completing" }).click();
  await nav(page, "Today");
  await expect(
    page.getByRole("heading", { name: "Good to see you, River." }),
  ).toBeVisible();
});

test("catalog authoring, exact review, revision history and local source import queue", async ({
  page,
}) => {
  await login(page);
  await parentTool(page, "Catalog studio");
  const title = `Original garden source ${test.info().project.name}`;
  await page.getByLabel("Title", { exact: true }).fill(title);
  await page.getByLabel("Structured content", { exact: true }).fill(
    JSON.stringify({
      domain: "reading",
      text: "A seed absorbs water. A root grows down into the soil. Leaves reach toward light.",
      publisher: "Synthetic family author",
      usage_status: "owned",
      visibility: "household",
      contains_child_data: false,
      skills: ["recall"],
      activity_ids: [],
    }),
  );
  await page
    .getByRole("button", { name: "Save draft version", exact: true })
    .click();
  await expect(
    page
      .getByRole("status")
      .filter({ hasText: "Draft version saved for review." }),
  ).toBeVisible();
  await page
    .getByLabel("Review note")
    .fill("Reviewed original facts, suitable wording, and ownership.");
  await page
    .getByRole("button", { name: "Approve exact version", exact: true })
    .click();
  await expect(
    page.getByRole("status").filter({ hasText: "Content approved." }),
  ).toBeVisible();
  await page.getByLabel("Title", { exact: true }).fill(`${title} revised`);
  await page
    .getByRole("button", { name: "Save draft version", exact: true })
    .click();
  await expect(
    page
      .getByRole("status")
      .filter({ hasText: "Draft version saved for review." }),
  ).toBeVisible();
  const catalog = await (
    await page.request.get("/api/caregiver/catalog?kind=source")
  ).json();
  expect(
    catalog.versions.filter((r: { title: string }) =>
      r.title.startsWith(title),
    ),
  ).toHaveLength(2);
  await page.getByRole("button", { name: "Import", exact: true }).click();
  await page.getByLabel("Source file", { exact: true }).setInputFiles({
    name: "seeds.md",
    mimeType: "text/markdown",
    buffer: Buffer.from(
      "# Seeds\nSeeds need water and a suitable place to grow.",
    ),
  });
  await page.getByRole("textbox", { name: "Source details", exact: true }).fill(
    JSON.stringify({
      title: "Imported seeds",
      domain: "reading",
      publisher: "Synthetic author",
      usage_status: "owned",
      visibility: "household",
      contains_child_data: false,
      skills: ["recall"],
      activity_ids: [],
    }),
  );
  await page
    .getByRole("button", { name: "Import source", exact: true })
    .click();
  await expect(
    page.getByRole("status").filter({ hasText: "Import queued." }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Operations", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Source import", exact: true }).first(),
  ).toBeVisible();
  await page.screenshot({
    path: `.local/browser-results/catalog-${test.info().project.name}.png`,
    fullPage: true,
  });
  await parentTool(page, "Advanced operations");
  await page
    .getByRole("button", { name: "Run local evaluation fixtures" })
    .click();
  await expect(
    page
      .getByRole("status")
      .filter({ hasText: "Local fixture evaluation completed." }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Queue live provider evaluation" }),
  ).toBeDisabled();
});

test("a profile switch in another tab closes the former session view", async ({
  page,
  context,
}) => {
  await login(page);
  const original = (await page.request.get("/api/me")).headers()[
    "x-relay-session"
  ];
  expect(original).toBeTruthy();
  const sibling = await context.newPage();
  await sibling.goto("/");
  await sibling.getByRole("button", { name: "R River Open my space" }).click();
  await expect(
    sibling.getByRole("heading", { name: "Good to see you, River." }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Welcome to your relay." }),
  ).toBeVisible();
  const csrf = (await (await page.request.get("/api/auth/csrf")).json())
    .csrf_token;
  const stale = await page.request.post("/api/wishlist", {
    headers: {
      "x-csrftoken": csrf,
      Origin: "http://127.0.0.1:3100",
      "X-Relay-Session": original,
    },
    data: { title: "Former tab must not create this wish" },
  });
  expect(stale.status()).toBe(409);
  expect(
    (await (await sibling.request.get("/api/wishlist")).json()).items.some(
      (item: { title: string }) =>
        item.title === "Former tab must not create this wish",
    ),
  ).toBe(false);
  await sibling.close();
});
