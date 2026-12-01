import { expect, test, type Page } from "@playwright/test";
import { parentTool } from "../tests/browser/parent-navigation";
import {
  caption,
  chapterBreak,
  glide,
  hideCaption,
  prepareStage,
  saveNarration,
  startNarrationClock,
  tap,
  titleCard,
  type,
  wait,
} from "./stage";

// A narrated walkthrough of one synthetic family's first session:
// parent setup → reviewed starter content → LangGraph daily plan with a parent
// review interrupt → the child's Today, reading, journal, social practice,
// building and wishes → back to the parent with credentials.
// All people and records are fictional and created in a throwaway database.

const EMAIL = process.env.RELAY_BROWSER_EMAIL!;
const PASSWORD = process.env.RELAY_BROWSER_PASSWORD!;
const CHILD = "Maya";
const STORY = "Joining a game at recess";
const STORY_REFLECTION = "Asking is a friendly way to find out how the game works.";
const BUILD = "Paper Mars rover";

async function api(page: Page) {
  const csrf = (await (await page.request.get("/api/auth/csrf")).json()).csrf_token;
  const headers = { Origin: "http://127.0.0.1:3100", "x-csrftoken": csrf };
  return async (path: string, data: unknown) => {
    const response = await page.request.post(path, { headers, data });
    expect(response.ok(), await response.text()).toBeTruthy();
    return response.json();
  };
}

async function childNav(page: Page, name: string) {
  const destination = page.getByRole("button", { name, exact: true });
  const menu = page.getByRole("button", { name: "Open navigation", exact: true });
  await destination.or(menu).first().waitFor({ state: "visible" });
  if (await menu.isVisible()) await tap(page, menu);
  await tap(page, destination);
}

test("Curious Relay walkthrough", async ({ page }) => {
  startNarrationClock();
  try {
    await walkthrough(page);
  } finally {
    saveNarration();
  }
});

async function walkthrough(page: Page) {
  await prepareStage(page);
  await page.goto("/");
  await expect(page.getByLabel("Email address", { exact: true })).toBeVisible();

  await titleCard(page, "Curious Relay", [
    "A private family app for reading, soccer practice, routines, journaling and parent planning.",
    "Parents review everything first. Children get a calm, focused space of their own.",
  ], {
    note: "Demonstration with a fictional family and synthetic data · local installation",
    hold: 6000,
    voice: "Welcome to Curious Relay: a private family app for reading, soccer practice, routines, journaling and parent planning. Parents review everything first, and children get a calm, focused space of their own. Everything you'll see uses a fictional family and synthetic data.",
  });

  // 1 — Parent sign in
  await caption(page, "Parent", "A parent signs in. Sessions are HTTP-only cookies with CSRF and exact-origin checks; there are no default passwords.", 2500);
  await type(page, page.getByLabel("Email address", { exact: true }), EMAIL);
  await glide(page, page.getByLabel("Password", { exact: true }));
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await tap(page, page.getByRole("button", { name: "Sign in", exact: true }));
  await expect(page.getByRole("heading", { name: "Whose space are we opening?" })).toBeVisible();
  await chapterBreak(page);

  // Behind the scenes: fictional child + two reviewed pieces of content.
  await caption(page, "Setup", `Adding a fictional child, ${CHILD}, plus a social story and a building project the parent has already approved.`, 1500);
  const post = await api(page);
  const child = await post("/api/children", { display_name: CHILD, age_range: "8–10" });
  for (const draft of [
    {
      kind: "social_story",
      title: STORY,
      payload: {
        situation: "Some kids are playing a game you don't know yet. You would like to join.",
        example: "You can watch for a moment, then ask how to play.",
        choices: [
          { id: "ask", label: "Ask how the game works", response: STORY_REFLECTION },
          { id: "watch", label: "Watch one round first", response: "Watching first can help you feel ready." },
        ],
      },
    },
    {
      kind: "building_project",
      title: BUILD,
      payload: {
        category: "space",
        description: "Build a rover that can roll across the table.",
        materials: ["cardstock", "4 bottle caps", "2 straws", "tape"],
        steps: ["Fold the cardstock into a box chassis.", "Push straws through as axles.", "Press bottle-cap wheels onto each end."],
      },
    },
  ]) {
    const version = await post("/api/caregiver/catalog", draft);
    await post(`/api/caregiver/catalog/${version.id}/publish`, {
      decision: "approved",
      payload_hash: version.payload_hash,
      reason: "Reviewed the exact original version for this demonstration.",
    });
  }

  // 2 — Overview
  await page.goto(`/parent?child=${child.id}`);
  await expect(page.getByRole("heading", { name: "Whose space are we opening?" })).toBeVisible();
  await caption(page, "Parent · Overview", "Overview is the parent's home: each child's space, and a review inbox for practice confirmations, rewards and content waiting for approval.", 4500);
  await chapterBreak(page);

  // 3 — Starter activities
  const prepare = page.locator("details").filter({ has: page.locator("summary", { hasText: "Prepare starter activities" }) });
  await tap(page, prepare.locator("summary").first());
  const pack = page.getByRole("region", { name: `Starter activities for ${CHILD}` });
  await caption(page, "Starter pack", "Starter manifests hold 85 original resources across Pre-K to grade 12. Nothing reaches a child until a parent reviews it.", 3500);
  await glide(page, pack.getByLabel("Show reading grade"));
  await pack.getByLabel("Show reading grade").selectOption("3");
  const listing = await (await page.request.get("/api/caregiver/starter-packs")).json();
  const passage = listing.packs[0].resources.find((item: { id: string }) => item.id === "reading-3-narrative");
  await tap(page, pack.getByText(`${passage.title} · Passage`, { exact: true }));
  await caption(page, "Starter pack", "The parent sees the real passage, its questions and answers, the grade range and its source before choosing it.", 3500);
  await tap(page, pack.getByLabel(`Include ${passage.title}`, { exact: true }));
  await tap(page, pack.getByRole("button", { name: /Preview selected activities/ }));
  await expect(pack.getByRole("heading", { name: "Review the exact activities" })).toBeVisible();
  await caption(page, "Starter pack", "Apply stays disabled until each resource and its dependencies are acknowledged. The preview is bound to exact content hashes.", 3200);
  for (const checkbox of await pack.getByRole("checkbox", { name: /I reviewed/ }).all()) await tap(page, checkbox);
  await tap(page, pack.getByRole("button", { name: "Apply reviewed selection" }));
  await expect(pack.getByRole("status")).toContainText("activities approved");
  await caption(page, "Starter pack", "Applied in one transaction with a household lock and a request receipt, so a retry can never add things twice.", 3500);
  await chapterBreak(page);

  // 4 — LangGraph daily plan
  await hideCaption(page);
  await page.goto(`/parent/plan/family?child=${child.id}`);
  const studio = page.getByRole("region", { name: "Caregiver workflows" });
  await glide(page, studio);
  await caption(page, "LangGraph workflow", "Family plan → Caregiver workflows. A bounded LangGraph flow drafts today's plan from approved activities only.", 3800);
  await type(page, studio.getByLabel("What should it help with?"), passage.title);
  await tap(page, studio.getByRole("button", { name: "Prepare for review" }));
  const proposal = studio.getByRole("article").filter({ hasText: passage.title }).first();
  await expect(proposal.getByText("Awaiting review", { exact: true })).toBeVisible();
  await glide(page, proposal);
  await caption(page, "LangGraph workflow", "authorize → collect approved sources → compose → validate → interrupt. The graph pauses here for the parent.", 4000);
  await page.reload();
  await expect(proposal.getByText("Awaiting review", { exact: true })).toBeVisible();
  await glide(page, proposal);
  await caption(page, "LangGraph workflow", "Reloading keeps the review: state lives in a PostgreSQL checkpoint that stores only IDs and hashes.", 3500);
  await tap(page, proposal.getByText("Workflow steps", { exact: true }));
  await wait(page, 2500);
  await tap(page, proposal.getByRole("button", { name: "Save plan for Today" }));
  await expect(proposal.getByText("Applied", { exact: true })).toBeVisible();
  await caption(page, "LangGraph workflow", "Approving resumes the graph. It re-checks permission and that every source is unchanged before saving the plan.", 4000);
  await chapterBreak(page);

  // 5 — Child space: Today + reading
  await hideCaption(page);
  await parentTool(page, "Family space");
  await caption(page, "Child space", `Opening ${CHILD}'s space swaps the parent session for a child-scoped one with no parent privileges.`, 3000);
  await tap(page, page.getByRole("button", { name: new RegExp(`${CHILD} Open my space`) }));
  await expect(page.getByRole("heading", { name: `Good to see you, ${CHILD}.` })).toBeVisible();
  const next = page.getByRole("region", { name: "A next step" });
  await glide(page, next);
  await caption(page, "Child · Today", "Today shows one clear next step, taken from the plan the parent just approved, with up to two alternatives.", 4200);
  await tap(page, next.getByRole("button", { name: "Let’s begin" }));
  await expect(page.getByRole("heading", { name: passage.title, exact: true })).toBeVisible();
  await caption(page, "Reading coach", "The reading coach opens the exact approved version. Answer keys, rubrics and hidden hints never reach the child's browser.", 4500);
  await page.mouse.wheel(0, 400);
  await wait(page, 1500);
  const choice = page.getByRole("radio").first();
  if (await choice.isVisible().catch(() => false)) {
    await tap(page, choice);
    await tap(page, page.getByRole("button", { name: "Submit my answer" }));
    await caption(page, "Reading coach", "Participation and accuracy are tracked separately. Opening an activity never earns points on its own.", 3500);
  }
  await chapterBreak(page);

  // 6 — Guided journal
  await hideCaption(page);
  await childNav(page, "My Space");
  await tap(page, page.getByRole("button", { name: "Guide me through my day" }));
  await expect(page.getByRole("heading", { name: "My day, one thought at a time" })).toBeVisible();
  await caption(page, "Journal", "A private guided journal. Typing, recording, skipping and saving are separate, deliberate actions.", 3000);
  const thought = "We built a fort with cushions and I read to my little brother.";
  await type(page, page.getByLabel("Your words", { exact: true }), thought);
  await tap(page, page.getByRole("button", { name: "Save entry", exact: true }));
  await expect(page.getByLabel("Guided journal sections")).toContainText("Saved");
  await expect(page.getByRole("heading", { name: "My Week", exact: true })).toBeVisible();
  const entry = page.locator("article.entry").filter({ hasText: thought });
  await glide(page, entry);
  await caption(page, "Journal", "My Week counts days in the family's timezone. Journals never go to an AI service or search index; optional speech runs locally.", 4000);
  await tap(page, entry.getByRole("button", { name: "Choose as a weekly highlight" }));
  await expect(page.getByLabel("My selected highlights")).toContainText(thought);
  await wait(page, 1500);
  await chapterBreak(page);

  // 7 — Social practice
  await hideCaption(page);
  await tap(page, page.getByRole("tab", { name: "Help & Talk", exact: true }));
  const stories = page.getByRole("region", { name: "Practice a social story" });
  await glide(page, stories);
  await caption(page, "Social practice", "Social stories the parent approved. No scores, no right answer, and pause or skip carry no penalty.", 3500);
  await tap(page, stories.getByRole("button", { name: STORY, exact: true }));
  await wait(page, 1500);
  await tap(page, stories.getByRole("button", { name: "Ask how the game works", exact: true }));
  await expect(stories.getByText(STORY_REFLECTION, { exact: true })).toBeVisible();
  await wait(page, 2500);
  await tap(page, stories.getByRole("button", { name: "Finish story", exact: true }));
  await expect(stories.getByText("Story finished.", { exact: true })).toBeVisible();
  await chapterBreak(page);

  // 8 — Building + wishes
  await hideCaption(page);
  await childNav(page, "Explore");
  await tap(page, page.getByRole("tab", { name: "Create & Build" }));
  const building = page.getByRole("region", { name: "Building collections" });
  await tap(page, building.getByRole("button", { name: "Space", exact: true }));
  const card = building.getByRole("article").filter({ hasText: BUILD });
  await glide(page, card);
  await caption(page, "Explore", "Illustrated building projects with materials and steps. Nothing is fetched from outside the app.", 4000);
  await childNav(page, "My Goals");
  await caption(page, "My Goals", "Wishes connect to rewards a parent approves. Points come from an append-only ledger, and requests reserve points exactly once.", 2500);
  await type(page, page.getByLabel("Wish name"), "Telescope for stargazing");
  await page.getByLabel("Wish category").selectOption("space");
  await tap(page, page.getByRole("button", { name: "Add a wish" }));
  await expect(page.getByRole("article").filter({ hasText: "Telescope for stargazing" })).toBeVisible();
  await wait(page, 2500);
  await chapterBreak(page);

  // 9 — Back to the parent
  await hideCaption(page);
  await childNav(page, "Parent access");
  await caption(page, "Privilege separation", "Returning to the parent view requires the parent's own credentials — a child can't simply switch back.", 2500);
  await type(page, page.getByLabel("Parent email"), EMAIL);
  await page.getByLabel("Parent password").fill(PASSWORD);
  await tap(page, page.getByRole("button", { name: "Open parent view", exact: true }));
  await expect(page.getByRole("heading", { name: "Whose space are we opening?" })).toBeVisible();
  await wait(page, 1500);
  await hideCaption(page);

  await titleCard(page, "What you just saw", [], {
    bullets: [
      "Parent-reviewed starter content, bound to exact versions",
      "A LangGraph plan that pauses for parent approval and survives reloads",
      "A child space with one clear next step, reading, journal, social practice and goals",
      "PostgreSQL as the single authority; private child data never leaves the installation",
      "Local-first: no cloud model key needed; speech and AI selection run on the machine",
    ],
    note: "Curious Relay · synthetic demonstration · content shown is pending human educational review",
    hold: 8000,
    voice: "To recap. Parents review starter content bound to exact versions. A Lang Graph plan pauses for parent approval and survives reloads. The child gets one clear next step, plus reading, journaling, social practice and goals. Postgres is the single source of truth, private child data never leaves the installation, and it all runs locally without a cloud model key. Thanks for watching.",
  });
}
