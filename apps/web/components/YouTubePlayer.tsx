"use client";

import { useEffect, useEffectEvent, useRef, useState } from "react";
import { Play } from "lucide-react";
import {
  api,
  ApiError,
  type ApiPath,
  type components,
} from "@curious-relay/api-client";
import { ErrorBox } from "./ui";

export type PlaybackDescriptor = components["schemas"]["PlaybackDescriptor"];

export type YouTubeControls = {
  getCurrentTime: () => number;
  seekTo: (seconds: number, allowSeekAhead: boolean) => void;
  playVideo: () => void;
  pauseVideo: () => void;
  destroy: () => void;
  cueVideoById: (video: {
    videoId: string;
    startSeconds: number;
    endSeconds?: number;
  }) => void;
};

type YouTubeAPI = {
  Player: new (
    element: HTMLIFrameElement,
    options: {
      events: {
        onReady: (event: { target: YouTubeControls }) => void;
        onError: (event: { data: number }) => void;
      };
    },
  ) => YouTubeControls;
};

declare global {
  interface Window {
    YT?: YouTubeAPI;
    onYouTubeIframeAPIReady?: () => void;
  }
}

let youtubeReady: Promise<YouTubeAPI> | null = null;
function loadYouTube(): Promise<YouTubeAPI> {
  if (window.YT?.Player) return Promise.resolve(window.YT);
  if (!youtubeReady) {
    youtubeReady = new Promise((resolve, reject) => {
      const previous = window.onYouTubeIframeAPIReady;
      const script = document.createElement("script");
      script.src = "https://www.youtube.com/iframe_api";
      script.async = true;
      script.referrerPolicy = "strict-origin-when-cross-origin";
      const cleanup = () => {
        window.clearTimeout(timeout);
        window.onYouTubeIframeAPIReady = previous;
        script.remove();
      };
      const fail = () => {
        cleanup();
        youtubeReady = null;
        reject(
          new Error(
            "YouTube could not be reached. You can still use the written instructions.",
          ),
        );
      };
      const timeout = window.setTimeout(fail, 12_000);
      script.onerror = fail;
      window.onYouTubeIframeAPIReady = () => {
        if (!window.YT?.Player) {
          fail();
          return;
        }
        cleanup();
        previous?.();
        resolve(window.YT);
      };
      document.head.append(script);
    });
  }
  return youtubeReady;
}

const providerError = (code: number) => {
  switch (code) {
    case 100:
      return "This video was removed or made private. You can still use the written instructions.";
    case 101:
    case 150:
      return "The creator does not allow embedded playback. You can still use the written instructions.";
    case 153:
      return "YouTube could not identify this site. You can still use the written instructions.";
    default:
      return "The YouTube player could not start. You can still use the written instructions.";
  }
};

type Props = {
  descriptor: PlaybackDescriptor;
  path: ApiPath;
  title: string;
  onReady?: (player: YouTubeControls | null) => void;
  onTimeUpdate?: (ms: number) => void;
  previewRange?: { start: number; end: number };
};

export default function YouTubePlayer(props: Props) {
  const { path, descriptor, previewRange } = props;
  return (
    <Player
      key={`${path}:${descriptor.provider_id}:${previewRange?.start}:${previewRange?.end}`}
      {...props}
    />
  );
}

function Player({
  descriptor,
  path,
  title,
  onReady,
  onTimeUpdate,
  previewRange,
}: Props) {
  const [active, setActive] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [blocked, setBlocked] = useState(descriptor.disabled_reason);
  const [error, setError] = useState<string | null>(null);
  const host = useRef<HTMLDivElement>(null);
  const playerReady = useEffectEvent((player: YouTubeControls | null) =>
    onReady?.(player),
  );
  const timeUpdated = useEffectEvent((ms: number) => onTimeUpdate?.(ms));
  const previewStart = previewRange?.start;
  const previewEnd = previewRange?.end;

  useEffect(() => {
    if (!active) return;
    let live = true;
    let request: AbortController | undefined;
    let player: YouTubeControls | undefined;
    let frame: HTMLIFrameElement | undefined;
    let ready = false;
    let approvedId: string | undefined;
    let timer: number | undefined;
    let readyTimeout: number | undefined;
    let stoppedAtEnd = false;

    const dispose = () => {
      if (!live) return;
      live = false;
      request?.abort();
      window.clearInterval(timer);
      window.clearTimeout(readyTimeout);
      player?.destroy();
      frame?.remove();
      playerReady(null);
    };
    const stop = (
      message?: string,
      reason?: PlaybackDescriptor["disabled_reason"],
    ) => {
      if (!live) return;
      dispose();
      setLoaded(false);
      setActive(false);
      setBlocked(reason ?? null);
      if (message) setError(message);
    };
    const mount = async (verified: PlaybackDescriptor) => {
      const videoId = verified.provider_id;
      if (!videoId || !host.current) return;
      const start = (previewStart ?? verified.start_ms ?? 0) / 1000;
      const endMs = previewEnd ?? verified.end_ms;
      const end = endMs == null ? undefined : endMs / 1000;
      const embed = new URL(
        `https://www.youtube-nocookie.com/embed/${videoId}`,
      );
      embed.searchParams.set("enablejsapi", "1");
      embed.searchParams.set("origin", window.location.origin);
      embed.searchParams.set("playsinline", "1");
      embed.searchParams.set("autoplay", "0");
      embed.searchParams.set("rel", "0");
      if (start) embed.searchParams.set("start", String(Math.floor(start)));
      if (end !== undefined)
        embed.searchParams.set("end", String(Math.ceil(end)));

      frame = document.createElement("iframe");
      frame.title = title;
      frame.referrerPolicy = "strict-origin-when-cross-origin";
      frame.allow = "encrypted-media; fullscreen; picture-in-picture";
      frame.allowFullscreen = true;
      frame.style.border = "0";
      frame.src = embed.href;
      host.current.append(frame);
      setLoaded(true);

      try {
        const yt = await loadYouTube();
        if (!live || !frame) return;
        readyTimeout = window.setTimeout(
          () =>
            stop(
              "The video player did not respond. You can still use the written instructions.",
            ),
          12_000,
        );
        player = new yt.Player(frame, {
          events: {
            onReady: ({ target }) => {
              if (!live) return;
              window.clearTimeout(readyTimeout);
              if (start || end !== undefined) {
                target.cueVideoById({
                  videoId,
                  startSeconds: start,
                  endSeconds: end,
                });
              }
              ready = true;
              playerReady(target);
            },
            onError: ({ data }) => stop(providerError(data)),
          },
        });
        if (!live) {
          player.destroy();
          return;
        }
        timer = window.setInterval(() => {
          if (!live || !ready || !player) return;
          const ms = player.getCurrentTime() * 1000;
          timeUpdated(ms);
          if (endMs != null && ms >= endMs) {
            if (!stoppedAtEnd) player.pauseVideo();
            stoppedAtEnd = true;
          } else {
            stoppedAtEnd = false;
          }
        }, 200);
      } catch (failure) {
        stop(failure instanceof Error ? failure.message : providerError(0));
      }
    };
    const authorize = async () => {
      if (!live || request) return;
      const controller = new AbortController();
      request = controller;
      const deadline = window.setTimeout(() => controller.abort(), 4_000);
      try {
        const verified = await api<PlaybackDescriptor>(path, {
          signal: controller.signal,
        });
        if (!live) return;
        if (!verified.playback_allowed) {
          stop(undefined, verified.disabled_reason ?? "video_unavailable");
          return;
        }
        if (
          verified.provider !== "youtube" ||
          verified.resource_id !== descriptor.resource_id ||
          verified.version_id !== descriptor.version_id ||
          !verified.provider_id ||
          !/^[A-Za-z0-9_-]{11}$/.test(verified.provider_id) ||
          (approvedId && verified.provider_id !== approvedId)
        ) {
          stop(
            "This video version is no longer available. You can still use the written instructions.",
          );
          return;
        }
        if (!approvedId) {
          approvedId = verified.provider_id;
          void mount(verified);
        }
      } catch (failure) {
        stop(
          failure instanceof ApiError &&
            [403, 404, 409].includes(failure.status)
            ? "This video version is no longer available. You can still use the written instructions."
            : "Video access could not be confirmed. You can still use the written instructions.",
        );
      } finally {
        window.clearTimeout(deadline);
        request = undefined;
      }
    };
    const resume = () => {
      if (!document.hidden) void authorize();
      else if (ready) player?.pauseVideo();
    };
    const deactivate = () => stop();
    // A check starts every 25 seconds and fails closed after four seconds.
    const interval = window.setInterval(authorize, 25_000);
    void authorize();
    document.addEventListener("visibilitychange", resume);
    window.addEventListener("focus", resume);
    window.addEventListener("pageshow", resume);
    window.addEventListener("pagehide", deactivate);
    window.addEventListener("relay-auth-expired", deactivate);
    return () => {
      dispose();
      window.clearInterval(interval);
      document.removeEventListener("visibilitychange", resume);
      window.removeEventListener("focus", resume);
      window.removeEventListener("pageshow", resume);
      window.removeEventListener("pagehide", deactivate);
      window.removeEventListener("relay-auth-expired", deactivate);
    };
  }, [
    active,
    descriptor.resource_id,
    descriptor.version_id,
    path,
    previewStart,
    previewEnd,
    title,
  ]);

  return (
    <div className="stack">
      <ErrorBox message={error} />
      {blocked === "external_video_disabled" && (
        <p role="status">Your caregiver controls access to YouTube videos.</p>
      )}
      {blocked === "video_unavailable" && (
        <p>Playback is unavailable for this video.</p>
      )}
      <div
        className={active ? "video-stage" : undefined}
        style={active ? { minHeight: 200 } : undefined}
      >
        <div ref={host} />
      </div>
      {active ? (
        <button
          type="button"
          className="btn ghost"
          onClick={() => {
            setActive(false);
            setLoaded(false);
          }}
        >
          {loaded ? "Close YouTube player" : "Cancel loading"}
        </button>
      ) : (
        blocked !== "video_unavailable" && (
          <div className="stack">
            <button
              type="button"
              className="btn secondary"
              onClick={() => {
                setError(null);
                setActive(true);
              }}
            >
              <Play size={18} />
              {blocked === "external_video_disabled"
                ? "Check video access"
                : "Load YouTube player"}
            </button>
            {!blocked && (
              <small>
                Loading connects to YouTube. Press play when you’re ready.
              </small>
            )}
          </div>
        )
      )}
    </div>
  );
}
