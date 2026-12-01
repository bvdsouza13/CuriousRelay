"use client";
import { useRef, useState } from "react";
import { api } from "@curious-relay/api-client";
import {
  ArrowLeft,
  BookOpen,
  Check,
  ChevronRight,
  Lightbulb,
  Play,
  Target,
} from "lucide-react";
import type { Drill, Lesson, Passage, ReadingSession } from "@/lib/types";
import {
  gradeLabel,
  gradeRange,
  strategyStageLabel,
  type GradeCode,
  type StrategyStage,
} from "@/lib/reading-curriculum";
import {
  Empty,
  ErrorBox,
  Loading,
  PageHeading,
  Status,
  humanize,
  useAction,
  useResource,
} from "./ui";
import TranscriptPlayer from "./TranscriptPlayer";
import PracticeMedia from "./PracticeMedia";
import CoachSources, { NextActivities } from "./CoachSources";
import { SoccerVideoLibrary } from "./VideoLibrary";
import type { Preferences } from "./CoachPreferences";
import DrillDiagram, { type Visual } from "./DrillDiagram";

type ReadingProps = { onBack: () => void; onAward: () => void };
type StrategyAid = {
  title: string;
  guidance: string;
  organizer_prompts: string[];
};
type ExternalReadingLink = {
  id: string;
  title: string;
  provider: "ixl";
  grade_min: GradeCode;
  grade_max: GradeCode;
  access_note: string;
  open_path: string;
};
function nextUnanswered(session: ReadingSession) {
  return session.questions.findIndex(
    (question) =>
      !Object.hasOwn(session.responses || {}, question.id) &&
      !session.skipped?.includes(question.id),
  );
}
export function ReadingCoach(props: ReadingProps) {
  const id = new URLSearchParams(window.location.search).get("session");
  const resumed = useResource<ReadingSession>(
    id ? `/reading/sessions/${encodeURIComponent(id)}` : null,
  );
  if (id && !resumed.data)
    return resumed.error ? (
      <>
        <ErrorBox message={resumed.error} />
        <button className="btn secondary" onClick={props.onBack}>
          Return to coaches
        </button>
      </>
    ) : (
      <Loading />
    );
  return (
    <ReadingPractice
      {...props}
      initial={resumed.data?.status === "in_progress" ? resumed.data : null}
    />
  );
}
function ReadingPractice({
  onBack,
  onAward,
  initial,
}: ReadingProps & { initial: ReadingSession | null }) {
  const preferences = useResource<Preferences>("/coaches/preferences");
  const [skill, setSkill] = useState("");
  const [topic, setTopic] = useState("");
  const [challenge, setChallenge] = useState("");
  const [grade, setGrade] = useState("");
  const [age, setAge] = useState("");
  const [filters, setFilters] = useState("");
  const catalog = useResource<{
    items: Passage[];
    demo: boolean;
    filters: { topics: string[]; skills: string[]; grades: GradeCode[] };
  }>(filters ? `/reading/passages?${filters}` : "/reading/passages");
  const resumable = useResource<{ items: ReadingSession[] }>(
    "/reading/sessions",
  );
  const [session, setSession] = useState<ReadingSession | null>(initial);
  const [mode, setMode] = useState<"learning" | "independent">(
    initial?.mode || "learning",
  );
  const [readWithAdult, setReadWithAdult] = useState(false);
  const [aids, setAids] = useState<Record<string, StrategyAid>>({});
  const externalFilters = new URLSearchParams(filters);
  externalFilters.delete("topic");
  externalFilters.delete("challenge");
  externalFilters.delete("age");
  const external = useResource<{ items: ExternalReadingLink[] }>(
    session ? null : `/coaches/reading/external-resources?${externalFilters}`,
  );
  const firstUnanswered = initial ? nextUnanswered(initial) : 0;
  const [index, setIndex] = useState(
    firstUnanswered < 0 && initial
      ? Math.max(0, initial.questions.length - 1)
      : firstUnanswered,
  );
  const [response, setResponse] = useState("");
  const [sequence, setSequence] = useState<string[]>([]);
  const [visual, setVisual] = useState<Visual | null>(null);
  const [answered, setAnswered] = useState(firstUnanswered < 0);
  const [hint, setHint] = useState("");
  const [feedback, setFeedback] = useState("");
  const [finished, setFinished] = useState<{
    message: string;
    awarded_points: number;
  } | null>(null);
  const action = useAction();
  const question = session?.questions[index];
  const start = async (passage_id: string, passage_version_id?: string) => {
    const value = await action.run(() =>
      api<ReadingSession>("/reading/sessions", {
        method: "POST",
        body: JSON.stringify({ passage_id, passage_version_id, mode, read_with_adult: readWithAdult }),
      }),
    );
    if (value) {
      setSession(value);
      setAids({});
      setIndex(0);
      setResponse("");
      setSequence([]);
      setVisual(null);
      setAnswered(false);
      setHint("");
      setFeedback("");
      setFinished(null);
    }
  };
  const strategyAids = (stage: StrategyStage) => {
    const available = session?.strategies?.filter((strategy) => strategy.stage === stage);
    if (!session || !available?.length) return null;
    return (
      <section className="stack" aria-label={strategyStageLabel[stage]}>
        <h3>{strategyStageLabel[stage]}</h3>
        {available.map((strategy) => {
          const aid = aids[strategy.version_id];
          return aid ? (
            <div className="notice info stack" key={strategy.version_id}>
              <strong>{aid.title}</strong>
              <p>{aid.guidance}</p>
              {!!aid.organizer_prompts.length && (
                <ul>
                  {aid.organizer_prompts.map((prompt, index) => (
                    <li key={index}>{prompt}</li>
                  ))}
                </ul>
              )}
            </div>
          ) : (
            <button
              className="btn secondary"
              disabled={action.busy}
              key={strategy.version_id}
              onClick={async () => {
                const opened = await action.run(() =>
                  api<StrategyAid>(`/reading/sessions/${session.id}/strategies/${encodeURIComponent(strategy.version_id)}`, {
                    method: "POST",
                  }),
                );
                if (opened) setAids((current) => ({ ...current, [strategy.version_id]: opened }));
              }}
            >
              <Lightbulb size={18} />
              {strategy.title}
            </button>
          );
        })}
      </section>
    );
  };
  const answer = async (skip = false) => {
    if (!session || !question) return;
    const value = await action.run(() =>
      api<{
        status: string;
        feedback: string;
        score: number | null;
        assistance_classification: string;
      }>(`/reading/sessions/${session.id}/answer`, {
        method: "POST",
        body: JSON.stringify({
          question_id: question.id,
          response: question.type === "sequence" ? sequence : response,
          skip,
        }),
      }),
    );
    if (value) {
      setAnswered(true);
      setFeedback(
        value.feedback ||
          (skip
            ? "You skipped this question."
            : "Your response has been recorded."),
      );
    }
  };
  const next = async () => {
    if (!session || !session.questions[index + 1]) return;
    const opened = await action.run(() =>
      api(`/reading/sessions/${session.id}/exposure`, {
        method: "POST",
        body: JSON.stringify({ question_id: session.questions[index + 1].id }),
      }),
    );
    if (!opened) return;
    setIndex((v) => v + 1);
    setResponse("");
    setSequence([]);
    setVisual(null);
    setAnswered(false);
    setHint("");
    setFeedback("");
  };
  const finish = async () => {
    if (!session) return;
    const value = await action.run(() =>
      api<{ message: string; awarded_points: number }>(
        `/reading/sessions/${session.id}/finish`,
        { method: "POST", body: "{}" },
      ),
    );
    if (value) {
      setFinished(value);
      resumable.refresh();
      onAward();
    }
  };
  return (
    <>
      <button
        className="btn ghost back-button"
        onClick={async () => {
          if (session && !finished) {
            const paused = await action.run(() =>
              api(`/reading/sessions/${session.id}/state`, {
                method: "POST",
                body: JSON.stringify({ action: "pause" }),
              }),
            );
            if (!paused) return;
          }
          onBack();
        }}
      >
        <ArrowLeft size={18} />
        All coaches
      </button>
      <PageHeading
        eyebrow="Reading Coach"
        title={session ? session.passage.title : "A new idea starts here."}
      >
        Choose a passage that catches your curiosity. Take it one question at a
        time.
      </PageHeading>
      <ErrorBox message={catalog.error || action.error} />
      {finished ? (
        <div className="panel stack">
          <BookOpen size={34} />
          <h2>Time to turn the page.</h2>
          <p>{finished.message}</p>
          {finished.awarded_points > 0 && (
            <Status>
              {finished.awarded_points} participation points added.
            </Status>
          )}
          <div>
            <button
              className="btn"
              onClick={() => {
                setSession(null);
                setFinished(null);
              }}
            >
              Choose another passage
            </button>
          </div>
        </div>
      ) : session && question ? (
        <div className="reading-layout">
          <article className="panel stack">
            <div className="row spread">
              <span className="pill">{humanize(session.mode || "learning")} mode</span>
              <span className="muted">{session.passage.word_count} words</span>
            </div>
            {session.prior_exposure && (
              <div className="notice info">
                You have seen this passage before. This practice is recorded as
                a repeat.
              </div>
            )}
            {strategyAids("before")}
            <div className="passage">{session.passage.text}</div>
            {strategyAids("during")}
            {strategyAids("after")}
            <div className="row">
              <button
                className="btn secondary"
                disabled={action.busy}
                onClick={async () => {
                  const paused = await action.run(() =>
                    api(`/reading/sessions/${session.id}/state`, {
                      method: "POST",
                      body: JSON.stringify({ action: "pause" }),
                    }),
                  );
                  if (paused) {
                    setSession(null);
                    resumable.refresh();
                  }
                }}
              >
                Pause reading
              </button>
              <button
                className="btn ghost"
                disabled={action.busy}
                onClick={async () => {
                  const abandoned = await action.run(() =>
                    api(`/reading/sessions/${session.id}/state`, {
                      method: "POST",
                      body: JSON.stringify({ action: "abandon" }),
                    }),
                  );
                  if (abandoned) {
                    setSession(null);
                    resumable.refresh();
                  }
                }}
              >
                End without completing
              </button>
            </div>
            <small>
              Pausing and ending early do not award completion points.
            </small>
            <CoachSources
              domain="reading"
              activityVersion={session.passage.version_id}
              request={{
                target_skill: skill || "recall",
                activity_ids: [session.passage.id],
                audience_age: Number(age) || 8,
                reading_challenge: Number(challenge) || 5,
              }}
            />
          </article>
          <section className="panel question-panel stack">
            <div>
              <p className="question-number">
                Question {index + 1} of {session.questions.length}
              </p>
              <h2>{question.prompt}</h2>
            </div>
            {question.type === "sequence" ? (
              <fieldset className="stack" disabled={answered || action.busy}>
                <legend>Choose events in the order they happened</legend>
                <ol className="stack" aria-label="Your chosen order">
                  {sequence.map((option, position) => (
                    <li key={option}>
                      <div className="subtle-card stack">
                        <span>{option}</span>
                        <div className="row">
                          <button
                            className="btn secondary"
                            disabled={position === 0 || answered || action.busy}
                            onClick={() =>
                              setSequence((current) => {
                                const next = [...current];
                                [next[position - 1], next[position]] = [
                                  next[position],
                                  next[position - 1],
                                ];
                                return next;
                              })
                            }
                            aria-label={`Move event ${position + 1} earlier`}
                          >
                            Move earlier
                          </button>
                          <button
                            className="btn ghost"
                            onClick={() =>
                              setSequence((current) =>
                                current.filter((value) => value !== option),
                              )
                            }
                            aria-label={`Remove event ${position + 1}`}
                          >
                            Remove
                          </button>
                        </div>
                      </div>
                    </li>
                  ))}
                </ol>
                {question.options
                  ?.filter((option) => !sequence.includes(option))
                  .map((option) => (
                    <button
                      key={option}
                      className="choice"
                      onClick={() =>
                        setSequence((current) => [...current, option])
                      }
                    >
                      Add next: {option}
                    </button>
                  ))}
              </fieldset>
            ) : question.options?.length ? (
              <fieldset
                className="answer-options"
                disabled={answered || action.busy}
              >
                <legend className="sr-only">Choose your answer</legend>
                {question.options.map((option) => (
                  <label key={option} className="choice">
                    <input
                      type="radio"
                      name="answer"
                      value={option}
                      checked={response === option}
                      onChange={() => setResponse(option)}
                    />
                    {option}
                  </label>
                ))}
              </fieldset>
            ) : (
              <div className="field">
                <label htmlFor="reading-answer">Your thoughts</label>
                <textarea
                  id="reading-answer"
                  value={response}
                  disabled={answered}
                  onChange={(e) => setResponse(e.target.value)}
                  placeholder="Write what you think…"
                />
              </div>
            )}
            {!answered && (
              <button
                className="btn ghost"
                disabled={action.busy}
                onClick={async () => {
                  const result = await action.run(() =>
                    api(`/reading/sessions/${session.id}/assistance`, {
                      method: "POST",
                      body: JSON.stringify({
                        question_id: question.id,
                        kind: "read_aloud",
                      }),
                    }),
                  );
                  if (result)
                    setHint(
                      "Read-aloud support recorded. Ask someone to read this passage or question with you.",
                    );
                }}
              >
                Someone is reading with me
              </button>
            )}
            {hint && (
              <div className="notice info">
                <Lightbulb size={20} />
                {hint}
              </div>
            )}
            {!!question.permitted_visual_ids?.length && (
              <div className="stack">
                {question.permitted_visual_ids.map((id) => (
                  <button
                    key={id}
                    className="btn secondary"
                    disabled={action.busy || answered}
                    onClick={async () => {
                      const value = await action.run(() =>
                        api<Visual>(
                          `/visuals/${encodeURIComponent(id)}/exposure?session_id=${encodeURIComponent(session.id)}`,
                          { method: "POST", body: "{}" },
                        ),
                      );
                      if (value) setVisual(value);
                    }}
                  >
                    Open reading organizer
                  </button>
                ))}
                <small>
                  Opening this learning organizer records support for this
                  question.
                </small>
                {visual && <DrillDiagram visual={visual} />}
              </div>
            )}
            {feedback && (
              <div className="question-feedback" role="status">
                {feedback}
              </div>
            )}
            {answered ? (
              <div className="row">
                <button
                  className="btn"
                  disabled={action.busy}
                  onClick={
                    index === session.questions.length - 1 ? finish : next
                  }
                >
                  {index === session.questions.length - 1
                    ? "Finish reading"
                    : "Next question"}
                  <ChevronRight size={18} />
                </button>
              </div>
            ) : (
              <>
                <div className="row">
                  <button
                    className="btn"
                    disabled={
                      action.busy ||
                      (question.type === "sequence"
                        ? sequence.length === 0
                        : !response.trim())
                    }
                    onClick={() => answer()}
                  >
                    Submit my answer
                    <Check size={18} />
                  </button>
                  <button
                    className="btn ghost"
                    disabled={action.busy}
                    onClick={() => answer(true)}
                  >
                    Skip this question
                  </button>
                </div>
                <button
                  className="text-link"
                  disabled={action.busy}
                  onClick={async () => {
                    const value = await action.run(() =>
                      api<{ hint: string }>(
                        `/reading/sessions/${session.id}/hint`,
                        {
                          method: "POST",
                          body: JSON.stringify({ question_id: question.id }),
                        },
                      ),
                    );
                    if (value) setHint(value.hint);
                  }}
                >
                  <Lightbulb
                    size={16}
                    style={{ display: "inline", marginRight: 7 }}
                  />
                  I’d like a hint
                </button>
                {session.mode === "independent" && (
                  <small>
                    A hint is always available. Using one records this answer as
                    supported practice.
                  </small>
                )}
              </>
            )}
          </section>
        </div>
      ) : (
        <div className="stack">
          <NextActivities domain="reading" onChoose={start} />
          {!!resumable.data?.items.length && (
            <section className="panel stack">
              <h2>Pick up where you paused</h2>
              {resumable.data.items.map((saved) => (
                <button
                  className="btn secondary"
                  key={saved.id}
                  onClick={async () => {
                    const resumed = await action.run(() =>
                      api<ReadingSession>(
                        `/reading/sessions/${saved.id}/state`,
                        {
                          method: "POST",
                          body: JSON.stringify({ action: "resume" }),
                        },
                      ),
                    );
                    if (!resumed) return;
                    setSession(resumed);
                    setMode(saved.mode || "learning");
                    setReadWithAdult(false);
                    setAids({});
                    const nextIndex = nextUnanswered(resumed);
                    setIndex(
                      nextIndex < 0 ? saved.questions.length - 1 : nextIndex,
                    );
                    setResponse("");
                    setSequence([]);
                    setHint("");
                    setVisual(null);
                    setAnswered(nextIndex < 0);
                    setFeedback(
                      nextIndex < 0
                        ? "Every question is recorded. Choose Finish reading when you are ready."
                        : "",
                    );
                  }}
                >
                  Continue {saved.passage.title}
                </button>
              ))}
            </section>
          )}
          <div className="panel">
            <fieldset className="stack">
              <legend style={{ marginBottom: 12 }}>
                How would you like to read?
              </legend>
              <div className="grid-three">
                <label className="choice">
                  <input
                    type="radio"
                    name="reading-mode"
                    checked={mode === "learning" && !readWithAdult}
                    onChange={() => {
                      setMode("learning");
                      setReadWithAdult(false);
                    }}
                  />
                  <span>
                    <strong>Learning together</strong>
                    <br />
                    <small>Try ideas with support along the way.</small>
                  </span>
                </label>
                <label className="choice">
                  <input
                    type="radio"
                    name="reading-mode"
                    checked={mode === "independent"}
                    onChange={() => {
                      setMode("independent");
                      setReadWithAdult(false);
                    }}
                  />
                  <span>
                    <strong>Independent check</strong>
                    <br />
                    <small>See what you can do on your own.</small>
                  </span>
                </label>
                <label className="choice">
                  <input
                    type="radio"
                    name="reading-mode"
                    checked={readWithAdult}
                    onChange={() => {
                      setMode("learning");
                      setReadWithAdult(true);
                    }}
                  />
                  <span>
                    <strong>Read with an adult</strong>
                    <br />
                    <small>Listen or take turns reading together.</small>
                  </span>
                </label>
              </div>
            </fieldset>
          </div>
          <form
            className="panel stack"
            onSubmit={(event) => {
              event.preventDefault();
              const params = new URLSearchParams();
              if (skill) params.set("skill", skill);
              if (topic) params.set("topic", topic);
              if (challenge) params.set("challenge", challenge);
              if (grade) params.set("grade", grade);
              if (age) params.set("age", age);
              setFilters(params.toString());
            }}
          >
            <h2>Find something that fits today</h2>
            {preferences.data && (
              <button
                className="btn secondary"
                type="button"
                onClick={() => {
                  const defaults = preferences.data!.reading;
                  setSkill(defaults.skill);
                  setTopic(defaults.topic);
                  setChallenge(String(defaults.challenge));
                  setMode(defaults.mode);
                  setReadWithAdult(false);
                  setAge(String(defaults.audience_age));
                  const params = new URLSearchParams({
                    skill: defaults.skill,
                    challenge: String(defaults.challenge),
                    age: String(defaults.audience_age),
                  });
                  if (defaults.topic) params.set("topic", defaults.topic);
                  if (grade) params.set("grade", grade);
                  setFilters(params.toString());
                }}
              >
                Use caregiver reading choices
              </button>
            )}
            <div className="grid-two">
              <div className="field">
                <label htmlFor="reading-grade">Grade level</label>
                <select id="reading-grade" value={grade} onChange={(event) => setGrade(event.target.value)}>
                  <option value="">All grades</option>
                  {catalog.data?.filters?.grades?.map((value) => (
                    <option key={value} value={value}>{gradeLabel(value)}</option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="reading-skill">Reading skill</label>
                <select
                  id="reading-skill"
                  value={skill}
                  onChange={(event) => setSkill(event.target.value)}
                >
                  <option value="">Any skill</option>
                  {catalog.data?.filters.skills.map((value) => (
                    <option key={value} value={value}>
                      {humanize(value)}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="reading-topic">Topic</label>
                <select
                  id="reading-topic"
                  value={topic}
                  onChange={(event) => setTopic(event.target.value)}
                >
                  <option value="">Any topic</option>
                  {catalog.data?.filters.topics.map((value) => (
                    <option key={value} value={value}>
                      {humanize(value)}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="reading-challenge">Maximum challenge</label>
                <select
                  id="reading-challenge"
                  value={challenge}
                  onChange={(event) => setChallenge(event.target.value)}
                >
                  <option value="">Any challenge</option>
                  {[1, 2, 3, 4, 5].map((value) => (
                    <option key={value} value={value}>
                      {value} and below
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="reading-age">Suitable age (optional)</label>
                <select
                  id="reading-age"
                  value={age}
                  onChange={(event) => setAge(event.target.value)}
                >
                  <option value="">Any suitable age</option>
                  {Array.from({ length: 16 }, (_, index) => index + 3).map(
                    (value) => (
                      <option key={value} value={value}>
                        {value}
                      </option>
                    ),
                  )}
                </select>
              </div>
            </div>
            <small>
              Choose grade level, reading challenge, and suitable age independently.
            </small>
            <div className="row">
              <button className="btn secondary">Find passages</button>
              {filters && (
                <button
                  className="btn ghost"
                  type="button"
                  onClick={() => {
                    setSkill("");
                    setTopic("");
                    setChallenge("");
                    setGrade("");
                    setAge("");
                    setFilters("");
                  }}
                >
                  Clear filters
                </button>
              )}
            </div>
          </form>
          {catalog.loading ? (
            <Loading />
          ) : catalog.data?.items.length ? (
            <div className="grid-three">
              {catalog.data.items.map((passage) => (
                <article className="panel catalog-card" key={passage.id}>
                  <BookOpen size={25} />
                  <span className="pill">
                    {passage.topics?.join(" · ") || "Reading"}
                  </span>
                  <h2>{passage.title}</h2>
                  <p>
                    {gradeRange(passage.grade_min, passage.grade_max)} · Challenge {passage.challenge}
                  </p>
                  <p>{passage.word_count} words · {passage.estimated_level}</p>
                  {passage.accessibility_estimate && <p>{passage.accessibility_estimate}</p>}
                  <small>
                    Suitable ages {passage.age_min}–{passage.age_max} ·{" "}
                    {humanize(passage.review_status)}
                  </small>
                  <button
                    className="btn secondary"
                    disabled={action.busy}
                    onClick={() => start(passage.id, passage.version_id)}
                  >
                    Read this passage
                    <ChevronRight size={18} />
                  </button>
                </article>
              ))}
            </div>
          ) : (
            <Empty
              title={
                filters
                  ? "No passages match these choices yet"
                  : "Your reading shelf is getting ready"
              }
            >
              {filters
                ? "Try another topic or clear the filters to see all approved passages."
                : "A caregiver can review passages and add them to your shelf."}
            </Empty>
          )}
          <ErrorBox message={external.error} />
          {!!external.data?.items.length && (
            <section className="stack" aria-labelledby="reading-external-title">
              <h2 id="reading-external-title">External reading practice</h2>
              <div className="grid-three">
                {external.data.items.map((link) => (
                  <article className="panel catalog-card" key={link.id}>
                    <span className="pill">IXL · {gradeRange(link.grade_min, link.grade_max)}</span>
                    <h3>{link.title}</h3>
                    <p>{link.access_note}</p>
                    <a className="btn secondary" href={link.open_path} target="_blank" rel="noopener noreferrer">
                      Open IXL
                    </a>
                  </article>
                ))}
              </div>
            </section>
          )}
        </div>
      )}
    </>
  );
}

export function SoccerCoach({ onBack }: { onBack: () => void }) {
  const query = new URLSearchParams(window.location.search);
  const id = query.get("drill");
  const version = query.get("version");
  const requested = useResource<Drill>(id && version ? `/soccer/drills/${encodeURIComponent(id)}?version=${encodeURIComponent(version)}` : null);
  if (id && !requested.data) return requested.error ? <><ErrorBox message={requested.error}/><button className="btn secondary" onClick={onBack}>Return to coaches</button></> : <Loading/>;
  return <SoccerPractice onBack={onBack} initial={requested.data} />;
}

function SoccerPractice({ onBack, initial }: { onBack: () => void; initial?: Drill | null }) {
  const practiceRequest = useRef<{ drillId: string; key: string } | null>(null);
  const options = useResource<{
    skills: string[];
    equipment: string[];
    locations: string[];
  }>("/soccer/options");
  const lessons = useResource<{ items: Lesson[] }>("/lessons");
  const action = useAction();
  const preferences = useResource<Preferences>("/coaches/preferences");
  const [skill, setSkill] = useState("");
  const [minutes, setMinutes] = useState(10);
  const [participants, setParticipants] = useState(1);
  const [equipment, setEquipment] = useState<string[]>(["ball"]);
  const [location, setLocation] = useState("outdoor");
  const [space, setSpace] = useState(20);
  const [age, setAge] = useState(8);
  const [difficulty, setDifficulty] = useState(1);
  const [drills, setDrills] = useState<Drill[] | null>(null);
  const [selected, setSelected] = useState<Drill | null>(initial || null);
  const [requested, setRequested] = useState("");
  const [practiceId, setPracticeId] = useState("");
  const [lesson, setLesson] = useState<Lesson | null>(null);
  const find = async () => {
    setSelected(null);
    setRequested("");
    setPracticeId("");
    const value = await action.run(() =>
      api<{ eligible: Drill[]; explanations?: Record<string, string> }>(
        "/soccer/select",
        {
          method: "POST",
          body: JSON.stringify({
            target_skill: skill || options.data?.skills[0],
            minutes,
            participants,
            equipment,
            location,
            space_m2: space,
            age,
            difficulty,
          }),
        },
      ),
    );
    if (value)
      setDrills(
        value.eligible.map((drill) => ({
          ...drill,
          explanation: value.explanations?.[drill.id],
        })),
      );
  };
  return (
    <>
      <button className="btn ghost back-button" onClick={onBack}>
        <ArrowLeft size={18} />
        All coaches
      </button>
      <PageHeading
        eyebrow="Soccer Coach"
        title="Make room for a little practice."
      >
        Your skill, your equipment, your space. Find a session that fits.
      </PageHeading>
      <ErrorBox message={options.error || action.error} />
      {lesson ? (
        <div className="stack">
          <button className="btn secondary" onClick={() => setLesson(null)}>
            <ArrowLeft size={18} />
            Back to practice
          </button>
          <TranscriptPlayer lesson={lesson} />
          <section className="panel stack">
            <h2>Try a practice</h2>
            <p>
              Choose a drill that fits your equipment, time and space. Your
              caregiver can confirm after you practice.
            </p>
            <button className="btn" onClick={() => setLesson(null)}>
              {selected ? "Return to my practice" : "Choose a practice"}
            </button>
          </section>
        </div>
      ) : selected ? (
        <div className="stack">
          <button className="btn secondary" onClick={() => setSelected(null)}>
            <ArrowLeft size={18} />
            Practice choices
          </button>
          <div className="grid-two">
            <article className="panel stack">
              <span className="pill">
                {selected.duration_minutes} minutes ·{" "}
                {selected.min_participants}–{selected.max_participants} players
              </span>
              <h2>{selected.title}</h2>
              <p>{selected.description}</p>
              {selected.explanation && (
                <div className="notice info">
                  Why it fits: {selected.explanation}
                </div>
              )}
              <div className="subtle-card">
                <h3>Set up your space</h3>
                <p>{selected.setup}</p>
                <p className="muted">
                  Equipment: {selected.required_equipment.join(", ")}. Clear
                  area: {selected.required_space_m2} m².
                </p>
              </div>
              {selected.visual_ids?.map((id) => (
                <DrillDiagram key={id} id={id} />
              ))}
              <CoachSources
                domain="soccer"
                activityVersion={selected.version}
                request={{
                  target_skill: skill || options.data?.skills[0],
                  activity_ids: [selected.id],
                  soccer: {
                    target_skill: skill || options.data?.skills[0],
                    minutes,
                    participants,
                    equipment,
                    location,
                    space_m2: space,
                    age,
                    difficulty,
                  },
                }}
              />
              {!!lessons.data?.items.length && (
                <details>
                  <summary>Watch a reviewed lesson</summary>
                  <div className="stack">
                    {lessons.data.items.map((item) => (
                      <button
                        className="btn secondary"
                        key={item.id}
                        onClick={() => setLesson(item)}
                      >
                        {item.title}
                      </button>
                    ))}
                  </div>
                </details>
              )}
              <h3>Give it a try</h3>
              <ol className="drill-steps">
                {selected.steps.map((step, i) => (
                  <li key={i}>{step}</li>
                ))}
              </ol>
            </article>
            <div className="stack">
              <section className="panel stack">
                <Target size={28} />
                <h2>Things to notice</h2>
                <ul className="drill-steps">
                  {selected.coaching_cues.map((cue, i) => (
                    <li key={i}>{cue}</li>
                  ))}
                </ul>
                <div className="notice info">
                  Clear the space, check the surface, and stop if anything
                  hurts. Ask your caregiver if you are unsure.
                </div>
                {!!selected.safety_notes?.length && (
                  <ul className="drill-steps">
                    {selected.safety_notes.map((note, index) => (
                      <li key={index}>{note}</li>
                    ))}
                  </ul>
                )}
              </section>
              <section className="panel stack">
                {practiceId && <PracticeMedia practiceId={practiceId} />}
                <h2>Finished your practice?</h2>
                <p className="muted">
                  Ask a caregiver to confirm what you tried. Points are added
                  after confirmation.
                </p>
                {requested ? (
                  <Status>{requested}</Status>
                ) : (
                  <button
                    className="btn"
                    disabled={action.busy}
                    onClick={async () => {
                      if (
                        !practiceRequest.current ||
                        practiceRequest.current.drillId !== selected.id
                      )
                        practiceRequest.current = {
                          drillId: selected.id,
                          key: crypto.randomUUID(),
                        };
                      const value = await action.run(() =>
                        api<{ id: string; message: string }>(
                          "/soccer/practices",
                          {
                            method: "POST",
                            body: JSON.stringify({
                              drill_id: selected.id,
                              drill_version: selected.version,
                              duration_minutes: selected.duration_minutes,
                              request_key: practiceRequest.current!.key,
                            }),
                          },
                        ),
                      );
                      if (value) {
                        setPracticeId(value.id);
                        setRequested(
                          value.message ||
                            "Your caregiver can now confirm your practice.",
                        );
                      }
                    }}
                  >
                    I practiced · ask for confirmation
                  </button>
                )}
              </section>
            </div>
          </div>
        </div>
      ) : (
        <div className="stack">
          <NextActivities domain="soccer" />
          <section className="panel stack">
            <div className="section-heading">
              <h2>What are you working with?</h2>
              {preferences.data && (
                <button
                  className="btn secondary"
                  onClick={() => {
                    const defaults = preferences.data!.soccer;
                    setSkill(defaults.target_skill);
                    setMinutes(defaults.minutes || 10);
                    setParticipants(defaults.participants || 1);
                    setEquipment(defaults.equipment || []);
                    setLocation(defaults.location || "outdoor");
                    setSpace(defaults.space_m2 || 20);
                    setAge(defaults.age || 8);
                    setDifficulty(defaults.difficulty || 1);
                  }}
                >
                  Use caregiver soccer choices
                </button>
              )}
              <span className="pill">Choose what fits today</span>
            </div>
            {options.loading ? (
              <Loading />
            ) : (
              <>
                <div className="grid-three">
                  <div className="field">
                    <label htmlFor="soccer-skill">A skill to practice</label>
                    <select
                      id="soccer-skill"
                      value={skill || options.data?.skills[0] || ""}
                      onChange={(e) => setSkill(e.target.value)}
                    >
                      {options.data?.skills.map((value) => (
                        <option key={value} value={value}>
                          {humanize(value)}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="field">
                    <label htmlFor="soccer-time">
                      Time available (minutes)
                    </label>
                    <input
                      id="soccer-time"
                      type="number"
                      min="1"
                      max="120"
                      value={minutes}
                      onChange={(e) => setMinutes(Number(e.target.value))}
                    />
                  </div>
                  <div className="field">
                    <label htmlFor="soccer-players">Number of players</label>
                    <input
                      id="soccer-players"
                      type="number"
                      min="1"
                      max="24"
                      value={participants}
                      onChange={(e) => setParticipants(Number(e.target.value))}
                    />
                  </div>
                  <div className="field">
                    <label htmlFor="soccer-location">
                      Where will you practice?
                    </label>
                    <select
                      id="soccer-location"
                      value={location}
                      onChange={(e) => setLocation(e.target.value)}
                    >
                      {options.data?.locations.map((value) => (
                        <option key={value} value={value}>
                          {humanize(value)}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="field">
                    <label htmlFor="soccer-area">
                      Clear area (square metres)
                    </label>
                    <input
                      id="soccer-area"
                      type="number"
                      min="1"
                      max="10000"
                      value={space}
                      onChange={(e) => setSpace(Number(e.target.value))}
                    />
                  </div>
                  <div className="field">
                    <label htmlFor="soccer-age">
                      Age for activity suitability
                    </label>
                    <input
                      id="soccer-age"
                      type="number"
                      min="5"
                      max="18"
                      value={age}
                      onChange={(e) => setAge(Number(e.target.value))}
                    />
                  </div>
                  <div className="field">
                    <label htmlFor="soccer-difficulty">
                      Practice challenge
                    </label>
                    <select
                      id="soccer-difficulty"
                      value={difficulty}
                      onChange={(e) => setDifficulty(Number(e.target.value))}
                    >
                      <option value="1">Start simple</option>
                      <option value="2">Build confidence</option>
                      <option value="3">Try a challenge</option>
                    </select>
                  </div>
                </div>
                <fieldset>
                  <legend>Equipment you have</legend>
                  <div className="row">
                    {options.data?.equipment.map((value) => (
                      <label className="checkbox" key={value}>
                        <input
                          type="checkbox"
                          checked={equipment.includes(value)}
                          onChange={(e) =>
                            setEquipment((prev) =>
                              e.target.checked
                                ? [...prev, value]
                                : prev.filter((v) => v !== value),
                            )
                          }
                        />
                        {humanize(value)}
                      </label>
                    ))}
                  </div>
                </fieldset>
                <div>
                  <button
                    className="btn"
                    disabled={action.busy || !options.data}
                    onClick={find}
                  >
                    {action.busy ? "Finding a fit…" : "Find my practice"}
                    <ChevronRight size={18} />
                  </button>
                </div>
              </>
            )}
          </section>
          {drills && (
            <section>
              <div className="section-heading">
                <h2>Practice that fits</h2>
                <p>All requirements checked by your coach</p>
              </div>
              {drills.length ? (
                <div className="grid-three">
                  {drills.map((drill) => (
                    <article className="panel catalog-card" key={drill.id}>
                      <span className="pill">
                        {drill.duration_minutes} minutes
                      </span>
                      <h2>{drill.title}</h2>
                      <p>{drill.description}</p>
                      <small>
                        {drill.required_equipment.join(" · ")} ·{" "}
                        {drill.required_space_m2} m²
                      </small>
                      <button
                        className="btn secondary"
                        onClick={() => {
                          setSelected(drill);
                          setRequested("");
                          practiceRequest.current = null;
                        }}
                      >
                        See this practice
                        <ChevronRight size={18} />
                      </button>
                    </article>
                  ))}
                </div>
              ) : (
                <Empty title="No exact fit this time">
                  Try changing your time, available equipment, or space. Your
                  coach will only suggest a reviewed practice that meets every
                  requirement.
                </Empty>
              )}
            </section>
          )}
          <SoccerVideoLibrary skill={skill || undefined} />
          <section>
            <div className="section-heading">
              <h2>Watch, read, and try</h2>
              <p>Recorded lessons</p>
            </div>
            <ErrorBox message={lessons.error} />
            {lessons.data?.items.length ? (
              <div className="grid-three">
                {lessons.data.items.map((item) => (
                  <article className="panel catalog-card" key={item.id}>
                    <Play size={25} />
                    <h3>{item.title}</h3>
                    <p>
                      {item.transcript_status === "approved"
                        ? "Reviewed transcript available"
                        : humanize(item.transcript_status)}
                    </p>
                    <button
                      className="btn secondary"
                      onClick={() => setLesson(item)}
                    >
                      Open lesson
                    </button>
                  </article>
                ))}
              </div>
            ) : (
              <Empty title="Lesson shelf">
                Approved video lessons will appear here. Written practice works
                on its own.
              </Empty>
            )}
          </section>
        </div>
      )}
    </>
  );
}
