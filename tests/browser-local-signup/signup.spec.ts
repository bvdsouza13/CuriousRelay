import { expect, test, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";

const password = "Synthetic-local-signup-2026!";

async function fillSignup(page: Page, email: string, family: string) {
  await page.goto("/");
  await page.getByRole("button", { name: "Create parent account", exact: true }).click();
  await page.getByLabel("Your name", { exact: true }).fill("Local Parent");
  await page.getByLabel("Family space name").fill(family);
  await page.getByLabel("Email address", { exact: true }).fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByLabel("Confirm password").fill(password);
}

async function csrf(page: Page) {
  const response = await page.request.get("/api/auth/csrf");
  return { Origin: "http://127.0.0.1:3101", "x-csrftoken": (await response.json()).csrf_token };
}

test("local signup keeps additional families private and existing accounts usable without email", async ({ page, browser }) => {
  const suffix = randomUUID();
  const emailA = `local-first-${suffix}@example.com`;
  const emailB = `local-second-${suffix}@example.com`;
  await fillSignup(page, emailA, "Local Blue Family");
  await page.getByRole("button", { name: "Create my family space" }).click();
  await expect(page.getByRole("heading", { name: "Set up Local Blue Family" })).toBeVisible();
  const identityA = await (await page.request.get("/api/me")).json();
  expect(identityA.children).toEqual([]);
  expect(identityA.principal.platform_operator).toBe(false);
  await page.getByLabel("Child’s name").fill("Local Rowan");
  await page.getByRole("button", { name: "Save child and continue" }).click();
  await page.getByRole("button", { name: "Choose later", exact: true }).click();
  await page.getByRole("button", { name: "Finish in Parent view" }).click();
  const childA = (await (await page.request.get("/api/me")).json()).children[0].id;

  const contextB = await browser.newContext({ baseURL: "http://127.0.0.1:3101" });
  const second = await contextB.newPage();
  try {
    await fillSignup(second, emailA.toUpperCase(), "Duplicate family");
    const duplicate = second.waitForResponse(response => response.url().endsWith("/api/auth/setup") && response.request().method() === "POST");
    await second.getByRole("button", { name: "Create my family space" }).click();
    expect((await duplicate).status()).toBe(409);
    await expect(second.getByRole("alert").filter({ hasText: /already|exists/i })).toBeVisible();
    expect((await second.request.get("/api/me")).status()).toBe(401);

    await second.getByLabel("Email address", { exact: true }).fill(emailB);
    await second.getByLabel("Family space name").fill("Local Green Family");
    await second.getByRole("button", { name: "Create my family space" }).click();
    await expect(second.getByRole("heading", { name: "Set up Local Green Family" })).toBeVisible();
    const identityB = await (await second.request.get("/api/me")).json();
    expect(identityB.household.id).not.toBe(identityA.household.id);
    expect(identityB.children).toEqual([]);
    expect(identityB.principal.platform_operator).toBe(false);
    const denied = await second.request.patch(`/api/children/${childA}`, {
      headers: await csrf(second), data: { display_name: "Cross-family write" },
    });
    expect(denied.status()).toBe(404);
    const mailbox = await second.request.get(`http://127.0.0.1:8101/__test/mail?email=${encodeURIComponent(emailB)}&action=verify`, {
      headers: { Authorization: `Bearer ${process.env.RELAY_MAIL_FIXTURE_KEY}` },
    });
    expect(mailbox.status()).toBe(404);

    await page.request.post("/api/auth/logout", { headers: await csrf(page) });
    await page.goto("/");
    await expect(page.getByRole("button", { name: "Create parent account", exact: true })).toBeVisible();
    await page.getByLabel("Email address", { exact: true }).fill(emailA);
    await page.getByLabel("Password", { exact: true }).fill(password);
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(page).toHaveURL(/\/parent/);
    const restored = await (await page.request.get("/api/me")).json();
    expect(restored.household.id).toBe(identityA.household.id);
    expect(restored.children[0].display_name).toBe("Local Rowan");
    expect((await (await page.request.get("/api/auth/options")).json()).registration_mode).toBe("local_signup");
  } finally {
    await contextB.close();
  }
});

test("a fresh private family reviews starter content before the first reading session", async ({ page }) => {
  const email = `starter-${randomUUID()}@example.com`;
  await fillSignup(page, email, "First Reading Family");
  await page.getByRole("button", { name: "Create my family space" }).click();
  await page.getByLabel("Child’s name").fill("Avery");
  await page.getByRole("button", { name: "Save child and continue" }).click();
  await page.getByRole("button", { name: "Choose later", exact: true }).click();
  const panel = page.getByRole("region", { name: "Starter activities for Avery" });
  await expect(panel).toBeVisible();
  const packs = await (await page.request.get("/api/caregiver/starter-packs")).json();
  const passage = packs.packs[0].resources.find((item: {id: string}) => item.id === "reading-3-narrative");
  await panel.getByText(`${passage.title} · Passage`, { exact: true }).click();
  await panel.getByLabel(`Include ${passage.title}`, { exact: true }).check();
  await panel.getByRole("button", { name: /Preview selected activities/ }).click();
  await expect(panel.getByRole("button", { name: "Apply reviewed selection" })).toBeDisabled();
  for (const checkbox of await panel.getByRole("checkbox", { name: /I reviewed/ }).all()) await checkbox.check();
  await panel.getByRole("button", { name: "Apply reviewed selection" }).click();
  await expect(panel.getByRole("status")).toContainText("activities approved");
  await page.getByRole("button", { name: "Open child space", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Good to see you, Avery." })).toBeVisible();
  await page.getByRole("region", { name: "A next step" }).getByRole("button", { name: "Let’s begin" }).click();
  await expect(page.getByRole("heading", { name: passage.title, exact: true })).toBeVisible();
  expect((await (await page.request.get("/api/wallet")).json()).balance).toBe(0);
});
