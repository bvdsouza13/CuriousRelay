"use client";

import Image from "next/image";
import { useState } from "react";
import { api, ApiError } from "@curious-relay/api-client";
import { BookOpen, ChevronRight } from "lucide-react";
import { useFeature } from "@/lib/features";
import type {
  StorySession,
  StorySessionSummary,
  StorySummary,
} from "@/lib/social";
import { ErrorBox, Loading, Status, useAction, useResource } from "./ui";

export function StoryIllustration({ src, alt }: { src: string; alt: string }) {
  return (
    <Image
      src={src}
      alt={alt}
      width={640}
      height={400}
      unoptimized
      style={{
        width: "100%",
        height: "auto",
        maxHeight: "24rem",
        objectFit: "contain",
        borderRadius: 12,
      }}
    />
  );
}

type StoryAction =
  | "choose"
  | "pause"
  | "resume"
  | "finish"
  | "skip"
  | "restart";

function sendAction(
  session: StorySession,
  action: StoryAction,
  choice_id?: string,
) {
  return api<StorySession>(
    `/social/sessions/${encodeURIComponent(session.id)}`,
    {
      method: "PATCH",
      body: JSON.stringify({ revision: session.revision, action, choice_id }),
    },
  );
}

function StoryPlayer() {
  const shelf = useResource<{
    items: StorySummary[];
    resumable: StorySessionSummary[];
  }>("/social/stories");
  const request = useAction();
  const [session, setSession] = useState<StorySession | null>(null);

  async function selectStory(versionId: string) {
    const value = await request.run(() =>
      api<StorySession>(
        `/social/stories/${encodeURIComponent(versionId)}/sessions`,
        { method: "POST" },
      ),
    );
    if (value) setSession(value);
  }

  async function resume(id: string) {
    const value = await request.run(async () => {
      const current = await api<StorySession>(
        `/social/sessions/${encodeURIComponent(id)}`,
      );
      return current.status === "paused"
        ? sendAction(current, "resume")
        : current;
    });
    if (value) setSession(value);
    else shelf.refresh();
  }

  async function act(action: StoryAction, choiceId?: string) {
    if (!session) return;
    const value = await request.run(async () => {
      try {
        return await sendAction(session, action, choiceId);
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) {
          setSession(null);
          shelf.refresh();
        }
        if (error instanceof ApiError && error.status === 409) {
          const current = await api<StorySession>(
            `/social/sessions/${encodeURIComponent(session.id)}`,
          );
          setSession(current);
        }
        throw error;
      }
    });
    if (!value) return;
    if (action === "pause") {
      setSession(null);
      shelf.refresh();
    } else {
      setSession(value);
    }
  }

  return (
    <section className="panel stack" aria-labelledby="social-stories-heading">
      <div className="row">
        <BookOpen size={24} aria-hidden="true" />
        <h2 id="social-stories-heading">Practice a social story</h2>
      </div>
      <ErrorBox message={shelf.error || request.error} />
      {shelf.loading && !shelf.data && <Loading />}
      {!session && shelf.data && (
        <div className="stack">
          {shelf.data.resumable.map((entry) => (
            <button
              className="btn secondary"
              key={entry.id}
              disabled={request.busy}
              onClick={() => resume(entry.id)}
            >
              Continue {entry.title}
            </button>
          ))}
          {shelf.data.items
            .filter(
              (story) =>
                !shelf.data!.resumable.some(
                  (entry) => entry.story_version_id === story.version_id,
                ),
            )
            .map((story) => (
              <button
                className="btn secondary"
                key={story.version_id}
                disabled={request.busy}
                onClick={() => selectStory(story.version_id)}
              >
                {story.title}
                <ChevronRight size={18} aria-hidden="true" />
              </button>
            ))}
          {!shelf.data.items.length && !shelf.data.resumable.length && (
            <p className="muted">
              Your caregiver can add a story to practice together.
            </p>
          )}
        </div>
      )}
      {session && (
        <article className="subtle-card stack">
          <h3>{session.story.title}</h3>
          {session.story.illustration_url && (
            <StoryIllustration
              src={session.story.illustration_url}
              alt={session.story.illustration_alt || ""}
            />
          )}
          <p>{session.story.situation}</p>
          <p>{session.story.example}</p>
          {session.status === "in_progress" && (
            <>
              {session.reflection ? (
                <div className="stack">
                  <h4>Something to think about</h4>
                  <p role="status">{session.reflection}</p>
                </div>
              ) : (
                <fieldset className="stack">
                  <legend>What might you try?</legend>
                  {session.story.choices.map((choice) => (
                    <button
                      className="btn secondary"
                      key={choice.id}
                      disabled={request.busy}
                      onClick={() => act("choose", choice.id)}
                    >
                      {choice.label}
                    </button>
                  ))}
                </fieldset>
              )}
              <div className="row">
                {session.selected_choice_id && (
                  <>
                    <button
                      className="btn"
                      disabled={request.busy}
                      onClick={() => act("finish")}
                    >
                      Finish story
                    </button>
                    <button
                      className="btn secondary"
                      disabled={request.busy}
                      onClick={() => act("restart")}
                    >
                      Try another response
                    </button>
                  </>
                )}
                <button
                  className="btn ghost"
                  disabled={request.busy}
                  onClick={() => act("pause")}
                >
                  Pause story
                </button>
                <button
                  className="btn ghost"
                  disabled={request.busy}
                  onClick={() => act("skip")}
                >
                  Skip story
                </button>
              </div>
            </>
          )}
          {session.status === "paused" && (
            <button
              className="btn secondary"
              disabled={request.busy}
              onClick={() => act("resume")}
            >
              Resume story
            </button>
          )}
          {(session.status === "completed" || session.status === "skipped") && (
            <>
              <Status>
                {session.status === "completed"
                  ? "Story finished."
                  : "Story skipped."}
              </Status>
              <div className="row">
                <button
                  className="btn secondary"
                  disabled={request.busy}
                  onClick={() => act("restart")}
                >
                  Read again
                </button>
                <button
                  className="btn ghost"
                  onClick={() => {
                    setSession(null);
                    shelf.refresh();
                  }}
                >
                  Back to stories
                </button>
              </div>
            </>
          )}
        </article>
      )}
    </section>
  );
}

export default function SocialStoryPlayer() {
  return useFeature("social_practice") ? <StoryPlayer /> : null;
}
