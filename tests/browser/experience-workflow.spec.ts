import { expect, test, type Page } from "@playwright/test";
import { parentTool } from "./parent-navigation";

test("a parent resumes a persisted plan review and it guides the child's Today view", async ({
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
  await expect(
    page.getByRole("heading", { name: "Whose space are we opening?" }),
  ).toBeVisible();
  const csrf = (await (await page.request.get("/api/auth/csrf")).json())
    .csrf_token;
  const headers = { Origin: "http://127.0.0.1:3100", "x-csrftoken": csrf };
  const profileName = `Workflow learner ${test.info().project.name}`;
  const childResponse = await page.request.post("/api/children", {
    headers,
    data: { display_name: profileName },
  });
  expect(childResponse.ok(), await childResponse.text()).toBeTruthy();
  const { id } = await childResponse.json();
  const title = "Pack the sketchbook";
  const routineResponse = await page.request.post("/api/caregiver/items", {
    headers,
    data: {
      kind: "routine",
      child_id: id,
      title,
      payload: {
        weekdays: [0, 1, 2, 3, 4, 5, 6],
        reminder_time: "00:00",
        points: 0,
      },
    },
  });
  expect(routineResponse.ok(), await routineResponse.text()).toBeTruthy();
  await page.goto(`/parent/plan/family?child=${id}`);
  const studio = page.getByRole("region", { name: "Caregiver workflows" });
  await studio.getByLabel("What should it help with?").fill(title);
  await studio.getByRole("button", { name: "Prepare for review" }).click();
  const proposed = studio.getByRole("article").filter({ hasText: title });
  await expect(
    proposed.getByText("Awaiting review", { exact: true }),
  ).toBeVisible();
  await page.reload();
  await expect(
    proposed.getByText("Awaiting review", { exact: true }),
  ).toBeVisible();
  await proposed.getByText("Workflow steps", { exact: true }).click();
  await expect(
    proposed.getByText("Read approved sources", { exact: true }),
  ).toBeVisible();
  await proposed.getByRole("button", { name: "Save plan for Today" }).click();
  await expect(proposed.getByText("Applied", { exact: true })).toBeVisible();
  await parentTool(page, "Family space");
  await page
    .getByRole("button", { name: new RegExp(profileName + " Open my space") })
    .click();
  await expect(
    page
      .getByRole("region", { name: "A next step" })
      .getByRole("heading", { name: title }),
  ).toBeVisible();
});

async function childNavigation(page: Page, name: string) {
  const destination = page.getByRole("button", { name, exact: true });
  const menu = page.getByRole("button", {
    name: "Open navigation",
    exact: true,
  });
  await destination.or(menu).first().waitFor({ state: "visible" });
  if (await menu.isVisible()) await menu.click();
  await destination.click();
}

test("a reviewed story proposal stays private until the caregiver approves its saved draft", async ({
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

  const csrf = (await (await page.request.get("/api/auth/csrf")).json())
    .csrf_token;
  const headers = { Origin: "http://127.0.0.1:3100", "x-csrftoken": csrf };
  const profileName = `Story workflow learner ${testInfo.project.name}`;
  const profile = await page.request.post("/api/children", {
    headers,
    data: { display_name: profileName },
  });
  expect(profile.ok(), await profile.text()).toBeTruthy();
  const { id: childId } = await profile.json();
  const sourceTitle = `Origami lantern workshop ${testInfo.project.name}`;
  const draftTitle = `Adapted from ${sourceTitle}`;
  const reflection =
    "Asking gives you a chance to learn which fold comes next.";
  const fixture = await page.request.post("/api/caregiver/catalog", {
    headers,
    data: {
      kind: "social_story",
      title: sourceTitle,
      payload: {
        situation:
          "The group is folding paper lanterns. You missed the first instruction.",
        example: "You can watch a fold or ask someone to show it again.",
        choices: [
          { id: "ask", label: "Ask to see the fold", response: reflection },
          {
            id: "watch",
            label: "Watch one fold first",
            response: "Watching can help you find a place to start.",
          },
        ],
      },
    },
  });
  expect(fixture.ok(), await fixture.text()).toBeTruthy();
  const source = await fixture.json();
  const approved = await page.request.post(
    `/api/caregiver/catalog/${source.id}/publish`,
    {
      headers,
      data: {
        decision: "approved",
        payload_hash: source.payload_hash,
        reason: "Reviewed the original workshop story.",
      },
    },
  );
  expect(approved.ok(), await approved.text()).toBeTruthy();

  await page.goto(`/parent/plan/family?child=${childId}`);
  const studio = page.getByRole("region", { name: "Caregiver workflows" });
  const kind = studio.getByRole("combobox", {
    name: "What would you like to prepare?",
  });
  await expect(
    kind.getByRole("option", { name: "Social story draft" }),
  ).toBeAttached();
  await kind.selectOption("story_draft");
  await studio.getByLabel("What should it help with?").fill(sourceTitle);
  await studio.getByRole("button", { name: "Prepare for review" }).click();
  const proposal = studio.getByRole("article").filter({
    has: page.getByRole("heading", { name: draftTitle, exact: true }),
  });
  await expect(
    proposal.getByText("Awaiting review", { exact: true }),
  ).toBeVisible();
  await page.reload();
  await expect(
    proposal.getByText("Awaiting review", { exact: true }),
  ).toBeVisible();
  await expect(
    proposal.getByText(`Approved source story: ${sourceTitle}`),
  ).toBeVisible();
  await proposal
    .getByRole("button", { name: "Save private draft", exact: true })
    .click();
  await expect(proposal.getByText("Applied", { exact: true })).toBeVisible();

  async function openStoryLibrary() {
    await parentTool(page, "Catalog studio");
    await page
      .getByRole("button", { name: "Social stories", exact: true })
      .click();
    return page.getByRole("combobox", { name: "Story version", exact: true });
  }
  const versions = await openStoryLibrary();
  const pending = versions.getByRole("option", {
    name: new RegExp(`^${draftTitle} · Pending review`),
  });
  await expect(pending).toBeAttached();
  const draftId = (await pending.getAttribute("value"))!;

  async function openChildStories() {
    await parentTool(page, "Family space");
    await page
      .getByRole("button", { name: new RegExp(`${profileName} Open my space`) })
      .click();
    await childNavigation(page, "My Space");
    await page.getByRole("tab", { name: "Help & Talk", exact: true }).click();
    const stories = page.getByRole("region", {
      name: "Practice a social story",
    });
    await expect(
      stories.getByRole("button", { name: sourceTitle, exact: true }),
    ).toBeVisible();
    return stories;
  }
  const unapprovedStories = await openChildStories();
  await expect(
    unapprovedStories.getByRole("button", { name: draftTitle, exact: true }),
  ).toHaveCount(0);

  await childNavigation(page, "Parent access");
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
  await (await openStoryLibrary()).selectOption(draftId);
  await expect(
    page.getByRole("heading", { name: `Review ${draftTitle}`, exact: true }),
  ).toBeVisible();
  await page
    .getByRole("textbox", { name: "Story review note" })
    .fill("Reviewed the exact draft for this child.");
  await page
    .getByRole("button", { name: "Approve story version", exact: true })
    .click();
  await expect(
    page.getByRole("status").filter({ hasText: "Story approved." }),
  ).toBeVisible();

  const stories = await openChildStories();
  await stories.getByRole("button", { name: draftTitle, exact: true }).click();
  await expect(stories.getByText(reflection, { exact: true })).toHaveCount(0);
  await stories
    .getByRole("button", { name: "Ask to see the fold", exact: true })
    .click();
  await expect(stories.getByText(reflection, { exact: true })).toBeVisible();
  await stories
    .getByRole("button", { name: "Finish story", exact: true })
    .click();
  await expect(
    stories.getByText("Story finished.", { exact: true }),
  ).toBeVisible();
});
