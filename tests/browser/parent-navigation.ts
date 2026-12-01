import { type Page } from "@playwright/test";
const destination: Record<string, string> = {
  "Family space": "Overview",
  Profiles: "Children",
  Journals: "Children",
  "Practice notes": "Children",
  "Coach preferences": "Children",
  "Routines & goals": "Family plan",
  "Practice & rewards": "Family plan",
  "Money & Future": "Family plan",
  "Data controls": "Settings",
  "Catalog studio": "Library",
  "Content review": "Library",
  "Advanced operations": "Settings",
  Settings: "Settings",
};
export async function parentTool(page: Page, tool: string) {
  const section = destination[tool];
  const primary = page
    .getByRole("link", { name: section, exact: true })
    .first();
  const open=page.getByRole("button",{name:"Open navigation",exact:true});
  await primary.or(open).first().waitFor({state:"visible"});
  if(await open.isVisible())await open.click();
  await primary.click();
  if (tool !== "Family space" && tool !== "Settings")
    await page.getByRole("link", { name: tool, exact: true }).click();
}
