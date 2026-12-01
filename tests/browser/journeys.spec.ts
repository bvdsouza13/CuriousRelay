import { parentTool } from "./parent-navigation";
import { test, expect, type Page } from "@playwright/test";

async function caregiverSignIn(page: Page) {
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
async function childSignIn(page: Page) {
  await caregiverSignIn(page);
  await page.getByRole("button", { name: "R River Open my space" }).click();
  await expect(
    page.getByRole("heading", { name: "Good to see you, River." }),
  ).toBeVisible();
}
async function nav(page: Page, name: string) {
  const button = page.getByRole("button", { name, exact: true });
  const open=page.getByRole("button",{name:"Open navigation",exact:true});
  await button.or(open).first().waitFor({state:"visible"});
  if(await open.isVisible())await open.click();
  await button.click();
}
async function caregiverReturn(page: Page) {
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
  await expect(
    page.getByLabel("Selected child", { exact: true }).locator("option:checked"),
  ).toHaveText("River");
}

test("authentic sign-in, child privilege drop, journal explicit save, caregiver reauthentication", async ({
  page,
}) => {
  await caregiverSignIn(page);
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({
    path: `.local/browser-results/caregiver-${test.info().project.name}.png`,
    fullPage: true,
  });
  await page.getByRole("button", { name: "R River Open my space" }).click();
  await expect(
    page.getByRole("heading", { name: "Good to see you, River." }),
  ).toBeVisible();
  await expect(page.locator(".points-pill")).toBeVisible();
  await expect(page.locator(".coach-progress").first()).toBeVisible();
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({
    path: `.local/browser-results/today-${test.info().project.name}.png`,
    fullPage: true,
  });
  const protectedSettings = await page.request.get("/api/settings");
  expect(protectedSettings.status()).toBe(403);
  await nav(page, "My Space");
  await expect(
    page.getByRole("heading", { name: "A little space for your thoughts." }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Record my words" }),
  ).toBeDisabled();
  const entry = `I made a paper bridge today. Browser ${test.info().project.name}.`;
  await page.getByLabel("Your words", { exact: true }).fill(entry);
  const before = await page.request.get("/api/journal");
  expect(
    (await before.json()).entries.some(
      (item: { text: string }) => item.text === entry,
    ),
  ).toBe(false);
  await page.getByRole("button", { name: "Save entry", exact: true }).click();
  await expect(
    page
      .getByRole("status")
      .filter({ hasText: "Your journal entry is saved." }),
  ).toBeVisible();
  await expect(page.getByText(entry, { exact: true })).toBeVisible();
  await caregiverReturn(page);
  await parentTool(page, "Journals");
  await page
    .getByLabel("Selected child", { exact: true })
    .selectOption({ label: "River" });
  await expect(page.getByText(entry, { exact: true })).toBeVisible();
  await page
    .getByLabel("Selected child", { exact: true })
    .selectOption({ label: "Sky" });
  await expect(page.getByText(entry, { exact: true })).toHaveCount(0);
  await nav(page, "Sign out");
  await expect(
    page.getByRole("heading", { name: "Welcome to your relay." }),
  ).toBeVisible();
  expect((await page.request.get("/api/me")).status()).toBe(401);
});

test("independent coaches record reading and require caregiver soccer confirmation", async ({
  page,
}) => {
  await childSignIn(page);
  await page.getByRole("button", { name: /Reading Coach/ }).click();
  await page.getByRole("article").filter({ has: page.getByRole("heading", { name: "The Quiet Ball", exact: true }) }).getByRole("button", { name: "Read this passage" }).click();
  await expect(page.getByText("Question 1 of 3")).toBeVisible();
  await page.getByRole("button", { name: "I’d like a hint" }).click();
  await page.getByRole("radio").first().check();
  await page.getByRole("button", { name: "Submit my answer" }).click();
  await page.getByRole("button", { name: "Next question" }).click();
  await page.getByRole("button", { name: "Skip this question" }).click();
  await page.getByRole("button", { name: "Next question" }).click();
  await page.getByRole("button", { name: "Skip this question" }).click();
  await page.getByRole("button", { name: "Finish reading" }).click();
  await expect(
    page.getByRole("heading", { name: "Time to turn the page." }),
  ).toBeVisible();
  await nav(page, "Coaches");
  await page.getByRole("button", { name: /Soccer Coach/ }).click();
  await page.getByLabel("A skill to practice").selectOption("close_control");
  await page.getByLabel("Time available (minutes)").fill("20");
  await page.getByLabel("Clear area (square metres)").fill("100");
  await page.getByLabel("Practice challenge").selectOption("3");
  await page.getByRole("checkbox", { name: "Cones", exact: true }).check();
  await page
    .getByRole("button", { name: "Find my practice", exact: true })
    .click();
  await page.getByRole("button", { name: "See this practice" }).first().click();
  await page
    .getByRole("button", { name: "I practiced · ask for confirmation" })
    .click();
  await expect(
    page.getByRole("status").filter({ hasText: "Ask your caregiver" }),
  ).toBeVisible();
  await caregiverReturn(page);
  await parentTool(page, "Practice & rewards");
  await page
    .getByRole("button", { name: "Confirm physical practice" })
    .first()
    .click();
  await expect(
    page.getByText("Confirmed", { exact: true }).first(),
  ).toBeVisible();
  await parentTool(page, "Practice notes");
  await page
    .getByLabel("Selected child", { exact: true })
    .selectOption({ label: "River" });
  await page
    .getByRole("button", { name: "Add caregiver review", exact: true })
    .first()
    .click();
  const reason = `Caregiver reviewed the original answer in context ${test.info().project.name}.`;
  await page
    .getByLabel("Reason and evidence for this review", { exact: true })
    .fill(reason);
  await page
    .getByRole("button", { name: "Append caregiver review", exact: true })
    .click();
  await expect(page.getByText(reason, { exact: true })).toBeVisible();
  await expect(
    page.getByText(/Original recorded result:/).first(),
  ).toBeVisible();
  await page
    .getByRole("tab", { name: "Soccer observations", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Add a practice observation", exact: true })
    .first()
    .click();
  const observation = `I observed controlled touches in clear space ${test.info().project.name}.`;
  await page
    .getByLabel("What you observed and the practice context", { exact: true })
    .fill(observation);
  await page
    .getByRole("button", { name: "Append observation", exact: true })
    .click();
  await expect(page.getByText(observation, { exact: true })).toBeVisible();
  await page
    .getByLabel("Selected child", { exact: true })
    .selectOption({ label: "Sky" });
  await expect(page.getByText(observation, { exact: true })).toHaveCount(0);
});

test("the public shell has no pretend session when the service is unavailable", async ({
  page,
}) => {
  await page.route("**/api/me", (route) => route.abort("failed"));
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Welcome to your relay." }),
  ).toBeVisible();
  await expect(
    page.getByRole("alert").filter({ hasText: "could not be reached" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: /Good to see you/ }),
  ).toHaveCount(0);
});

test("authorized captions can be corrected, reviewed, and synchronized with protected media", async ({
  page,
}) => {
  await caregiverSignIn(page);
  const lessons = await (await page.request.get("/api/lessons")).json();
  const fixture = lessons.items.find(
    (item: { title: string }) =>
      item.title === "Synthetic timing fixture (not instructional)",
  );
  expect(fixture).toBeTruthy();
  const title = `Browser caption review ${test.info().project.name}`;
  await parentTool(page, "Content review");
  await page.getByRole("button", { name: "Add authorized lesson" }).click();
  await page.getByLabel("Lesson title", { exact: true }).fill(title);
  await page
    .getByLabel("Rights and permitted use")
    .fill(
      "Original generated test tones owned by this test suite; authorized caption display.",
    );
  await page.getByLabel("Matching media duration (milliseconds)").fill("5000");
  await page
    .getByLabel("Protected media ID (optional)")
    .fill(fixture.media_url.split("/").at(-1));
  await page
    .getByLabel("Caption or transcript file", { exact: true })
    .setInputFiles({
      name: "tones.vtt",
      mimeType: "text/vtt",
      buffer: Buffer.from(
        "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\n[First test tone]\n\n00:00:03.000 --> 00:00:04.000\n[Second test tone]\n",
      ),
    });
  await page
    .getByRole("button", { name: "Add to review", exact: true })
    .click();
  const review = page
    .locator("article")
    .filter({ has: page.getByRole("heading", { name: title, exact: true }) });
  await expect(review).toBeVisible();
  await review.getByRole("button", { name: "Correct transcript cues" }).click();
  await review
    .getByLabel("Words in this cue")
    .first()
    .fill("[First test tone, 440 Hz]");
  await review
    .getByRole("button", { name: "Save as a new review version" })
    .click();
  await expect(
    review.getByText("[First test tone, 440 Hz]", { exact: true }),
  ).toBeVisible();
  await review
    .getByRole("checkbox", {
      name: "I have reviewed this exact version for suitability and accuracy.",
    })
    .check();
  await review.getByRole("button", { name: "Approve this version" }).click();
  await expect(review.getByText("Approved", { exact: true })).toBeVisible();
  await parentTool(page, "Family space");
  await page.getByRole("button", { name: "R River Open my space" }).click();
  await page.getByRole("button", { name: /Soccer Coach/ }).click();
  await page
    .locator("article")
    .filter({ has: page.getByRole("heading", { name: title, exact: true }) })
    .getByRole("button", { name: "Open lesson" })
    .click();
  const player = page.locator("video");
  await expect
    .poll(() => player.evaluate((video: HTMLVideoElement) => video.readyState))
    .toBeGreaterThan(0);
  expect(await player.evaluate((video: HTMLVideoElement) => video.paused)).toBe(
    true,
  );
  await page
    .getByRole("button", { name: "Jump to this instruction" })
    .nth(1)
    .click();
  await expect
    .poll(() => player.evaluate((video: HTMLVideoElement) => video.currentTime))
    .toBeGreaterThanOrEqual(3);
  await expect(page.locator(".transcript-cue.active")).toContainText(
    "Second test tone",
  );
  await player.evaluate((video: HTMLVideoElement) => {
    video.muted = true;
  });
  await page.getByRole("button", { name: "Replay this part" }).nth(1).click();
  if (test.info().project.name === "webkit-tablet") {
    // On this headless Mac, WebKit reports playing + fully buffered without advancing
    // either WAV or MP4 time. Exercise the real seek/timeupdate boundary; do not
    // report continuous WebKit playback or physical iPad verification from this.
    test.info().annotations.push({
      type: "limitation",
      description:
        "WebKit natural playback clock did not advance in this headless environment; seek, cue highlight, and end-boundary pause verified via actual media API.",
    });
    await expect
      .poll(() => player.evaluate((video: HTMLVideoElement) => video.paused))
      .toBe(false);
    await player.evaluate((video: HTMLVideoElement) => {
      video.currentTime = 4.05;
    });
  } else {
    await expect
      .poll(() =>
        player.evaluate((video: HTMLVideoElement) => video.currentTime),
      )
      .toBeGreaterThanOrEqual(4);
  }
  await expect
    .poll(() => player.evaluate((video: HTMLVideoElement) => video.paused))
    .toBe(true);
  await page.getByRole("checkbox", { name: "Follow along" }).uncheck();
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({
    path: `.local/browser-results/transcript-${test.info().project.name}.png`,
    fullPage: true,
  });
});

test("a stale journal draft preserves writing and requires a deliberate conflict choice", async ({
  page,
}) => {
  await childSignIn(page);
  await nav(page, "My Space");
  await page
    .getByLabel("Your words", { exact: true })
    .fill("Original unfinished thought.");
  await page.getByRole("button", { name: "Keep as a draft" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Draft kept." }),
  ).toBeVisible();
  const journal = await (await page.request.get("/api/journal")).json();
  const draft = journal.drafts.find(
    (item: { text: string }) => item.text === "Original unfinished thought.",
  );
  const csrf = await (await page.request.get("/api/auth/csrf")).json();
  const changed = await page.request.patch(`/api/journal/drafts/${draft.id}`, {
    headers: {
      "x-csrftoken": csrf.csrf_token,
      Origin: "http://127.0.0.1:3100",
    },
    data: {
      revision: draft.revision,
      text: "A newer draft from another open tab.",
    },
  });
  expect(changed.status()).toBe(200);
  const local = `My current words should stay. ${test.info().project.name}`;
  await page.getByLabel("Your words", { exact: true }).fill(local);
  await page.getByRole("button", { name: "Save entry", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "A newer draft is available" }),
  ).toBeVisible();
  await expect(page.getByLabel("Your words", { exact: true })).toHaveValue(
    local,
  );
  await expect(
    page.getByRole("button", { name: "Save entry", exact: true }),
  ).toBeDisabled();
  await page
    .getByRole("button", { name: "Keep my current writing", exact: true })
    .click();
  await page.getByRole("button", { name: "Save entry", exact: true }).click();
  await expect(
    page
      .getByRole("status")
      .filter({ hasText: "Your journal entry is saved." }),
  ).toBeVisible();
  await expect(page.getByText(local, { exact: true })).toBeVisible();
});

test("caregiver plans dated balances, bounded allocations, and a reviewed education scenario", async ({
  page,
}) => {
  await caregiverSignIn(page);
  await parentTool(page, "Money & Future");
  await page
    .getByRole("button", { name: "Add an account", exact: true })
    .click();
  const account = `Test savings ${test.info().project.name}`;
  await page.getByLabel("Account label", { exact: true }).fill(account);
  await page
    .getByRole("checkbox", {
      name: "Add a balance I have verified from a dated statement",
    })
    .check();
  await page.getByLabel("Verified balance", { exact: true }).fill("1000.00");
  const today = new Date().toISOString().slice(0, 10);
  await page.getByLabel("Statement as-of date", { exact: true }).fill(today);
  await page
    .getByLabel("Source note", { exact: true })
    .fill("Synthetic test statement reviewed by caregiver");
  await page.getByRole("button", { name: "Save account", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: account, exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Add a financial goal", exact: true })
    .click();
  const goal = `Test education ${test.info().project.name}`;
  await page.getByLabel("Goal title", { exact: true }).fill(goal);
  await page
    .getByLabel("Goal purpose", { exact: true })
    .selectOption("education");
  await page.getByLabel("Target amount", { exact: true }).fill("600.00");
  await page.getByLabel("Target date", { exact: true }).fill("2035-01-01");
  await page
    .getByRole("button", { name: "Save financial goal", exact: true })
    .click();
  await page
    .getByLabel("From account", { exact: true })
    .selectOption({ label: `${account} · USD` });
  await page
    .getByLabel("Toward goal", { exact: true })
    .selectOption({ label: `${goal} · USD` });
  await page
    .getByLabel("Total allocated to this goal", { exact: true })
    .fill("600.00");
  await page
    .getByRole("button", { name: "Set allocation", exact: true })
    .click();
  await expect(
    page.getByRole("status").filter({ hasText: "No money was transferred." }),
  ).toBeVisible();
  await page
    .getByLabel("Total allocated to this goal", { exact: true })
    .fill("1000.01");
  await page
    .getByRole("button", { name: "Set allocation", exact: true })
    .click();
  await expect(
    page
      .getByRole("alert")
      .filter({ hasText: "exceed the dated verified balance" }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Education paths", exact: true })
    .click();
  const plan = `Community college scenario ${test.info().project.name}`;
  await page.getByLabel("Plan title", { exact: true }).fill(plan);
  await page
    .getByLabel("Education path", { exact: true })
    .selectOption({ label: "Community college" });
  await page.getByLabel("Region", { exact: true }).fill("Synthetic region");
  await page
    .getByLabel("Annual full cost estimate", { exact: true })
    .fill("1000.00");
  await page
    .getByLabel("Cost estimate as-of date", { exact: true })
    .fill(today);
  const future = new Date(`${today}T12:00:00Z`);
  future.setUTCFullYear(future.getUTCFullYear() + 2);
  await page
    .getByLabel("Expected start date", { exact: true })
    .fill(future.toISOString().slice(0, 10));
  await page.getByLabel("Program years", { exact: true }).fill("2");
  await page
    .getByLabel("Annual cost inflation (decimal)", { exact: true })
    .fill("0");
  await page
    .getByLabel("Source, included costs, and missing information", {
      exact: true,
    })
    .fill("Synthetic caregiver estimate for testing. Includes tuition only.");
  await page
    .getByRole("button", { name: "Preview education scenario", exact: true })
    .click();
  const scenarioForm = page.locator("form").filter({
    has: page.getByRole("button", {
      name: "Preview education scenario",
      exact: true,
    }),
  });
  await expect(
    scenarioForm.getByRole("heading", { name: "USD 2000.00", exact: true }),
  ).toBeVisible();
  await expect(
    scenarioForm.getByRole("heading", { name: "USD 83.34", exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Save this reviewed plan", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: plan, exact: true }),
  ).toBeVisible();
});

test("routine templates require preview, preserve custom tasks, and do not duplicate on retry", async ({
  page,
}) => {
  await caregiverSignIn(page);
  await parentTool(page, "Routines & goals");
  await page
    .getByRole("button", { name: "Preview template", exact: true })
    .click();
  await expect(page.getByText(/Times use America\/New_York/)).toBeVisible();
  await page
    .getByRole("button", { name: "Add this reviewed template", exact: true })
    .click();
  await expect(
    page.getByRole("status").filter({ hasText: "Template added" }),
  ).toBeVisible();
  const title = `My custom routine ${test.info().project.name}`;
  await page.getByLabel("Title", { exact: true }).fill(title);
  await page
    .getByLabel("In-app reminder time (household local time)", { exact: true })
    .fill("08:35");
  await page
    .getByRole("button", { name: "Save family item", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: title, exact: true }),
  ).toBeVisible();
  const first = await (
    await page.request.get("/api/caregiver/items?kind=routine")
  ).json();
  await page
    .getByRole("button", { name: "Preview template", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Add this reviewed template", exact: true })
    .click();
  await expect(
    page.getByRole("status").filter({ hasText: "Template added" }),
  ).toBeVisible();
  const again = await (
    await page.request.get("/api/caregiver/items?kind=routine")
  ).json();
  expect(again.items.length).toBe(first.items.length);
  expect(
    again.items.find((item: { title: string }) => item.title === title).payload
      .reminder_time,
  ).toBe("08:35");
});

test("caregiver goal progress is explicitly recorded and editable", async ({
  page,
}) => {
  await caregiverSignIn(page);
  await parentTool(page, "Routines & goals");
  await page
    .getByLabel("What would you like to add?", { exact: true })
    .selectOption("goal");
  const title = `Recorded practice goal ${test.info().project.name}`;
  await page.getByLabel("Title", { exact: true }).fill(title);
  await page.getByLabel("Target", { exact: true }).fill("10");
  await page.getByLabel("Recorded progress", { exact: true }).fill("2");
  await page
    .getByLabel("Progress source or note", { exact: true })
    .fill("Caregiver counted two completed practices.");
  await page
    .getByRole("button", { name: "Save family item", exact: true })
    .click();
  const card = page
    .locator("article")
    .filter({ has: page.getByRole("heading", { name: title, exact: true }) });
  await expect(
    card.getByText("Caregiver recorded: 2 of 10 practices", { exact: true }),
  ).toBeVisible();
  await card
    .getByRole("button", { name: `Edit ${title}`, exact: true })
    .click();
  await page.getByLabel("Recorded progress", { exact: true }).fill("4");
  await page
    .getByLabel("Progress source or note", { exact: true })
    .fill("Caregiver counted four completed practices.");
  await page.getByRole("button", { name: "Save changes", exact: true }).click();
  await expect(
    card.getByText("Caregiver recorded: 4 of 10 practices", { exact: true }),
  ).toBeVisible();
  const saved = await (
    await page.request.get("/api/caregiver/items?kind=goal")
  ).json();
  expect(
    saved.items.find((item: { title: string }) => item.title === title).payload
      .current,
  ).toBe(4);
});

for (const transition of ["child", "logout"] as const) {
  test(`a delayed caregiver refresh cannot restore access after ${transition}`, async ({
    page,
  }) => {
    await caregiverSignIn(page);
    await page.goto(transition === "child" ? "/today" : "/");
    await expect(
      page.getByRole("heading", {
        name: "Whose space are we opening?",
        exact: true,
      }),
    ).toBeVisible();
    let release!: () => void;
    let fetched!: () => void;
    const held = new Promise<void>((resolve) => {
      release = resolve;
    });
    const arrived = new Promise<void>((resolve) => {
      fetched = resolve;
    });
    await parentTool(page, "Settings");
    await page.route(
      "**/api/me",
      async (route) => {
        const response = await route.fetch();
        fetched();
        await held;
        await route.fulfill({ response }).catch(() => {});
      },
      { times: 1 },
    );

    await page
      .getByRole("button", { name: "Save settings", exact: true })
      .click();
    await arrived;
    if (transition === "child") {
      await parentTool(page, "Family space");
      await page
        .getByRole("button", { name: "R River Open my space", exact: true })
        .click();
      await expect(
        page.getByRole("heading", {
          name: "Good to see you, River.",
          exact: true,
        }),
      ).toBeVisible();
    } else {
      await nav(page, "Sign out");
      await expect(
        page.getByRole("heading", {
          name: "Welcome to your relay.",
          exact: true,
        }),
      ).toBeVisible();
    }
    release();
    // Let the real held response's promise settle before checking the current principal.
    await page.waitForTimeout(200);
    await expect(
      page.getByRole("heading", {
        name: "Whose space are we opening?",
        exact: true,
      }),
    ).toHaveCount(0);
    await expect(
      page.getByRole("link", { name: "Profiles", exact: true }),
    ).toHaveCount(0);
    if (transition === "child") {
      await expect(
        page.getByRole("heading", {
          name: "Good to see you, River.",
          exact: true,
        }),
      ).toBeVisible();
      expect((await page.request.get("/api/settings")).status()).toBe(403);
    } else {
      await expect(
        page.getByRole("heading", {
          name: "Welcome to your relay.",
          exact: true,
        }),
      ).toBeVisible();
      expect((await page.request.get("/api/me")).status()).toBe(401);
    }
  });
}

test("an unauthorized profile refresh clears mounted caregiver content", async ({
  page,
}) => {
  await caregiverSignIn(page);
  await parentTool(page, "Settings");
  await page.route(
    "**/api/me",
    async (route) => {
      const { csrf_token } = await (
        await page.request.get("/api/auth/csrf")
      ).json();
      const logout = await page.request.post("/api/auth/logout", {
        headers: { "x-csrftoken": csrf_token, Origin: "http://127.0.0.1:3100" },
      });
      expect(logout.status()).toBe(204);
      await route.continue();
    },
    { times: 1 },
  );

  await page
    .getByRole("button", { name: "Save settings", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Welcome to your relay.", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Profiles", exact: true }),
  ).toHaveCount(0);
});

test("reading organizers require a deliberate learning exposure and stay unavailable in an independent check", async ({
  page,
}) => {
  await childSignIn(page);
  await page.getByRole("button", { name: /Reading Coach/ }).click();
  await page
    .getByLabel("Reading skill", { exact: true })
    .selectOption("sequencing");
  await page.getByLabel("Topic", { exact: true }).selectOption("soccer");
  await page.getByLabel("Maximum challenge", { exact: true }).selectOption("1");
  await page
    .getByLabel("Suitable age (optional)", { exact: true })
    .selectOption("10");
  const filtered = page.waitForResponse(
    (response) =>
      response.url().includes("/api/reading/passages?") &&
      response.request().method() === "GET",
  );
  await page
    .getByRole("button", { name: "Find passages", exact: true })
    .click();
  const selection = await (await filtered).json();
  expect(selection.items.length).toBeGreaterThan(0);
  expect(
    selection.items.every(
      (passage: { topics: string[]; challenge: number }) =>
        passage.topics.includes("soccer") && passage.challenge <= 1,
    ),
  ).toBe(true);
  await page.getByRole("radio", { name: /Independent check/ }).check();
  const passageCard = page.locator("article").filter({
    has: page.getByRole("heading", { name: "The Quiet Ball", exact: true }),
  });
  const started = page.waitForResponse(
    (response) =>
      response.url().endsWith("/api/reading/sessions") &&
      response.request().method() === "POST",
  );
  await passageCard
    .getByRole("button", { name: "Read this passage", exact: true })
    .click();
  const independent = await (await started).json();
  expect(
    independent.questions.every(
      (question: { permitted_visual_ids: string[] }) =>
        !question.permitted_visual_ids.length,
    ),
  ).toBe(true);
  expect(JSON.stringify(independent)).not.toContain('"accepted_answers"');
  await page
    .getByRole("button", { name: "Skip this question", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Next question", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Open reading organizer", exact: true }),
  ).toHaveCount(0);
  const { csrf_token } = await (
    await page.request.get("/api/auth/csrf")
  ).json();
  const blocked = await page.request.post(
    `/api/visuals/visual-passage-quiet-ball-sequence/exposure?session_id=${independent.id}`,
    {
      headers: { "x-csrftoken": csrf_token, Origin: "http://127.0.0.1:3100" },
      data: {},
    },
  );
  expect(blocked.status()).toBe(403);
  await page.getByRole("button", { name: "All coaches", exact: true }).click();
  await page.getByRole("button", { name: /Reading Coach/ }).click();
  await page.getByRole("radio", { name: /Learning together/ }).check();
  const learningStarted = page.waitForResponse(
    (response) =>
      response.url().endsWith("/api/reading/sessions") &&
      response.request().method() === "POST",
  );
  await passageCard
    .getByRole("button", { name: "Read this passage", exact: true })
    .click();
  const learning = await (await learningStarted).json();
  expect(learning.questions[1].permitted_visual_ids).toContain(
    "visual-passage-quiet-ball-sequence",
  );
  expect(learning.assistance).toEqual({});
  await page
    .getByRole("button", { name: "Skip this question", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Next question", exact: true })
    .click();
  await expect(
    page.getByRole("img", { name: /Sequence organizer:/ }),
  ).toHaveCount(0);
  const exposed = page.waitForResponse(
    (response) =>
      response
        .url()
        .includes("/visuals/visual-passage-quiet-ball-sequence/exposure") &&
      response.request().method() === "POST",
  );
  await page
    .getByRole("button", { name: "Open reading organizer", exact: true })
    .click();
  expect((await exposed).status()).toBe(200);
  await expect(
    page.getByRole("img", { name: /Sequence organizer:/ }),
  ).toBeVisible();
  await expect(
    page
      .locator("svg text")
      .filter({ hasText: "Mina asked her dad for an idea." }),
  ).toBeVisible();
  const saved = await (
    await page.request.get(`/api/reading/sessions/${learning.id}`)
  ).json();
  expect(saved.assistance[learning.questions[1].id].kind).toBe(
    "answer_revealing_visual",
  );
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({
    path: `.local/browser-results/reading-organizer-${test.info().project.name}.png`,
    fullPage: true,
  });
});
