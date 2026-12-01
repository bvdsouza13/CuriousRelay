"use client";
import { useState } from "react";
import { api, errorMessage, type Session } from "@curious-relay/api-client";
import { ErrorBox } from "../ui";

export type FamilyAccountInput = {
  email: string;
  password: string;
  display_name: string;
  household_name: string;
  timezone: string;
  region: string;
  currency: string;
};

export default function CreateParentAccount({
  local,
  onSetup,
  onRegistered,
  onBack,
}: {
  local: false | "first_run" | "signup";
  onSetup: (input: FamilyAccountInput) => Promise<void>;
  onRegistered: (email: string) => void;
  onBack: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  return (
    <>
      <h2>Create your family space</h2>
      <p>
        One private home for your family’s curiosity. Children use profiles and
        do not need an email address.
      </p>
      <form
        className="stack"
        onSubmit={async (event) => {
          event.preventDefault();
          const form = new FormData(event.currentTarget);
          const value = (key: string) => String(form.get(key) || "");
          if (value("password") !== value("confirm")) {
            setError("Passwords do not match. Please try again.");
            return;
          }
          setBusy(true);
          setError(null);
          const input: FamilyAccountInput = {
            email: value("email"),
            password: value("password"),
            display_name: value("display_name"),
            household_name: value("household_name"),
            timezone: value("timezone"),
            region: value("region"),
            currency: value("currency"),
          };
          try {
            if (local) await onSetup(input);
            else {
              await api("/auth/register", {
                method: "POST",
                body: JSON.stringify(input),
              });
              onRegistered(input.email);
            }
          } catch (err) {
            setError(errorMessage(err));
          } finally {
            setBusy(false);
          }
        }}
      >
        <ErrorBox message={error} />
        <div className="field">
          <label htmlFor="create-name">Your name</label>
          <input
            autoFocus
            id="create-name"
            name="display_name"
            autoComplete="name"
            required
            maxLength={100}
          />
        </div>
        <div className="field">
          <label htmlFor="create-family">Family space name</label>
          <input
            id="create-family"
            name="household_name"
            placeholder="The Curious Family"
            required
            maxLength={100}
          />
        </div>
        <div className="field">
          <label htmlFor="create-email">Email address</label>
          <input
            id="create-email"
            name="email"
            type="email"
            autoComplete="username"
            required
            maxLength={320}
          />
        </div>
        <div className="field">
          <label htmlFor="create-password">Password</label>
          <input
            id="create-password"
            name="password"
            type="password"
            autoComplete="new-password"
            required
            minLength={12}
            maxLength={1024}
            aria-describedby="password-hint"
          />
          <small id="password-hint">
            Use at least 12 characters. A memorable phrase works well.
          </small>
        </div>
        <div className="field">
          <label htmlFor="create-confirm">Confirm password</label>
          <input
            id="create-confirm"
            name="confirm"
            type="password"
            autoComplete="new-password"
            required
            minLength={12}
          />
        </div>
        <details>
          <summary>Time zone and location</summary>
          <div className="stack">
            <div className="field">
              <label htmlFor="create-timezone">Time zone</label>
              <input
                id="create-timezone"
                name="timezone"
                defaultValue={
                  Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC"
                }
                required
              />
            </div>
            <div className="field">
              <label htmlFor="create-region">Region</label>
              <input
                id="create-region"
                name="region"
                defaultValue="US"
                required
                minLength={2}
                maxLength={32}
              />
            </div>
            <div className="field">
              <label htmlFor="create-currency">Currency</label>
              <select id="create-currency" name="currency" defaultValue="USD">
                <option>USD</option>
                <option>CAD</option>
                <option>GBP</option>
                <option>EUR</option>
                <option>AUD</option>
                <option>INR</option>
              </select>
            </div>
          </div>
        </details>
        <p className="muted">
          {local === "signup"
            ? "Local development signup creates a separate, empty family space. You’ll sign in immediately without email verification. Use synthetic profiles here."
            : local === "first_run"
              ? "This local installation creates its first parent account here. Email is not verified by this step."
              : "We’ll send a verification link before you can sign in. Your family’s space starts empty."}
        </p>
        <button className="btn" disabled={busy}>
          {busy ? "Creating your space…" : "Create my family space"}
        </button>
        <button
          type="button"
          className="btn secondary"
          onClick={onBack}
          disabled={busy}
        >
          Back to sign in
        </button>
      </form>
    </>
  );
}

export async function setupFamily(input: FamilyAccountInput): Promise<Session> {
  return api<Session>("/auth/setup", {
    method: "POST",
    body: JSON.stringify(input),
  });
}
