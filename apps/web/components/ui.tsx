"use client";
import { submittedDraft } from "@/lib/draft-navigation";
import { areaTheme } from "@/lib/design-tokens";
import { useCallback, useEffect, useState } from "react";
import { api, errorMessage, type ApiPath } from "@curious-relay/api-client";
import {
  AlertCircle,
  ArrowRight,
  BookOpen,
  Compass,
  Flag,
  Home,
  Leaf,
  MessageCircle,
  ShieldCheck,
  Sparkles,
  Target,
  Trophy,
  UserRound,
  Volleyball,
} from "lucide-react";
export const icons = {
  today: Home,
  coaches: Target,
  explore: Compass,
  space: UserRound,
  goals: Flag,
  reading: BookOpen,
  soccer: Volleyball,
  help: MessageCircle,
  caregiver: ShieldCheck,
};
export function ErrorBox({ message }: { message: string | null }) {
  return message ? (
    <div className="notice error" role="alert">
      <AlertCircle size={20} />
      <span>{message}</span>
    </div>
  ) : null;
}
export function Status({ children }: { children: React.ReactNode }) {
  return (
    <div className="notice success" role="status">
      {children}
    </div>
  );
}
export function Empty({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div className="empty">
      <Leaf size={28} />
      <h3>{title}</h3>
      <p>{children}</p>
    </div>
  );
}
export function Loading() {
  return (
    <div className="loading" role="status">
      <span className="loading-dot" />
      Opening your space…
    </div>
  );
}
export function PageHeading({
  eyebrow,
  title,
  children,
  action,
}: {
  eyebrow: string;
  title: string;
  children?: React.ReactNode;
  action?: React.ReactNode;
}) {
  return (
    <div className="page-heading">
      <div>
        <p className="eyebrow">{eyebrow}</p>
        <h1>{title}</h1>
        {children && <p className="lede">{children}</p>}
      </div>
      {action}
    </div>
  );
}
export function DemoNotice() {
  return (
    <div className="demo-note">
      <Sparkles size={16} />
      <span>
        Synthetic demonstration · sample content awaits caregiver review for
        real use
      </span>
    </div>
  );
}
export function CoachCard({
  kind,
  onClick,
  progressText,
  title,
  order,
}: {
  kind: "reading" | "soccer";
  onClick: () => void;
  progressText?: string;
  title?: string;
  order?: number;
}) {
  const reading = kind === "reading";
  const { icon: Icon } = areaTheme(kind);
  return (
    <button
      className={`coach-card ${kind}`}
      style={{ order }}
      onClick={onClick}
    >
      <div className="coach-art" aria-hidden="true">
        <Icon size={64} strokeWidth={1.3} />
        <span className="art-dot one" />
        <span className="art-dot two" />
        <span className="art-line" />
      </div>
      <div className="coach-copy">
        <span className="pill">
          {reading
            ? "A little reading. New ideas."
            : "Your space. Your practice."}
        </span>
        <h2>{title || (reading ? "Reading Coach" : "Soccer Coach")}</h2>
        <p>
          {reading
            ? "Find a story. Think it through. Go at your own pace."
            : "Choose a skill and find a practice that fits today."}
        </p>
        <span className="card-link">
          {reading ? "Let’s read" : "Let’s practice"}
          <ArrowRight size={20} />
        </span>
        {progressText && (
          <small className="coach-progress">{progressText}</small>
        )}
      </div>
    </button>
  );
}
export function PointsPill({ value }: { value: number }) {
  return (
    <span className="points-pill">
      <Trophy size={16} />
      {value} points
    </span>
  );
}
export function useResource<T>(path: ApiPath | null) {
  const [resource, setResource] = useState<{ path: ApiPath; data: T } | null>(
    null,
  );
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [version, setVersion] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    let live = true;
    if (!path) return () => controller.abort();
    Promise.resolve().then(() => {
      if (live) {
        setLoading(true);
        setError(null);
      }
    });
    api<T>(path, { signal: controller.signal })
      .then((value) => {
        if (live) setResource({ path, data: value });
      })
      .catch((err) => {
        if (live && err.name !== "AbortError") setError(errorMessage(err));
      })
      .finally(() => {
        if (live) setLoading(false);
      });
    return () => {
      live = false;
      controller.abort();
    };
  }, [path, version]);
  const refresh = useCallback(() => setVersion((v) => v + 1), []);
  return {
    data: resource?.path === path ? resource.data : null,
    error,
    loading,
    refresh,
  };
}
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const run = async <T,>(fn: () => Promise<T>): Promise<T | undefined> => {
    const saved = submittedDraft();
    setBusy(true);
    setError(null);
    try {
      const result = await fn();
      saved?.();
      return result;
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  return { busy, error, run, setError };
}
export function humanize(value: string) {
  return value.replaceAll("_", " ").replace(/^./, (char) => char.toUpperCase());
}
export function formatDate(value: string) {
  return new Date(value).toLocaleDateString("en", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}
