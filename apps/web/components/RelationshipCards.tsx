"use client";

import { useState } from "react";
import { useFeature } from "@/lib/features";
import type { RelationshipCard } from "@/lib/social";
import { ErrorBox, useResource } from "./ui";

const steps = ["Ask", "Listen", "Share"] as const;

type Props = { onUse: (text: string, relationshipId: string) => void };

function ConversationPractice({ onUse }: Props) {
  const content = useResource<{ items: RelationshipCard[] }>(
    "/social/relationships",
  );
  const [id, setId] = useState("");
  const [interest, setInterest] = useState("");
  const [step, setStep] = useState(0);
  const items = content.data?.items || [];
  const card = items.find((item) => item.id === id);
  const stepName = steps[step];
  const starter =
    stepName === "Share"
      ? interest
        ? `Here’s something I’ve noticed about ${interest}.`
        : "Could I share something I tried today?"
      : interest
        ? `What do you enjoy about ${interest}?`
        : "What have you been enjoying lately?";

  if (!items.length) return <ErrorBox message={content.error} />;

  return (
    <div className="subtle-card stack">
      <h3>Practice a conversation</h3>
      <ErrorBox message={content.error} />
      <label className="field">
        Practice with
        <select
          value={id}
          onChange={(event) => {
            setId(event.target.value);
            setInterest("");
            setStep(0);
          }}
        >
          <option value="">Choose someone</option>
          {items.map((item) => (
            <option key={item.id} value={item.id}>
              {item.label}
            </option>
          ))}
        </select>
      </label>
      {card && (
        <>
          {!!card.interests.length && (
            <label className="field">
              Shared interest
              <select
                value={interest}
                onChange={(event) => {
                  setInterest(event.target.value);
                  setStep(0);
                }}
              >
                <option value="">Any topic</option>
                {card.interests.map((value) => (
                  <option key={value}>{value}</option>
                ))}
              </select>
            </label>
          )}
          {stepName ? (
            <div className="stack">
              <h4>{stepName}</h4>
              <p>
                {stepName === "Listen"
                  ? "Give them a moment to reply. You can ask a follow-up if you want."
                  : starter}
              </p>
              <div className="row">
                {stepName !== "Listen" && (
                  <button
                    className="btn secondary"
                    onClick={() => onUse(starter, card.id)}
                  >
                    Use as my starter
                  </button>
                )}
                <button
                  className="btn ghost"
                  onClick={() => setStep((current) => current + 1)}
                >
                  Skip this step
                </button>
                <button
                  className="btn ghost"
                  onClick={() => setStep((current) => current + 1)}
                >
                  {step === 2 ? "Finish practice" : "Next step"}
                </button>
              </div>
            </div>
          ) : (
            <button className="btn secondary" onClick={() => setStep(0)}>
              Practice again
            </button>
          )}
        </>
      )}
    </div>
  );
}

export default function RelationshipCards(props: Props) {
  return useFeature("social_practice") ? (
    <ConversationPractice {...props} />
  ) : null;
}
