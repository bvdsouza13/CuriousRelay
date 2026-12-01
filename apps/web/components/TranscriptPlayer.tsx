"use client";
import { useEffect, useRef, useState } from "react";
import { Captions } from "lucide-react";
import type { Cue, Lesson } from "@/lib/types";
import { ErrorBox, humanize } from "./ui";

import YouTubePlayer, { type YouTubeControls } from "./YouTubePlayer";

const stamp = (ms: number) =>
  `${Math.floor(ms / 60000)}:${String(Math.floor(ms / 1000) % 60).padStart(2, "0")}`;
export default function TranscriptPlayer({ lesson }: { lesson: Lesson }) {
  return (
    <Player
      key={`${lesson.id}:${lesson.playback.version_id}:${lesson.media_url}:${lesson.provider_id}`}
      lesson={lesson}
    />
  );
}
function Player({ lesson }: { lesson: Lesson }) {
  const video = useRef<HTMLVideoElement>(null);
  const youtube = useRef<YouTubeControls | null>(null);
  const transcript = useRef<HTMLDivElement>(null);
  const replayEnd = useRef<number | null>(null);
  const [time, setTime] = useState(0);
  const [ready, setReady] = useState(false);
  const [autoScroll, setAutoScroll] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const current = lesson.cues.find(
    (cue) => time >= cue.start_ms && time < cue.end_ms,
  )?.id;
  useEffect(() => {
    if (!autoScroll || !current || !transcript.current) return;
    const node = transcript.current.querySelector<HTMLElement>(
      `[data-cue-id="${CSS.escape(current)}"]`,
    );
    if (node) {
      const container = transcript.current;
      container.scrollTo({
        top: Math.max(
          0,
          node.getBoundingClientRect().top -
            container.getBoundingClientRect().top +
            container.scrollTop -
            24,
        ),
        behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches
          ? "instant"
          : "smooth",
      });
    }
  }, [current, autoScroll]);
  const seek = (cue: Cue, replay: boolean) => {
    if (!ready) return;
    replayEnd.current = replay ? cue.end_ms : null;
    setTime(cue.start_ms);
    if (video.current) {
      video.current.currentTime = cue.start_ms / 1000;
      if (replay)
        video.current
          .play()
          .catch(() => setError("Tap play in the video controls to begin."));
    } else if (youtube.current) {
      youtube.current.seekTo(cue.start_ms / 1000, true);
      if (replay) youtube.current.playVideo();
    }
  };
  return (
    <section className="panel stack">
      <div className="row spread">
        <h2>{lesson.title}</h2>
        <span className="pill">
          <Captions size={15} />
          {humanize(lesson.transcript_status)}
        </span>
      </div>
      <ErrorBox message={error} />
      <div className="lesson-layout">
        <div className="stack">
          {lesson.provider === "local" && lesson.media_url ? (
            <div className="video-stage">
              <video
                ref={video}
                controls
                playsInline
                preload="metadata"
                src={lesson.media_url}
                aria-label={lesson.title}
                onLoadedMetadata={() => setReady(true)}
                onTimeUpdate={(event) => {
                  const ms = event.currentTarget.currentTime * 1000;
                  setTime(ms);
                  if (replayEnd.current !== null && ms >= replayEnd.current) {
                    event.currentTarget.pause();
                    replayEnd.current = null;
                  }
                }}
                onSeeking={() => {
                  if (video.current) setTime(video.current.currentTime * 1000);
                }}
                onError={() => {
                  setReady(false);
                  setError(
                    "The lesson video could not be loaded. The written instructions are still here.",
                  );
                }}
              />
            </div>
          ) : lesson.provider === "youtube" ? (
            <YouTubePlayer
              descriptor={lesson.playback}
              path={`/lessons/${encodeURIComponent(lesson.id)}/playback?version_id=${encodeURIComponent(lesson.playback.version_id)}`}
              title={lesson.title}
              onReady={(player) => {
                youtube.current = player;
                setReady(Boolean(player));
                if (!player) replayEnd.current = null;
              }}
              onTimeUpdate={(ms) => {
                setTime(ms);
                if (replayEnd.current !== null && ms >= replayEnd.current) {
                  youtube.current?.pauseVideo();
                  replayEnd.current = null;
                }
              }}
            />
          ) : (
            <p className="muted">
              Video unavailable. The written lesson is below.
            </p>
          )}
          <h3>Written instructions</h3>
          {lesson.instructions.length ? (
            <ol className="drill-steps">
              {lesson.instructions.map((text, i) => (
                <li key={i}>{text}</li>
              ))}
            </ol>
          ) : (
            <p className="muted">
              Written instructions have not been added to this lesson.
            </p>
          )}
        </div>
        <div className="stack">
          <div className="row spread">
            <h3>Lesson transcript</h3>
            <label className="checkbox">
              <input
                type="checkbox"
                checked={autoScroll}
                onChange={(e) => setAutoScroll(e.target.checked)}
              />
              Follow along
            </label>
          </div>
          {!ready && lesson.cues.length > 0 && (
            <p className="muted">
              Text-only view. Load the matching video to synchronize
              instructions.
            </p>
          )}
          {lesson.cues.length ? (
            <div
              ref={transcript}
              className="transcript-list"
              tabIndex={0}
              aria-label="Timestamped lesson transcript"
              style={{ position: "relative" }}
            >
              {lesson.cues.map((cue) => (
                <div
                  key={cue.id}
                  data-cue-id={cue.id}
                  className={`transcript-cue ${current === cue.id ? "active" : ""}`}
                  aria-current={current === cue.id ? "true" : undefined}
                >
                  <span className="cue-time">
                    {stamp(cue.start_ms)}–{stamp(cue.end_ms)}
                  </span>
                  <p>{cue.text}</p>
                  <div className="cue-actions">
                    <button disabled={!ready} onClick={() => seek(cue, false)}>
                      Jump to this instruction
                    </button>
                    <button disabled={!ready} onClick={() => seek(cue, true)}>
                      Replay this part
                    </button>
                  </div>
                </div>
              ))}
            </div>
          ) : lesson.text ? (
            <>
              <div className="notice info">
                This transcript has no timestamps and cannot be synchronized.
              </div>
              <p style={{ whiteSpace: "pre-wrap" }}>{lesson.text}</p>
            </>
          ) : (
            <div className="empty">
              <h3>Transcript unavailable</h3>
              <p>
                Use the written instructions or the player’s captions when
                available.
              </p>
            </div>
          )}
          <small>
            Transcript text records what was said. It does not establish what
            was visually demonstrated.
          </small>
        </div>
      </div>
    </section>
  );
}
