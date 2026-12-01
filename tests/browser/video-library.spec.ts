import { expect, test, type Page } from "@playwright/test";
import { parentTool } from "./parent-navigation";

const origin = "http://127.0.0.1:3100";

async function navigate(page: Page, label: string) {
  const button = page.getByRole("button", { name: label, exact: true });
  const open = page.getByRole("button", {
    name: "Open navigation",
    exact: true,
  });
  await button.or(open).first().waitFor({ state: "visible" });
  if (await open.isVisible()) await open.click();
  await button.click();
}

test("caregiver publishes a video without metadata or captions and child playback is deliberate", async ({
  page,
  playwright,
}) => {
  const videoId = test.info().project.name.startsWith("webkit")
    ? "T5kRGz9O4oA"
    : "M7lc1UVf-VE";
  const videoTitle = `Passing without captions ${test.info().project.name}`;
  const externalRequests: string[] = [];
  await page.route(
    /https:\/\/[^/]*(?:youtube(?:-nocookie)?\.com|ytimg\.com|googlevideo\.com)\//,
    async (route) => {
      const url = route.request().url();
      externalRequests.push(url);
      if (url.endsWith("/iframe_api")) {
        await route.fulfill({
          contentType: "text/javascript",
          body: `
          window.YT = { Player: class {
            constructor(frame, options) {
              this.frame = frame;
              window.relayTestVideoError = (data) => options.events.onError({ data });
              setTimeout(() => options.events.onReady({ target: this }), 0);
            }
            getCurrentTime() { return 0; }
            pauseVideo() {}
            destroy() { this.frame.remove(); }
            playVideo() { window.relayTestAutoplay = true; }
            cueVideoById() {}
          } };
          window.onYouTubeIframeAPIReady();
        `,
        });
      } else {
        await route.fulfill({
          contentType: "text/html",
          body: "<p>Video frame fixture</p>",
        });
      }
    },
  );
  await page.route("**/api/caregiver/videos/preview", (route) =>
    route.fulfill({
      json: {
        provider_id: videoId,
        canonical_url: `https://www.youtube.com/watch?v=${videoId}`,
        metadata_status: "unavailable",
        metadata: null,
      },
    }),
  );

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
  const profileName = `Video learner ${test.info().project.name}`;
  const profile = await page.request.post("/api/children", {
    headers: { Origin: origin, "x-csrftoken": csrf },
    data: {
      display_name: profileName,
      preferences: { external_video_enabled: true },
    },
  });
  expect(profile.ok()).toBeTruthy();
  const childId = (await profile.json()).id;
  await page.reload();
  await parentTool(page, "Catalog studio");
  await page.getByRole("button", { name: "Videos", exact: true }).click();
  const library = page.getByRole("region", { name: "Soccer video library" });
  await library.getByRole("button", { name: "Add video", exact: true }).click();
  await library
    .getByLabel("YouTube video URL")
    .fill(`https://youtu.be/${videoId}`);
  await library
    .getByRole("button", { name: "Preview video", exact: true })
    .click();
  await expect(
    library.getByText("Enter the video details manually", { exact: false }),
  ).toBeVisible();
  expect(externalRequests).toEqual([]);
  await library.getByLabel("Video title").fill(videoTitle);
  await library
    .getByLabel("Creator or channel")
    .fill("Example training channel");
  await library
    .getByLabel("Age and suitability review")
    .fill("Checked for this family.");
  await library
    .getByLabel("Written practice instructions")
    .fill("Plant your foot beside the ball.");
  await library.getByLabel("I confirmed the video and creator").check();
  await library.getByLabel("Allow this video to be embedded").check();
  await library.getByRole("button", { name: "Save video draft" }).click();
  const draft = library.getByRole("article").filter({ hasText: videoTitle });
  await draft.getByLabel("I reviewed this exact video version").check();
  await draft.getByRole("button", { name: "Approve video version" }).click();
  await expect(draft.getByText("Approved", { exact: true })).toBeVisible();

  await parentTool(page, "Family space");
  await page.getByRole("button", { name: new RegExp(profileName) }).click();
  await page.getByRole("button", { name: /Soccer Coach/ }).click();
  const video = page.getByRole("article").filter({ hasText: videoTitle });
  await expect(
    video.getByText("Plant your foot beside the ball."),
  ).toBeVisible();
  expect(externalRequests).toEqual([]);
  const frame = video.locator("iframe");
  for (const [code, message] of [
    [100, /removed or made private/],
    [101, /does not allow embedded playback/],
    [150, /does not allow embedded playback/],
    [153, /could not identify this site/],
  ] as const) {
    await video
      .getByRole("button", { name: "Load YouTube player", exact: true })
      .click();
    await expect(frame).toBeVisible();
    const src = new URL((await frame.getAttribute("src"))!);
    expect(src.origin).toBe("https://www.youtube-nocookie.com");
    expect(src.searchParams.get("autoplay")).toBe("0");
    expect(src.searchParams.get("origin")).toBe(origin);
    expect(src.href).not.toContain(childId);
    await expect(frame).toHaveAttribute(
      "referrerpolicy",
      "strict-origin-when-cross-origin",
    );
    await page.waitForFunction(() => "relayTestVideoError" in window);
    await page.evaluate((providerCode) => {
      (
        window as unknown as { relayTestVideoError: (id: number) => void }
      ).relayTestVideoError(providerCode);
    }, code);
    await expect(video.getByRole("alert")).toHaveText(message);
    await expect(frame).toHaveCount(0);
    await expect(
      video.getByText("Plant your foot beside the ball."),
    ).toBeVisible();
  }
  expect(await page.evaluate(() => "relayTestAutoplay" in window)).toBe(false);

  await video
    .getByRole("button", { name: "Load YouTube player", exact: true })
    .click();
  await expect(frame).toBeVisible();
  const parent = await playwright.request.newContext({ baseURL: origin });
  try {
    const token = (await (await parent.get("/api/auth/csrf")).json())
      .csrf_token;
    const headers = { Origin: origin, "x-csrftoken": token };
    const login = await parent.post("/api/auth/login", {
      headers,
      data: {
        email: process.env.RELAY_BROWSER_EMAIL!,
        password: process.env.RELAY_BROWSER_PASSWORD!,
      },
    });
    expect(login.ok()).toBeTruthy();
    const disabled = await parent.patch(`/api/children/${childId}`, {
      headers,
      data: { preferences: { external_video_enabled: false } },
    });
    expect(disabled.ok()).toBeTruthy();
    await expect(frame).toHaveCount(0, { timeout: 30_000 });
    await expect(
      video.getByText("Your caregiver controls access to YouTube videos."),
    ).toBeVisible();

    const enabled = await parent.patch(`/api/children/${childId}`, {
      headers,
      data: { preferences: { external_video_enabled: true } },
    });
    expect(enabled.ok()).toBeTruthy();
    await video.getByRole("button", { name: "Check video access" }).click();
    await expect(frame).toBeVisible();
  } finally {
    await parent.dispose();
  }

  await navigate(page, "Parent access");
  await page.getByLabel("Parent email").fill(process.env.RELAY_BROWSER_EMAIL!);
  await page
    .getByLabel("Parent password")
    .fill(process.env.RELAY_BROWSER_PASSWORD!);
  await page.getByRole("button", { name: "Open parent view" }).click();
  await expect(page.locator('iframe[src*="youtube"]')).toHaveCount(0);
  await parentTool(page, "Family space");
  await page
    .getByRole("button", { name: "S Sky Open my space", exact: true })
    .click();
  await page.getByRole("button", { name: /Soccer Coach/ }).click();
  await expect(
    video.getByText("Your caregiver controls access to YouTube videos."),
  ).toBeVisible();
  await expect(page.locator('iframe[src*="youtube"]')).toHaveCount(0);
});
