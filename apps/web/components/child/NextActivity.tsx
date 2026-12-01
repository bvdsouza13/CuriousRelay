"use client";
import { useRouter } from "next/navigation";
import { api } from "@curious-relay/api-client";
import type { Dashboard, ReadingSession, NextAction } from "@/lib/types";
import { ErrorBox, useAction } from "../ui";

export default function NextActivity({ dashboard }: { dashboard: Dashboard | null }) {
  const router = useRouter();
  const action = useAction();
  const open = async (item: NextAction) => {
    if (item.kind === "reading" || item.kind === "reading_session") {
      const session = await action.run(() => api<ReadingSession>(item.kind === "reading" ? "/reading/sessions" : `/reading/sessions/${item.resource_id}/state`, {
        method: "POST", body: JSON.stringify(item.kind === "reading" ? { passage_id: item.resource_id, passage_version_id: item.version_id, mode: item.mode || "learning", read_with_adult: !!item.read_with_adult } : { action: "resume", expected_current_version: item.version_id }),
      }));
      if (session) router.push(`/coaches/reading?session=${encodeURIComponent(session.id)}`);
    } else if (item.kind === "routine") {
      document.getElementById("today-routines")?.scrollIntoView({ behavior: "auto", block: "center" });
      document.getElementById("today-routines")?.focus();
    } else if (item.kind === "soccer" && item.route.startsWith("/coaches/soccer?")) router.push(item.route);
  };
  const item = dashboard?.next_activity;
  if (!dashboard) return null;
  return <section className={`panel next-activity ${item?.kind.startsWith("reading") ? "next-reading" : item?.kind === "soccer" ? "next-soccer" : "next-routine"}`} aria-label="A next step">
    <ErrorBox message={action.error}/>
    {item ? <><p className="eyebrow">A next step for you</p><h2>{item.title}</h2><p>{item.reason}{item.estimated_minutes ? ` About ${item.estimated_minutes} minutes.` : ""}</p><button className="btn" disabled={action.busy} onClick={() => void open(item)}>{item.kind === "reading_session" ? "Resume reading" : item.kind === "routine" ? "See my routine" : item.read_with_adult ? "Read with an adult" : "Let’s begin"}</button>
      {!!dashboard.alternatives?.length && <details><summary>Or choose another small step</summary><div className="row">{dashboard.alternatives.map(alternative => <button key={`${alternative.kind}:${alternative.resource_id}`} className="btn secondary" disabled={action.busy} onClick={() => void open(alternative)}>{alternative.title}</button>)}</div></details>}
    </> : <><h2>Room for your next idea</h2><p>Explore your coaches, write a thought, or ask your parent to prepare a starter activity.</p></>}
  </section>;
}
