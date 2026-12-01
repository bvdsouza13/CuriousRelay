"use client";
import { useState } from "react";
import { api } from "@curious-relay/api-client";
import { Destinations } from "./CatalogStudio";
import { ErrorBox, Status, useAction, useResource } from "./ui";

export default function DeveloperTools() {
  const status = useResource<{ configured: boolean }>("/integrations/status");
  const [acknowledged, setAcknowledged] = useState(false);
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const action = useAction();
  const run = async (mode: "local_fixture" | "live") => {
    setResult(null);
    const response = await action.run(() =>
      api<Record<string, unknown>>("/caregiver/evaluation/run", {
        method: "POST",
        body: JSON.stringify({
          mode,
          acknowledge_external_calls: mode === "live" && acknowledged,
          request_key: crypto.randomUUID(),
        }),
      }),
    );
    if (response) setResult(response);
  };
  return (
    <div className="stack">
      <section className="panel stack">
        <h2>Developer evaluation</h2>
        <p>
          Compare vector retrieval, graph-filtered retrieval, and graph-guided
          retrieval using the same fixed cases. Local fixtures exercise logic;
          live runs measure configured providers and retain failures.
        </p>
        <button
          className="btn secondary"
          disabled={action.busy}
          onClick={() => run("local_fixture")}
        >
          Run local evaluation fixtures
        </button>
        <label className="choice">
          <input
            type="checkbox"
            checked={acknowledged}
            onChange={(e) => setAcknowledged(e.target.checked)}
          />
          I authorize external calls for the synthetic evaluation corpus and
          have reviewed the household usage limits.
        </label>
        <button
          className="btn secondary"
          disabled={!status.data?.configured || !acknowledged || action.busy}
          onClick={() => run("live")}
        >
          Queue live provider evaluation
        </button>
        {!status.data?.configured && (
          <small>
            Live providers are not configured. No external evaluation is
            available.
          </small>
        )}
        <ErrorBox message={action.error || status.error} />
        {result && (
          <>
            <Status>
              {result.job_id
                ? "Evaluation queued. Follow its progress in catalog operations."
                : "Local fixture evaluation completed."}
            </Status>
            <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
              {JSON.stringify(result, null, 2)}
            </pre>
          </>
        )}
      </section>
      <Destinations />
    </div>
  );
}
