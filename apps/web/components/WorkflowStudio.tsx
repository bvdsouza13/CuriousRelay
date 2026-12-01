"use client";

import { useRef, useState } from "react";
import { useFeature } from "@/lib/features";
import { api, type components } from "@curious-relay/api-client";
import {
  ErrorBox,
  humanize,
  Loading,
  Status,
  useAction,
  useResource,
} from "./ui";

type Workflow = components["schemas"]["WorkflowView"];
type WorkflowKind = Workflow["kind"];

const labels: Record<WorkflowKind, string> = {
  daily_plan: "Daily activity plan",
  story_draft: "Social story draft",
};

function WorkflowCard({
  row,
  refresh,
}: {
  row: Workflow;
  refresh: () => void;
}) {
  const action = useAction();
  const [notice, setNotice] = useState("");
  const decide = async (decision: "apply" | "reject") => {
    if (!row.preview_hash) return;
    const result = await action.run(() =>
      api<Workflow>(`/agents/workflows/${row.id}/decision`, {
        method: "POST",
        body: JSON.stringify({ decision, preview_hash: row.preview_hash }),
      }),
    );
    if (result) {
      setNotice(
        result.status === "rejected"
          ? "Proposal rejected."
          : row.kind === "daily_plan"
            ? "Plan saved for Today."
            : "Private draft saved to the Social stories library for review.",
      );
      refresh();
    }
  };
  return (
    <article className="subtle-card stack">
      <div className="row spread">
        <h3>{labels[row.kind]}</h3>
        <span className="pill">{humanize(row.status)}</span>
      </div>
      <p className="muted">
        {row.mode === "local"
          ? "Selected with the local model"
          : "Selected by local rules"}
      </p>
      {!!row.activities?.length && (
        <ol className="drill-steps">
          {row.activities.map((activity) => (
            <li key={activity.resource_id}>
              <strong>{activity.title}</strong>
              <p>{activity.reason}</p>
            </li>
          ))}
        </ol>
      )}
      {row.story && (
        <div className="stack">
          <h4>{row.story.draft_title}</h4>
          <small>Approved source story: {row.story.source_title}</small>
          <p>{row.story.situation}</p>
          <p>{row.story.example}</p>
          <ul className="drill-steps">
            {row.story.choices.map((choice) => (
              <li key={choice}>{choice}</li>
            ))}
          </ul>
        </div>
      )}
      {row.status === "empty" && (
        <p>
          No eligible approved activities or story templates are available for
          this request.
        </p>
      )}
      {!!row.trace?.length && (
        <details>
          <summary>Workflow steps</summary>
          <ol className="drill-steps">
            {row.trace.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ol>
        </details>
      )}
      <ErrorBox message={action.error} />
      {notice && <Status>{notice}</Status>}
      {row.status === "awaiting_review" && (
        <div className="row">
          <button
            className="btn"
            disabled={action.busy}
            onClick={() => void decide("apply")}
          >
            {row.kind === "daily_plan"
              ? "Save plan for Today"
              : "Save private draft"}
          </button>
          <button
            className="btn ghost"
            disabled={action.busy}
            onClick={() => void decide("reject")}
          >
            Reject proposal
          </button>
        </div>
      )}
    </article>
  );
}

export default function WorkflowStudio({ childId }: { childId: string }) {
  const action = useAction();
  const [selection, setKind] = useState<WorkflowKind>("daily_plan");
  const socialEnabled = useFeature("social_practice");
  const kind = socialEnabled ? selection : "daily_plan";
  const [goal, setGoal] = useState("");
  const previous = useRef<{ input: string; key: string } | null>(null);
  const workflows = useResource<components["schemas"]["WorkflowList"]>(
    `/agents/workflows?child_id=${encodeURIComponent(childId)}`,
  );
  return (
    <section className="panel stack" aria-label="Caregiver workflows">
      <h2>Caregiver workflows</h2>
      <form
        className="stack"
        onSubmit={async (event) => {
          event.preventDefault();
          const input = JSON.stringify([childId, kind, goal.trim()]);
          if (previous.current?.input !== input) {
            previous.current = { input, key: crypto.randomUUID() };
          }
          const result = await action.run(() =>
            api<Workflow>("/agents/workflows", {
              method: "POST",
              body: JSON.stringify({
                kind,
                child_id: childId,
                goal: goal.trim(),
                request_key: previous.current?.key,
              }),
            }),
          );
          if (result) {
            previous.current = null;
            setGoal("");
            workflows.refresh();
          }
        }}
      >
        <label className="field">
          What would you like to prepare?
          <select
            value={kind}
            onChange={(e) => setKind(e.target.value as WorkflowKind)}
            disabled={action.busy}
          >
            {Object.entries(labels)
              .filter(([value]) => socialEnabled || value !== "story_draft")
              .map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
          </select>
        </label>
        <label className="field">
          What should it help with?
          <textarea
            required
            maxLength={300}
            value={goal}
            onChange={(e) => setGoal(e.target.value)}
            disabled={action.busy}
          />
        </label>
        <button
          className="btn secondary"
          disabled={action.busy || !goal.trim()}
        >
          {action.busy ? "Preparing proposal…" : "Prepare for review"}
        </button>
      </form>
      <ErrorBox message={action.error || workflows.error} />
      {workflows.loading && !workflows.data && <Loading />}
      {workflows.data?.items.map((row) => (
        <WorkflowCard key={row.id} row={row} refresh={workflows.refresh} />
      ))}
    </section>
  );
}
