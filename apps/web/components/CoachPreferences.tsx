"use client";
import { useState } from "react";
import { api, type Child } from "@curious-relay/api-client";
import { ErrorBox, Status, useAction, useResource, humanize } from "./ui";

export type Preferences = {
  reading: {
    skill: string;
    challenge: number;
    topic: string;
    mode: "learning" | "independent";
    audience_age: number;
  };
  soccer: {
    target_skill: string;
    minutes: number;
    participants: number;
    equipment: string[];
    location: string;
    space_m2: number;
    age: number;
    difficulty: number;
  };
  use_history: boolean;
  use_interests: boolean;
  reading_goal_id: string | null;
  soccer_goal_id: string | null;
};
const readingSkills = [
  "recall",
  "sequencing",
  "main_idea",
  "inference",
  "cause_effect",
  "summarizing",
];
export default function CoachPreferences({
  childrenProfiles,
}: {
  childrenProfiles: Child[];
}) {
  const [child, setChild] = useState(childrenProfiles[0]?.id || "");
  return (
    <div className="stack">
      <h2>Coach starting choices</h2>
      <p>
        Choose a comfortable starting point. Children can change today’s choices
        before beginning.
      </p>
      <label className="field">
        Child
        <select value={child} onChange={(e) => setChild(e.target.value)}>
          {childrenProfiles.map((c) => (
            <option key={c.id} value={c.id}>
              {c.display_name}
            </option>
          ))}
        </select>
      </label>
      {child && <Editor key={child} childId={child} />}
    </div>
  );
}
function Editor({ childId }: { childId: string }) {
  const resource = useResource<Preferences>(
    `/caregiver/coach-preferences/${childId}`,
  );
  return (
    <>
      <ErrorBox message={resource.error} />
      {resource.data && <Form childId={childId} initial={resource.data} />}
    </>
  );
}
function Form({ childId, initial }: { childId: string; initial: Preferences }) {
  const [value, setValue] = useState(initial);
  const [saved, setSaved] = useState(false);
  const action = useAction();
  const goals = useResource<{ items: { id: string; title: string }[] }>(
    `/caregiver/coach-goals/${childId}`,
  );
  const options = useResource<{ skills: string[]; equipment: string[] }>(
    "/caregiver/coach-options",
  );
  return (
    <form
      className="panel stack"
      onSubmit={async (e) => {
        e.preventDefault();
        setSaved(false);
        const result = await action.run(() =>
          api(`/caregiver/coach-preferences/${childId}`, {
            method: "PUT",
            body: JSON.stringify(value),
          }),
        );
        if (result) setSaved(true);
      }}
    >
      <ErrorBox message={action.error || options.error} />
      <h3>Reading</h3>
      <div className="grid-two">
        <label className="field">
          Starting skill
          <select
            value={value.reading.skill}
            onChange={(e) =>
              setValue({
                ...value,
                reading: { ...value.reading, skill: e.target.value },
              })
            }
          >
            {readingSkills.map((s) => (
              <option key={s} value={s}>
                {humanize(s)}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          Maximum reading challenge
          <input
            type="number"
            min={1}
            max={5}
            value={value.reading.challenge}
            onChange={(e) =>
              setValue({
                ...value,
                reading: { ...value.reading, challenge: +e.target.value },
              })
            }
          />
        </label>
        <label className="field">
          Preferred topic (optional)
          <input
            value={value.reading.topic}
            maxLength={100}
            onChange={(e) =>
              setValue({
                ...value,
                reading: { ...value.reading, topic: e.target.value },
              })
            }
          />
        </label>
        <label className="field">
          Starting mode
          <select
            value={value.reading.mode}
            onChange={(e) =>
              setValue({
                ...value,
                reading: {
                  ...value.reading,
                  mode: e.target.value as "learning" | "independent",
                },
              })
            }
          >
            <option value="learning">Learning together</option>
            <option value="independent">Independent check</option>
          </select>
        </label>
      </div>
      <label className="field">
        Reading topic suitability age
        <input
          type="number"
          min={4}
          max={18}
          value={value.reading.audience_age}
          onChange={(e) =>
            setValue({
              ...value,
              reading: { ...value.reading, audience_age: +e.target.value },
            })
          }
        />
      </label>
      <small>
        Age selects suitable subject matter. Challenge and reading accessibility
        stay separate.
      </small>
      <h3>Soccer</h3>
      <div className="grid-two">
        <label className="field">
          Starting soccer skill
          <select
            value={value.soccer.target_skill}
            onChange={(e) =>
              setValue({
                ...value,
                soccer: { ...value.soccer, target_skill: e.target.value },
              })
            }
          >
            {(options.data?.skills || [value.soccer.target_skill]).map((s) => (
              <option key={s} value={s}>
                {humanize(s)}
              </option>
            ))}
          </select>
        </label>
        {(
          [
            ["minutes", "Minutes", 1, 240],
            ["participants", "Players", 1, 20],
            ["space_m2", "Clear space (m²)", 1, 10000],
            ["age", "Suitable age", 4, 18],
            ["difficulty", "Maximum difficulty", 1, 5],
          ] as const
        ).map(([key, label, min, max]) => (
          <label className="field" key={key}>
            {label}
            <input
              type="number"
              min={min}
              max={max}
              value={value.soccer[key] ?? ""}
              onChange={(e) =>
                setValue({
                  ...value,
                  soccer: { ...value.soccer, [key]: +e.target.value },
                })
              }
            />
          </label>
        ))}
        <label className="field">
          Location
          <select
            value={value.soccer.location}
            onChange={(e) =>
              setValue({
                ...value,
                soccer: { ...value.soccer, location: e.target.value },
              })
            }
          >
            <option value="outdoor">Outdoor</option>
            <option value="indoor">Indoor</option>
          </select>
        </label>
      </div>
      <fieldset>
        <legend>Available equipment</legend>
        <div className="row">
          {(options.data?.equipment || ["ball", "cones"]).map((item) => (
            <label className="choice" key={item}>
              <input
                type="checkbox"
                checked={value.soccer.equipment.includes(item)}
                onChange={(e) =>
                  setValue({
                    ...value,
                    soccer: {
                      ...value.soccer,
                      equipment: e.target.checked
                        ? [...value.soccer.equipment, item]
                        : value.soccer.equipment.filter((x) => x !== item),
                    },
                  })
                }
              />
              {humanize(item)}
            </label>
          ))}
        </div>
      </fieldset>
      <label className="choice">
        <input
          type="checkbox"
          checked={value.use_history}
          onChange={(e) =>
            setValue({ ...value, use_history: e.target.checked })
          }
        />
        Use completed reading and confirmed soccer history to suggest
        less-practiced activities.
      </label>
      <label className="choice">
        <input
          type="checkbox"
          checked={value.use_interests}
          onChange={(e) =>
            setValue({ ...value, use_interests: e.target.checked })
          }
        />
        Use explicitly chosen interests to order matching reading topics.
      </label>
      <div className="grid-two">
        {(["reading", "soccer"] as const).map((domain) => (
          <label className="field" key={domain}>
            {humanize(domain)} goal (optional)
            <select
              value={value[`${domain}_goal_id`] || ""}
              onChange={(e) =>
                setValue({
                  ...value,
                  [`${domain}_goal_id`]: e.target.value || null,
                })
              }
            >
              <option value="">No linked goal</option>
              {goals.data?.items.map((g) => (
                <option value={g.id} key={g.id}>
                  {g.title}
                </option>
              ))}
            </select>
          </label>
        ))}
      </div>
      <button className="btn" disabled={action.busy}>
        Save coach choices
      </button>
      {saved && <Status>Coach choices saved.</Status>}
    </form>
  );
}
