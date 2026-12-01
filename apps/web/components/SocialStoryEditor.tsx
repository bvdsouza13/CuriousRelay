"use client";

import { useState, type FormEvent } from "react";
import { api } from "@curious-relay/api-client";
import { useFeature } from "@/lib/features";
import type { StoryChoice, StoryPayload } from "@/lib/social";
import {
  ErrorBox,
  Loading,
  Status,
  humanize,
  useAction,
  useResource,
} from "./ui";
import { StoryIllustration } from "./SocialStoryPlayer";

type Version = {
  id: string;
  canonical_id: string;
  version: string;
  title: string;
  status: string;
  payload: StoryPayload;
  payload_hash: string;
  retirement_reason?: "superseded" | "withdrawn" | null;
};

function blankChoice(id: string): StoryChoice {
  return { id, label: "", response: "" };
}

function StoryDraft({
  selected,
  saving,
  onSave,
}: {
  selected: Version | null;
  saving: boolean;
  onSave: (payload: StoryPayload) => void;
}) {
  const payload = selected?.payload;
  const [choices, setChoices] = useState(
    payload?.choices || [blankChoice("choice-1"), blankChoice("choice-2")],
  );
  const [asset, setAsset] = useState(payload?.illustration_asset_id || "");
  const [starterAsset, setStarterAsset] = useState(
    payload?.starter_illustration || "",
  );
  const [alt, setAlt] = useState(
    payload?.illustration_alt || payload?.starter_illustration_alt || "",
  );
  const [file, setFile] = useState<File | null>(null);
  const [rights, setRights] = useState("");
  const upload = useAction();
  const preview = asset
    ? `/api/caregiver/social/illustrations/${encodeURIComponent(asset)}`
    : starterAsset
      ? `/social/${starterAsset}.png`
      : null;

  async function uploadImage() {
    if (!file || !rights) return;
    const body = new FormData();
    body.append("file", file);
    body.append("rights_basis", rights);
    const result = await upload.run(() =>
      api<{ id: string }>("/caregiver/social/illustrations", {
        method: "POST",
        body,
      }),
    );
    if (result) {
      setAsset(result.id);
      setStarterAsset("");
    }
  }

  function updateChoice(index: number, fields: Partial<StoryChoice>) {
    setChoices((previous) =>
      previous.map((choice, i) =>
        i === index ? { ...choice, ...fields } : choice,
      ),
    );
  }

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    onSave({
      title: String(fields.get("title") || "").trim(),
      situation: String(fields.get("situation") || "").trim(),
      example: String(fields.get("example") || "").trim(),
      choices,
      illustration_asset_id: asset || null,
      illustration_alt: asset ? alt : null,
      starter_illustration: starterAsset || null,
      starter_illustration_alt: starterAsset ? alt : null,
    });
  }

  return (
    <form className="panel stack" onSubmit={save}>
      <h3>{selected ? "Revise this story" : "Write a social story"}</h3>
      <label className="field">
        Story title
        <input
          name="title"
          defaultValue={selected?.title}
          maxLength={200}
          required
        />
      </label>
      <label className="field">
        Situation
        <textarea
          name="situation"
          defaultValue={payload?.situation}
          maxLength={3000}
          required
        />
      </label>
      <label className="field">
        Example
        <textarea
          name="example"
          defaultValue={payload?.example}
          maxLength={3000}
          required
        />
      </label>
      <details className="subtle-card stack" open={preview ? true : undefined}>
        <summary>Story illustration</summary>
        {preview && (
          <div className="stack">
            <StoryIllustration
              src={preview}
              alt={alt || "Story illustration preview"}
            />
            <label className="field">
              Illustration description
              <input
                value={alt}
                maxLength={300}
                onChange={(event) => setAlt(event.target.value)}
              />
            </label>
            <button
              className="btn ghost"
              type="button"
              onClick={() => {
                setAsset("");
                setStarterAsset("");
                setAlt("");
              }}
            >
              Remove illustration
            </button>
          </div>
        )}
        <ErrorBox message={upload.error} />
        <label className="field">
          Illustration file
          <input
            type="file"
            accept="image/png,image/jpeg,image/webp"
            onChange={(event) => setFile(event.target.files?.[0] || null)}
          />
        </label>
        <label className="field">
          Illustration usage rights
          <select
            value={rights}
            onChange={(event) => setRights(event.target.value)}
          >
            <option value="">Choose the usage rights</option>
            {[
              "original",
              "owned",
              "licensed",
              "public_domain",
              "permission_granted",
            ].map((basis) => (
              <option value={basis} key={basis}>
                {humanize(basis)}
              </option>
            ))}
          </select>
        </label>
        <button
          className="btn secondary"
          type="button"
          disabled={!file || !rights || upload.busy}
          onClick={uploadImage}
        >
          Upload illustration
        </button>
      </details>
      {choices.map((choice, index) => (
        <fieldset className="subtle-card stack" key={choice.id}>
          <legend>Response {index + 1}</legend>
          <label className="field">
            Choice {index + 1} label
            <input
              value={choice.label}
              onChange={(event) =>
                updateChoice(index, { label: event.target.value })
              }
              maxLength={120}
              required
            />
          </label>
          <label className="field">
            Choice {index + 1} reflection
            <textarea
              value={choice.response}
              onChange={(event) =>
                updateChoice(index, { response: event.target.value })
              }
              maxLength={3000}
              required
            />
          </label>
          {choices.length > 2 && (
            <button
              className="btn ghost"
              type="button"
              onClick={() =>
                setChoices((current) =>
                  current.filter((entry) => entry.id !== choice.id),
                )
              }
            >
              Remove choice {index + 1}
            </button>
          )}
        </fieldset>
      ))}
      {choices.length < 4 && (
        <button
          className="btn secondary"
          type="button"
          onClick={() =>
            setChoices((current) => [
              ...current,
              blankChoice(crypto.randomUUID()),
            ])
          }
        >
          Add a choice
        </button>
      )}
      <button
        className="btn"
        disabled={saving || upload.busy || (!!preview && !alt.trim())}
      >
        Save story draft
      </button>
    </form>
  );
}

function StoryEditor() {
  const catalog = useResource<{ versions: Version[] }>(
    "/caregiver/catalog?kind=social_story",
  );
  const action = useAction();
  const [selected, setSelected] = useState<Version | null>(null);
  const [note, setNote] = useState("");
  const [message, setMessage] = useState("");
  const [withdraw, setWithdraw] = useState(false);

  function choose(row: Version | null) {
    setSelected(row);
    setNote("");
    setMessage("");
    setWithdraw(false);
  }

  async function save(payload: StoryPayload) {
    const value = await action.run(() =>
      api<Version>("/caregiver/catalog", {
        method: "POST",
        body: JSON.stringify({
          title: payload.title,
          kind: "social_story",
          payload,
          ...(selected
            ? {
                canonical_id: selected.canonical_id,
                base_version_id: selected.id,
              }
            : {}),
        }),
      }),
    );
    if (value) {
      choose(value);
      catalog.refresh();
      setMessage("Story draft saved.");
    }
  }

  async function review(decision: "approved" | "rejected") {
    if (!selected) return;
    const value = await action.run(() =>
      api<{ status: string }>(`/caregiver/catalog/${selected.id}/publish`, {
        method: "POST",
        body: JSON.stringify({
          decision,
          reason: note.trim(),
          payload_hash: selected.payload_hash,
        }),
      }),
    );
    if (value) {
      setSelected({ ...selected, status: value.status });
      setMessage(
        decision === "approved"
          ? "Story approved."
          : "Story returned for revision.",
      );
      catalog.refresh();
      setNote("");
    }
  }

  async function withdrawVersion() {
    if (!selected) return;
    const value = await action.run(() =>
      api<{ status: string; retirement_reason: "withdrawn" }>(
        `/caregiver/social/stories/${encodeURIComponent(selected.version)}/withdraw`,
        { method: "POST" },
      ),
    );
    if (value) {
      setSelected({ ...selected, ...value });
      setMessage("Story version withdrawn.");
      setWithdraw(false);
      catalog.refresh();
    }
  }

  const saved = selected?.payload;
  const source = catalog.data?.versions.find(
    (version) => version.id === saved?.source_story_version_id,
  );
  const savedImage = saved?.illustration_asset_id
    ? `/api/caregiver/social/illustrations/${encodeURIComponent(saved.illustration_asset_id)}`
    : saved?.starter_illustration
      ? `/social/${saved.starter_illustration}.png`
      : null;

  return (
    <div className="stack">
      <h2>Social stories</h2>
      <ErrorBox message={action.error || catalog.error} />
      {message && <Status>{message}</Status>}
      {catalog.loading && !catalog.data && <Loading />}
      <section className="panel stack">
        <label className="field">
          Story version
          <select
            value={selected?.id || ""}
            onChange={(event) =>
              choose(
                catalog.data?.versions.find(
                  (row) => row.id === event.target.value,
                ) || null,
              )
            }
          >
            <option value="">New story</option>
            {catalog.data?.versions.map((row) => (
              <option key={row.id} value={row.id}>
                {row.title} · {humanize(row.retirement_reason || row.status)} ·{" "}
                {row.version.slice(0, 8)}
              </option>
            ))}
          </select>
        </label>
        {selected && (
          <button className="btn secondary" onClick={() => choose(null)}>
            New story
          </button>
        )}
      </section>
      {selected && saved && (
        <section className="panel stack">
          <h3>Review {selected.title}</h3>
          <p className="muted">
            {humanize(selected.retirement_reason || selected.status)} · Version{" "}
            {selected.version.slice(0, 8)}
          </p>
          {source && (
            <p className="muted">
              Adapted from {source.title} · Version {source.version.slice(0, 8)}
            </p>
          )}
          <details>
            <summary>Preview the saved story</summary>
            <div className="stack">
              {savedImage && (
                <StoryIllustration
                  src={savedImage}
                  alt={
                    saved.illustration_alt ||
                    saved.starter_illustration_alt ||
                    ""
                  }
                />
              )}
              <p>{saved.situation}</p>
              <p>{saved.example}</p>
              {saved.choices.map((choice) => (
                <details className="subtle-card" key={choice.id}>
                  <summary>{choice.label}</summary>
                  <p>{choice.response}</p>
                </details>
              ))}
            </div>
          </details>
          {selected.status === "pending_review" && (
            <>
              <label className="field">
                Story review note
                <textarea
                  value={note}
                  maxLength={1000}
                  onChange={(event) => setNote(event.target.value)}
                />
              </label>
              <div className="row">
                <button
                  className="btn"
                  disabled={!note.trim() || action.busy}
                  onClick={() => review("approved")}
                >
                  Approve story version
                </button>
                <button
                  className="btn secondary"
                  disabled={!note.trim() || action.busy}
                  onClick={() => review("rejected")}
                >
                  Return for revision
                </button>
              </div>
            </>
          )}
          {(selected.status === "approved" ||
            selected.retirement_reason === "superseded") && (
            <>
              <label className="choice">
                <input
                  type="checkbox"
                  checked={withdraw}
                  onChange={(event) => setWithdraw(event.target.checked)}
                />
                End access to this version, including open child sessions
              </label>
              <button
                className="btn secondary"
                disabled={!withdraw || action.busy}
                onClick={withdrawVersion}
              >
                Withdraw story version
              </button>
            </>
          )}
        </section>
      )}
      <StoryDraft
        key={selected?.id || "new"}
        selected={selected}
        saving={action.busy}
        onSave={save}
      />
    </div>
  );
}

export default function SocialStoryEditor() {
  return useFeature("social_practice") ? <StoryEditor /> : null;
}
