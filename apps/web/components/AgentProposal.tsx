"use client";
import { useRef, useState } from "react";
import { Sparkles } from "lucide-react";
import { api, errorMessage, type components } from "@curious-relay/api-client";
import { markSaved } from "@/lib/draft-navigation";
import { ErrorBox, Status } from "./ui";

type Proposal = components["schemas"]["AgentProposal"];
export default function AgentProposal({
  kind,
  childId,
}: {
  kind: "planner" | "curator" | "reading" | "soccer";
  childId?: string;
}) {
  const [goal, setGoal] = useState("");
  const [proposal, setProposal] = useState<Proposal | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const awaitingDecision =
    proposal?.review_status === "pending" ||
    proposal?.review_status === "planning";
  const request = useRef<{ signature: string; key: string } | null>(null);
  const title =
    kind === "curator"
      ? "Prepare a library suggestion"
      : kind === "reading"
        ? "Suggest reading practice"
        : kind === "soccer"
          ? "Suggest soccer practice"
          : "Help plan the next small step";
  return (
    <section className="card stack" aria-label={title}>
      <div className="row">
        <Sparkles aria-hidden="true" />
        <h2>{title}</h2>
      </div>
      <p>
        Choose a goal. Review the suggestion before adding anything to your
        family’s plan or library.
      </p>
      <ErrorBox message={error} />
      {!childId ? (
        <p>Select a child to prepare a suggestion.</p>
      ) : (
        <form
          className="stack"
          onSubmit={async (event) => {
            event.preventDefault();
            const form = event.currentTarget;
            setBusy(true);
            setError(null);
            const signature = JSON.stringify([kind, childId, goal]);
            if (!request.current || request.current.signature !== signature)
              request.current = { signature, key: crypto.randomUUID() };
            try {
              setProposal(
                await api<Proposal>("/agents/proposals", {
                  method: "POST",
                  body: JSON.stringify({
                    kind,
                    child_id: childId,
                    goal,
                    input_refs: [],
                    request_key: request.current.key,
                  }),
                }),
              );
              markSaved(form);
            } catch (err) {
              setError(errorMessage(err));
            } finally {
              setBusy(false);
            }
          }}
        >
          <div className="field">
            <label htmlFor={`agent-goal-${kind}`}>
              What would you like help with?
            </label>
            <input
              id={`agent-goal-${kind}`}
              value={goal}
              onChange={(event) => setGoal(event.target.value)}
              maxLength={300}
              required
              placeholder="A short activity for a busy afternoon"
            />
          </div>
          <button className="btn secondary" disabled={busy || awaitingDecision}>
            {busy ? "Preparing a suggestion…" : "Prepare suggestion"}
          </button>
        </form>
      )}
      {proposal && (
        <div className="stack">
          <p className="pill">
            {proposal.mode === "local"
              ? "Local reasoning assistance"
              : "Prepared from available choices · model assistance is off"}
          </p>
          <p>{proposal.explanation}</p>
          {proposal.proposed_actions.map((action, index) => (
            <div className="notice" key={`${action.source_ref}-${index}`}>
              <div>
                <strong>{action.title}</strong>
                <p>
                  {action.kind === "draft_library_item"
                    ? "Creates a library draft for a separate content review."
                    : "Adds a routine to the family plan. This does not award points or confirm practice."}
                </p>
                <details>
                  <summary>Source reference</summary>
                  <code className="source-reference">{action.source_ref}</code>
                </details>
              </div>
            </div>
          ))}
          <p>
            Status: {proposal.review_status}. Expires{" "}
            {new Date(proposal.expires_at).toLocaleString()}.
          </p>
          {(proposal.review_status === "planning" ||
            proposal.review_status === "pending") && (
            <ReviewDecision
              key={proposal.id + proposal.review_status}
              proposal={proposal}
              onResult={(result) => {
                setProposal(result);
                if (result.review_status === "cancelled")
                  request.current = null;
              }}
            />
          )}
          {proposal.review_status === "applied" && (
            <Status>
              Suggestion added. You can review it in your family plan or
              library.
            </Status>
          )}
        </div>
      )}
    </section>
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
function ReviewDecision({
  proposal,
  onResult,
}: {
  proposal: Proposal;
  onResult: (proposal: Proposal) => void;
}) {
  const action = proposal.proposed_actions[0];
  const [title, setTitle] = useState(action?.title || "");
  const [days, setDays] = useState<number[]>(
    action?.weekdays || weekdays.map((_, index) => index),
  );
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const pending = proposal.review_status === "pending";
  const routine = action?.kind === "add_routine";
  async function decide(decision: "check" | "cancel" | "apply") {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      const path = `/agents/proposals/${proposal.id}` as const;
      const result =
        decision === "check"
          ? await api<Proposal>(path)
          : decision === "cancel"
            ? await api<Proposal>(`${path}/cancel`, { method: "POST" })
            : await api<Proposal>(`${path}/apply`, {
                method: "POST",
                body: JSON.stringify({
                  title: title.trim(),
                  ...(routine
                    ? { weekdays: [...days].sort((a, b) => a - b) }
                    : {}),
                }),
              });
      onResult(result);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="stack">
      <ErrorBox message={error} />
      {pending && action && (
        <form
          className="stack"
          onSubmit={(event) => {
            event.preventDefault();
            void decide("apply");
          }}
        >
          <label className="field">
            Suggestion title
            <input
              required
              maxLength={200}
              value={title}
              onChange={(event) => setTitle(event.target.value)}
            />
          </label>
          {routine && (
            <fieldset>
              <legend>Suggested routine weekdays</legend>
              <div className="row">
                {weekdays.map((day, index) => (
                  <label key={day} className="check">
                    <input
                      type="checkbox"
                      checked={days.includes(index)}
                      onChange={(event) =>
                        setDays(
                          event.target.checked
                            ? [...days, index]
                            : days.filter((value) => value !== index),
                        )
                      }
                    />
                    {day}
                  </label>
                ))}
              </div>
              {!days.length && <small>Choose at least one day.</small>}
            </fieldset>
          )}
          <button
            className="btn"
            disabled={busy || !title.trim() || (routine && !days.length)}
          >
            Apply reviewed suggestion
          </button>
        </form>
      )}
      <div className="row">
        {!pending && (
          <button
            className="btn secondary"
            disabled={busy}
            onClick={() => void decide("check")}
          >
            Check suggestion
          </button>
        )}
        <button
          className="btn secondary"
          disabled={busy}
          onClick={() => void decide("cancel")}
        >
          Discard suggestion
        </button>
      </div>
    </div>
  );
}
