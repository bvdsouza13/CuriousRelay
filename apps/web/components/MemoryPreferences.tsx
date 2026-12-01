"use client";
import { useState } from "react";
import {
  api,
  jsonBody,
  type Child,
  type components,
} from "@curious-relay/api-client";
import {
  Empty,
  ErrorBox,
  useAction,
  useResource,
  formatDate,
  humanize,
} from "./ui";
type Memory = {
  id: string;
  kind: string;
  value: string;
  revision: number;
  visibility: string;
  provenance: { source: string; at: string };
};
export default function MemoryPreferences({
  childrenProfiles,
}: {
  childrenProfiles: Child[];
}) {
  const [childId, setChildId] = useState(childrenProfiles[0]?.id ?? "");
  return (
    <section className="panel stack">
      <h2>Things to remember</h2>
      <p>
        Keep only facts and preferences you choose to save. Journals and
        recordings are never used to fill this list.
      </p>
      <label className="field">
        Child
        <select value={childId} onChange={(e) => setChildId(e.target.value)}>
          {childrenProfiles.map((c) => (
            <option key={c.id} value={c.id}>
              {c.display_name}
            </option>
          ))}
        </select>
      </label>
      {childId ? (
        <MemoryList key={childId} childId={childId} />
      ) : (
        <Empty title="Add a profile first">
          Then choose the interests and preferences you want to remember.
        </Empty>
      )}
    </section>
  );
}
function MemoryList({ childId }: { childId: string }) {
  const resource = useResource<{ items: Memory[] }>(
    `/caregiver/memories?child_id=${childId}`,
  );
  const action = useAction();
  const [kind, setKind] =
    useState<components["schemas"]["MemoryInput"]["kind"]>("interest");
  const [value, setValue] = useState("");
  const [visibility, setVisibility] = useState<
    "caregivers" | "child_and_caregivers"
  >("child_and_caregivers");
  const [editing, setEditing] = useState<Memory | null>(null);
  async function save(e: React.FormEvent) {
    e.preventDefault();
    await action.run(async () => {
      if (editing)
        await api(`/caregiver/memories/${editing.id}`, {
          method: "PATCH",
          body: jsonBody("MemoryEdit", {
            value,
            expected_revision: editing.revision,
          }),
        });
      else
        await api("/caregiver/memories", {
          method: "POST",
          body: jsonBody("MemoryInput", {
            child_id: childId,
            kind,
            value,
            visibility,
          }),
        });
      setValue("");
      setEditing(null);
      resource.refresh();
    });
  }
  return (
    <>
      <ErrorBox message={resource.error ?? action.error} />
      <form className="stack" onSubmit={save}>
        {!editing && (
          <>
            <label className="field">
              Kind
              <select
                value={kind}
                onChange={(e) => setKind(e.target.value as typeof kind)}
              >
                {[
                  "interest",
                  "preference",
                  "chosen_goal",
                  "confirmed_fact",
                ].map((k) => (
                  <option key={k} value={k}>
                    {humanize(k)}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              Visible to
              <select
                value={visibility}
                onChange={(e) =>
                  setVisibility(e.target.value as typeof visibility)
                }
              >
                <option value="child_and_caregivers">
                  This child and caregivers
                </option>
                <option value="caregivers">Caregivers</option>
              </select>
            </label>
          </>
        )}
        <label className="field">
          {editing ? "Correction" : "Fact or preference"}
          <input
            required
            maxLength={1000}
            value={value}
            onChange={(e) => setValue(e.target.value)}
          />
        </label>
        <div className="row">
          <button className="btn primary" disabled={action.busy}>
            {editing ? "Save correction" : "Remember this"}
          </button>
          {editing && (
            <button
              type="button"
              className="btn secondary"
              onClick={() => {
                setEditing(null);
                setValue("");
              }}
            >
              Cancel
            </button>
          )}
        </div>
      </form>
      {(resource.data?.items ?? []).map((m) => (
        <article className="subtle-card stack" key={m.id}>
          <h3>{m.value}</h3>
          <p>
            {humanize(m.kind)} ·{" "}
            {m.visibility === "caregivers"
              ? "Caregivers only"
              : "Shared with this child"}
          </p>
          <small>
            {humanize(m.provenance.source)} · {formatDate(m.provenance.at)}
          </small>
          <div className="row">
            <button
              className="btn secondary"
              onClick={() => {
                setEditing(m);
                setValue(m.value);
              }}
            >
              Correct
            </button>
            <button
              className="btn secondary"
              disabled={action.busy}
              onClick={() =>
                action.run(async () => {
                  await api(`/caregiver/memories/${m.id}`, {
                    method: "DELETE",
                  });
                  resource.refresh();
                })
              }
            >
              Remove
            </button>
          </div>
        </article>
      ))}
    </>
  );
}
