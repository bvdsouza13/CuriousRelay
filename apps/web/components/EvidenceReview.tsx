"use client";
import { useRef, useState } from "react";
import {
  api,
  jsonBody,
  type Child,
  type components,
} from "@curious-relay/api-client";
import {
  Empty,
  ErrorBox,
  Status,
  formatDate,
  humanize,
  useAction,
  useResource,
} from "./ui";

type Review = {
  id: string;
  recorded_at: string;
  score: number | null;
  reason: string;
};
type ReadingEvidence = {
  id: string;
  title: string;
  passage_version: string;
  passage_text: string;
  mode: string;
  status: string;
  questions: {
    id: string;
    version: string;
    prompt: string;
    response: {
      response: string | string[];
      score: number | null;
      classification: string;
      feedback?: string;
    } | null;
    skipped: boolean;
    assistance: unknown;
    corrections: Review[];
  }[];
};
type Observation = {
  id: string;
  context: string;
  recorded_at: string;
  observed_at: string | null;
  metric: { name: string; value: string; unit: string } | null;
};
type PracticeEvidence = {
  id: string;
  title: string;
  drill_version: string;
  status: string;
  created_at: string;
  observations: Observation[];
  skills: string[];
  duration_minutes: number;
  corrections: {
    id: string;
    reason: string;
    status: string;
    original: { status: string; duration_minutes: number };
    at: string;
  }[];
};
type Evidence = {
  reading_sessions: ReadingEvidence[];
  practices: PracticeEvidence[];
  note: string;
};
export default function EvidenceReview({
  childrenProfiles,
}: {
  childrenProfiles: Child[];
}) {
  const [child, setChild] = useState(childrenProfiles[0]?.id || "");
  const [area, setArea] = useState("reading");
  return (
    <div className="stack">
      <div className="field">
        <label htmlFor="evidence-child">Child for caregiver review</label>
        <select
          id="evidence-child"
          value={child}
          onChange={(e) => setChild(e.target.value)}
        >
          {childrenProfiles.map((profile) => (
            <option key={profile.id} value={profile.id}>
              {profile.display_name}
            </option>
          ))}
        </select>
      </div>
      <div
        className="tabs"
        role="tablist"
        aria-label="Caregiver practice evidence"
      >
        <button
          role="tab"
          aria-selected={area === "reading"}
          className={`tab ${area === "reading" ? "active" : ""}`}
          onClick={() => setArea("reading")}
        >
          Reading review
        </button>
        <button
          role="tab"
          aria-selected={area === "soccer"}
          className={`tab ${area === "soccer" ? "active" : ""}`}
          onClick={() => setArea("soccer")}
        >
          Soccer observations
        </button>
      </div>
      {child && <EvidenceList key={child} childId={child} area={area} />}
    </div>
  );
}
function EvidenceList({ childId, area }: { childId: string; area: string }) {
  const content = useResource<Evidence>(
    `/caregiver/evidence?child_id=${encodeURIComponent(childId)}`,
  );
  return (
    <div className="stack">
      <ErrorBox message={content.error} />
      <div className="notice info">
        Caregiver notes add context. They do not replace original answers,
        assistance records, practice confirmations, or awards.
      </div>
      {area === "reading" ? (
        content.data?.reading_sessions.length ? (
          content.data.reading_sessions.map((session) => (
            <article className="panel stack" key={session.id}>
              <div className="row spread">
                <h2>{session.title}</h2>
                <span className="pill">
                  {humanize(session.mode)} · {humanize(session.status)}
                </span>
              </div>
              <details>
                <summary>Read the pinned passage</summary>
                <p className="passage" style={{ marginTop: 16 }}>
                  {session.passage_text}
                </p>
              </details>
              {session.questions.map((question) => (
                <section className="subtle-card stack" key={question.id}>
                  <h3>{question.prompt}</h3>
                  {question.response ? (
                    <>
                      <p style={{ whiteSpace: "pre-wrap" }}>
                        {Array.isArray(question.response.response)
                          ? question.response.response.join(" → ")
                          : question.response.response}
                      </p>
                      <p className="muted">
                        Original recorded result:{" "}
                        {question.response.score === null
                          ? "unresolved"
                          : question.response.score === 1
                            ? "supported by the check"
                            : "not supported by the check"}{" "}
                        · {humanize(question.response.classification)} evidence
                      </p>
                      <details>
                        <summary>Support and response history</summary>
                        <pre
                          style={{
                            whiteSpace: "pre-wrap",
                            overflowWrap: "anywhere",
                          }}
                        >
                          {JSON.stringify(
                            {
                              assistance: question.assistance,
                              response: question.response,
                            },
                            null,
                            2,
                          )}
                        </pre>
                      </details>
                      <ReadingCorrection
                        session={session}
                        question={question}
                        onSaved={content.refresh}
                      />
                      {question.corrections.map((review) => (
                        <div className="panel" key={review.id}>
                          <p>
                            <strong>
                              Caregiver review:{" "}
                              {review.score === null
                                ? "unresolved"
                                : review.score === 1
                                  ? "supported"
                                  : "not supported"}
                            </strong>
                          </p>
                          <p>{review.reason}</p>
                          <small>
                            {formatDate(review.recorded_at)} · recorded
                            separately from the original
                          </small>
                        </div>
                      ))}
                    </>
                  ) : (
                    <p className="muted">
                      {question.skipped
                        ? "This question was skipped."
                        : "No response has been recorded."}
                    </p>
                  )}
                </section>
              ))}
            </article>
          ))
        ) : (
          <Empty title="No reading sessions to review">
            A child’s recorded responses will appear here with their original
            assistance and version context.
          </Empty>
        )
      ) : content.data?.practices.length ? (
        content.data.practices.map((practice) => (
          <article className="panel stack" key={practice.id}>
            <div className="row spread">
              <h2>{practice.title}</h2>
              <span className="pill">{humanize(practice.status)}</span>
            </div>
            <small>Requested {formatDate(practice.created_at)}</small>
            <PracticeCorrection practice={practice} onSaved={content.refresh} />
            <PracticeObservation
              practice={practice}
              onSaved={content.refresh}
            />
            {practice.observations.map((observation) => (
              <div className="subtle-card" key={observation.id}>
                <p>{observation.context}</p>
                {observation.metric && (
                  <p>
                    {observation.metric.name}: {observation.metric.value}{" "}
                    {observation.metric.unit}
                  </p>
                )}
                <small>
                  Caregiver note recorded {formatDate(observation.recorded_at)}
                  {observation.observed_at
                    ? ` · observed ${formatDate(observation.observed_at)}`
                    : " · observation time not specified"}
                </small>
              </div>
            ))}
          </article>
        ))
      ) : (
        <Empty title="No practice records to annotate">
          Soccer practice requests appear here. Adding a note never confirms a
          practice or awards points.
        </Empty>
      )}
    </div>
  );
}
function ReadingCorrection({
  session,
  question,
  onSaved,
}: {
  session: ReadingEvidence;
  question: ReadingEvidence["questions"][number];
  onSaved: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [score, setScore] = useState("unresolved");
  const [message, setMessage] = useState("");
  const key = useRef(crypto.randomUUID());
  const action = useAction();
  return (
    <div className="stack">
      <ErrorBox message={action.error} />
      {message && <Status>{message}</Status>}
      <button
        className="btn secondary"
        onClick={() => setOpen((value) => !value)}
      >
        Add caregiver review
      </button>
      {open && (
        <form
          className="stack"
          onSubmit={async (event) => {
            event.preventDefault();
            const value = await action.run(() =>
              api("/caregiver/evidence/reading-corrections", {
                method: "POST",
                body: jsonBody("ReadingCorrectionInput", {
                  session_id: session.id,
                  question_id: question.id,
                  expected_passage_version: session.passage_version,
                  expected_question_version: question.version,
                  score:
                    score === "unresolved"
                      ? null
                      : score === "supported"
                        ? 1
                        : 0,
                  reason,
                  request_key: key.current,
                }),
              }),
            );
            if (value) {
              setMessage(
                "Caregiver review added. The original response and score are preserved.",
              );
              setOpen(false);
              setReason("");
              key.current = crypto.randomUUID();
              onSaved();
            }
          }}
        >
          <div className="field">
            <label htmlFor={`review-score-${question.id}`}>
              Caregiver judgment for this response
            </label>
            <select
              id={`review-score-${question.id}`}
              value={score}
              onChange={(e) => setScore(e.target.value)}
            >
              <option value="unresolved">Unresolved · needs more review</option>
              <option value="supported">Supported by the passage</option>
              <option value="unsupported">Not supported by the passage</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor={`review-reason-${question.id}`}>
              Reason and evidence for this review
            </label>
            <textarea
              id={`review-reason-${question.id}`}
              minLength={5}
              maxLength={2000}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              required
            />
          </div>
          <div>
            <button className="btn" disabled={action.busy}>
              Append caregiver review
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
function PracticeObservation({
  practice,
  onSaved,
}: {
  practice: PracticeEvidence;
  onSaved: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [message, setMessage] = useState("");
  const key = useRef(crypto.randomUUID());
  const action = useAction();
  return (
    <div className="stack">
      <ErrorBox message={action.error} />
      {message && <Status>{message}</Status>}
      <button
        className="btn secondary"
        onClick={() => setOpen((value) => !value)}
      >
        Add a practice observation
      </button>
      {open && (
        <form
          className="stack"
          onSubmit={async (event) => {
            event.preventDefault();
            const data = new FormData(event.currentTarget);
            const observed = String(data.get("observed_at") || "");
            const value = await action.run(() =>
              api("/caregiver/evidence/observations", {
                method: "POST",
                body: jsonBody("PracticeObservationInput", {
                  practice_id: practice.id,
                  context: String(data.get("context")),
                  skill: (String(data.get("skill")) ||
                    null) as components["schemas"]["PracticeObservationInput"]["skill"],
                  observed_at: observed
                    ? new Date(observed).toISOString()
                    : null,
                  metric_name: String(data.get("metric_name")) || null,
                  metric_value: String(data.get("metric_value")) || null,
                  metric_unit: String(data.get("metric_unit")) || null,
                  request_key: key.current,
                }),
              }),
            );
            if (value) {
              setMessage(
                "Observation added. Practice confirmation and awards were not changed.",
              );
              setOpen(false);
              key.current = crypto.randomUUID();
              onSaved();
            }
          }}
        >
          <div className="field">
            <label htmlFor={`observation-context-${practice.id}`}>
              What you observed and the practice context
            </label>
            <textarea
              id={`observation-context-${practice.id}`}
              name="context"
              minLength={5}
              maxLength={2000}
              required
            />
          </div>
          <div className="field">
            <label htmlFor={`observation-at-${practice.id}`}>
              When you observed it (optional, your local time)
            </label>
            <input
              id={`observation-at-${practice.id}`}
              name="observed_at"
              type="datetime-local"
            />
          </div>
          <label className="field">
            Skill observed (optional)
            <select name="skill">
              <option value="">General practice context</option>
              {practice.skills?.map((skill) => (
                <option value={skill} key={skill}>
                  {humanize(skill)}
                </option>
              ))}
            </select>
          </label>
          <div className="grid-three">
            <div className="field">
              <label htmlFor={`metric-name-${practice.id}`}>
                Optional measure
              </label>
              <input
                id={`metric-name-${practice.id}`}
                name="metric_name"
                maxLength={80}
                placeholder="For example, controlled touches"
              />
            </div>
            <div className="field">
              <label htmlFor={`metric-value-${practice.id}`}>Exact value</label>
              <input
                id={`metric-value-${practice.id}`}
                name="metric_value"
                inputMode="decimal"
                maxLength={100}
              />
            </div>
            <div className="field">
              <label htmlFor={`metric-unit-${practice.id}`}>Unit</label>
              <input
                id={`metric-unit-${practice.id}`}
                name="metric_unit"
                maxLength={40}
                placeholder="For example, count"
              />
            </div>
          </div>
          <small>
            Fill all three measure fields or leave all three blank. These
            contextual observations do not establish mastery.
          </small>
          <div>
            <button className="btn" disabled={action.busy}>
              Append observation
            </button>
          </div>
        </form>
      )}
    </div>
  );
}

function PracticeCorrection({
  practice,
  onSaved,
}: {
  practice: PracticeEvidence;
  onSaved: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [status, setStatus] = useState("voided");
  const [minutes, setMinutes] = useState(practice.duration_minutes);
  const key = useRef(crypto.randomUUID());
  const action = useAction();
  return (
    <div className="stack">
      <button className="btn secondary" onClick={() => setOpen(!open)}>
        Correct practice record
      </button>
      {open && (
        <form
          className="stack"
          onSubmit={async (e) => {
            e.preventDefault();
            const result = await action.run(() =>
              api(`/caregiver/practices/${practice.id}/correct`, {
                method: "POST",
                body: JSON.stringify({
                  expected_status: practice.status,
                  status,
                  duration_minutes: minutes,
                  reason,
                  request_key: key.current,
                }),
              }),
            );
            if (result) {
              key.current = crypto.randomUUID();
              setOpen(false);
              setReason("");
              onSaved();
            }
          }}
        >
          <p>
            The correction retains the original record. Points remain in the
            shared ledger; use an explicit wallet correction if they need
            changing.
          </p>
          <label className="field">
            Corrected participation
            <select value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="voided">Void participation record</option>
              <option value="confirmed">Confirmed participation</option>
            </select>
          </label>
          <label className="field">
            Corrected minutes
            <input
              type="number"
              min={1}
              max={240}
              value={minutes}
              onChange={(e) => setMinutes(+e.target.value)}
            />
          </label>
          <label className="field">
            Reason for practice correction
            <textarea
              required
              minLength={5}
              maxLength={1000}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
          </label>
          <button className="btn" disabled={action.busy}>
            Save practice correction
          </button>
        </form>
      )}
      <ErrorBox message={action.error} />
      {practice.corrections?.map((c) => (
        <div className="notice info" key={c.id}>
          <p>{c.reason}</p>
          <small>
            {humanize(c.original.status)} ({c.original.duration_minutes}{" "}
            minutes) → {humanize(c.status)} · {formatDate(c.at)}
          </small>
        </div>
      ))}
    </div>
  );
}
