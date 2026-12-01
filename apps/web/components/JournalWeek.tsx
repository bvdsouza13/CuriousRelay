"use client";
import { useState } from "react";
import { api } from "@curious-relay/api-client";
import type { JournalEntry } from "@/lib/types";
import { ErrorBox, useAction, useResource } from "./ui";

type Week = {
  week_start: string; timezone: string; count: number; previous_week_count: number;
  days: { date: string; entry_count: number; entry_ids: string[] }[];
  highlights: { id: string; entry: JournalEntry }[];
};

export default function JournalWeek() {
  const [start, setStart] = useState("");
  const week = useResource<Week>(start ? `/journal/week?week_start=${start}` : "/journal/week");
  const action = useAction();
  const move = (offset: number) => {
    if (!week.data) return;
    const date = new Date(`${week.data.week_start}T12:00:00Z`);
    date.setUTCDate(date.getUTCDate() + offset);
    setStart(date.toISOString().slice(0, 10));
  };
  return <section className="panel stack journal-week" aria-label="Weekly journal">
    <div className="row spread"><h2>My Week</h2><div className="row">
      <button className="btn secondary" onClick={() => move(-7)} disabled={week.loading}>Previous week</button>
      <button className="btn secondary" onClick={() => move(7)} disabled={week.loading}>Next week</button>
      <button className="btn ghost" onClick={() => setStart("")}>This week</button>
    </div></div>
    <ErrorBox message={week.error || action.error} />
    {week.data && <>
      <p>Week of {week.data.week_start} · {week.data.timezone}</p>
      <p>{week.data.count} {week.data.count === 1 ? "day" : "days"} with saved thoughts. Previous week: {week.data.previous_week_count}. There is no daily target—write when it helps you.</p>
      <div className="journal-calendar" aria-label="Days with saved entries">
        {week.data.days.map(day => <div className={`subtle-card ${day.entry_count ? "has-entry" : ""}`} key={day.date}>
          <time dateTime={day.date}>{new Date(`${day.date}T12:00:00Z`).toLocaleDateString("en", { weekday: "short", day: "numeric", timeZone: "UTC" })}</time>
          <small>{day.entry_count ? `${day.entry_count} saved` : "No entry"}</small>
        </div>)}
      </div>
      <div className="stack" aria-label="My selected highlights"><h3>Thoughts I chose to revisit</h3>
        {week.data.highlights.length ? week.data.highlights.map(h => <article className="subtle-card" key={h.id}>
          <p style={{whiteSpace:"pre-wrap"}}>{h.entry.text}</p>
          <button className="btn ghost" disabled={action.busy} onClick={async () => {
            const result = await action.run(() => api(`/journal/highlights/${h.id}`, {method:"DELETE"}));
            if (result) week.refresh();
          }}>Remove highlight</button>
        </article>) : <p className="muted">Choose a saved entry below to add a highlight. Only your choices appear here.</p>}
      </div>
    </>}
  </section>;
}
