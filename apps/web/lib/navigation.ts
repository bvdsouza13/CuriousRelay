import type { Session } from "@curious-relay/api-client";

export const parentSections = {
  overview: { label: "Overview", tools: ["home"] },
  children: {
    label: "Children",
    tools: [
      "profiles",
      "progress",
      "evidence",
      "coach-preferences",
      "memory",
      "communication",
      "journals",
      "preview",
    ],
  },
  plan: { label: "Family plan", tools: ["family", "approvals", "finance"] },
  library: { label: "Library", tools: ["review", "catalog", "activities"] },
  settings: {
    label: "Settings",
    tools: ["settings", "adults", "data", "developer"],
  },
} as const;
export type ParentSection = keyof typeof parentSections;
export const toolLabels: Record<string, string> = {
  home: "Family space",
  preview: "Preview",
  profiles: "Profiles",
  progress: "Coach progress",
  evidence: "Practice notes",
  "coach-preferences": "Coach preferences",
  memory: "Chosen preferences",
  communication: "Conversation starters",
  journals: "Journals",
  family: "Routines & goals",
  approvals: "Practice & rewards",
  finance: "Money & Future",
  review: "Content review",
  catalog: "Catalog studio",
  activities: "Family activities",
  settings: "Household preferences",
  adults: "Adults & invitations",
  data: "Data controls",
  developer: "Advanced operations",
};
const grants: Record<string, string[]> = {
  progress: ["profiles:manage"],
  preview: ["profiles:manage", "child_mode:enter"],
  profiles: ["profiles:manage"],
  evidence: ["profiles:manage"],
  "coach-preferences": ["profiles:manage"],
  memory: ["profiles:manage"],
  communication: ["profiles:manage"],
  journals: ["journals:read", "view_journals"],
  family: ["settings:manage", "manage_settings"],
  approvals: ["confirm_practice", "rewards:approve", "approve_rewards"],
  finance: ["finance:manage"],
  review: ["content:approve", "approve_content"],
  catalog: ["content:approve", "approve_content"],
  settings: ["settings:manage", "manage_settings"],
  adults: ["caregivers:manage"],
  data: ["data:export", "data:delete"],
};
export function toolAllowed(session: Session, tool: string): boolean {
  if (tool === "activities")
    return toolAllowed(session, "family") && toolAllowed(session, "review");
  if (tool === "developer") return session.principal.platform_operator === true;
  const needed = grants[tool];
  return (
    !needed ||
    session.principal.permissions.includes("*") ||
    needed.some((key) => session.principal.permissions.includes(key))
  );
}
export function parentPath(
  section: ParentSection,
  childId?: string,
  tool?: string,
) {
  const params = new URLSearchParams();
  let path = section === "overview" ? "/parent" : `/parent/${section}`;
  if (section === "children" && (tool || childId))
    path += "/" + encodeURIComponent(childId || "all");
  else if (childId) params.set("child", childId);
  if (tool && tool !== "home") path += "/" + encodeURIComponent(tool);
  return path + (params.size ? "?" + params.toString() : "");
}
export function currentParentRoute(pathname: string, search: string) {
  const [, , segment, first, second] = pathname.split("/");
  const section = (segment || "overview") as ParentSection;
  const childId =
    section === "children"
      ? first === "all"
        ? null
        : first
      : new URLSearchParams(search).get("child");
  const tool = section === "children" ? second : first;
  return { section, childId, tool };
}
