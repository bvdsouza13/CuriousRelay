import { type Page } from "@playwright/test";
import { execFileSync, spawn } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";

// On-screen staging for the recorded walkthrough: caption bar, title cards, a
// visible pointer (Playwright videos do not draw the mouse) and spoken narration.
const present = process.env.DEMO_PRESENT === "1";
export const pace = Number(process.env.DEMO_PACE || (present ? 1.4 : 1));

// Narration uses the macOS built-in `say` voice, entirely on this machine.
// Recording: each line is rendered to an audio file and its start time logged;
// scripts/finish_demo_video.py mixes them into the MP4.
// Presenter mode: lines are spoken aloud only when DEMO_VOICE=1.
const NARRATION_DIR = join(process.cwd(), ".local", "demo-results", "narration");
const VOICE = process.env.DEMO_VOICE_NAME || "Samantha";
const RATE = process.env.DEMO_VOICE_RATE || "180";
const narrationWanted = present ? process.env.DEMO_VOICE === "1" : process.env.DEMO_NARRATION !== "0";
const timeline: { file: string; start_ms: number; duration_ms: number; text: string }[] = [];
let clock = Date.now();
let narrationAvailable = narrationWanted && process.platform === "darwin";

const SPOKEN: [RegExp, string][] = [
  [/→/g, ", then "],
  [/ · /g, ", "],
  [/—/g, ", "],
  [/\bCSRF\b/g, "C.S.R.F."],
  [/\bHTTP-only\b/g, "H.T.T.P.-only"],
  [/\bIDs\b/g, "I.D.s"],
  [/\bPostgreSQL\b/g, "Postgres"],
  [/\bLangGraph\b/g, "Lang Graph"],
  [/\bPre-K\b/g, "pre-K"],
];

export function spoken(text: string) {
  return SPOKEN.reduce((line, [pattern, replacement]) => line.replace(pattern, replacement), text);
}

export function startNarrationClock() {
  clock = Date.now();
  timeline.length = 0;
}

// Renders one line of narration and returns its length in milliseconds (0 when unavailable).
function narrate(text: string): number {
  if (!narrationAvailable) return 0;
  try {
    mkdirSync(NARRATION_DIR, { recursive: true });
    const file = join(NARRATION_DIR, `${String(timeline.length).padStart(2, "0")}.aiff`);
    execFileSync("say", ["-v", VOICE, "-r", RATE, "-o", file, spoken(text)]);
    const info = execFileSync("afinfo", [file], { encoding: "utf8" });
    const seconds = Number(/estimated duration: ([0-9.]+)/.exec(info)?.[1] ?? 0);
    const duration = Math.round(seconds * 1000);
    timeline.push({ file, start_ms: Date.now() - clock, duration_ms: duration, text });
    if (present) spawn("afplay", [file], { stdio: "ignore" }).unref();
    return duration;
  } catch {
    narrationAvailable = false;
    return 0;
  }
}

export function saveNarration() {
  if (!timeline.length) return;
  mkdirSync(NARRATION_DIR, { recursive: true });
  writeFileSync(join(NARRATION_DIR, "timeline.json"), JSON.stringify({ voice: VOICE, lines: timeline }, null, 2));
}

const overlayScript = () => {
  const style = document.createElement("style");
  style.textContent = `
    #demo-pointer{position:fixed;z-index:2147483647;width:22px;height:22px;margin:-11px 0 0 -11px;
      border-radius:50%;background:rgba(255,196,61,.55);border:2px solid #b87900;pointer-events:none;
      transition:transform .12s ease;left:-50px;top:-50px}
    #demo-pointer.down{transform:scale(.6);background:rgba(255,140,0,.85)}
    #demo-caption{position:fixed;z-index:2147483646;left:24px;right:24px;bottom:20px;pointer-events:none;
      display:flex;gap:14px;align-items:flex-start;padding:14px 18px;border-radius:14px;
      background:rgba(18,30,56,.92);color:#fff;font:500 17px/1.45 -apple-system,Helvetica,Arial,sans-serif;
      box-shadow:0 8px 30px rgba(0,0,0,.25);opacity:0;transition:opacity .35s ease}
    #demo-caption.on{opacity:1}
    #demo-caption b{flex:none;font-size:12px;letter-spacing:.08em;text-transform:uppercase;
      background:#ffc43d;color:#1b2740;border-radius:999px;padding:4px 10px;margin-top:2px}
    #demo-card{position:fixed;inset:0;z-index:2147483645;display:flex;flex-direction:column;
      justify-content:center;align-items:center;text-align:center;padding:60px;
      background:linear-gradient(135deg,#14234a,#2f4a7a);color:#fff;pointer-events:none;
      font-family:-apple-system,Helvetica,Arial,sans-serif;opacity:0;transition:opacity .45s ease}
    #demo-card.on{opacity:1}
    #demo-card h1{font-size:46px;margin:0 0 12px;font-weight:700}
    #demo-card p{font-size:21px;max-width:900px;margin:6px 0;opacity:.92;line-height:1.5}
    #demo-card ul{text-align:left;font-size:19px;line-height:1.7;margin-top:18px}
    #demo-card small{margin-top:30px;font-size:15px;opacity:.9;color:#ffe3a3}`;
  const mount = () => {
    if (document.getElementById("demo-pointer")) return;
    document.head.appendChild(style);
    const pointer = document.createElement("div");
    pointer.id = "demo-pointer";
    document.body.appendChild(pointer);
    addEventListener("mousemove", e => {
      pointer.style.left = e.clientX + "px";
      pointer.style.top = e.clientY + "px";
    }, true);
    addEventListener("mousedown", () => pointer.classList.add("down"), true);
    addEventListener("mouseup", () => pointer.classList.remove("down"), true);
  };
  if (document.body) mount();
  else addEventListener("DOMContentLoaded", mount);
};

export async function prepareStage(page: Page) {
  await page.addInitScript(overlayScript);
}

export async function wait(page: Page, ms: number) {
  await page.waitForTimeout(ms * pace);
}

export async function caption(page: Page, chapter: string, text: string, hold = 3200, voice = text) {
  await page.evaluate(([chapterText, body]) => {
    let bar = document.getElementById("demo-caption");
    if (!bar) {
      bar = document.createElement("div");
      bar.id = "demo-caption";
      document.body.appendChild(bar);
    }
    bar.innerHTML = "";
    const label = document.createElement("b");
    label.textContent = chapterText;
    const span = document.createElement("span");
    span.textContent = body;
    bar.append(label, span);
    requestAnimationFrame(() => bar!.classList.add("on"));
  }, [chapter, text]);
  const speaking = narrate(voice);
  await page.waitForTimeout(Math.max(hold * pace, speaking + 450));
}

export async function hideCaption(page: Page) {
  await page.evaluate(() => document.getElementById("demo-caption")?.classList.remove("on"));
}

export async function titleCard(
  page: Page,
  heading: string,
  lines: string[],
  options: { bullets?: string[]; note?: string; hold?: number; voice?: string } = {},
) {
  await page.evaluate(([h, ls, bullets, note]) => {
    document.getElementById("demo-card")?.remove();
    const card = document.createElement("div");
    card.id = "demo-card";
    const title = document.createElement("h1");
    title.textContent = h as string;
    card.appendChild(title);
    for (const line of ls as string[]) {
      const p = document.createElement("p");
      p.textContent = line;
      card.appendChild(p);
    }
    if ((bullets as string[]).length) {
      const ul = document.createElement("ul");
      for (const b of bullets as string[]) {
        const li = document.createElement("li");
        li.textContent = b;
        ul.appendChild(li);
      }
      card.appendChild(ul);
    }
    if (note) {
      const small = document.createElement("small");
      small.textContent = note as string;
      card.appendChild(small);
    }
    document.body.appendChild(card);
    requestAnimationFrame(() => card.classList.add("on"));
  }, [heading, lines, options.bullets ?? [], options.note ?? ""] as const);
  const speaking = options.voice ? narrate(options.voice) : 0;
  await page.waitForTimeout(Math.max((options.hold ?? 5000) * pace, speaking + 700));
  await page.evaluate(() => {
    const card = document.getElementById("demo-card");
    card?.classList.remove("on");
    setTimeout(() => card?.remove(), 500);
  });
  await page.waitForTimeout(500);
}

// In presenter mode, stop between chapters so the presenter can talk;
// press "Resume" in the Playwright Inspector to continue.
export async function chapterBreak(page: Page) {
  if (present && process.env.DEMO_STEP === "1") await page.pause();
}

export async function glide(page: Page, locator: ReturnType<Page["locator"]>) {
  await locator.evaluate(el => el.scrollIntoView({ block: "center", behavior: "smooth" }));
  await page.waitForTimeout(350);
  const box = await locator.boundingBox();
  if (box) await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2, { steps: 14 });
}

export async function tap(page: Page, locator: ReturnType<Page["locator"]>) {
  await glide(page, locator);
  await locator.click();
}

export async function type(page: Page, locator: ReturnType<Page["locator"]>, text: string) {
  await glide(page, locator);
  await locator.click();
  await locator.pressSequentially(text, { delay: 28 * pace });
}
