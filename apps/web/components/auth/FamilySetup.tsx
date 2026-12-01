"use client";
import { useState } from "react";
import Link from "next/link";
import {
  api,
  errorMessage,
  type Child,
  type Session,
} from "@curious-relay/api-client";
import { ErrorBox, useResource } from "../ui";
import StarterPackReview from "../StarterPackReview";

type Progress = {
  step: string;
  preferences: Record<string, unknown>;
  completed: boolean;
};
export default function FamilySetup({
  session,
  onRefresh,
  onChild,
}: {
  session: Session;
  onRefresh: () => void;
  onChild: (id: string) => Promise<void>;
}) {
  const progress = useResource<Progress>("/onboarding");
  const [created, setCreated] = useState<Child | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const savedChildId = progress.data?.preferences.child_id;
  const child =
    created ||
    (typeof savedChildId === "string"
      ? session.children.find((profile) => profile.id === savedChildId)
      : session.children[0]);
  if (
    done ||
    progress.data?.completed ||
    (!progress.data && session.children.length > 0)
  )
    return null;
  if (typeof savedChildId === "string" && !child)
    return (
      <section className="card stack">
        <h2>Choose a profile to resume setup</h2>
        <p>
          The profile saved with this setup is no longer available. Choose a
          current child explicitly before changing their preferences.
        </p>
        <ErrorBox message={error} />
        {session.children.length ? (
          <div className="field">
            <label htmlFor="resume-setup-child">Resume setup for</label>
            <select
              id="resume-setup-child"
              value=""
              disabled={busy}
              onChange={async (event) => {
                if (!event.target.value) return;
                setBusy(true);
                setError(null);
                try {
                  await api("/onboarding", {
                    method: "PATCH",
                    body: JSON.stringify({
                      step: "preferences",
                      completed: false,
                      preferences: { child_id: event.target.value },
                    }),
                  });
                  progress.refresh();
                } catch (err) {
                  setError(errorMessage(err));
                } finally {
                  setBusy(false);
                }
              }}
            >
              <option value="">Choose a child…</option>
              {session.children.map((profile) => (
                <option key={profile.id} value={profile.id}>
                  {profile.display_name}
                </option>
              ))}
            </select>
          </div>
        ) : (
          <Link className="btn secondary" href="/parent/children">
            Add a child profile
          </Link>
        )}
      </section>
    );
  const save = async (step: string, completed = false) => {
    await api("/onboarding", {
      method: "PATCH",
      body: JSON.stringify({
        step,
        completed,
        preferences: { child_id: child?.id },
      }),
    });
    progress.refresh();
    onRefresh();
  };
  return (
    <section
      className="card stack setup-card"
      aria-labelledby="family-setup-title"
    >
      <div>
        <p className="eyebrow">Make it yours</p>
        <h2 id="family-setup-title">Set up {session.household.display_name}</h2>
        <p>
          Your progress is saved after each step. Add more children and adjust
          choices in Children.
        </p>
      </div>
      <ol className="setup-steps" aria-label="Setup progress">
        <li>Family account ✓</li>
        <li>{child ? "Child profile ✓" : "Add a child"}</li>
        <li>Choose a comfortable experience</li>
        <li>Preview and begin</li>
      </ol>
      <ErrorBox message={error || progress.error} />
      {!child ? (
        <form
          className="stack"
          onSubmit={async (event) => {
            event.preventDefault();
            const data = new FormData(event.currentTarget);
            setBusy(true);
            setError(null);
            try {
              const profile = await api<Child>("/children", {
                method: "POST",
                body: JSON.stringify({
                  display_name: data.get("name"),
                  age_range: data.get("age") || "not specified",
                  reading_level:
                    data.get("reading") || "caregiver to configure",
                  interests: String(data.get("interests") || "")
                    .split(",")
                    .map((value) => value.trim())
                    .filter(Boolean),
                  preferences: { theme: "illustrated", voice_enabled: false },
                }),
              });
              setCreated(profile);
              onRefresh();
              await api("/onboarding", {
                method: "PATCH",
                body: JSON.stringify({
                  step: "preferences",
                  completed: false,
                  preferences: { child_id: profile.id },
                }),
              });
              progress.refresh();
            } catch (err) {
              setError(errorMessage(err));
            } finally {
              setBusy(false);
            }
          }}
        >
          <div className="field">
            <label htmlFor="setup-child-name">Child’s name</label>
            <input
              id="setup-child-name"
              name="name"
              required
              maxLength={100}
              autoComplete="off"
            />
          </div>
          <div className="field">
            <label htmlFor="setup-age">Age range (optional)</label>
            <input
              id="setup-age"
              name="age"
              placeholder="For example, 10–12"
              maxLength={32}
            />
          </div>
          <div className="field">
            <label htmlFor="setup-reading">Reading comfort (optional)</label>
            <select id="setup-reading" name="reading">
              <option value="caregiver to configure">Choose later</option>
              <option>short sentences</option>
              <option>short paragraphs</option>
              <option>longer passages</option>
            </select>
            <small>Reading comfort is separate from age.</small>
          </div>
          <div className="field">
            <label htmlFor="setup-interests">
              Interests (optional, separated by commas)
            </label>
            <input
              id="setup-interests"
              name="interests"
              placeholder="Space, soccer, building"
            />
          </div>
          <button className="btn" disabled={busy}>
            {busy ? "Saving…" : "Save child and continue"}
          </button>
        </form>
      ) : progress.data?.step !== "preview" ? (
        <form
          className="stack"
          key={child.id}
          onSubmit={async (event) => {
            event.preventDefault();
            const data = new FormData(event.currentTarget);
            setBusy(true);
            setError(null);
            try {
              const profile = await api<Child>(`/children/${child.id}`, {
                method: "PATCH",
                body: JSON.stringify({
                  preferences: {
                    ...child.preferences,
                    theme:
                      data.get("appearance") === "quiet"
                        ? "quiet"
                        : "illustrated",
                    text_size: data.get("text_size"),
                    voice_enabled: data.get("voice") === "on",
                  },
                  modules: {
                    ...child.modules,
                    reading: data.get("reading") === "on",
                    soccer: data.get("soccer") === "on",
                    journal: data.get("journal") === "on",
                  },
                }),
              });
              setCreated(profile);
              await save("preview");
            } catch (err) {
              setError(errorMessage(err));
            } finally {
              setBusy(false);
            }
          }}
        >
          <h3>A comfortable space for {child.display_name}</h3>
          <div className="field">
            <label htmlFor="setup-appearance">Appearance</label>
            <select
              id="setup-appearance"
              name="appearance"
              defaultValue={
                child.preferences.theme === "quiet" ? "quiet" : "vivid"
              }
            >
              <option value="vivid">Vivid — colorful activity cards</option>
              <option value="quiet">Quiet — calmer surfaces</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="setup-text">Text size</label>
            <select
              id="setup-text"
              name="text_size"
              defaultValue={String(child.preferences.text_size || "standard")}
            >
              <option value="standard">Standard</option>
              <option value="large">Large</option>
            </select>
          </div>
          <fieldset className="stack">
            <legend>Start with these activities</legend>
            {["reading", "soccer", "journal"].map((name) => (
              <label className="check" key={name}>
                <input
                  type="checkbox"
                  name={name}
                  defaultChecked={child.modules[name] !== false}
                />
                {name === "journal"
                  ? "Diary"
                  : name === "soccer"
                    ? "Soccer"
                    : "Reading"}
              </label>
            ))}
          </fieldset>
          <label className="check">
            <input
              type="checkbox"
              name="voice"
              defaultChecked={child.preferences.voice_enabled === true}
            />
            Allow optional voice recording for this child
          </label>
          <small>
            Speech is processed locally when available. The browser asks for
            microphone permission when recording starts. Typing is always
            available.
          </small>
          <div className="row">
            <button className="btn" disabled={busy}>
              {busy ? "Saving…" : "Save choices and preview"}
            </button>
            <button
              className="btn secondary"
              type="button"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  await save("preview");
                } catch (err) {
                  setError(errorMessage(err));
                } finally {
                  setBusy(false);
                }
              }}
            >
              Choose later
            </button>
          </div>
        </form>
      ) : (
        <div className="stack">
          {(session.principal.permissions.includes("*") || session.principal.permissions.includes("content:approve")) && <StarterPackReview key={child.id} child={child} onApplied={onRefresh} />}
          <div className="notice">
            <div>
              <strong>{child.display_name}’s space is ready to explore.</strong>
              <p>
                Today leads to Reading, Soccer and the diary. New activities
                appear after you prepare and approve content in Library.
              </p>
              <p>
                This is a parent preview. Opening Child space removes parent
                access until you sign in again.
              </p>
            </div>
          </div>
          <div className="row">
            <button
              className="btn"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                setError(null);
                try {
                  await save("complete", true);
                  await onChild(child.id);
                  setDone(true);
                } catch (err) {
                  setError(errorMessage(err));
                } finally {
                  setBusy(false);
                }
              }}
            >
              Open child space
            </button>
            <button
              className="btn secondary"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                setError(null);
                try {
                  await save("complete", true);
                  setDone(true);
                } catch (err) {
                  setError(errorMessage(err));
                } finally {
                  setBusy(false);
                }
              }}
            >
              Finish in Parent view
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
