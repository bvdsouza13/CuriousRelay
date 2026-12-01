"use client";

import { useState } from "react";
import { api, jsonBody, type Session } from "@curious-relay/api-client";
import { ErrorBox, humanize, useAction, useResource } from "./ui";

type DataScope = "household" | "profile" | "content" | "finance";
type Operation = {
  id: string;
  action: "delete" | "export";
  scope: { type: DataScope; id: string | null };
  status: string;
  preview_hash: string;
  confirmation: string | null;
  counts: Record<string, number>;
  cleanup: Record<string, string>;
  error: string | null;
  backup_limitations: string;
};

export default function LifecycleConsole() {
  const session = useResource<Session>("/me");
  const operations = useResource<{ operations: Operation[] }>("/lifecycle/operations");
  const action = useAction();
  const [scopeType, setScopeType] = useState<DataScope>("profile");
  const [target, setTarget] = useState("");
  const [journals, setJournals] = useState(false);
  const [finance, setFinance] = useState(false);
  const [preview, setPreview] = useState<Operation | null>(null);
  const [confirmation, setConfirmation] = useState("");
  const selectedId = scopeType === "profile" ? target || session.data?.children[0]?.id || "" : target;
  const scope = {
    type: scopeType,
    id: scopeType === "profile" || scopeType === "content" ? selectedId : null,
    include_journals: journals,
    include_finance: finance,
  };
  const needsTarget = ["profile", "content"].includes(scopeType) && !selectedId;
  const permissions = session.data?.principal.permissions ?? [];
  const canExport = permissions.some((p) => ["*", "data:export", "export_data"].includes(p));
  const canDelete = permissions.some((p) => ["*", "data:delete", "delete_data"].includes(p));

  async function create(kind: "delete" | "export") {
    await action.run(async () => {
      const operation = await api<Operation>(
        kind === "delete" ? "/lifecycle/deletions/preview" : "/lifecycle/exports",
        {
          method: "POST",
          body: jsonBody("LifecycleRequest", { scope, request_key: crypto.randomUUID() }),
        },
      );
      setPreview(kind === "delete" ? operation : null);
      setConfirmation("");
      operations.refresh();
    });
  }

  async function erase() {
    if (!preview) return;
    await action.run(async () => {
      await api(`/lifecycle/deletions/${preview.id}/confirm`, {
        method: "POST",
        body: jsonBody("ErasureConfirmation", {
          preview_hash: preview.preview_hash,
          confirmation,
        }),
      });
      setPreview(null);
      setConfirmation("");
      operations.refresh();
      session.refresh();
    });
  }

  return (
    <section className="panel stack">
      <h2>Export and erase data</h2>
      <p>
        Make a private archive with records and original files, or review exactly
        which records will be erased. Exports expire after 24 hours. A fresh
        caregiver sign-in is required for these actions.
      </p>
      <ErrorBox message={action.error ?? operations.error} />
      <label className="field">
        Data to include
        <select
          value={scopeType}
          onChange={(event) => {
            setScopeType(event.target.value as DataScope);
            setTarget("");
            setPreview(null);
          }}
        >
          <option value="profile">One child profile</option>
          <option value="content">One content resource and its versions</option>
          <option value="finance">Financial data</option>
          <option value="household">Entire household</option>
        </select>
      </label>
      {scopeType === "profile" && (
        <label className="field">
          Child profile
          <select value={selectedId} onChange={(event) => { setTarget(event.target.value); setPreview(null); }}>
            {(session.data?.children ?? []).map((child) => (
              <option key={child.id} value={child.id}>{child.display_name}</option>
            ))}
          </select>
        </label>
      )}
      {scopeType === "content" && (
        <label className="field">
          Resource identifier from content review
          <input value={target} onChange={(event) => { setTarget(event.target.value); setPreview(null); }} />
        </label>
      )}
      <fieldset className="stack">
        <legend>Private archive options</legend>
        <label className="checkbox">
          <input type="checkbox" checked={journals} onChange={(event) => setJournals(event.target.checked)} />
          Include journals and journal photos (journal reading permission required)
        </label>
        <label className="checkbox">
          <input type="checkbox" checked={finance} onChange={(event) => setFinance(event.target.checked)} />
          Include financial records and original statements (financial permission required)
        </label>
      </fieldset>
      <div className="row">
        {canExport && <button className="btn" disabled={action.busy || needsTarget} onClick={() => create("export")}>Create private export</button>}
        {canDelete && <button className="btn secondary" disabled={action.busy || needsTarget} onClick={() => create("delete")}>Preview erasure</button>}
      </div>
      <p>
        Erasure includes private data in the selected scope, regardless of archive
        options. It stops active work and invalidates existing household exports.
        Deleting a profile or household requires journal, financial and profile
        permissions. Minimal identifiers and cleanup receipts remain for recovery.
      </p>
      {preview && (
        <section className="panel stack" aria-label="Review erasure preview">
          <h3>Review this erasure</h3>
          <p>{humanize(preview.scope.type)}{preview.scope.id ? `: ${preview.scope.id}` : ""}</p>
          <ul>
            {Object.entries(preview.counts).filter(([, count]) => count > 0).map(([table, count]) => (
              <li key={table}>{humanize(table)}: {count}</li>
            ))}
          </ul>
          <p>{preview.backup_limitations}</p>
          <p>Type <strong>{preview.confirmation}</strong> to confirm this preview. It expires in 15 minutes; changed records require another preview.</p>
          <label className="field">
            Erasure confirmation
            <input autoComplete="off" value={confirmation} onChange={(event) => setConfirmation(event.target.value)} />
          </label>
          <button className="btn" disabled={action.busy || confirmation !== preview.confirmation} onClick={erase}>Confirm erasure</button>
        </section>
      )}
      <div className="row spread">
        <h3>Operation status</h3>
        <button className="btn secondary" onClick={() => operations.refresh()}>Refresh status</button>
      </div>
      <p>Packaging and cleanup run in the background. Failed cleanup stays visible and can be retried.</p>
      {(operations.data?.operations ?? []).map((operation) => (
        <article key={operation.id} className="subtle-card stack">
          <h4>{operation.action === "delete" ? "Erasure" : "Private export"}: {humanize(operation.status)}</h4>
          <p>{humanize(operation.scope.type)} · {operation.id}</p>
          {operation.error && <ErrorBox message={operation.error} />}
          {Object.entries(operation.cleanup).map(([step, status]) => <p key={step}>{humanize(step)}: {humanize(status)}</p>)}
          {operation.action === "export" && operation.status === "complete" && (
            <a className="btn" href={`/api/lifecycle/exports/${operation.id}/download`} download>Download private ZIP</a>
          )}
          {operation.status === "retry" && (
            <button className="btn" disabled={action.busy} onClick={() => action.run(async () => {
              await api(`/lifecycle/operations/${operation.id}/retry`, { method: "POST" });
              operations.refresh();
            })}>Retry incomplete work</button>
          )}
        </article>
      ))}
      <p>
        Current object deletion cannot erase retained backups, remote object
        versions or copies already downloaded. Restore and retention procedures
        must carry forward erasure receipts before reopening access.
      </p>
    </section>
  );
}
