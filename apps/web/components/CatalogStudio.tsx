"use client";
import { useState } from "react";
import { api, type Session } from "@curious-relay/api-client";
import { ErrorBox, Status, humanize, useAction, useResource } from "./ui";
import ReadingLibraryEditor from "./ReadingLibraryEditor";
import VideoLibrary from "./VideoLibrary";
import SocialStoryEditor from "./SocialStoryEditor";
import SupportCardEditor from "./SupportCardEditor";
import { useFeature } from "@/lib/features";

type Version = {
  id: string;
  canonical_id: string;
  version: string;
  kind: string;
  title: string;
  payload: Record<string, unknown>;
  payload_hash: string;
  status: string;
  indexing_status: string;
};
const sourceTemplate = {
  domain: "reading",
  text: "",
  publisher: "",
  usage_status: "owned",
  visibility: "household",
  contains_child_data: false,
  skills: ["recall"],
  activity_ids: [],
};
export default function CatalogStudio({ session }: { session: Session }) {
  const socialPractice = useFeature("social_practice");
  const videoLibrary = useFeature("video_library");
  const catalog = useResource<{ versions: Version[] }>("/caregiver/catalog");
  const action = useAction();
  const [selected, setSelected] = useState<Version | null>(null);
  const [kind, setKind] = useState("source");
  const [title, setTitle] = useState("");
  const [payload, setPayload] = useState(
    JSON.stringify(sourceTemplate, null, 2),
  );
  const [reason, setReason] = useState("");
  const [message, setMessage] = useState("");
  const [tab, setTab] = useState("versions");
  const inspect = (row: Version) => {
    setSelected(row);
    setKind(row.kind);
    setTitle(row.title);
    setPayload(JSON.stringify(row.payload, null, 2));
    setReason("");
    setMessage("");
  };
  return (
    <div className="stack">
      <h2>Instructional content studio</h2>
      <p>
        Create a draft, review its exact contents, and publish it to your
        family’s shelf.
      </p>
      <div className="row">
        {[
          "reading_library",
          ...(videoLibrary ? ["videos"] : []),
          ...(socialPractice ? ["social_stories", "help_cards"] : []),
          "versions",
          "import",
          "operations",
        ].map((t) => (
          <button
            key={t}
            className={`btn ${tab === t ? "" : "secondary"}`}
            onClick={() => setTab(t)}
          >
            {humanize(t)}
          </button>
        ))}
      </div>
      <ErrorBox message={action.error || catalog.error} />
      {message && <Status>{message}</Status>}
      {tab === "reading_library" && <ReadingLibraryEditor session={session} />}
      {tab === "videos" && <VideoLibrary />}
      {tab === "social_stories" && <SocialStoryEditor />}
      {tab === "help_cards" && <SupportCardEditor session={session} />}
      {tab === "versions" && (
        <>
          <div className="grid-two">
            <section className="panel stack">
              <h3>Content versions</h3>
              <button
                className="btn secondary"
                onClick={() => {
                  setSelected(null);
                  setKind("source");
                  setTitle("");
                  setPayload(JSON.stringify(sourceTemplate, null, 2));
                }}
              >
                New source
              </button>
              <label className="field">
                Choose a version
                <select
                  aria-label="Catalog version"
                  value={selected?.id || ""}
                  onChange={(e) => {
                    const row = catalog.data?.versions.find(
                      (r) => r.id === e.target.value,
                    );
                    if (row) inspect(row);
                  }}
                >
                  <option value="">New content draft</option>
                  {catalog.data?.versions.map((row) => (
                    <option key={row.id} value={row.id}>
                      {row.title} · {humanize(row.kind)} ·{" "}
                      {humanize(row.status)} · {row.version.slice(0, 8)}
                    </option>
                  ))}
                </select>
              </label>
              {selected && (
                <>
                  <Status>
                    {humanize(selected.status)} ·{" "}
                    {humanize(selected.indexing_status)}
                  </Status>
                  <small>
                    Each saved revision preserves the previous version.
                  </small>
                  <details>
                    <summary>Version contents</summary>
                    <pre
                      style={{
                        whiteSpace: "pre-wrap",
                        overflowWrap: "anywhere",
                      }}
                    >
                      {JSON.stringify(selected.payload, null, 2)}
                    </pre>
                  </details>
                </>
              )}
            </section>
            <form
              className="panel stack"
              onSubmit={async (e) => {
                e.preventDefault();
                setMessage("");
                const result = await action.run(async () =>
                  api<Version>("/caregiver/catalog", {
                    method: "POST",
                    body: JSON.stringify({
                      kind,
                      title,
                      payload: JSON.parse(payload),
                      ...(selected
                        ? {
                            canonical_id: selected.canonical_id,
                            base_version_id: selected.id,
                          }
                        : {}),
                    }),
                  }),
                );
                if (result) {
                  inspect(result);
                  catalog.refresh();
                  setMessage("Draft version saved for review.");
                }
              }}
            >
              <h3>
                {selected
                  ? "Revise this content"
                  : "Create instructional source"}
              </h3>
              <label className="field">
                Title
                <input
                  value={title}
                  maxLength={200}
                  required
                  onChange={(e) => setTitle(e.target.value)}
                />
              </label>
              <label className="field">
                Content kind
                <select
                  value={kind}
                  disabled={!!selected}
                  onChange={(e) => setKind(e.target.value)}
                >
                  {[
                    "source",
                    "discovery",
                    "drill",
                    "passage",
                    "visual",
                    "video",
                  ].map((k) => (
                    <option key={k} value={k}>
                      {humanize(k)}
                    </option>
                  ))}
                </select>
              </label>
              <p className="muted">
                For a drill, passage, or diagram, select an existing example and
                revise its structured fields. Sources include ownership, coach,
                skills, and activity links.
              </p>
              <label className="field">
                Structured content
                <textarea
                  aria-label="Structured content"
                  rows={14}
                  value={payload}
                  onChange={(e) => setPayload(e.target.value)}
                  spellCheck={false}
                  required
                />
              </label>
              <button className="btn" disabled={action.busy}>
                Save draft version
              </button>
            </form>
          </div>
          {selected && (
            <section className="panel stack">
              <h3>Review {selected.title}</h3>
              <label className="field">
                Review note
                <input
                  value={reason}
                  minLength={1}
                  maxLength={1000}
                  onChange={(e) => setReason(e.target.value)}
                  placeholder="Accuracy, suitability, rights and source checks"
                />
              </label>
              <div className="row">
                {(["approved", "rejected"] as const).map((decision) => (
                  <button
                    key={decision}
                    className="btn secondary"
                    disabled={
                      action.busy ||
                      !reason.trim() ||
                      selected.status !== "pending_review"
                    }
                    onClick={async () => {
                      const result = await action.run(() =>
                        api(`/caregiver/catalog/${selected.id}/publish`, {
                          method: "POST",
                          body: JSON.stringify({
                            payload_hash: selected.payload_hash,
                            decision,
                            reason,
                          }),
                        }),
                      );
                      if (result) {
                        setSelected({ ...selected, status: decision });
                        catalog.refresh();
                        setMessage(`Content ${decision}.`);
                      }
                    }}
                  >
                    {decision === "approved"
                      ? "Approve exact version"
                      : "Reject exact version"}
                  </button>
                ))}
              </div>
              <IndexGrant row={selected} refresh={catalog.refresh} />
              <Provenance
                row={selected}
                versions={catalog.data?.versions || []}
              />
              <TranscriptSource
                row={selected}
                versions={catalog.data?.versions || []}
                refresh={catalog.refresh}
              />
            </section>
          )}
        </>
      )}
      {tab === "import" && <ImportForm refresh={catalog.refresh} />}
      {tab === "operations" && (
        <>
          <Operations
            administrator={
              session.principal.permissions.includes("*") ||
              session.principal.permissions.includes("settings:manage")
            }
          />
          <Generation versions={catalog.data?.versions || []} />
        </>
      )}
    </div>
  );
}
function IndexGrant({ row, refresh }: { row: Version; refresh: () => void }) {
  const action = useAction();
  const [checked, setChecked] = useState(false);
  const [done, setDone] = useState("");
  if (
    row.status !== "approved" ||
    !["drill", "passage", "source", "discovery", "video"].includes(row.kind)
  )
    return null;
  return (
    <details className="stack">
      <summary>Source retrieval permission</summary>
      <p>
        External retrieval processes only this approved instructional content.
        Personal child information is never eligible.
      </p>
      <label className="choice">
        <input
          type="checkbox"
          checked={checked}
          onChange={(e) => setChecked(e.target.checked)}
        />
        I reviewed this version, its rights, and confirm it contains only
        nonpersonal instructional content.
      </label>
      <div className="row">
        <button
          className="btn secondary"
          disabled={!checked || action.busy}
          onClick={async () => {
            const r = await action.run(() =>
              api(`/caregiver/integrations/catalog/${row.id}/enable`, {
                method: "POST",
                body: JSON.stringify({
                  payload_hash: row.payload_hash,
                  visibility: row.payload.visibility || "shared",
                  acknowledge_instructional_only: true,
                  purpose: "instructional_retrieval",
                }),
              }),
            );
            if (r) {
              setDone(
                "Retrieval permission saved; indexing still requires configured services.",
              );
              refresh();
            }
          }}
        >
          Enable this source
        </button>
        <button
          className="btn ghost"
          disabled={action.busy}
          onClick={async () => {
            const r = await action.run(() =>
              api(`/caregiver/integrations/catalog/${row.id}/disable`, {
                method: "POST",
                body: JSON.stringify({ payload_hash: row.payload_hash }),
              }),
            );
            if (r) {
              setDone("Retrieval permission revoked; cleanup queued.");
              refresh();
            }
          }}
        >
          Revoke retrieval permission
        </button>
      </div>
      <ErrorBox message={action.error} />
      {done && <Status>{done}</Status>}
    </details>
  );
}
function TranscriptSource({
  row,
  versions,
  refresh,
}: {
  row: Version;
  versions: Version[];
  refresh: () => void;
}) {
  const [activities, setActivities] = useState<string[]>([]);
  const [skill, setSkill] = useState("close_control");
  const [uncertain, setUncertain] = useState<string[]>([]);
  const [done, setDone] = useState(false);
  const action = useAction();
  if (row.kind !== "transcript" || row.status !== "approved") return null;
  const cues = (row.payload.cues || []) as {
    id: string;
    text: string;
    start_ms: number;
    end_ms: number;
  }[];
  return (
    <details className="stack">
      <summary>Review transcript as an instructional source</summary>
      <label className="field">
        Soccer skill
        <input value={skill} onChange={(e) => setSkill(e.target.value)} />
      </label>
      <label className="field">
        Practices supported by this transcript
        <select
          multiple
          value={activities}
          onChange={(e) =>
            setActivities(
              Array.from(e.target.selectedOptions).map((o) => o.value),
            )
          }
        >
          {versions
            .filter((v) => v.kind === "drill" && v.status === "approved")
            .map((v) => (
              <option key={v.id} value={v.canonical_id}>
                {v.title}
              </option>
            ))}
        </select>
      </label>
      <p>Mark any uncertain cues for exclusion from retrieval.</p>
      {cues.map((c) => (
        <label className="choice" key={c.id}>
          <input
            type="checkbox"
            checked={uncertain.includes(c.id)}
            onChange={(e) =>
              setUncertain(
                e.target.checked
                  ? [...uncertain, c.id]
                  : uncertain.filter((x) => x !== c.id),
              )
            }
          />
          {Math.round(c.start_ms / 1000)}–{Math.round(c.end_ms / 1000)}s:{" "}
          {c.text}
        </label>
      ))}
      <button
        className="btn secondary"
        disabled={action.busy || !activities.length}
        onClick={async () => {
          const r = await action.run(() =>
            api(`/caregiver/catalog/transcripts/${row.id}/source`, {
              method: "POST",
              body: JSON.stringify({
                domain: "soccer",
                payload_hash: row.payload_hash,
                skills: [skill],
                activity_ids: activities,
                contains_child_data: false,
                uncertain_cue_ids: uncertain,
                acknowledge_instructional_only: true,
              }),
            }),
          );
          if (r) {
            setDone(true);
            refresh();
          }
        }}
      >
        Confirm instructional content and create source draft
      </button>
      <ErrorBox message={action.error} />
      {done && <Status>Source draft created for exact-version review.</Status>}
    </details>
  );
}
function ImportForm({ refresh }: { refresh: () => void }) {
  const action = useAction();
  const [file, setFile] = useState<File | null>(null);
  const [manifest, setManifest] = useState(
    JSON.stringify(
      { title: "New instructional source", ...sourceTemplate },
      null,
      2,
    ),
  );
  const [message, setMessage] = useState("");
  return (
    <form
      className="panel stack"
      onSubmit={async (e) => {
        e.preventDefault();
        if (!file) return;
        const body = new FormData();
        body.set("file", file);
        body.set("manifest", manifest);
        body.set("request_key", crypto.randomUUID());
        const result = await action.run(() =>
          api<{ job_id: string }>("/caregiver/catalog/import", {
            method: "POST",
            body,
          }),
        );
        if (result) {
          setMessage(
            "Import queued. Refresh Operations to follow progress, then review the extracted draft.",
          );
          refresh();
        }
      }}
    >
      <h3>Import an instructional source</h3>
      <p>
        Text, Markdown, text PDFs, and JSON manifests are extracted locally.
        Each import becomes a draft for caregiver review.
      </p>
      <label className="field">
        Source file
        <input
          type="file"
          accept=".txt,.md,.pdf,.json"
          required
          onChange={(e) => setFile(e.target.files?.[0] || null)}
        />
      </label>
      <label className="field">
        Source details
        <textarea
          rows={12}
          value={manifest}
          onChange={(e) => setManifest(e.target.value)}
          spellCheck={false}
        />
      </label>
      <button className="btn" disabled={action.busy}>
        Import source
      </button>
      <ErrorBox message={action.error} />
      {message && <Status>{message}</Status>}
    </form>
  );
}
function Operations({ administrator }: { administrator: boolean }) {
  const work = useResource<{
    operations: {
      id: string;
      kind: string;
      status: string;
      attempts: number;
      error: string | null;
      result: unknown;
    }[];
  }>("/caregiver/integrations/operations");
  const action = useAction();
  return (
    <div className="stack">
      <button className="btn secondary" onClick={work.refresh}>
        Refresh operations
      </button>
      <ErrorBox message={work.error || action.error} />
      {work.data?.operations.map((op) => (
        <article className="panel stack" key={op.id}>
          <h3>{humanize(op.kind)}</h3>
          <Status>
            {humanize(op.status)} · {op.attempts} attempts
          </Status>
          {op.error && <p>{op.error}</p>}
          <details>
            <summary>Result</summary>
            <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
              {JSON.stringify(op.result, null, 2)}
            </pre>
          </details>
          {["queued", "processing"].includes(op.status) &&
            ["source_import", "catalog_generation"].includes(op.kind) && (
              <button
                className="btn ghost"
                onClick={async () => {
                  const r = await action.run(() =>
                    api(`/caregiver/integrations/operations/${op.id}/cancel`, {
                      method: "POST",
                      body: "{}",
                    }),
                  );
                  if (r) work.refresh();
                }}
              >
                Cancel operation
              </button>
            )}
        </article>
      ))}
      {administrator && <UsageLimits />}
    </div>
  );
}
function UsageLimits() {
  const usage = useResource<{
    limits: Record<string, number>;
    used: Record<string, number>;
    day: string;
  }>("/caregiver/integrations/usage");
  return (
    <>
      {usage.data && <UsageForm initial={usage.data} />}
      <ErrorBox message={usage.error} />
    </>
  );
}
function UsageForm({
  initial,
}: {
  initial: {
    limits: Record<string, number>;
    used: Record<string, number>;
    day: string;
  };
}) {
  const [limits, setLimits] = useState(initial.limits);
  const [done, setDone] = useState(false);
  const action = useAction();
  return (
    <form
      className="panel stack"
      onSubmit={async (e) => {
        e.preventDefault();
        const r = await action.run(() =>
          api("/caregiver/integrations/usage", {
            method: "PATCH",
            body: JSON.stringify(limits),
          }),
        );
        if (r) setDone(true);
      }}
    >
      <h3>Instructional processing limits</h3>
      <p>Usage day: {initial.day}</p>
      <div className="grid-two">
        {Object.entries(limits).map(([key, value]) => (
          <label className="field" key={key}>
            {humanize(key)} · used {initial.used[key] || 0}
            <input
              type="number"
              min={key === "concurrent_jobs" ? 1 : 0}
              value={value}
              onChange={(e) => setLimits({ ...limits, [key]: +e.target.value })}
            />
          </label>
        ))}
      </div>
      <button className="btn secondary" disabled={action.busy}>
        Save processing limits
      </button>
      <ErrorBox message={action.error} />
      {done && <Status>Limits saved.</Status>}
    </form>
  );
}

function Generation({ versions }: { versions: Version[] }) {
  const [ids, setIds] = useState<string[]>([]);
  const [domain, setDomain] = useState("reading");
  const [message, setMessage] = useState("");
  const action = useAction();
  return (
    <form
      className="panel stack"
      onSubmit={async (e) => {
        e.preventDefault();
        const result = await action.run(() =>
          api("/caregiver/integrations/generation", {
            method: "POST",
            body: JSON.stringify({
              content_version_ids: ids,
              domain,
              instruction: "select_instructional_excerpts",
              request_key: crypto.randomUUID(),
            }),
          }),
        );
        if (result)
          setMessage(
            "Instructional excerpt task queued. Results will appear in Operations.",
          );
      }}
    >
      <h3>Prepare source-supported coaching excerpts</h3>
      <p>
        Select up to three approved sources with retrieval permission. This task
        requires configured external instructional processing.
      </p>
      <label className="field">
        Coach
        <select value={domain} onChange={(e) => setDomain(e.target.value)}>
          <option value="reading">Reading</option>
          <option value="soccer">Soccer</option>
        </select>
      </label>
      <label className="field">
        Approved source versions
        <select
          multiple
          value={ids}
          onChange={(e) =>
            setIds(
              Array.from(e.target.selectedOptions)
                .map((o) => o.value)
                .slice(0, 3),
            )
          }
        >
          {versions
            .filter(
              (v) =>
                v.status === "approved" &&
                ["source", "drill", "passage", "discovery"].includes(v.kind),
            )
            .map((v) => (
              <option value={v.id} key={v.id}>
                {v.title} · {v.version.slice(0, 8)}
              </option>
            ))}
        </select>
      </label>
      <button className="btn secondary" disabled={action.busy || !ids.length}>
        Queue instructional excerpts
      </button>
      <ErrorBox message={action.error} />
      {message && <Status>{message}</Status>}
    </form>
  );
}

export function Destinations() {
  const resource = useResource<{
    active: string;
    destinations: {
      destination: string;
      embedding_space: string;
      expected: number;
      verified: number;
      ready: boolean;
      configured: boolean;
    }[];
  }>("/caregiver/integrations/destinations");
  const [reviewed, setReviewed] = useState(false);
  const [reason, setReason] = useState("");
  const [message, setMessage] = useState("");
  const action = useAction();
  return (
    <section className="panel stack">
      <h3>Search index migration</h3>
      <p>
        Active destination: {resource.data?.active || "Loading"}. Both graph and
        vector read-back checks must pass before switching.
      </p>
      <ErrorBox message={resource.error || action.error} />
      <label className="choice">
        <input
          type="checkbox"
          checked={reviewed}
          onChange={(e) => setReviewed(e.target.checked)}
        />
        I reviewed evaluation results for the target destination.
      </label>
      <label className="field">
        Migration reason
        <input
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          maxLength={1000}
        />
      </label>
      {resource.data?.destinations.map((d) => (
        <div className="subtle-card stack" key={d.destination}>
          <h4>{d.destination}</h4>
          <p>
            {d.verified} of {d.expected} content versions verified ·{" "}
            {d.configured ? "Services configured" : "Services unavailable"}
          </p>
          <div className="row">
            {(["stage", "cutover", "rollback"] as const).map((operation) => (
              <button
                className="btn secondary"
                key={operation}
                disabled={
                  action.busy ||
                  !d.configured ||
                  (operation !== "stage" &&
                    (!d.ready || !reviewed || !reason.trim()))
                }
                onClick={async () => {
                  const r = await action.run(() =>
                    api(`/caregiver/integrations/destinations/${operation}`, {
                      method: "POST",
                      body: JSON.stringify({
                        destination: d.destination,
                        reviewed_evaluation: reviewed,
                        reason,
                      }),
                    }),
                  );
                  if (r) {
                    resource.refresh();
                    setMessage(`${humanize(operation)} recorded.`);
                  }
                }}
              >
                {humanize(operation)}
              </button>
            ))}
          </div>
        </div>
      ))}
      <button className="btn ghost" onClick={resource.refresh}>
        Refresh readiness
      </button>
      {message && <Status>{message}</Status>}
    </section>
  );
}

function Provenance({ row, versions }: { row: Version; versions: Version[] }) {
  const [target, setTarget] = useState("");
  const [reason, setReason] = useState("");
  const [done, setDone] = useState(false);
  const action = useAction();
  const pair = (
    {
      drill: ["ADAPTED_FROM", "drill"],
      passage: ["DERIVED_FROM", "source"],
      visual: ["BASED_ON", "source"],
    } as Record<string, string[]>
  )[row.kind];
  if (!pair) return null;
  return (
    <details className="stack">
      <summary>Document source provenance</summary>
      <p>
        Add a relationship only when this exact version was adapted or derived
        from the reviewed source.
      </p>
      <label className="field">
        Reviewed source version
        <select value={target} onChange={(e) => setTarget(e.target.value)}>
          <option value="">Choose a source</option>
          {versions
            .filter(
              (v) =>
                v.id !== row.id &&
                v.kind === pair[1] &&
                v.status === "approved",
            )
            .map((v) => (
              <option key={v.id} value={v.id}>
                {v.title} · {v.version.slice(0, 8)}
              </option>
            ))}
        </select>
      </label>
      <label className="field">
        Evidence for this relationship
        <input
          value={reason}
          maxLength={1000}
          onChange={(e) => setReason(e.target.value)}
        />
      </label>
      <button
        className="btn secondary"
        disabled={!target || !reason.trim() || action.busy}
        onClick={async () => {
          const result = await action.run(() =>
            api(`/caregiver/catalog/${row.id}/relationships`, {
              method: "POST",
              body: JSON.stringify({
                payload_hash: row.payload_hash,
                target_version_id: target,
                relation: pair[0],
                reason,
              }),
            }),
          );
          if (result) setDone(true);
        }}
      >
        Save reviewed provenance
      </button>
      <ErrorBox message={action.error} />
      {done && <Status>Reviewed relationship recorded.</Status>}
    </details>
  );
}
