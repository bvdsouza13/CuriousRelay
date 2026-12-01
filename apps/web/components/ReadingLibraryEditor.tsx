"use client";

import { useState, type FormEvent, type ReactNode } from "react";
import { api, type Session } from "@curious-relay/api-client";
import {
  gradeCodes,
  gradeLabel,
  gradeRange,
  readingSkills,
  strategyStageLabel,
  type GradeCode,
  type ReadingSkill,
  type StrategyStage,
} from "@/lib/reading-curriculum";
import {
  ErrorBox,
  Loading,
  Status,
  humanize,
  useAction,
  useResource,
} from "./ui";

const readingKinds = {
  passage: "Passage and questions",
  reading_strategy: "Reading strategy",
  external_resource: "IXL practice link",
};

type ReadingKind = keyof typeof readingKinds;
type QuestionKind = "choice" | "sequence" | "free_text";
type SavedQuestion = {
  id: string;
  version: number;
  skill: ReadingSkill;
  type: QuestionKind;
  prompt: string;
  options: string[];
  acceptable_answers: (string | string[])[];
  rubric: string;
  hints: string[];
  evidence_locations: [number, number][];
  permitted_visual_ids?: string[];
};
type ReadingPayload = {
  text?: string;
  estimated_level?: string;
  accessibility_estimate?: string;
  age_min?: number;
  age_max?: number;
  grade_min?: GradeCode | null;
  grade_max?: GradeCode | null;
  challenge?: number;
  interests?: string[];
  pack?: string;
  questions?: SavedQuestion[];
  strategy_version_ids?: string[];
  stage?: StrategyStage;
  guidance?: string;
  skills?: ReadingSkill[];
  usage_basis?: string;
  source_url?: string | null;
  organizer_type?: string | null;
  organizer_prompts?: string[];
  url?: string;
  access_note?: string;
  reviewed_date?: string | null;
  review_status?: string;
};
type ReadingVersion = {
  id: string;
  canonical_id: string;
  version: string;
  kind: ReadingKind;
  title: string;
  status: string;
  payload_hash: string;
  payload: ReadingPayload;
};
type Count = { approved: number; draft?: number };
type CoverageBucket = Count & { skills: Record<ReadingSkill, Count> };
type Coverage = {
  grades: (CoverageBucket & { grade: GradeCode })[];
  unclassified: CoverageBucket;
};

const blankQuestion: SavedQuestion = {
  id: "q1",
  version: 1,
  skill: "recall",
  type: "choice",
  prompt: "",
  options: [],
  acceptable_answers: [],
  rubric: "",
  hints: [],
  evidence_locations: [],
};

const formText = (form: FormData, name: string) => String(form.get(name) ?? "");
const lines = (text: string) =>
  text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
const blocks = (text: string) =>
  text
    .split(/\n\s*\n/)
    .map((block) => block.trim())
    .filter(Boolean);

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="field">
      {label}
      {children}
    </label>
  );
}

function GradeFields({
  payload,
  required,
}: {
  payload: ReadingPayload;
  required: boolean;
}) {
  return (
    <div className="grid-two">
      {(["grade_min", "grade_max"] as const).map((name) => (
        <Field
          key={name}
          label={name === "grade_min" ? "Grade from" : "Grade through"}
        >
          <select
            name={name}
            defaultValue={payload[name] || ""}
            required={required}
          >
            <option value="">
              {required ? "Choose a grade" : "Unclassified"}
            </option>
            {gradeCodes.map((grade) => (
              <option key={grade} value={grade}>
                {gradeLabel(grade)}
              </option>
            ))}
          </select>
        </Field>
      ))}
    </div>
  );
}

function SkillCheckboxes({ selected }: { selected: ReadingSkill[] }) {
  return (
    <fieldset className="stack">
      <legend>Compatible skills</legend>
      <div className="grid-three">
        {readingSkills.map((skill) => (
          <label className="choice" key={skill}>
            <input
              type="checkbox"
              name="skills"
              value={skill}
              defaultChecked={selected.includes(skill)}
            />
            {humanize(skill)}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

function QuestionFields({
  question,
  passage,
  ordinal,
  onRemove,
}: {
  question: SavedQuestion;
  passage: string;
  ordinal: number;
  onRemove?: () => void;
}) {
  const [type, setType] = useState(question.type);
  const [options, setOptions] = useState(question.options.join("\n"));
  const prefix = question.id;
  const accepted = question.acceptable_answers.filter(
    (answer): answer is string => typeof answer === "string",
  );
  const source = Array.from(passage);
  return (
    <fieldset className="panel stack">
      <legend>Question {ordinal}</legend>
      <Field label="Question prompt">
        <textarea
          name={`${prefix}.prompt`}
          defaultValue={question.prompt}
          required
        />
      </Field>
      <div className="grid-two">
        <Field label="Question type">
          <select
            name={`${prefix}.type`}
            value={type}
            onChange={(event) => setType(event.target.value as QuestionKind)}
          >
            <option value="choice">Multiple choice</option>
            <option value="sequence">Sequence</option>
            <option value="free_text">Written response</option>
          </select>
        </Field>
        <Field label="Question skill">
          <select name={`${prefix}.skill`} defaultValue={question.skill}>
            {readingSkills.map((skill) => (
              <option key={skill} value={skill}>
                {humanize(skill)}
              </option>
            ))}
          </select>
        </Field>
      </div>
      {type !== "free_text" && (
        <Field label="Answer options">
          <textarea
            name={`${prefix}.options`}
            value={options}
            onChange={(event) => setOptions(event.target.value)}
            placeholder="One option per line"
            required
          />
        </Field>
      )}
      {type === "choice" && (
        <>
          <fieldset className="stack">
            <legend>Correct answers</legend>
            {[...new Set(lines(options))].map((option) => (
              <label className="choice" key={option}>
                <input
                  type="checkbox"
                  name={`${prefix}.answers`}
                  value={option}
                  defaultChecked={accepted.includes(option)}
                />
                {option}
              </label>
            ))}
          </fieldset>
        </>
      )}
      {type === "sequence" && (
        <Field label="Correct sequences">
          <textarea
            name={`${prefix}.sequences`}
            defaultValue={question.acceptable_answers
              .filter(Array.isArray)
              .map((answer) => answer.join("\n"))
              .join("\n\n")}
            required
          />
          <small>
            Enter each option on its own line in the right order. Leave a blank
            line between alternate correct sequences.
          </small>
        </Field>
      )}
      {type === "free_text" && (
        <Field label="Example answers for review">
          <textarea
            name={`${prefix}.examples`}
            defaultValue={accepted.join("\n\n")}
          />
          <small>
            Leave a blank line between examples. Written responses go to a
            caregiver for review.
          </small>
        </Field>
      )}
      <Field label="Review rubric">
        <textarea
          name={`${prefix}.rubric`}
          defaultValue={question.rubric}
          required
        />
      </Field>
      <Field label="Evidence excerpts">
        <textarea
          name={`${prefix}.evidence`}
          defaultValue={question.evidence_locations
            .map(([start, end]) => source.slice(start, end).join(""))
            .join("\n\n")}
        />
        <small>
          Copy exact wording from the passage. Leave a blank line between
          excerpts.
        </small>
      </Field>
      <Field label="Hints in reveal order">
        <textarea
          name={`${prefix}.hints`}
          defaultValue={question.hints.join("\n\n")}
        />
        <small>Leave a blank line between hints.</small>
      </Field>
      {onRemove && (
        <button className="btn ghost" type="button" onClick={onRemove}>
          Remove question {ordinal}
        </button>
      )}
    </fieldset>
  );
}

function evidenceOffsets(
  excerpts: string,
  text: string,
  original: SavedQuestion,
) {
  const source = Array.from(text);
  return blocks(excerpts).map((excerpt, index) => {
    const existing = original.evidence_locations[index];
    if (existing && source.slice(...existing).join("") === excerpt)
      return existing;
    const start = text.indexOf(excerpt);
    if (start < 0 || text.indexOf(excerpt, start + 1) >= 0) {
      throw new Error(
        "Use evidence excerpts that occur exactly once in the passage.",
      );
    }
    return [
      Array.from(text.slice(0, start)).length,
      Array.from(text.slice(0, start + excerpt.length)).length,
    ];
  });
}

function serializeQuestion(
  form: FormData,
  question: SavedQuestion,
  passage: string,
) {
  const read = (name: string) => formText(form, `${question.id}.${name}`);
  const type = read("type") as QuestionKind;
  const sequenceText = read("sequences");
  const answerKey = {
    choice: () => form.getAll(`${question.id}.answers`).map(String),
    sequence: () => blocks(sequenceText).map(lines),
    free_text: () => blocks(read("examples")),
  };
  return {
    ...question,
    type,
    skill: read("skill"),
    prompt: read("prompt"),
    options: type === "free_text" ? [] : lines(read("options")),
    acceptable_answers: answerKey[type](),
    rubric: read("rubric"),
    evidence_locations: evidenceOffsets(read("evidence"), passage, question),
    hints: blocks(read("hints")),
  };
}

function ReadingDraftForm({
  selected,
  strategyVersions,
  busy,
  onSave,
}: {
  selected: ReadingVersion | null;
  strategyVersions: ReadingVersion[];
  busy: boolean;
  onSave: (kind: ReadingKind, title: string, payload: () => object) => void;
}) {
  const [kind, setKind] = useState<ReadingKind>(selected?.kind || "passage");
  const [questions, setQuestions] = useState(
    selected?.payload.questions || [blankQuestion],
  );
  const payload = selected?.payload || {};
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const read = (name: string) => formText(form, name);
    const title = read("title").trim();
    onSave(kind, title, () => {
      const skills = form.getAll("skills").map(String);
      if (kind === "reading_strategy") {
        return {
          domain: "reading",
          stage: read("stage"),
          guidance: read("guidance"),
          skills,
          usage_basis: read("usage_basis"),
          source_url: read("source_url") || null,
          organizer_type: read("organizer_type") || null,
          organizer_prompts: lines(read("organizer_prompts")),
        };
      }
      const grade_min = read("grade_min") || null;
      const grade_max = read("grade_max") || null;
      if (kind === "external_resource") {
        return {
          provider: "ixl",
          url: read("url").trim(),
          grade_min,
          grade_max,
          skills,
          access_note: read("access_note"),
          reviewed_date: read("reviewed_date") || null,
          review_status: read("review_status"),
        };
      }
      const text = read("text").trim();
      return {
        ...payload,
        text,
        word_count: text.split(/\s+/u).length,
        estimated_level: read("estimated_level"),
        accessibility_estimate: read("accessibility_estimate"),
        age_min: Number(read("age_min")),
        age_max: Number(read("age_max")),
        grade_min,
        grade_max,
        challenge: Number(read("challenge")),
        interests: lines(read("interests")),
        pack: read("pack"),
        questions: questions.map((question) =>
          serializeQuestion(form, question, text),
        ),
        strategy_version_ids: form.getAll("strategy_version_ids").map(String),
      };
    });
  }

  return (
    <form className="panel stack" onSubmit={submit}>
      <h3>
        {selected
          ? "Revise this reading resource"
          : "Create a reading resource"}
      </h3>
      <Field label="Reading content kind">
        <select
          value={kind}
          disabled={!!selected}
          onChange={(event) => setKind(event.target.value as ReadingKind)}
        >
          {Object.entries(readingKinds).map(([value, label]) => (
            <option value={value} key={value}>
              {label}
            </option>
          ))}
        </select>
      </Field>
      <Field label="Title">
        <input
          name="title"
          defaultValue={selected?.title}
          maxLength={200}
          required
        />
      </Field>
      {kind === "passage" && (
        <>
          <Field label="Passage text">
            <textarea
              name="text"
              defaultValue={payload.text}
              rows={7}
              required
            />
          </Field>
          <GradeFields payload={payload} required={false} />
          <div className="grid-two">
            <Field label="Suitable age from">
              <input
                type="number"
                name="age_min"
                min={0}
                defaultValue={payload.age_min}
                required
              />
            </Field>
            <Field label="Suitable age through">
              <input
                type="number"
                name="age_max"
                min={0}
                defaultValue={payload.age_max}
                required
              />
            </Field>
            <Field label="Reading level">
              <input
                name="estimated_level"
                defaultValue={payload.estimated_level}
                required
              />
            </Field>
            <Field label="Accessibility estimate">
              <input
                name="accessibility_estimate"
                defaultValue={payload.accessibility_estimate}
                required
              />
            </Field>
            <Field label="Challenge">
              <select name="challenge" defaultValue={payload.challenge ?? 1}>
                {[1, 2, 3, 4, 5].map((challenge) => (
                  <option key={challenge}>{challenge}</option>
                ))}
              </select>
            </Field>
            <Field label="Collection">
              <select name="pack" defaultValue={payload.pack || "starter"}>
                <option value="starter">Starter</option>
                <option value="upper_elementary">Upper elementary</option>
                <option value="middle_school">Middle school</option>
              </select>
            </Field>
          </div>
          <Field label="Topics">
            <textarea
              name="interests"
              defaultValue={payload.interests?.join("\n")}
              placeholder="One topic per line"
            />
          </Field>
          {!!strategyVersions.length && (
            <fieldset className="stack">
              <legend>Learning strategies</legend>
              {strategyVersions.map((row) => (
                <label className="choice" key={row.id}>
                  <input
                    type="checkbox"
                    name="strategy_version_ids"
                    value={row.version}
                    defaultChecked={payload.strategy_version_ids?.includes(
                      row.version,
                    )}
                  />
                  {row.title}
                  {row.status !== "approved" && (
                    <small>{humanize(row.status)}</small>
                  )}
                </label>
              ))}
            </fieldset>
          )}
          {questions.map((question, index) => (
            <QuestionFields
              key={question.id}
              question={question}
              passage={payload.text || ""}
              ordinal={index + 1}
              onRemove={
                questions.length === 1
                  ? undefined
                  : () =>
                      setQuestions((current) =>
                        current.filter((entry) => entry.id !== question.id),
                      )
              }
            />
          ))}
          <button
            className="btn secondary"
            type="button"
            disabled={questions.length >= 30}
            onClick={() =>
              setQuestions((current) => [
                ...current,
                { ...blankQuestion, id: crypto.randomUUID() },
              ])
            }
          >
            Add question
          </button>
        </>
      )}
      {kind === "reading_strategy" && (
        <>
          <Field label="When to use it">
            <select name="stage" defaultValue={payload.stage || "before"}>
              {Object.entries(strategyStageLabel).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Guidance">
            <textarea
              name="guidance"
              defaultValue={payload.guidance}
              maxLength={12000}
              required
            />
          </Field>
          <SkillCheckboxes selected={payload.skills || []} />
          <div className="grid-two">
            <Field label="Usage rights">
              <select
                name="usage_basis"
                defaultValue={payload.usage_basis || "original"}
              >
                {[
                  "original",
                  "owned",
                  "licensed",
                  "public_domain",
                  "permission_granted",
                ].map((basis) => (
                  <option key={basis} value={basis}>
                    {humanize(basis)}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Source URL">
              <input
                type="url"
                name="source_url"
                defaultValue={payload.source_url || ""}
              />
            </Field>
            <Field label="Organizer type">
              <select
                name="organizer_type"
                defaultValue={payload.organizer_type || ""}
              >
                <option value="">Guidance only</option>
                {[
                  "prediction",
                  "sequence",
                  "story_map",
                  "problem_solution",
                  "main_idea_evidence",
                  "kwl",
                ].map((organizer) => (
                  <option key={organizer} value={organizer}>
                    {humanize(organizer)}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Organizer prompts">
              <textarea
                name="organizer_prompts"
                defaultValue={payload.organizer_prompts?.join("\n")}
                placeholder="One prompt per line"
              />
            </Field>
          </div>
        </>
      )}
      {kind === "external_resource" && (
        <>
          <Field label="IXL URL">
            <input
              type="url"
              name="url"
              defaultValue={payload.url}
              placeholder="https://www.ixl.com/ela/grade-1"
              required
            />
          </Field>
          <GradeFields payload={payload} required />
          <SkillCheckboxes selected={payload.skills || []} />
          <Field label="Access note">
            <textarea
              name="access_note"
              defaultValue={payload.access_note}
              maxLength={1000}
              placeholder="What should a learner know about accounts or access?"
              required
            />
          </Field>
          <div className="grid-two">
            <Field label="Link review status">
              <select
                name="review_status"
                defaultValue={payload.review_status || "pending_review"}
              >
                <option value="pending_review">Pending check</option>
                <option value="reviewed">Destination checked</option>
                <option value="rejected">Destination rejected</option>
              </select>
            </Field>
            <Field label="Link checked on">
              <input
                type="date"
                name="reviewed_date"
                defaultValue={payload.reviewed_date || ""}
              />
            </Field>
          </div>
        </>
      )}
      <button className="btn" disabled={busy}>
        Save reading draft
      </button>
    </form>
  );
}

function CoverageView({ coverage }: { coverage: Coverage }) {
  const [skill, setSkill] = useState<ReadingSkill | "">("");
  const rows = [
    ...coverage.grades.map((row) => ({
      label: gradeLabel(row.grade),
      bucket: row,
    })),
    { label: "Unclassified", bucket: coverage.unclassified },
  ];
  return (
    <details className="panel stack">
      <summary>Passage coverage by grade and skill</summary>
      <div className="stack">
        <p>
          Each grade counts its applicable passage versions. Draft counts
          include passages awaiting review.
        </p>
        <Field label="Coverage skill">
          <select
            value={skill}
            onChange={(event) =>
              setSkill(event.target.value as ReadingSkill | "")
            }
          >
            <option value="">All passages</option>
            {readingSkills.map((value) => (
              <option key={value} value={value}>
                {humanize(value)}
              </option>
            ))}
          </select>
        </Field>
        <table>
          <thead>
            <tr>
              <th scope="col">Grade</th>
              <th scope="col">Approved</th>
              <th scope="col">Draft</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(({ label, bucket }) => {
              const count = skill ? bucket.skills[skill] : bucket;
              return (
                <tr key={label}>
                  <th scope="row">{label}</th>
                  <td>{count.approved}</td>
                  <td>{count.draft ?? 0}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </details>
  );
}

function SavedContents({
  selected,
  versions,
}: {
  selected: ReadingVersion;
  versions: ReadingVersion[];
}) {
  const payload = selected.payload;
  return (
    <div className="stack">
      {selected.kind === "passage" && (
        <>
          <p>
            {gradeRange(payload.grade_min, payload.grade_max)} · Ages{" "}
            {payload.age_min}–{payload.age_max} · Challenge {payload.challenge}
          </p>
          <p>
            {payload.estimated_level} · {payload.accessibility_estimate}
          </p>
          <p className="passage">{payload.text}</p>
          {!!payload.strategy_version_ids?.length && (
            <ul>
              {payload.strategy_version_ids.map((id) => (
                <li key={id}>
                  {versions.find((row) => row.version === id)?.title ||
                    "Unavailable strategy"}{" "}
                  · {id.slice(0, 8)}
                </li>
              ))}
            </ul>
          )}
          {payload.questions?.map((question) => (
            <div key={question.id} className="panel stack">
              <strong>{question.prompt}</strong>
              <p>
                {humanize(question.skill)} · {humanize(question.type)}
              </p>
              {!!question.options.length && (
                <ul>
                  {question.options.map((option, index) => (
                    <li key={index}>{option}</li>
                  ))}
                </ul>
              )}
              <p>
                <strong>Answer key</strong>{" "}
                {question.acceptable_answers
                  .map((answer) =>
                    Array.isArray(answer) ? answer.join(" → ") : answer,
                  )
                  .join(" / ") || "Caregiver review"}
              </p>
              <p>
                <strong>Rubric</strong> {question.rubric}
              </p>
              {!!question.hints.length && (
                <p>
                  <strong>Hints</strong> {question.hints.join(" · ")}
                </p>
              )}
              {!!question.evidence_locations.length && (
                <p>
                  <strong>Evidence</strong>{" "}
                  {question.evidence_locations
                    .map(([start, end]) =>
                      Array.from(payload.text || "")
                        .slice(start, end)
                        .join(""),
                    )
                    .join(" · ")}
                </p>
              )}
            </div>
          ))}
        </>
      )}
      {selected.kind === "reading_strategy" && (
        <>
          <p>
            {payload.stage && strategyStageLabel[payload.stage]} ·{" "}
            {payload.skills?.map(humanize).join(" · ")}
          </p>
          <p>{payload.guidance}</p>
          {!!payload.organizer_prompts?.length && (
            <div>
              <strong>{humanize(payload.organizer_type || "")}</strong>
              <ul>
                {payload.organizer_prompts.map((prompt, index) => (
                  <li key={index}>{prompt}</li>
                ))}
              </ul>
            </div>
          )}
          <p>
            {humanize(payload.usage_basis || "")}
            {payload.source_url && ` · ${payload.source_url}`}
          </p>
        </>
      )}
      {selected.kind === "external_resource" && (
        <>
          <p>
            IXL · {gradeRange(payload.grade_min, payload.grade_max)} ·{" "}
            {payload.skills?.map(humanize).join(" · ")}
          </p>
          <a href={payload.url} target="_blank" rel="noopener noreferrer">
            {payload.url}
          </a>
          <p>{payload.access_note}</p>
          <p>
            {humanize(payload.review_status || "pending_review")}
            {payload.reviewed_date && ` · ${payload.reviewed_date}`}
          </p>
        </>
      )}
    </div>
  );
}

function ReadingLibrary() {
  const catalog = useResource<{ versions: ReadingVersion[] }>(
    "/caregiver/catalog",
  );
  const coverage = useResource<Coverage>("/coaches/reading/coverage");
  const action = useAction();
  const [selected, setSelected] = useState<ReadingVersion | null>(null);
  const [formKey, setFormKey] = useState(0);
  const [reason, setReason] = useState("");
  const [message, setMessage] = useState("");
  const versions = (catalog.data?.versions || []).filter((row) =>
    Object.hasOwn(readingKinds, row.kind),
  );
  const strategyVersions = versions.filter(
    (row) =>
      row.kind === "reading_strategy" &&
      (row.status === "approved" ||
        selected?.payload.strategy_version_ids?.includes(row.version)),
  );

  function inspect(row: ReadingVersion | null) {
    setSelected(row);
    setFormKey((key) => key + 1);
    setMessage("");
    setReason("");
  }

  async function save(kind: ReadingKind, title: string, payload: () => object) {
    setMessage("");
    const row = await action.run(() =>
      api<ReadingVersion>("/caregiver/catalog", {
        method: "POST",
        body: JSON.stringify({
          title,
          kind,
          payload: payload(),
          ...(selected
            ? {
                canonical_id: selected.canonical_id,
                base_version_id: selected.id,
              }
            : {}),
        }),
      }),
    );
    if (!row) return;
    inspect(row);
    catalog.refresh();
    coverage.refresh();
    setMessage("Reading draft saved for review.");
  }

  async function review(decision: "approved" | "rejected") {
    if (!selected) return;
    const result = await action.run(() =>
      api<{ status: string }>(`/caregiver/catalog/${selected.id}/publish`, {
        method: "POST",
        body: JSON.stringify({
          decision,
          reason: reason.trim(),
          payload_hash: selected.payload_hash,
        }),
      }),
    );
    if (!result) return;
    setSelected({ ...selected, status: result.status });
    setReason("");
    catalog.refresh();
    coverage.refresh();
    setMessage(
      decision === "approved"
        ? "Content approved."
        : "Content returned for revision.",
    );
  }

  return (
    <div className="stack">
      <h2>Reading library</h2>
      <ErrorBox message={action.error || catalog.error || coverage.error} />
      {message && <Status>{message}</Status>}
      {coverage.data && <CoverageView coverage={coverage.data} />}
      {catalog.loading && !catalog.data ? (
        <Loading />
      ) : (
        <section className="panel stack">
          <Field label="Reading version">
            <select
              value={selected?.id || ""}
              onChange={(event) =>
                inspect(
                  versions.find((row) => row.id === event.target.value) || null,
                )
              }
            >
              <option value="">New reading draft</option>
              {versions.map((row) => (
                <option key={row.id} value={row.id}>
                  {row.title} · {readingKinds[row.kind]} ·{" "}
                  {humanize(row.status)} · {row.version.slice(0, 8)}
                </option>
              ))}
            </select>
          </Field>
          {selected && (
            <button
              className="btn secondary"
              type="button"
              onClick={() => inspect(null)}
            >
              New reading draft
            </button>
          )}
        </section>
      )}
      {selected && (
        <section className="panel stack">
          <h3>Review {selected.title}</h3>
          <p className="muted">
            Saved version {selected.version.slice(0, 8)} ·{" "}
            {humanize(selected.status)}
          </p>
          <details className="stack">
            <summary>Exact saved contents</summary>
            <SavedContents selected={selected} versions={versions} />
          </details>
          {selected.status === "pending_review" && (
            <>
              <Field label="Review note">
                <textarea
                  value={reason}
                  onChange={(event) => setReason(event.target.value)}
                  maxLength={1000}
                />
              </Field>
              <div className="row">
                <button
                  className="btn"
                  type="button"
                  disabled={!reason.trim() || action.busy}
                  onClick={() => review("approved")}
                >
                  Approve exact version
                </button>
                <button
                  className="btn secondary"
                  type="button"
                  disabled={!reason.trim() || action.busy}
                  onClick={() => review("rejected")}
                >
                  Return for revision
                </button>
              </div>
            </>
          )}
        </section>
      )}
      <ReadingDraftForm
        key={formKey}
        selected={selected}
        strategyVersions={strategyVersions}
        busy={action.busy}
        onSave={save}
      />
    </div>
  );
}

export default function ReadingLibraryEditor({
  session,
}: {
  session: Session;
}) {
  return <ReadingLibrary key={session.household.id} />;
}
