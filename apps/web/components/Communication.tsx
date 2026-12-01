"use client";
import { useEffect, useState } from "react";
import { api, type Child } from "@curious-relay/api-client";
import { en } from "@/lib/strings";
import { markSaved } from "@/lib/draft-navigation";
import { ErrorBox, Status, useAction, useResource } from "./ui";
import RelationshipCards from "./RelationshipCards";
type Phrase = { id: string; interest: string; text: string; relationship_id?: string };
export default function Communication({
  childId,
  caregiver = false,
  refreshKey = 0,
}: {
  childId?: string;
  caregiver?: boolean;
  refreshKey?: number;
}) {
  const content = useResource<{ interests: string[]; phrases: Phrase[] }>(
    childId
      ? `/communication?child_id=${encodeURIComponent(childId)}`
      : "/communication",
  );
  const refresh = content.refresh;
  useEffect(() => {
    if (refreshKey > 0) refresh();
  }, [refresh, refreshKey]);
  const action = useAction();
  const [text, setText] = useState("");
  const [context, setContext] = useState("");
  const [possibilities, setPossibilities] = useState<{
    possibilities: string[];
    clarifying_phrase: string;
    notice: string;
  } | null>(null);
  const [interest, setInterest] = useState("");
  const [starter, setStarter] = useState("");
  const [relationshipId, setRelationshipId] = useState<string | null>();
  const [editing, setEditing] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  return (
    <div className="stack">
      <ErrorBox message={content.error || action.error} />
      {message && <Status>{message}</Status>}
      {!caregiver && (
        <section className="panel stack">
          <h2>{en.communication.meaning}</h2>
          <p>
            We cannot know what another person intended. These local reflection
            prompts help you consider possibilities; your words are not stored
            or sent to an AI service.
          </p>
          <form
            className="stack"
            onSubmit={async (e) => {
              e.preventDefault();
              const form = e.currentTarget;
              const value = await action.run(() =>
                api<{
                  possibilities: string[];
                  clarifying_phrase: string;
                  notice: string;
                }>("/communication/interpret", {
                  method: "POST",
                  body: JSON.stringify({ text, context }),
                }),
              );
              if (value) {
                markSaved(form);
                setPossibilities(value);
              }
            }}
          >
            <label className="field">
              {en.communication.text}
              <textarea
                required
                maxLength={1500}
                value={text}
                onChange={(e) => setText(e.target.value)}
              />
            </label>
            <label className="field">
              {en.communication.context}
              <textarea
                maxLength={1500}
                value={context}
                onChange={(e) => setContext(e.target.value)}
              />
            </label>
            <div className="row">
              <button className="btn secondary" disabled={action.busy}>
                {en.communication.explore}
              </button>
              <button
                className="btn ghost"
                type="button"
                onClick={() => {
                  setText("");
                  setContext("");
                  setPossibilities(null);
                  setMessage(en.communication.reset);
                }}
              >
                {en.communication.pause}
              </button>
            </div>
          </form>
          {possibilities && (
            <div className="subtle-card stack">
              <p>{possibilities.notice}</p>
              <ul>
                {possibilities.possibilities.map((value) => (
                  <li key={value}>{value}</li>
                ))}
              </ul>
              <p>You could ask: “{possibilities.clarifying_phrase}”</p>
            </div>
          )}
        </section>
      )}
      <section className="panel stack">
        <h2>{en.communication.conversation}</h2>
        <p>{en.communication.notice}</p>
        {!caregiver && (
          <RelationshipCards
            onUse={(phrase, id) => {
              setStarter(phrase);
              setRelationshipId(id);
              setEditing(null);
              setInterest("");
            }}
          />
        )}
        <div className="row" aria-label="Chosen conversation interests">
          {content.data?.interests.map((value) => (
            <button
              key={value}
              className="btn ghost"
              disabled={action.busy}
              onClick={async () => {
                const result = await action.run(() =>
                  api("/communication/interests/remove", {
                    method: "POST",
                    body: JSON.stringify({
                      interest: value,
                      child_id: childId || undefined,
                    }),
                  }),
                );
                if (result) {
                  if (interest === value) {
                    setInterest("");
                    setStarter("");
                  }
                  content.refresh();
                  setMessage(
                    "Chosen interest removed. Saved phrases can be edited or removed separately.",
                  );
                }
              }}
            >
              Remove interest: {value}
            </button>
          ))}
        </div>
        {caregiver && (
          <p>
            Remove chosen interests in Profiles. Saved phrases can be edited or
            removed here.
          </p>
        )}
        {(!caregiver || editing) && (
          <form
            className="stack"
            onSubmit={async (e) => {
              e.preventDefault();
              const form = e.currentTarget;
              const value = await action.run(() =>
                api(
                  editing
                    ? `/communication/phrases/${editing}`
                    : "/communication/phrases",
                  {
                    method: editing ? "PATCH" : "POST",
                    body: JSON.stringify({
                      interest,
                      text: starter,
                      relationship_id: relationshipId,
                    }),
                  },
                ),
              );
              if (value) {
                markSaved(form);
                setEditing(null);
                setStarter("");
                setRelationshipId(null);
                content.refresh();
                setMessage(
                  "Starter saved. You can change or remove it whenever you like.",
                );
              }
            }}
          >
            <label className="field">
              {en.communication.interest}
              <select
                value={interest}
                onChange={(e) => {
                  setInterest(e.target.value);
                  setRelationshipId(null);
                  setStarter(
                    e.target.value
                      ? `I enjoy ${e.target.value}. What do you like about it?`
                      : "",
                  );
                }}
              >
                <option value="">My own idea</option>
                {content.data?.interests.map((value) => (
                  <option key={value} value={value}>
                    {value}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              {en.communication.starter}
              <textarea
                required
                maxLength={1000}
                value={starter}
                onChange={(e) => setStarter(e.target.value)}
              />
            </label>
            <div className="row">
              <button className="btn secondary" disabled={action.busy}>
                {editing ? en.form.saveChanges : en.communication.save}
              </button>
              <button
                className="btn ghost"
                type="button"
                onClick={() => {
                  setEditing(null);
                  setStarter("");
                  setInterest("");
                  setRelationshipId(null);
                  setMessage(en.communication.reset);
                }}
              >
                {en.communication.pause}
              </button>
            </div>
          </form>
        )}
        {content.data?.phrases.map((phrase) => (
          <article className="subtle-card stack" key={phrase.id}>
            <p>{phrase.text}</p>
            {phrase.interest && (
              <small>Chosen interest: {phrase.interest}</small>
            )}
            <div className="row">
              <button
                className="btn ghost"
                onClick={() => {
                  setEditing(phrase.id);
                  setStarter(phrase.text);
                  setInterest(phrase.interest);
                  // Leave the saved association alone unless this edit explicitly changes it.
                  setRelationshipId(undefined);
                }}
              >
                {en.form.edit}
              </button>
              <button
                className="btn ghost"
                disabled={action.busy}
                onClick={async () => {
                  const value = await action.run(() =>
                    api(`/communication/phrases/${phrase.id}`, {
                      method: "DELETE",
                    }),
                  );
                  if (value) content.refresh();
                }}
              >
                {en.form.remove}
              </button>
            </div>
          </article>
        ))}
      </section>
    </div>
  );
}
export function CommunicationReview({
  childrenProfiles,
}: {
  childrenProfiles: Child[];
}) {
  const [child, setChild] = useState(childrenProfiles[0]?.id || "");
  return (
    <section className="stack">
      <label className="field">
        Conversation practice owner
        <select value={child} onChange={(e) => setChild(e.target.value)}>
          {childrenProfiles.map((c) => (
            <option key={c.id} value={c.id}>
              {c.display_name}
            </option>
          ))}
        </select>
      </label>
      {child && <Communication key={child} childId={child} caregiver />}
    </section>
  );
}
