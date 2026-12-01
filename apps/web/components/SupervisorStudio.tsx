"use client";

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Sparkles } from "lucide-react";
import { api, ApiError } from "@curious-relay/api-client";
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

function SourceDetails({
  runId,
  candidate,
  preview,
}: {
  runId: string;
  candidate: Candidate;
  preview: Pick<Preview, "revision" | "preview_hash">;
}) {
  const [open, setOpen] = useState(false);
  const params = new URLSearchParams({
    revision: String(preview.revision),
    preview_hash: preview.preview_hash,
  });
  const source = useResource<{
    title: string;
    kind: string;
    version: string | null;
    details: string[];
  }>(
    open
      ? `/agents/supervisor/runs/${runId}/sources/${candidate.id}?${params}`
      : null,
  );
  return (
    <details onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>View source: {candidate.title}</summary>
      {open && (
        <div className="subtle-card">
          {source.loading && <Loading />}
          <ErrorBox message={source.error} />
          {source.data && (
            <>
              <strong>{source.data.title}</strong>
              <p>
                {humanize(source.data.kind)}
                {source.data.version ? ` · Version ${source.data.version}` : ""}
              </p>
              {source.data.details.map((line, index) => (
                <p key={index}>{line}</p>
              ))}
            </>
          )}
        </div>
      )}
    </details>
  );
}

const weekdays = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];

type PreviewEdits = {
  expected_revision: number;
  accept_partial: boolean;
  effects: Effect[];
  allocations: Record<string, number>;
};

type Recovery = { previous: Preview; edits: PreviewEdits; revision: number };
type RunAction = (
  ...args:
    | ["preview", PreviewEdits]
    | ["messages" | "decision" | "cancel", object]
) => Promise<Run | null>;

function effectKey(effect: Effect) {
  return effect.kind === "save_daily_plan"
    ? effect.kind
    : `${effect.kind}:${effect.candidate_id}`;
}

function dailyIds(effects: Effect[]) {
  return (
    effects.find((effect) => effect.kind === "save_daily_plan")
      ?.candidate_ids ?? []
  );
}

function restoreEdits(preview: Preview, recovery?: Recovery) {
  const nextIds = candidateIds(preview.effects);
  const allocations = { ...preview.allocations };
  if (!recovery)
    return {
      selected: nextIds,
      enabled: preview.effects.map(() => true),
      allocations,
      routines: [],
    };

  const { previous, edits } = recovery;
  const available = new Set(
    preview.candidates.map((candidate) => candidate.id),
  );
  const previousIds = candidateIds(previous.effects);
  const editedIds = candidateIds(edits.effects);
  const retainedIds = nextIds.filter(
    (id) => !previousIds.includes(id) || editedIds.includes(id),
  );
  const changedOrder =
    dailyIds(previous.effects).join(",") !== dailyIds(edits.effects).join(",");
  const selected = [
    ...new Set([
      ...(changedOrder
        ? editedIds.filter((id) => retainedIds.includes(id))
        : []),
      ...retainedIds,
      ...editedIds.filter(
        (id) => !previousIds.includes(id) && available.has(id),
      ),
    ]),
  ];
  for (const id of dailyIds(edits.effects)) {
    if (edits.allocations[id] === previous.allocations[id]) continue;
    if (edits.allocations[id] === undefined) delete allocations[id];
    else allocations[id] = edits.allocations[id];
  }

  const previousKeys = new Set(previous.effects.map(effectKey));
  const editedKeys = new Set(edits.effects.map(effectKey));
  const currentKeys = new Set(preview.effects.map(effectKey));
  const enabled = preview.effects.map(
    (effect) =>
      !previousKeys.has(effectKey(effect)) || editedKeys.has(effectKey(effect)),
  );
  const routines = edits.effects.flatMap((effect) =>
    effect.kind === "add_routine" &&
    available.has(effect.candidate_id) &&
    !previousKeys.has(effectKey(effect)) &&
    !currentKeys.has(effectKey(effect))
      ? [effect]
      : [],
  );
  return { selected, enabled, allocations, routines };
}

function Review({
  row,
  send,
  recovery,
}: {
  row: Run;
  send: RunAction;
  recovery?: Recovery;
}) {
  const preview = row.preview!;
  const [initial] = useState(() => restoreEdits(preview, recovery));
  const [selected, setSelected] = useState(initial.selected);
  const [enabled, setEnabled] = useState(initial.enabled);
  const [allocations, setAllocations] = useState(initial.allocations);
  const [dirty, setDirty] = useState(!!recovery);
  const [acceptPartial, setAcceptPartial] = useState(
    recovery?.edits.accept_partial ?? false,
  );
  const [routineSources, setRoutineSources] = useState(
    initial.routines.map((effect) => effect.candidate_id),
  );
  const [routineTitles, setRoutineTitles] = useState<Record<string, string>>(
    Object.fromEntries(
      initial.routines.map((effect) => [
        effect.candidate_id,
        effect.title || "",
      ]),
    ),
  );
  const activityInputs = useRef(new Map<string, HTMLInputElement>());
  const otherActivities = useRef<HTMLDetailsElement>(null);
  const effectsHeading = useRef<HTMLLegendElement>(null);
  const focusActivity = useRef<string | null>(null);
  useLayoutEffect(() => {
    const id = focusActivity.current;
    if (!id) return;
    focusActivity.current = null;
    const input = activityInputs.current.get(id);
    if (input && !selected.includes(id) && otherActivities.current) {
      otherActivities.current.open = true;
    }
    (input ?? effectsHeading.current)?.focus();
  }, [selected]);
  const activityRef = (id: string) => (input: HTMLInputElement | null) => {
    if (input) activityInputs.current.set(id, input);
    else activityInputs.current.delete(id);
  };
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
  const originalSources = candidateIds(preview.effects);
  const hasTodayEffect = preview.effects.some(
    (effect) => effect.kind === "save_daily_plan",
  );
  const otherCandidates = ordered.filter(
    (candidate) =>
      !selected.includes(candidate.id) &&
      (originalSources.includes(candidate.id) ||
        (hasTodayEffect &&
          ["reading", "soccer", "routines"].includes(candidate.domain))),
  );
  const effects = preview.effects
    .filter((_, index) => enabled[index])
    .flatMap<Effect>((effect) => {
      if (effect.kind !== "save_daily_plan")
        return selected.includes(effect.candidate_id) ? [effect] : [];
      const ids = selected.filter(
        (id) =>
          effect.candidate_ids.includes(id) || !originalSources.includes(id),
      );
      return ids.length ? [{ ...effect, candidate_ids: ids }] : [];
    });
  for (const id of routineSources.filter((id) => selected.includes(id))) {
    effects.push({
      kind: "add_routine",
      candidate_id: id,
      title:
        routineTitles[id]?.trim() ||
        preview.candidates.find((candidate) => candidate.id === id)?.title,
      weekdays: [0, 1, 2, 3, 4, 5, 6],
    });
  }
  const daily =
    effects.find((effect) => effect.kind === "save_daily_plan")
      ?.candidate_ids ?? [];
  const chosen = preview.candidates.filter((candidate) =>
    daily.includes(candidate.id),
  );
  const proposedAllocations = Object.fromEntries(
    Object.entries(allocations).filter(([id]) => daily.includes(id)),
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
          ? effects.some((effect) => effect.kind.endsWith("draft")) &&
            effects.every((effect) => effect.kind.endsWith("draft"))
            ? "Private draft preview"
            : "No activities scheduled for Today"
          : unknown
            ? `${known} known minutes; some durations are unknown`
            : `${known} minutes including any parent estimates`}
      </p>
      <fieldset className={styles.choices}>
        <legend>Activities in this preview</legend>
        {ordered
          .filter((candidate) => selected.includes(candidate.id))
          .map((candidate) => (
            <div className="subtle-card stack" key={candidate.id}>
              <label className={styles.choice}>
                <input
                  type="checkbox"
                  ref={activityRef(candidate.id)}
                  disabled={!editing}
                  checked={selected.includes(candidate.id)}
                  onChange={(event) => {
                    focusActivity.current = candidate.id;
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
              {daily.includes(candidate.id) && (
                <small>
                  {humanize(candidate.domain)} ·{" "}
                  {candidate.estimated_minutes
                    ? `${candidate.estimated_minutes} minutes (${candidate.duration_kind === "estimate" ? "estimated" : "from source"})`
                    : "Duration unknown"}
                </small>
              )}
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
              <SourceDetails
                runId={row.id}
                candidate={candidate}
                preview={preview}
              />
              {!editing &&
                daily.includes(candidate.id) &&
                allocations[candidate.id] && (
                  <p>Parent estimate: {allocations[candidate.id]} minutes</p>
                )}
              {editing && daily.includes(candidate.id) && (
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
      {editing && (hasTodayEffect || otherCandidates.length > 0) && (
        <details ref={otherActivities}>
          <summary>Other eligible activities</summary>
          <div className="stack">
            {otherCandidates.map((candidate) => (
              <label key={candidate.id} className={styles.choice}>
                <input
                  type="checkbox"
                  ref={activityRef(candidate.id)}
                  checked={false}
                  onChange={() => {
                    focusActivity.current = candidate.id;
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
        <legend ref={effectsHeading} tabIndex={-1}>
          Changes to approve
        </legend>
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
            {effect.kind === "add_routine"
              ? `: ${effect.title || preview.candidates.find((c) => c.id === effect.candidate_id)?.title} · ${(effect.weekdays ?? [0, 1, 2, 3, 4, 5, 6]).map((day) => weekdays[day]).join(", ")} · 0 points`
              : effect.kind !== "save_daily_plan"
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
              disabled={!effects.length}
              onClick={() => {
                const edits = {
                  expected_revision: row.revision,
                  accept_partial: acceptPartial,
                  effects,
                  allocations: proposedAllocations,
                };
                void send("preview", edits);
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

function RunCard({ row: listed, refresh }: { row: Run; refresh: () => void }) {
  const action = useAction();
  const [message, setMessage] = useState("");
  const [conflict, setConflict] = useState(false);
  const [failedEdits, setFailedEdits] = useState<Omit<Recovery, "revision">>();
  const [recovery, setRecovery] = useState<Recovery>();
  const [returned, setReturned] = useState<{
    run: Run;
    previousListRow: Run;
  } | null>(null);
  // Use the mutation immediately, then defer to refreshed server permissions and status.
  const preferReturned =
    returned &&
    (returned.run.revision > listed.revision ||
      returned.previousListRow === listed);
  const row = preferReturned ? returned.run : listed;
  const heading = useRef<HTMLHeadingElement>(null);
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);
  const send: RunAction = async (...[suffix, body]) => {
    controller.current?.abort();
    controller.current = new AbortController();
    const result = await action.run(async () => {
      try {
        return await api<Run>(`/agents/supervisor/runs/${row.id}/${suffix}`, {
          method: "POST",
          body: JSON.stringify(body),
          signal: controller.current!.signal,
        });
      } catch (err) {
        if (err instanceof ApiError && err.status === 409) {
          setConflict(true);
          setFailedEdits(
            suffix === "preview" && row.preview
              ? { previous: row.preview, edits: body }
              : undefined,
          );
        }
        throw err;
      }
    });
    if (result) {
      setMessage("");
      setReturned({ run: result, previousListRow: listed });
      setConflict(false);
      setRecovery(undefined);
      if (suffix === "preview") heading.current?.focus();
      refresh();
    }
    return result ?? null;
  };
  return (
    <article className={`${styles.run} stack`} aria-label="Relay plan">
      <div className="row spread">
        <h3 tabIndex={-1} ref={heading}>
          {row.goal || "Your Relay plan"}
        </h3>
        <span className="pill">{humanize(row.status)}</span>
      </div>
      <small>
        {!row.preview && !row.question
          ? "Planning mode pending"
          : row.mode === "local_model"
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
      {recovery?.revision === row.revision && (
        <p role="status">
          Current preview loaded. Check your edits before saving.
        </p>
      )}
      <fieldset disabled={action.busy || conflict} className={styles.unframed}>
        {row.preview && (
          <Review
            key={`${row.id}-${row.revision}-${row.preview.preview_hash}`}
            row={row}
            send={send}
            recovery={
              recovery?.revision === row.revision ? recovery : undefined
            }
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
        {["queued", "running", "awaiting_input", "awaiting_review"].includes(
          row.status,
        ) && (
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
      {conflict && (
        <button
          className="btn secondary"
          disabled={action.busy}
          onClick={async () => {
            controller.current?.abort();
            controller.current = new AbortController();
            const current = await action.run(() =>
              api<Run>(`/agents/supervisor/runs/${row.id}`, {
                signal: controller.current?.signal,
              }),
            );
            if (current) {
              setRecovery(
                failedEdits && current.status === "awaiting_review"
                  ? { ...failedEdits, revision: current.revision }
                  : undefined,
              );
              setReturned({ run: current, previousListRow: listed });
              setConflict(false);
              refresh();
              heading.current?.focus();
            }
          }}
        >
          Load current preview
        </button>
      )}
      {row.status === "applied" && (
        <Status>
          Approved changes saved.{" "}
          {row.preview?.effects
            .map((effect) =>
              effect.kind === "save_daily_plan"
                ? "Your child’s Today is ready."
                : effect.kind === "add_routine"
                  ? `Added routine: ${effect.title || row.preview?.candidates.find((c) => c.id === effect.candidate_id)?.title}.`
                  : effect.kind === "create_story_draft"
                    ? "Private story draft created. Review and publish it separately."
                    : "Private discovery draft created. Review and publish it separately.",
            )
            .join(" ")}
        </Status>
      )}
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
    if (!planning || runs.loading) return;
    const interval = window.setTimeout(runs.refresh, 1500);
    return () => window.clearTimeout(interval);
  }, [planning, runs.loading, runs.refresh]);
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
