"use client";

import { useState } from "react";
import { api } from "@curious-relay/api-client";
import { useFeature } from "@/lib/features";
import { supportIcons, type SupportCard } from "@/lib/social";
import { ErrorBox, Status, useAction, useResource } from "./ui";

type TrustedAdult = { id: string; label: string };
type Props = { onDisplay: (text: string) => void; onSave: () => void };

function PhraseComposer({ onDisplay, onSave }: Props) {
  const resource = useResource<{
    items: SupportCard[];
    trusted_adults: TrustedAdult[];
  }>("/social/support-cards");
  const action = useAction();
  const [cardId, setCardId] = useState("");
  const [audience, setAudience] = useState<"child" | "adult">("child");
  const [context, setContext] = useState("");
  const [adultId, setAdultId] = useState("");
  const [text, setText] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const items = resource.data?.items || [];
  const selected = items.find((card) => card.id === cardId);

  async function compose() {
    if (!selected) return;
    const result = await action.run(() =>
      api<{ text: string }>("/social/compose-help", {
        method: "POST",
        body: JSON.stringify({
          support_card_id: selected.id,
          audience,
          context: context || null,
          trusted_adult_id: audience === "adult" && adultId ? adultId : null,
        }),
      }),
    );
    if (result) {
      setText(result.text);
      setSaved(false);
    }
  }

  async function save() {
    if (!text?.trim()) return;
    const result = await action.run(() =>
      api("/communication/phrases", {
        method: "POST",
        body: JSON.stringify({ text: text.trim() }),
      }),
    );
    if (result) {
      setSaved(true);
      onSave();
    }
  }

  if (!items.length) return <ErrorBox message={resource.error} />;

  return (
    <section className="panel stack" aria-labelledby="contextual-help-title">
      <h2 id="contextual-help-title">Find words for this moment</h2>
      <ErrorBox message={resource.error || action.error} />
      <div className="grid-two">
        {items.map((card) => {
          const Icon = supportIcons[card.icon];
          return (
            <button
              className={`btn ${card.id === cardId ? "" : "secondary"}`}
              key={card.id}
              aria-pressed={card.id === cardId}
              disabled={action.busy}
              onClick={() => {
                setCardId(card.id);
                setContext("");
                setText(null);
                setSaved(false);
              }}
            >
              <Icon size={18} aria-hidden="true" />
              {card.label}
            </button>
          );
        })}
      </div>
      {selected && (
        <div className="stack">
          <div className="grid-two">
            <label className="field">
              Who are you asking?
              <select
                value={audience}
                disabled={action.busy}
                onChange={(event) => {
                  setAudience(event.target.value as "child" | "adult");
                  setText(null);
                }}
              >
                <option value="child">Another child</option>
                <option value="adult">An adult</option>
              </select>
            </label>
            {!!selected.contexts.length && (
              <label className="field">
                Context (optional)
                <select
                  value={context}
                  disabled={action.busy}
                  onChange={(event) => {
                    setContext(event.target.value);
                    setText(null);
                  }}
                >
                  <option value="">Any situation</option>
                  {selected.contexts.map((label) => (
                    <option key={label}>{label}</option>
                  ))}
                </select>
              </label>
            )}
            {audience === "adult" && !!resource.data?.trusted_adults.length && (
              <label className="field">
                Trusted adult (optional)
                <select
                  value={adultId}
                  disabled={action.busy}
                  onChange={(event) => {
                    setAdultId(event.target.value);
                    setText(null);
                  }}
                >
                  <option value="">Any trusted adult</option>
                  {resource.data.trusted_adults.map((adult) => (
                    <option key={adult.id} value={adult.id}>
                      {adult.label}
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>
          <button
            className="btn secondary"
            disabled={action.busy}
            onClick={compose}
          >
            Draft my words
          </button>
        </div>
      )}
      {text !== null && (
        <div className="stack">
          <label className="field">
            My help phrase
            <textarea
              value={text}
              maxLength={1000}
              disabled={action.busy}
              onChange={(event) => {
                setText(event.target.value);
                setSaved(false);
              }}
            />
          </label>
          <div className="row">
            <button
              className="btn"
              disabled={!text.trim()}
              onClick={() => onDisplay(text.trim())}
            >
              Show my words
            </button>
            <button
              className="btn secondary"
              disabled={!text.trim() || action.busy || saved}
              onClick={save}
            >
              Save my help phrase
            </button>
          </div>
          {saved && <Status>Help phrase saved.</Status>}
        </div>
      )}
    </section>
  );
}

export default function ContextualHelp(props: Props) {
  return useFeature("social_practice") ? <PhraseComposer {...props} /> : null;
}
