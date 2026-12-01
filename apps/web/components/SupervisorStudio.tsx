"use client";

import { useEffect, useRef, useState } from "react";
import { Sparkles } from "lucide-react";
import { api } from "@curious-relay/api-client";
import { useFeature } from "@/lib/features";
import {
  ErrorBox,
  humanize,
  Loading,
  Status,
  useAction,
  useResource,
} from "./ui";
import styles from "./SupervisorStudio.module.css";

type Domain = "reading" | "soccer" | "routines" | "discoveries" | "social";
type Candidate = {
  id: string;
  title: string;
  domain: Domain;
  estimated_minutes: number | null;
  duration_kind: string;
  href?: string | null;
};
type Effect =
  | { kind: "save_daily_plan"; candidate_ids: string[] }
  | {
      kind: "add_routine" | "create_story_draft" | "create_discovery_draft";
      candidate_id: string;
      title?: string | null;
      weekdays?: number[];
    };
type Preview = {
  revision: number;
  preview_hash: string;
  effects: Effect[];
  candidates: Candidate[];
  allocations: Record<string, number>;
  unresolved: string[];
  local_date: string;
};
type Run = {
  id: string;
  child_id: string;
  status: string;
  revision: number;
  mode: string;
  question?: string | null;
  goal?: string;
  trace: { kind: string; specialist?: string; status?: string }[];
  preview?: Preview | null;
  result_ids: string[];
  error?: string | null;
};
const domains: [Domain, string][] = [
  ["reading", "Reading"],
  ["soccer", "Soccer"],
  ["routines", "Routines"],
  ["discoveries", "Discoveries"],
  ["social", "Social stories"],
];
const effectsLabel = {
  save_daily_plan: "Save to Today",
  add_routine: "Add a routine",
  create_story_draft: "Create a private story draft",
  create_discovery_draft: "Create a private discovery draft",
};
const active = new Set(["queued", "running"]);
function localDay(timezone: string) {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone: timezone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(new Date());
  return ["year", "month", "day"]
    .map((key) => parts.find((p) => p.type === key)?.value)
    .join("-");
}
function candidateIds(effects: Effect[]) {
  return [
    ...new Set(
      effects.flatMap((effect) =>
        effect.kind === "save_daily_plan"
          ? effect.candidate_ids
          : [effect.candidate_id],
      ),
    ),
  ];
}

function Review({
  row,
  send,
}: {
  row: Run;
  send: (
    suffix: "messages" | "preview" | "decision" | "cancel",
    body: object,
  ) => Promise<Run | null>;
}) {
  const preview = row.preview!;
  const [selected, setSelected] = useState(() => candidateIds(preview.effects));
  const [enabled, setEnabled] = useState(() => preview.effects.map(() => true));
  const [allocations, setAllocations] = useState<Record<string, number>>(
    preview.allocations || {},
  );
  const [dirty, setDirty] = useState(false);
  const [acceptPartial, setAcceptPartial] = useState(false);
  const [routineSources, setRoutineSources] = useState<string[]>([]);
  const [routineTitles, setRoutineTitles] = useState<Record<string, string>>(
    {},
  );
  const ordered = [...preview.candidates].sort((a, b) => {
    const ai = selected.indexOf(a.id),
      bi = selected.indexOf(b.id);
    return (ai < 0 ? 100 : ai) - (bi < 0 ? 100 : bi);
  });
  const move = (id: string, delta: number) => {
    setSelected((previous) => {
      const next = [...previous];
      const index = next.indexOf(id);
      const to = index + delta;
      if (index >= 0 && to >= 0 && to < next.length)
        [next[index], next[to]] = [next[to], next[index]];
      return next;
    });
    setDirty(true);
  };
  const editing = row.status === "awaiting_review";
  const chosen = preview.candidates.filter(
    (candidate) =>
      selected.includes(candidate.id) &&
      ["reading", "soccer", "routines"].includes(candidate.domain),
  );
  const known = chosen.reduce(
    (total, candidate) =>
      total + (allocations[candidate.id] ?? candidate.estimated_minutes ?? 0),
    0,
  );
  const unknown = chosen.some(
    (candidate) => !allocations[candidate.id] && !candidate.estimated_minutes,
  );
  return (
    <div className="stack">
      <p>
        <strong>Plan for {preview.local_date}</strong> ·{" "}
        {!chosen.length
          ? "Private draft preview"
          : unknown
            ? `${known} known minutes; some durations are unknown`
            : `${known} minutes including any parent estimates`}
      </p>
      <fieldset className={styles.choices} disabled={!editing}>
        <legend>Activities in this preview</legend>
        {ordered
          .filter((candidate) => selected.includes(candidate.id))
          .map((candidate) => (
            <div className="subtle-card stack" key={candidate.id}>
              <label className={styles.choice}>
                <input
                  type="checkbox"
                  checked={selected.includes(candidate.id)}
                  onChange={(event) => {
                    setSelected((ids) =>
                      event.target.checked
                        ? [...ids, candidate.id]
                        : ids.filter((id) => id !== candidate.id),
                    );
                    setDirty(true);
                  }}
                />
                <strong>{candidate.title}</strong>
              </label>
              <small>
                {humanize(candidate.domain)} ·{" "}
                {candidate.estimated_minutes
                  ? `${candidate.estimated_minutes} minutes (${candidate.duration_kind === "estimate" ? "estimated" : "from source"})`
                  : "Duration unknown"}
              </small>
              {editing && selected.includes(candidate.id) && (
                <div className="row">
                  <button
                    type="button"
                    className="btn ghost"
                    disabled={selected.indexOf(candidate.id) === 0}
                    aria-label={`Move ${candidate.title} earlier`}
                    onClick={() => move(candidate.id, -1)}
                  >
                    Move earlier
                  </button>
                  <button
                    type="button"
                    className="btn ghost"
                    disabled={
                      selected.indexOf(candidate.id) === selected.length - 1
                    }
                    aria-label={`Move ${candidate.title} later`}
                    onClick={() => move(candidate.id, 1)}
                  >
                    Move later
                  </button>
                </div>
              )}
              {candidate.href && (
                <a
                  href={candidate.href}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  View source: {candidate.title}
                </a>
              )}
              {editing && selected.includes(candidate.id) && (
                <label className="field">
                  Your estimated minutes for {candidate.title}
                  <input
                    type="number"
                    min={
                      candidate.duration_kind === "source"
                        ? candidate.estimated_minutes || 1
                        : 1
                    }
                    max={180}
                    value={allocations[candidate.id] ?? ""}
                    placeholder="Optional estimate"
                    onChange={(event) => {
                      setAllocations((previous) => {
                        const next = { ...previous };
                        if (event.target.value)
                          next[candidate.id] = Number(event.target.value);
                        else delete next[candidate.id];
                        return next;
                      });
                      setDirty(true);
                    }}
                  />
                </label>
              )}
              {editing &&
                selected.includes(candidate.id) &&
                ["reading", "soccer", "routines"].includes(candidate.domain) &&
                !preview.effects.some(
                  (effect) =>
                    effect.kind === "add_routine" &&
                    effect.candidate_id === candidate.id,
                ) && (
                  <>
                    <label className={styles.choice}>
                      <input
                        type="checkbox"
                        checked={routineSources.includes(candidate.id)}
                        onChange={(event) => {
                          setRoutineSources((ids) =>
                            event.target.checked
                              ? [...ids, candidate.id]
                              : ids.filter((id) => id !== candidate.id),
                          );
                          setDirty(true);
                        }}
                      />
                      Also create a daily routine from {candidate.title}
                    </label>
                    {routineSources.includes(candidate.id) && (
                      <label className="field">
                        Routine title for {candidate.title}
                        <input
                          maxLength={200}
                          value={routineTitles[candidate.id] ?? candidate.title}
                          onChange={(event) => {
                            setRoutineTitles((values) => ({
                              ...values,
                              [candidate.id]: event.target.value,
                            }));
                            setDirty(true);
                          }}
                        />
                      </label>
                    )}
                  </>
                )}
            </div>
          ))}
      </fieldset>
      {editing &&
        preview.effects.some((effect) => effect.kind === "save_daily_plan") && (
          <details>
            <summary>Other eligible activities</summary>
            <div className="stack">
              {ordered
                .filter(
                  (candidate) =>
                    !selected.includes(candidate.id) &&
                    ["reading", "soccer", "routines"].includes(
                      candidate.domain,
                    ),
                )
                .map((candidate) => (
                  <label key={candidate.id} className={styles.choice}>
                    <input
                      type="checkbox"
                      checked={false}
                      onChange={() => {
                        setSelected((ids) => [...ids, candidate.id]);
                        setDirty(true);
                      }}
                    />
                    {candidate.title}
                  </label>
                ))}
            </div>
          </details>
        )}
      <fieldset className={styles.choices} disabled={!editing}>
        <legend>Changes to approve</legend>
        {preview.effects.map((effect, index) => (
          <label key={index} className={styles.choice}>
            <input
              type="checkbox"
              checked={enabled[index]}
              onChange={(event) => {
                setEnabled((previous) =>
                  previous.map((value, at) =>
                    at === index ? event.target.checked : value,
                  ),
                );
                setDirty(true);
              }}
            />
            {effectsLabel[effect.kind]}
            {effect.kind !== "save_daily_plan"
              ? `: ${preview.candidates.find((candidate) => candidate.id === effect.candidate_id)?.title || "Selected source"}`
              : ""}
          </label>
        ))}
      </fieldset>
      {preview.effects.some((effect) => effect.kind.endsWith("draft")) && (
        <p className="muted">
          Drafts stay private in the library. Review and publish them separately
          before a child can open them.
        </p>
      )}
      {!!preview.unresolved?.length && (
        <div className="notice" role="status">
          <div>
            <strong>This preview is incomplete</strong>
            <ul>
              {preview.unresolved.map((reason, index) => (
                <li key={index}>{humanize(reason)}</li>
              ))}
            </ul>
            <p>
              Adjust the request or explicitly save a smaller selection for
              another review.
            </p>
          </div>
        </div>
      )}
      {editing &&
        preview.unresolved.some((reason) =>
          /^No .+ activity selected\.$/.test(reason),
        ) && (
          <label className={styles.choice}>
            <input
              type="checkbox"
              checked={acceptPartial}
              onChange={(event) => {
                setAcceptPartial(event.target.checked);
                setDirty(true);
              }}
            />
            Review a smaller plan without the missing activities
          </label>
        )}
      {editing && (
        <div className="row">
          {dirty ? (
            <button
              className="btn secondary"
              disabled={!selected.length || !enabled.some(Boolean)}
              onClick={() => {
                const effects = preview.effects
                  .filter((_, index) => enabled[index])
                  .flatMap<Effect>((effect) => {
                    if (effect.kind === "save_daily_plan") {
                      const ids = selected.filter((id) =>
                        ["reading", "soccer", "routines"].includes(
                          preview.candidates.find(
                            (candidate) => candidate.id === id,
                          )?.domain || "",
                        ),
                      );
                      return ids.length
                        ? [{ ...effect, candidate_ids: ids }]
                        : [];
                    }
                    return selected.includes(effect.candidate_id)
                      ? [effect]
                      : [];
                  });
                for (const id of routineSources.filter((id) =>
                  selected.includes(id),
                ))
                  effects.push({
                    kind: "add_routine",
                    candidate_id: id,
                    title:
                      routineTitles[id]?.trim() ||
                      preview.candidates.find(
                        (candidate) => candidate.id === id,
                      )?.title,
                    weekdays: [0, 1, 2, 3, 4, 5, 6],
                  });
                void send("preview", {
                  expected_revision: row.revision,
                  accept_partial: acceptPartial,
                  effects,
                  allocations: Object.fromEntries(
                    Object.entries(allocations).filter(([id]) =>
                      selected.includes(id),
                    ),
                  ),
                });
              }}
            >
              Save edits for review
            </button>
          ) : (
            <button
              className="btn"
              disabled={!!preview.unresolved?.length || !preview.effects.length}
              onClick={() =>
                void send("decision", {
                  decision: "apply",
                  revision: row.revision,
                  preview_hash: preview.preview_hash,
                  request_key: `apply-${row.id}-${row.revision}`,
                })
              }
            >
              Approve these changes
            </button>
          )}
          <button
            className="btn ghost"
            onClick={() =>
              void send("decision", {
                decision: "reject",
                revision: row.revision,
                preview_hash: preview.preview_hash,
                request_key: `reject-${row.id}-${row.revision}`,
              })
            }
          >
            Reject preview
          </button>
        </div>
      )}
    </div>
  );
}

function RunCard({ row, refresh }: { row: Run; refresh: () => void }) {
  const action = useAction();
  const [message, setMessage] = useState("");
  const [notice, setNotice] = useState("");
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);
  const send = async (
    suffix: "messages" | "preview" | "decision" | "cancel",
    body: object,
  ) => {
    controller.current?.abort();
    controller.current = new AbortController();
    const result = await action.run(() =>
      api<Run>(`/agents/supervisor/runs/${row.id}/${suffix}`, {
        method: "POST",
        body: JSON.stringify(body),
        signal: controller.current!.signal,
      }),
    );
    if (result) {
      setMessage("");
      setNotice(
        result.status === "applied"
          ? "Approved changes saved. Your child’s Today is ready; any drafts still need publication."
          : result.status === "rejected"
            ? "Preview rejected."
            : "",
      );
      refresh();
    }
    return result ?? null;
  };
  return (
    <article className={`${styles.run} stack`} aria-label="Relay plan">
      <div className="row spread">
        <h3>{row.goal || "Your Relay plan"}</h3>
        <span className="pill">{humanize(row.status)}</span>
      </div>
      <small>
        {row.mode === "local_model"
          ? "Planned by the local reasoning model"
          : "Planned using local rules"}{" "}
        · Revision {row.revision}
      </small>
      {active.has(row.status) && (
        <p role="status">
          Relay is coordinating the selected specialists. You can leave this
          page and return.
        </p>
      )}
      {!!row.trace?.length && (
        <details>
          <summary>Specialists and steps</summary>
          <ol>
            {row.trace.map((step, index) => (
              <li key={index}>
                {step.kind === "delegate"
                  ? "Asked specialist"
                  : humanize(step.kind)}
                {step.specialist ? ` · ${humanize(step.specialist)}` : ""}
                {step.status ? ` · ${humanize(step.status)}` : ""}
              </li>
            ))}
          </ol>
        </details>
      )}
      <fieldset disabled={action.busy} className={styles.unframed}>
        {row.preview && (
          <Review
            key={`${row.id}-${row.revision}-${row.preview.preview_hash}`}
            row={row}
            send={send}
          />
        )}
        {["awaiting_input", "awaiting_review"].includes(row.status) && (
          <form
            className="stack"
            onSubmit={(event) => {
              event.preventDefault();
              void send("messages", {
                text: message.trim(),
                expected_revision: row.revision,
                request_key: `message-${row.id}-${row.revision}-${message.trim().length}`,
              });
            }}
          >
            {row.question && (
              <p className="notice" role="status">
                {row.question}
              </p>
            )}
            <label className="field">
              {row.status === "awaiting_input"
                ? "Answer Relay"
                : "Refine this request"}
              <textarea
                maxLength={1000}
                required
                value={message}
                onChange={(event) => setMessage(event.target.value)}
              />
            </label>
            <button className="btn secondary" disabled={!message.trim()}>
              Send to Relay
            </button>
          </form>
        )}
        {[
          "queued",
          "running",
          "awaiting_input",
          "awaiting_review",
          "failed",
        ].includes(row.status) && (
          <button className="btn ghost" onClick={() => void send("cancel", {})}>
            Cancel this plan
          </button>
        )}
      </fieldset>
      <ErrorBox message={action.error || row.error || null} />
      {row.status === "failed" && (
        <p>
          Your request is retained. Start a new plan when the local service is
          ready.
        </p>
      )}
      {notice && <Status>{notice}</Status>}
    </article>
  );
}

function EnabledStudio({
  childId,
  timezone,
}: {
  childId: string;
  timezone: string;
}) {
  const action = useAction();
  const [goal, setGoal] = useState("");
  const [minutes, setMinutes] = useState("");
  const [chosen, setChosen] = useState<Domain[]>([]);
  const [equipment, setEquipment] = useState("");
  const [location, setLocation] = useState("");
  const [space, setSpace] = useState("");
  const request = useRef<{ input: string; key: string } | null>(null);
  const controller = useRef<AbortController | null>(null);
  const runs = useResource<{ runs: Run[] }>(
    `/agents/supervisor/runs?child_id=${encodeURIComponent(childId)}`,
  );
  const planning = runs.data?.runs.some((row) => active.has(row.status));
  useEffect(() => {
    if (!planning) return;
    const interval = window.setInterval(runs.refresh, 1500);
    return () => window.clearInterval(interval);
  }, [planning, runs.refresh]);
  useEffect(() => () => controller.current?.abort(), []);
  return (
    <section
      className={`panel stack ${styles.studio}`}
      aria-label="Plan with Relay"
    >
      <div className="row">
        <Sparkles size={28} aria-hidden="true" />
        <div>
          <p className="eyebrow">One request. Your approval.</p>
          <h2>Plan with Relay</h2>
        </div>
      </div>
      <p>
        Bring reading, soccer, routines and discoveries into one plan for today.
        Relay asks the specialists, then you review every change.
      </p>
      <form
        className="stack"
        onSubmit={async (event) => {
          event.preventDefault();
          const body = {
            child_id: childId,
            goal: goal.trim(),
            local_date: localDay(timezone),
            minutes: minutes ? Number(minutes) : null,
            domains: chosen.length ? chosen : null,
            equipment: equipment.trim()
              ? equipment
                  .split(",")
                  .map((value) => value.trim())
                  .filter(Boolean)
              : null,
            space:
              location || space
                ? {
                    location: location || null,
                    space_m2: space ? Number(space) : null,
                  }
                : null,
          };
          const input = JSON.stringify(body);
          if (request.current?.input !== input)
            request.current = { input, key: crypto.randomUUID() };
          controller.current?.abort();
          controller.current = new AbortController();
          const result = await action.run(() =>
            api<Run>("/agents/supervisor/runs", {
              method: "POST",
              body: JSON.stringify({
                ...body,
                request_key: request.current!.key,
              }),
              signal: controller.current!.signal,
            }),
          );
          if (result) {
            request.current = null;
            runs.refresh();
          }
        }}
      >
        <fieldset className={`stack ${styles.unframed}`} disabled={action.busy}>
          <label className="field">
            What would you like Relay to plan?
            <textarea
              required
              maxLength={1000}
              placeholder="Prepare 25 minutes of reading and soccer. We have a ball, no cones, and a small outdoor space."
              value={goal}
              onChange={(event) => setGoal(event.target.value)}
            />
          </label>
          <div className={styles.fields}>
            <label className="field">
              Time available in minutes
              <input
                type="number"
                min={1}
                max={180}
                value={minutes}
                onChange={(event) => setMinutes(event.target.value)}
                placeholder="Optional"
              />
            </label>
            <label className="field">
              Available equipment
              <input
                maxLength={300}
                value={equipment}
                onChange={(event) => setEquipment(event.target.value)}
                placeholder="ball, cones (optional)"
              />
            </label>
            <label className="field">
              Practice location
              <select
                value={location}
                onChange={(event) => setLocation(event.target.value)}
              >
                <option value="">Not specified</option>
                <option value="indoor">Indoor</option>
                <option value="outdoor">Outdoor</option>
              </select>
            </label>
            <label className="field">
              Space in square metres
              <input
                type="number"
                min={0.1}
                max={10000}
                step="any"
                value={space}
                onChange={(event) => setSpace(event.target.value)}
                placeholder="Optional"
              />
            </label>
          </div>
          <fieldset className={styles.choices}>
            <legend>Include these areas (optional)</legend>
            <div className="row">
              {domains.map(([domain, label]) => (
                <label key={domain} className={styles.choice}>
                  <input
                    type="checkbox"
                    checked={chosen.includes(domain)}
                    onChange={(event) =>
                      setChosen((values) =>
                        event.target.checked
                          ? [...values, domain]
                          : values.filter((value) => value !== domain),
                      )
                    }
                  />
                  {label}
                </label>
              ))}
            </div>
          </fieldset>
          <button className="btn" disabled={!goal.trim()}>
            {action.busy ? "Starting Relay…" : "Ask Relay to plan"}
          </button>
        </fieldset>
      </form>
      <ErrorBox message={action.error || runs.error} />
      {runs.loading && !runs.data && <Loading />}
      {runs.data?.runs.map((row) => (
        <RunCard key={row.id} row={row} refresh={runs.refresh} />
      ))}
    </section>
  );
}
export default function SupervisorStudio(props: {
  childId: string;
  timezone: string;
}) {
  const enabled = useFeature("supervisor");
  return enabled ? <EnabledStudio key={props.childId} {...props} /> : null;
}
