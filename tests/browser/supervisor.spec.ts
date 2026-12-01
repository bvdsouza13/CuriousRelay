import { expect, test, type Page } from "@playwright/test";
import { parentTool } from "./parent-navigation";

async function family(page: Page) {
  await page.goto("/");
  await page
    .getByLabel("Email address", { exact: true })
    .fill(`supervisor-${process.env.RELAY_BROWSER_EMAIL!}`);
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
  const name = `Relay learner ${test.info().project.name} ${Date.now()}`;
  const response = await page.request.post("/api/children", {
    headers,
    data: { display_name: name },
  });
  expect(response.ok(), await response.text()).toBeTruthy();
  const { id } = await response.json();
  const routine = await page.request.post("/api/caregiver/items", {
    headers,
    data: {
      kind: "routine",
      child_id: id,
      title: "Prepare the art notebook",
      payload: {
        weekdays: [0, 1, 2, 3, 4, 5, 6],
        reminder_time: "00:00",
        points: 0,
      },
    },
  });
  expect(routine.ok(), await routine.text()).toBeTruthy();
  await page.goto(`/parent/plan/family?child=${id}`);
  return {
    id,
    name,
    headers,
    studio: page.getByRole("region", { name: "Plan with Relay" }),
  };
}

test("Relay retains a request, clarifies, resumes after reload, and applies an exact edited plan", async ({
  page,
}) => {
  const { id, name, studio } = await family(page);
  await studio
    .getByLabel("What would you like Relay to plan?")
    .fill("Help me choose something for today");
  await studio
    .getByRole("button", { name: "Ask Relay to plan", exact: true })
    .click();
  const run = studio.getByRole("article").first();
  await expect(run.getByText("Awaiting input", { exact: true })).toBeVisible();
  await run
    .getByLabel("Answer Relay")
    .fill("Routines, please. Prepare the art notebook.");
  await run.getByRole("button", { name: "Send to Relay" }).click();
  await expect(run.getByText("Awaiting review", { exact: true })).toBeVisible();
  await page.reload();
  await expect(run.getByText("Awaiting review", { exact: true })).toBeVisible();
  await expect(run.getByText(/Duration unknown/).first()).toBeVisible();
  const parentUrl = page.url();
  await run
    .getByText("View source: Prepare the art notebook", { exact: true })
    .click();
  await expect(
    run.getByText(
      "Monday, Tuesday, Wednesday, Thursday, Friday, Saturday, Sunday",
      { exact: true },
    ),
  ).toBeVisible();
  await expect(page).toHaveURL(parentUrl);
  await run
    .getByLabel("Your estimated minutes for Prepare the art notebook")
    .fill("5");
  await expect(
    run.getByRole("button", { name: "Approve these changes" }),
  ).toHaveCount(0);
  await run
    .getByLabel("Also create a daily routine from Prepare the art notebook")
    .check();
  await run
    .getByLabel("Routine title for Prepare the art notebook")
    .fill("Relay notebook rhythm");
  await run.getByRole("button", { name: "Save edits for review" }).click();
  await expect(
    run.getByText(/5 minutes including any parent estimates/),
  ).toBeVisible();
  await expect(
    run.getByRole("checkbox", { name: /Add a routine.*Relay notebook rhythm/ }),
  ).toHaveAccessibleName(
    /Relay notebook rhythm.*Monday, Tuesday, Wednesday, Thursday, Friday, Saturday, Sunday.*0 points/,
  );
  await run.getByRole("button", { name: "Approve these changes" }).click();
  await expect(run.getByText("Applied", { exact: true })).toBeVisible();
  await expect(
    run.getByText("Parent estimate: 5 minutes", { exact: true }),
  ).toBeVisible();
  const routines = await (
    await page.request.get("/api/caregiver/items?kind=routine")
  ).json();
  expect(
    routines.items.filter(
      (item: { child_id: string; title: string }) =>
        item.child_id === id && item.title === "Relay notebook rhythm",
    ),
  ).toMatchObject([{ points: 0 }]);
  await parentTool(page, "Family space");
  await page
    .getByRole("button", { name: new RegExp(`${name} Open my space`) })
    .click();
  await expect(
    page
      .getByRole("region", { name: "A next step" })
      .getByRole("heading", { name: "Prepare the art notebook" }),
  ).toBeVisible();
  const denied = await page.request.get(
    `/api/agents/supervisor/runs?child_id=${id}`,
  );
  expect(denied.status()).toBe(403);
});

test("Relay shows mixed specialist work and reflows with keyboard input at phone and tablet sizes", async ({
  page,
}) => {
  const { id, headers, studio } = await family(page);
  for (const kind of ["passage", "drill"]) {
    const catalog = await (
      await page.request.get(`/api/caregiver/catalog?kind=${kind}`)
    ).json();
    const template = catalog.versions[0].payload;
    const payload =
      kind === "passage"
        ? {
            ...template,
            age_min: 7,
            age_max: 10,
            challenge: 1,
            grade_min: null,
            grade_max: null,
            strategy_version_ids: [],
            questions: template.questions.map((question: object) => ({
              ...question,
              skill: "recall",
              permitted_visual_ids: [],
            })),
          }
        : {
            ...template,
            skills: ["close_control"],
            duration_minutes: 6,
            required_equipment: ["ball"],
            equipment_counts: { ball: 1 },
            allowed_locations: ["outdoor"],
            space_m2: 10,
            difficulty: 1,
            age_min: 7,
            age_max: 10,
            min_participants: 1,
            max_participants: 1,
          };
    const created = await page.request.post("/api/caregiver/catalog", {
      headers,
      data: {
        kind,
        title: `Relay ${kind} ${test.info().project.name}`,
        payload,
      },
    });
    expect(created.ok(), await created.text()).toBeTruthy();
    const source = await created.json();
    const approved = await page.request.post(
      `/api/caregiver/catalog/${source.id}/publish`,
      {
        headers,
        data: {
          decision: "approved",
          payload_hash: source.payload_hash,
          reason: "Reviewed synthetic Relay fixture.",
        },
      },
    );
    expect(approved.ok(), await approved.text()).toBeTruthy();
  }
  await studio
    .getByLabel("What would you like Relay to plan?")
    .fill("Reading and soccer practice today");
  await studio.getByLabel("Reading", { exact: true }).check();
  await studio.getByLabel("Soccer", { exact: true }).check();
  await studio.getByLabel("Available equipment").fill("ball");
  await studio
    .getByRole("button", { name: "Ask Relay to plan", exact: true })
    .click();
  const run = studio.getByRole("article").first();
  await expect(run.getByText("Awaiting review", { exact: true })).toBeVisible();
  await run.getByText("Specialists and steps", { exact: true }).click();
  await expect(
    run.locator("details").filter({ hasText: "Specialists and steps" }),
  ).toContainText("Reading");
  await expect(
    run.locator("details").filter({ hasText: "Specialists and steps" }),
  ).toContainText("Soccer");
  await expect(
    run.getByText("This preview is incomplete", { exact: true }),
  ).toHaveCount(0);
  await expect(
    run.getByRole("button", { name: "Approve these changes" }),
  ).toBeEnabled();
  for (const [width, height] of [
    [390, 844],
    [810, 1080],
    [1080, 810],
  ]) {
    await page.setViewportSize({ width, height });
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
      path: `.local/design-review/${test.info().project.name}/supervisor-${width}.png`,
      fullPage: true,
    });
  }
  const input = studio.getByLabel("What would you like Relay to plan?");
  await input.focus();
  await page.keyboard.press("Tab");
  await expect(studio.getByLabel("Time available in minutes")).toBeFocused();
  await run.getByRole("button", { name: "Approve these changes" }).click();
  await expect(run.getByText("Applied", { exact: true })).toBeVisible();
  const saved = await (
    await page.request.get(`/api/agents/supervisor/runs?child_id=${id}`)
  ).json();
  expect(saved.runs[0].preview.effects[0].candidate_ids).toHaveLength(2);
});

test("Relay preserves form input after a network failure and can cancel persisted work", async ({
  page,
}) => {
  const { studio } = await family(page);
  const goal = "Prepare a routine for today";
  await studio.getByLabel("What would you like Relay to plan?").fill(goal);
  await page.route(
    "**/api/agents/supervisor/runs",
    (route) => route.abort("failed"),
    { times: 1 },
  );
  await studio
    .getByRole("button", { name: "Ask Relay to plan", exact: true })
    .click();
  await expect(studio.getByRole("alert")).toBeVisible();
  await expect(
    studio.getByLabel("What would you like Relay to plan?"),
  ).toHaveValue(goal);
  await studio
    .getByRole("button", { name: "Ask Relay to plan", exact: true })
    .click();
  const run = studio.getByRole("article").first();
  await expect(run.getByText("Awaiting review", { exact: true })).toBeVisible();
  await run.getByRole("button", { name: "Cancel this plan" }).click();
  await expect(run.getByText("Cancelled", { exact: true })).toBeVisible();
  await page.reload();
  await expect(run.getByText("Cancelled", { exact: true })).toBeVisible();
});

test("Relay makes an empty constrained result explicit and lets a parent reject it", async ({
  page,
}) => {
  const { studio } = await family(page);
  await studio
    .getByLabel("What would you like Relay to plan?")
    .fill("Soccer practice");
  await studio.getByLabel("Soccer", { exact: true }).check();
  await studio.getByLabel("Available equipment").fill("none");
  await studio
    .getByRole("button", { name: "Ask Relay to plan", exact: true })
    .click();
  const run = studio.getByRole("article").first();
  await expect(run.getByText("Awaiting review", { exact: true })).toBeVisible();
  await expect(
    run.getByText("This preview is incomplete", { exact: true }),
  ).toBeVisible();
  await expect(
    run.getByRole("button", { name: "Approve these changes" }),
  ).toBeDisabled();
  await run.getByRole("button", { name: "Reject preview" }).click();
  await expect(run.getByText("Rejected", { exact: true })).toBeVisible();
});

test("Relay creates a private story draft that requires a separate publication review", async ({
  page,
}) => {
  const { id, name, headers, studio } = await family(page);
  const sourceTitle = `Relay workshop story ${test.info().project.name}`;
  const created = await page.request.post("/api/caregiver/catalog", {
    headers,
    data: {
      kind: "social_story",
      title: sourceTitle,
      payload: {
        situation: "You missed a paper-folding instruction.",
        example: "You can ask to see the fold again.",
        choices: [
          {
            id: "ask",
            label: "Ask for help",
            response: "Asking helps you find the next step.",
          },
          {
            id: "watch",
            label: "Watch a fold",
            response: "You can take your time.",
          },
        ],
      },
    },
  });
  expect(created.ok(), await created.text()).toBeTruthy();
  const source = await created.json();
  const published = await page.request.post(
    `/api/caregiver/catalog/${source.id}/publish`,
    {
      headers,
      data: {
        decision: "approved",
        payload_hash: source.payload_hash,
        reason: "Reviewed original workshop story.",
      },
    },
  );
  expect(published.ok(), await published.text()).toBeTruthy();
  await studio
    .getByLabel("What would you like Relay to plan?")
    .fill(`Prepare a social story from ${sourceTitle}`);
  await studio.getByLabel("Social stories", { exact: true }).check();
  await studio
    .getByRole("button", { name: "Ask Relay to plan", exact: true })
    .click();
  const run = studio.getByRole("article").first();
  await expect(run.getByText("Awaiting review", { exact: true })).toBeVisible();
  await expect(
    run.getByText(/Drafts stay private in the library/),
  ).toBeVisible();
  await expect(run.getByLabel(/Your estimated minutes for/)).toHaveCount(0);
  const draftSource = run.getByRole("checkbox", {
    name: sourceTitle,
    exact: true,
  });
  await draftSource.focus();
  await page.keyboard.press("Space");
  await expect(draftSource).toBeFocused();
  await expect(draftSource).not.toBeChecked();
  await page.keyboard.press("Space");
  await expect(draftSource).toBeFocused();
  await expect(draftSource).toBeChecked();
  await run.getByRole("button", { name: "Save edits for review" }).click();
  await expect(
    run.getByRole("button", { name: "Approve these changes" }),
  ).toBeEnabled();
  const parentUrl = page.url();
  await run.getByText(`View source: ${sourceTitle}`, { exact: true }).click();
  await expect(
    run.getByText("You missed a paper-folding instruction.", { exact: true }),
  ).toBeVisible();
  await expect(
    run.getByText("You can ask to see the fold again.", { exact: true }),
  ).toBeVisible();
  await expect(page).toHaveURL(parentUrl);
  await run.getByRole("button", { name: "Approve these changes" }).click();
  await expect(run.getByText("Applied", { exact: true })).toBeVisible();
  await expect(run.getByText(/Private story draft created/)).toBeVisible();
  await expect(run.getByText(/Today is ready/)).toHaveCount(0);
  const runs = await (
    await page.request.get(`/api/agents/supervisor/runs?child_id=${id}`)
  ).json();
  const draftId = runs.runs[0].result_ids[0];
  const catalog = await (
    await page.request.get("/api/caregiver/catalog?kind=social_story")
  ).json();
  const draft = catalog.versions.find(
    (item: { id: string }) => item.id === draftId,
  );
  expect(draft.status).toBe("pending_review");
  expect(draft.payload.source_story_version_id).toBe(source.id);
  await parentTool(page, "Family space");
  await page
    .getByRole("button", { name: new RegExp(`${name} Open my space`) })
    .click();
  const childStories = await (
    await page.request.get("/api/social/stories")
  ).json();
  expect(JSON.stringify(childStories)).not.toContain(draftId);
});

test("Relay saves a new routine without Today or a previously entered estimate", async ({
  page,
}) => {
  const { id, studio } = await family(page);
  const goal = "Prepare a routine for today";
  await studio.getByLabel("What would you like Relay to plan?").fill(goal);
  await studio.getByRole("button", { name: "Ask Relay to plan" }).click();
  const run = studio.getByRole("article").first();
  await expect(run.getByText("Awaiting review", { exact: true })).toBeVisible();
  const title = "Prepare the art notebook";
  const activity = run.getByRole("checkbox", { name: title, exact: true });
  const otherActivities = run.getByText("Other eligible activities", {
    exact: true,
  });
  await otherActivities.click();
  await activity.focus();
  await page.keyboard.press("Space");
  const restore = run.getByRole("checkbox", { name: title, exact: true });
  await expect(restore).toBeFocused();
  await page.keyboard.press("Space");
  await expect(activity).toBeFocused();
  await expect(activity).toBeChecked();
  await run.getByLabel(`Your estimated minutes for ${title}`).fill("9");
  await run.getByLabel(`Also create a daily routine from ${title}`).check();
  await run
    .getByLabel(`Routine title for ${title}`)
    .fill("Notebook setup only");
  await run.getByLabel("Save to Today", { exact: true }).uncheck();
  await expect(run.getByLabel(/Your estimated minutes for/)).toHaveCount(0);
  await expect(
    run.getByText(/No activities scheduled for Today/),
  ).toBeVisible();
  const save = run.getByRole("button", { name: "Save edits for review" });
  await expect(save).toBeEnabled();
  await save.focus();
  await page.keyboard.press("Enter");
  await expect(
    run.getByRole("button", { name: "Approve these changes" }),
  ).toBeEnabled();
  await expect(run.getByRole("heading", { name: goal })).toBeFocused();
  const runs = await (
    await page.request.get(`/api/agents/supervisor/runs?child_id=${id}`)
  ).json();
  expect(runs.runs[0].preview.effects).toMatchObject([
    { kind: "add_routine", title: "Notebook setup only" },
  ]);
  expect(runs.runs[0].preview.allocations).toEqual({});
  await run.getByRole("button", { name: "Approve these changes" }).click();
  await expect(
    run.getByText(/Added routine: Notebook setup only/),
  ).toBeVisible();
  await expect(run.getByText(/Today is ready/)).toHaveCount(0);
});

test("Relay completes slow active polls and labels pending planning accurately", async ({
  page,
}) => {
  const { id, studio } = await family(page);
  let activePolls = 0;
  let created = false;
  let showFailure = false;
  await page.route("**/api/agents/supervisor/runs", async (route) => {
    const upstream = await route.fetch();
    created = upstream.ok();
    await route.fulfill({ response: upstream });
  });
  await page.route(
    `**/api/agents/supervisor/runs?child_id=${id}`,
    async (route) => {
      if (!created) {
        await route.continue();
        return;
      }
      const poll = ++activePolls;
      const upstream = await route.fetch();
      const body = await upstream.json();
      if (poll === 1 || showFailure) {
        body.runs = body.runs.map((row: object) => ({
          ...row,
          status: showFailure ? "failed" : "queued",
          preview: null,
          question: null,
        }));
      }
      // Hold the real status response past the recurring poll interval.
      if (!showFailure) {
        await new Promise((resolve) => setTimeout(resolve, 2200));
      }
      await route.fulfill({ response: upstream, json: body });
    },
  );
  await studio
    .getByLabel("What would you like Relay to plan?")
    .fill("Prepare a routine for today");
  await studio.getByRole("button", { name: "Ask Relay to plan" }).click();
  const run = studio.getByRole("article").first();
  await expect(run.getByText("Queued", { exact: true })).toBeVisible();
  await expect(run.getByText(/Planning mode pending/)).toBeVisible();
  await expect(run.getByText(/Planned using local rules/)).toHaveCount(0);
  await expect(run.getByText("Awaiting review", { exact: true })).toBeVisible();
  expect(activePolls).toBeGreaterThanOrEqual(2);

  showFailure = true;
  await page.reload();
  await expect(run.getByText("Failed", { exact: true })).toBeVisible();
  await expect(
    run.getByRole("button", { name: "Cancel this plan" }),
  ).toHaveCount(0);
});

test("Relay reloads a stale preview from a second tab and preserves local edits", async ({
  page,
  context,
}) => {
  const { id, headers, studio } = await family(page);
  const goal = "Prepare a routine for today";
  await studio.getByLabel("What would you like Relay to plan?").fill(goal);
  await studio.getByRole("button", { name: "Ask Relay to plan" }).click();
  const run = studio.getByRole("article").first();
  await expect(run.getByText("Awaiting review", { exact: true })).toBeVisible();
  const other = await context.newPage();
  await other.goto(page.url());
  const otherRun = other
    .getByRole("region", { name: "Plan with Relay" })
    .getByRole("article")
    .first();
  await expect(
    otherRun.getByText("Awaiting review", { exact: true }),
  ).toBeVisible();
  const sourceTitle = "Prepare the art notebook";
  const estimate = run.getByLabel(`Your estimated minutes for ${sourceTitle}`);
  await estimate.fill("12");

  const { runs } = await (
    await page.request.get(`/api/agents/supervisor/runs?child_id=${id}`)
  ).json();
  const candidateId = runs[0].preview.candidates.find(
    (candidate: { title: string }) => candidate.title === sourceTitle,
  ).id;
  const changed = await other.request.patch(
    `/api/caregiver/items/${candidateId}`,
    {
      headers,
      data: {
        payload: {
          weekdays: [0, 1, 2, 3, 4, 5, 6],
          reminder_time: "00:00",
          points: 4,
        },
      },
    },
  );
  expect(changed.ok(), await changed.text()).toBeTruthy();
  await otherRun
    .getByLabel("Refine this request")
    .fill("Keep the art notebook routine");
  await otherRun.getByRole("button", { name: "Send to Relay" }).click();
  await expect(otherRun.getByText(/Revision 2/)).toBeVisible();
  await expect(
    otherRun.getByText("Awaiting review", { exact: true }),
  ).toBeVisible();

  const sourceLabel = `View source: ${sourceTitle}`;
  const staleSource = page.waitForResponse((response) =>
    response.url().includes(`/sources/${candidateId}?`),
  );
  await run.getByText(sourceLabel, { exact: true }).click();
  expect((await staleSource).status()).toBe(409);
  await expect(
    run.getByText("Refresh the current preview before viewing its source.", {
      exact: true,
    }),
  ).toBeVisible();
  await expect(run.getByText("4 points", { exact: true })).toHaveCount(0);
  await otherRun.getByText(sourceLabel, { exact: true }).click();
  await expect(otherRun.getByText("4 points", { exact: true })).toBeVisible();

  await otherRun
    .getByLabel(`Also create a daily routine from ${sourceTitle}`)
    .check();
  await otherRun
    .getByLabel(`Routine title for ${sourceTitle}`)
    .fill("Routine saved in the second tab");
  await otherRun.getByRole("button", { name: "Save edits for review" }).click();
  await expect(
    otherRun.getByRole("checkbox", {
      name: /Add a routine.*Routine saved in the second tab/,
    }),
  ).toBeVisible();

  const conflict = page.waitForResponse(
    (response) =>
      response.url().endsWith("/preview") && response.status() === 409,
  );
  const save = run.getByRole("button", { name: "Save edits for review" });
  await save.click();
  await conflict;
  await expect(estimate).toHaveValue("12");
  await run.getByRole("button", { name: "Load current preview" }).click();
  const routine = run.getByRole("checkbox", {
    name: /Add a routine.*Routine saved in the second tab/,
  });
  await expect(routine).toBeChecked();
  await expect(estimate).toHaveValue("12");
  await save.click();
  await expect(
    run.getByRole("button", { name: "Approve these changes" }),
  ).toBeEnabled();
  await expect(routine).toBeChecked();
  await expect(estimate).toHaveValue("12");

  await other.reload();
  await expect(
    otherRun.getByLabel(`Your estimated minutes for ${sourceTitle}`),
  ).toHaveValue("12");
  await otherRun.getByRole("button", { name: "Approve these changes" }).click();
  await expect(otherRun.getByText("Applied", { exact: true })).toBeVisible();
  await studio
    .getByLabel("What would you like Relay to plan?")
    .fill("Plan a morning routine");
  await studio.getByRole("button", { name: "Ask Relay to plan" }).click();
  await expect(
    studio
      .getByRole("article")
      .filter({ has: page.getByRole("heading", { name: goal, exact: true }) })
      .getByText("Applied", { exact: true }),
  ).toBeVisible();
});
