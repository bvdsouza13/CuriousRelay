import { test, expect, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";

const password = "Synthetic-account-journey-2026!";
async function mail(page: Page, email: string, action: string) {
  const response = await page.request.get(`http://127.0.0.1:8101/__test/mail?email=${encodeURIComponent(email)}&action=${action}`, { headers: { Authorization: `Bearer ${process.env.RELAY_MAIL_FIXTURE_KEY}` } });
  expect(response.ok(), await response.text()).toBeTruthy();
  return (await response.json()).url as string;
}
async function signIn(page: Page, email: string, secret = password) {
  await page.goto("/");
  await page.getByLabel("Email address", { exact: true }).fill(email);
  await page.getByLabel("Password", { exact: true }).fill(secret);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
}
async function register(page: Page, email: string, family: string) {
  await page.goto("/");
  await page.getByRole("button", { name: "Create parent account", exact: true }).click();
  await page.getByLabel("Your name", { exact: true }).fill("Synthetic Parent");
  await page.getByLabel("Family space name").fill(family);
  await page.getByLabel("Email address", { exact: true }).fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByLabel("Confirm password").fill(password);
  await page.getByRole("button", { name: "Create my family space" }).click();
  await expect(page.getByRole("heading", { name: "Check your email" })).toBeVisible();
  await page.goto(await mail(page, email, "verify"));
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByLabel("Confirm password").fill(password);
  await page.getByRole("button", { name: "Verify email", exact: true }).click();
  await expect(page.getByText("Email verified. You can now sign in.")).toBeVisible();
  await signIn(page, email);
  await expect(page).toHaveURL(/\/parent/);
}
async function csrf(page: Page) {
  const response = await page.request.get("/api/auth/csrf");
  return { Origin: "http://127.0.0.1:3101", "x-csrftoken": (await response.json()).csrf_token };
}

test("new families onboard separately, verify email, invite adults, recover passwords and isolate children", async ({ page, browser }) => {
  const suffix = randomUUID();
  const emailA = `first-${suffix}@example.com`, emailB = `second-${suffix}@example.com`;
  await register(page, emailA, "Blue Family");
  await expect(page.getByRole("heading", { name: "Set up Blue Family" })).toBeVisible();
  await page.getByLabel("Child’s name").fill("Maple");
  await page.getByLabel("Age range (optional)").fill("10–12");
  await page.getByRole("button", { name: "Save child and continue" }).click();
  await expect(page.getByRole("heading", { name: "A comfortable space for Maple" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "A comfortable space for Maple" })).toBeVisible();
  await page.getByLabel("Appearance", { exact: true }).selectOption("quiet");
  await page.getByRole("button", { name: "Save choices and preview" }).click();
  await page.getByRole("button", { name: "Finish in Parent view" }).click();
  const identityA = await (await page.request.get("/api/me")).json();
  expect(identityA.children).toHaveLength(1);
  expect(identityA.principal.platform_operator).toBe(false);
  const childA = identityA.children[0].id;
  const contextB = await browser.newContext({ baseURL: "http://127.0.0.1:3101" });
  const second = await contextB.newPage();
  try {
    await register(second, emailB, "Green Family");
    const identityB = await (await second.request.get("/api/me")).json();
    expect(identityB.household.id).not.toBe(identityA.household.id);
    expect(identityB.children).toHaveLength(0);
    const denied = await second.request.patch(`/api/children/${childA}`, { headers: await csrf(second), data: { display_name: "Cross-family write" } });
    expect(denied.status()).toBe(404);
    await second.goto("/parent/settings/adults");
    await second.getByLabel("Adult’s email address").fill(emailA);
    await second.getByLabel("Manage child profiles").check();
    await second.getByRole("button", { name: "Send invitation", exact: true }).click();
    await expect(second.getByRole("status").filter({ hasText: "Invitation prepared" })).toBeVisible();
    const invitation = await mail(second, emailA, "invite");
    await page.request.post("/api/auth/logout", { headers: await csrf(page) });
    await page.goto(invitation);
    await page.getByLabel("Email address", { exact: true }).fill(emailA);
    await page.getByLabel("Password", { exact: true }).fill(password);
    await page.getByRole("button", { name: "Accept invitation" }).click();
    await expect(page.getByText("Invitation accepted. Sign in to choose your family.")).toBeVisible();
    await signIn(page, emailA);
    await page.getByLabel("Choose your family").selectOption(identityA.household.id);
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(page).toHaveURL(/\/parent/);
    expect((await (await page.request.get("/api/me")).json()).children[0].display_name).toBe("Maple");
    await page.request.post("/api/auth/child", { headers: await csrf(page), data: { child_id: childA } });
    await page.reload();
    await second.request.post("/api/auth/logout", { headers: await csrf(second) });
    await second.goto("/");
    await second.getByRole("button", { name: "Forgot password?" }).click();
    await second.getByLabel("Email address", { exact: true }).fill(emailA);
    await second.getByRole("button", { name: "Send reset link" }).click();
    await expect(second.getByRole("heading", { name: "Check your email" })).toBeVisible();
    const reset = await mail(second, emailA, "reset");
    await second.goto(reset);
    await second.getByLabel("Password", { exact: true }).fill(password + "New");
    await second.getByLabel("Confirm password").fill(password + "New");
    await second.getByRole("button", { name: "Save new password" }).click();
    await expect(second.getByText("Password updated. Sign in with your new password.")).toBeVisible();
    expect((await page.request.get("/api/me")).status()).toBe(401);
    await signIn(second, emailA, password + "New");
    await second.getByLabel("Choose your family").selectOption(identityB.household.id);
    await second.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(second).toHaveURL(/\/parent/);
    expect((await (await second.request.get("/api/me")).json()).children).toHaveLength(0);
  } finally { await contextB.close().catch(() => {}); }
});
