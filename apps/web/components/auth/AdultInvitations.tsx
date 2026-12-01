"use client";
import { useState } from "react";
import { markSaved } from "@/lib/draft-navigation";
import { api, errorMessage, type Session } from "@curious-relay/api-client";
import { ErrorBox, Status, useResource } from "../ui";

type Invitation = {
  id: string;
  email: string;
  permissions: string[];
  status: string;
  expires_at: string;
};
const grants = [
  ["profiles:manage", "Manage child profiles"],
  ["child_mode:enter", "Open Child space"],
  ["journals:read", "Read saved journals"],
  ["content:approve", "Review learning content"],
  ["confirm_practice", "Confirm practice"],
  ["rewards:approve", "Review rewards"],
  ["settings:manage", "Manage family settings"],
  ["data:export", "Export family data"],
  ["finance:manage", "Manage Money & Future"],
] as const;
export default function AdultInvitations({ session }: { session: Session }) {
  const allowed =
    session.principal.permissions.includes("caregivers:manage") ||
    session.principal.permissions.includes("*");
  const invites = useResource<{ invitations: Invitation[] }>(
    allowed ? "/caregiver-invitations" : null,
  );
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (!allowed) return null;
  return (
    <section className="card stack">
      <h2>Invite another parent or trusted adult</h2>
      <p>
        Each adult uses their own account. Choose what they may access in this
        family.
      </p>
      <ErrorBox message={error || invites.error} />
      {message && <Status>{message}</Status>}
      <form
        className="stack"
        onSubmit={async (event) => {
          event.preventDefault();
          const form = event.currentTarget;
          const values = new FormData(form);
          setBusy(true);
          setError(null);
          setMessage(null);
          try {
            await api("/caregiver-invitations", {
              method: "POST",
              body: JSON.stringify({
                email: values.get("email"),
                permissions: values.getAll("permission"),
              }),
            });
            form.reset();
          markSaved(form);
            markSaved(form);
            invites.refresh();
            setMessage(
              "Invitation prepared for email delivery. The adult accepts with their own password.",
            );
          } catch (err) {
            setError(errorMessage(err));
          } finally {
            setBusy(false);
          }
        }}
      >
        <div className="field">
          <label htmlFor="invite-adult-email">Adult’s email address</label>
          <input id="invite-adult-email" name="email" type="email" required />
        </div>
        <fieldset className="stack">
          <legend>Family permissions</legend>
          <small>
            Opening Child space requires both Open Child space and Read saved
            journals.
          </small>
          {grants
            .filter(
              ([grant]) =>
                session.principal.permissions.includes(grant) ||
                session.principal.permissions.includes("*"),
            )
            .map(([grant, label]) => (
              <label className="check" key={grant}>
                <input type="checkbox" name="permission" value={grant} />
                {label}
              </label>
            ))}
        </fieldset>
        <button className="btn" disabled={busy}>
          {busy ? "Preparing…" : "Send invitation"}
        </button>
      </form>
      {invites.data?.invitations?.map((invite) => (
        <div className="list-row" key={invite.id}>
          <div>
            <strong>{invite.email}</strong>
            <p>
              {invite.status} · expires{" "}
              {new Date(invite.expires_at).toLocaleDateString()}
            </p>
          </div>
          {!["revoked", "accepted", "expired"].includes(invite.status) && (
            <button
              className="btn secondary"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                setError(null);
                try {
                  await api(`/caregiver-invitations/${invite.id}`, {
                    method: "DELETE",
                  });
                  invites.refresh();
                  setMessage("Invitation revoked.");
                } catch (err) {
                  setError(errorMessage(err));
                } finally {
                  setBusy(false);
                }
              }}
            >
              Revoke invitation
            </button>
          )}
        </div>
      ))}
    </section>
  );
}
