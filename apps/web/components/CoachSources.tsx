"use client";
import { useState } from "react";
import { api, type components } from "@curious-relay/api-client";
import { ReviewedVideoCard } from "./VideoLibrary";
import { ErrorBox, Status, useAction, useResource } from "./ui";

type Evidence = {
  mode: string;
  status: string;
  statements: { quote: string; chunk_id: string }[];
  sources: {
    title: string;
    url: string;
    excerpt: string;
    source_id: string;
    chunk_id: string;
    version_id: string;
  }[];
};
export default function CoachSources({
  domain,
  request,
  activityVersion,
}: {
  domain: "reading" | "soccer";
  request: Record<string, unknown>;
  activityVersion?: string;
}) {
  const provider = useResource<{
    configured: boolean;
    explicit_demo_available: boolean;
  }>("/integrations/status");
  const action = useAction();
  const [result, setResult] = useState<Evidence | null>(null);
  return (
    <details className="panel stack">
      <summary>Where the coaching ideas come from</summary>
      <p>Explore source passages that support this activity.</p>
      {activityVersion &&
        Array.isArray(request.activity_ids) &&
        request.activity_ids[0] && (
          <ReviewedMedia
            domain={domain}
            activityId={String(request.activity_ids[0])}
            version={activityVersion}
          />
        )}
      <div className="row">
        <button
          className="btn secondary"
          disabled={action.busy || !provider.data?.configured}
          onClick={async () => {
            setResult(null);
            const value = await action.run(() =>
              api<Evidence>(`/coaches/${domain}/evidence`, {
                method: "POST",
                body: JSON.stringify({ ...request, mode: "live" }),
              }),
            );
            if (value) setResult(value);
          }}
        >
          Find approved evidence
        </button>
        {provider.data?.explicit_demo_available && (
          <button
            className="btn ghost"
            disabled={action.busy}
            onClick={async () => {
              setResult(null);
              const value = await action.run(() =>
                api<Evidence>(`/coaches/${domain}/evidence`, {
                  method: "POST",
                  body: JSON.stringify({ ...request, mode: "demo" }),
                }),
              );
              if (value) setResult(value);
            }}
          >
            Explore demonstration sources
          </button>
        )}
      </div>
      {!provider.data?.configured && (
        <small>Live source retrieval has not been configured.</small>
      )}
      <ErrorBox message={action.error || provider.error} />
      {result && (
        <div className="stack">
          <Status>
            {result.mode === "demo"
              ? "Demonstration sources"
              : "Approved source evidence"}
          </Status>
          {!result.sources.length && (
            <p>No matching source evidence is available for these choices.</p>
          )}
          {result.statements.map((s, i) => (
            <p key={i}>{s.quote}</p>
          ))}
          {result.sources.map((s, i) => (
            <article className="subtle-card stack" key={`${s.chunk_id}-${i}`}>
              <h3>{s.title}</h3>
              <p>{s.excerpt}</p>
              <a href={s.url} target="_blank" rel="noreferrer">
                Open source
              </a>
              <small>Source version: {s.version_id}</small>
            </article>
          ))}
        </div>
      )}
    </details>
  );
}

function ReviewedMedia({
  domain,
  activityId,
  version,
}: {
  domain: "reading" | "soccer";
  activityId: string;
  version: string;
}) {
  const media = useResource<components["schemas"]["VideoShelf"]>(
    `/coaches/${domain}/media?activity_id=${encodeURIComponent(activityId)}&activity_version_id=${encodeURIComponent(version)}`,
  );
  return (
    <>
      <ErrorBox message={media.error} />
      {media.data?.videos.map((video) => (
        <ReviewedVideoCard
          key={video.playback.version_id}
          video={video}
          domain={domain}
        />
      ))}
    </>
  );
}

export function NextActivities({
  domain,
  onChoose,
}: {
  domain: "reading" | "soccer";
  onChoose?: (id: string) => void;
}) {
  const next = useResource<{
    items: { id: string; title: string; reason: string }[];
  }>(`/coaches/${domain}/next`);
  if (!next.data?.items.length) return null;
  return (
    <section className="panel stack">
      <h2>A few ideas for next time</h2>
      {next.data.items.map((item) => (
        <div className="subtle-card stack" key={item.id}>
          <h3>{item.title}</h3>
          <p>{item.reason}</p>
          {onChoose && (
            <button className="btn secondary" onClick={() => onChoose(item.id)}>
              Try this suggestion
            </button>
          )}
        </div>
      ))}
    </section>
  );
}
