"use client";

import { useState, type FormEvent } from "react";
import { api, type Session } from "@curious-relay/api-client";
import { useFeature } from "@/lib/features";
import {
  supportIcons,
  type RelationshipCard,
  type SupportCard,
} from "@/lib/social";
import {
  ErrorBox,
  Loading,
  Status,
  humanize,
  useAction,
  useResource,
} from "./ui";

type CardKind = "support-cards" | "relationships";
type Card = SupportCard | RelationshipCard;

const splitLabels = (value: unknown) =>
  String(value || "")
    .split("\n")
    .map((entry) => entry.trim())
    .filter(Boolean);

function CardAuthoring({ childId, kind }: { childId: string; kind: CardKind }) {
  const path = `/caregiver/social/${kind}` as const;
  const cards = useResource<{ items: Card[] }>(
    `${path}?child_id=${encodeURIComponent(childId)}`,
  );
  const action = useAction();
  const [editing, setEditing] = useState<Card | null>(null);
  const [formRevision, setFormRevision] = useState(0);
  const [message, setMessage] = useState("");
  const support = kind === "support-cards";
  const supportCard = editing && "child_wording" in editing ? editing : null;
  const relationship = editing && "interests" in editing ? editing : null;

  function edit(card: Card | null) {
    setEditing(card);
    setFormRevision((value) => value + 1);
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setMessage("");
    const form = new FormData(event.currentTarget);
    const card = {
      child_id: childId,
      label: form.get("label"),
      ...(support
        ? {
            icon: form.get("icon"),
            order: Number(form.get("order")),
            contexts: splitLabels(form.get("contexts")),
            child_wording: form.get("child_wording"),
            adult_wording: form.get("adult_wording"),
          }
        : {
            relationship_label: form.get("relationship_label") || null,
            interests: splitLabels(form.get("interests")),
          }),
    };
    const value = await action.run(() =>
      api<Card>(editing ? `${path}/${editing.id}` : path, {
        method: editing ? "PATCH" : "POST",
        body: JSON.stringify(card),
      }),
    );
    if (value) {
      edit(null);
      cards.refresh();
      setMessage("Card draft saved.");
    }
  }

  async function approve(card: Card) {
    const value = await action.run(() =>
      api<Card>(`${path}/${card.id}/approve`, {
        method: "POST",
        body: JSON.stringify({ payload_hash: card.payload_hash }),
      }),
    );
    if (value) {
      cards.refresh();
      setMessage("Card approved.");
    }
  }

  async function remove(card: Card) {
    const value = await action.run(() =>
      api(`${path}/${card.id}`, { method: "DELETE" }),
    );
    if (value) {
      if (editing?.id === card.id) edit(null);
      cards.refresh();
      setMessage(
        support
          ? "Support card removed."
          : "Relationship card removed. Saved phrases are still available.",
      );
    }
  }

  return (
    <div className="stack">
      <ErrorBox message={cards.error || action.error} />
      {message && <Status>{message}</Status>}
      <form className="panel stack" key={formRevision} onSubmit={save}>
        <h3>
          {editing
            ? "Revise card"
            : support
              ? "New support card"
              : "New relationship card"}
        </h3>
        <label className="field">
          Card label
          <input
            name="label"
            defaultValue={editing?.label}
            maxLength={120}
            required
          />
        </label>
        {support ? (
          <>
            <div className="grid-two">
              <label className="field">
                Icon
                <select name="icon" defaultValue={supportCard?.icon || "help"}>
                  {Object.keys(supportIcons).map((icon) => (
                    <option key={icon} value={icon}>
                      {humanize(icon)}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                Display order
                <input
                  name="order"
                  type="number"
                  min={0}
                  max={1000}
                  defaultValue={supportCard?.order ?? 0}
                  required
                />
              </label>
            </div>
            <label className="field">
              Words for another child
              <textarea
                name="child_wording"
                defaultValue={supportCard?.child_wording}
                maxLength={700}
                required
              />
            </label>
            <label className="field">
              Words for an adult
              <textarea
                name="adult_wording"
                defaultValue={supportCard?.adult_wording}
                maxLength={700}
                required
              />
            </label>
            <label className="field">
              Optional contexts
              <textarea
                name="contexts"
                defaultValue={supportCard?.contexts.join("\n")}
              />
              <small>One context per line.</small>
            </label>
          </>
        ) : (
          <>
            <label className="field">
              Relationship label (optional)
              <input
                name="relationship_label"
                defaultValue={relationship?.relationship_label || ""}
                maxLength={120}
              />
            </label>
            <label className="field">
              Shared interests
              <textarea
                name="interests"
                defaultValue={relationship?.interests.join("\n")}
              />
              <small>One shared interest per line.</small>
            </label>
          </>
        )}
        <div className="row">
          <button className="btn" disabled={action.busy}>
            Save card draft
          </button>
          {editing && (
            <button
              className="btn ghost"
              type="button"
              onClick={() => edit(null)}
            >
              Cancel edit
            </button>
          )}
        </div>
      </form>
      {cards.loading && !cards.data && <Loading />}
      {!!cards.data?.items.length && (
        <div className="grid-two">
          {cards.data.items.map((card) => (
            <article className="panel stack" key={card.id}>
              <div className="row spread">
                <h3>{card.label}</h3>
                <span className="pill">{humanize(card.status)}</span>
              </div>
              {"child_wording" in card ? (
                <>
                  <p>
                    <strong>For another child</strong> {card.child_wording}
                  </p>
                  <p>
                    <strong>For an adult</strong> {card.adult_wording}
                  </p>
                  {!!card.contexts.length && <p>{card.contexts.join(" · ")}</p>}
                </>
              ) : (
                <>
                  {card.relationship_label && <p>{card.relationship_label}</p>}
                  {!!card.interests.length && (
                    <p>{card.interests.join(" · ")}</p>
                  )}
                </>
              )}
              <div className="row">
                {card.status === "draft" && (
                  <button
                    className="btn"
                    disabled={action.busy || !card.payload_hash}
                    onClick={() => approve(card)}
                  >
                    Approve card
                  </button>
                )}
                <button
                  className="btn secondary"
                  disabled={action.busy}
                  onClick={() => edit(card)}
                >
                  Edit card
                </button>
                <button
                  className="btn ghost"
                  disabled={action.busy}
                  onClick={() => remove(card)}
                >
                  Remove card
                </button>
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}

function CardEditor({ session }: { session: Session }) {
  const [childId, setChildId] = useState(session.children[0]?.id || "");
  const [kind, setKind] = useState<CardKind>("support-cards");
  return (
    <div className="stack">
      <div className="panel stack">
        <h2>Help and relationship cards</h2>
        {session.children.length ? (
          <label className="field">
            Card owner
            <select
              value={childId}
              onChange={(event) => setChildId(event.target.value)}
            >
              {session.children.map((profile) => (
                <option key={profile.id} value={profile.id}>
                  {profile.display_name}
                </option>
              ))}
            </select>
          </label>
        ) : (
          <p>Add a child profile to create their cards.</p>
        )}
        <div className="row">
          <button
            className={`btn ${kind === "support-cards" ? "" : "secondary"}`}
            aria-pressed={kind === "support-cards"}
            onClick={() => setKind("support-cards")}
          >
            Support cards
          </button>
          <button
            className={`btn ${kind === "relationships" ? "" : "secondary"}`}
            aria-pressed={kind === "relationships"}
            onClick={() => setKind("relationships")}
          >
            Relationship cards
          </button>
        </div>
      </div>
      {childId && (
        <CardAuthoring
          key={`${childId}:${kind}`}
          childId={childId}
          kind={kind}
        />
      )}
    </div>
  );
}

export default function SupportCardEditor({ session }: { session: Session }) {
  return useFeature("social_practice") ? (
    <CardEditor session={session} />
  ) : null;
}
