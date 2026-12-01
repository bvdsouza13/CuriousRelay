import { useState } from "react";
import { ChevronRight, Eye } from "lucide-react";
import type { Child, Session, components } from "@curious-relay/api-client";
import { parentPath, toolAllowed } from "@/lib/navigation";
import { areaTheme } from "@/lib/design-tokens";
import { childShellClass } from "../child/ChildShell";
import { avatarFor, moduleLabel } from "@/lib/strings";
import { Empty, ErrorBox, Loading, humanize, useResource } from "../ui";
import FamilySetup from "../auth/FamilySetup";
import StarterPackReview from "../StarterPackReview";
import { confirmLeaveDraft } from "@/lib/draft-navigation";

export default function ParentOverview({
  session,
  child,
  onChild,
  onRefresh,
}: {
  session: Session;
  child?: Child;
  onChild: (id: string) => Promise<void>;
  onRefresh: () => void;
}) {
  const [allReviews, setAllReviews] = useState(false);
  const grants = session.principal.permissions;
  const has = (permission: string) =>
    grants.includes("*") || grants.includes(permission);
  const canOpen =
    has("child_mode:enter") && (has("journals:read") || has("view_journals"));
  const routineItems = useResource<{
    items: {
      id: string;
      title: string;
      child_id: string | null;
      status: string;
      reminder_time?: string;
    }[];
  }>(has("settings:manage") ? "/caregiver/items?kind=routine" : null);
  const routines =
    routineItems.data?.items.filter(
      (item) =>
        item.status === "approved" &&
        (!child || !item.child_id || item.child_id === child.id),
    ) || [];
  const inbox = useResource<components["schemas"]["Overview"]>(
    child
      ? `/parent/overview?child_id=${encodeURIComponent(child.id)}`
      : "/parent/overview",
  );
  return (
    <div className="stack">
      {has("settings:manage") && has("profiles:manage") && canOpen && (
        <FamilySetup
          session={session}
          onRefresh={onRefresh}
          onChild={onChild}
        />
      )}
      <section className="panel stack">
        <div className="section-heading">
          <h2>Review inbox</h2>
          {inbox.data && (
            <span className="pill">{inbox.data.total} waiting</span>
          )}
        </div>
        {inbox.error ? (
          <>
            <ErrorBox message={inbox.error} />
            <button className="btn secondary" onClick={inbox.refresh}>
              Retry inbox
            </button>
          </>
        ) : inbox.loading ? (
          <Loading />
        ) : inbox.data?.tasks.length ? (
          inbox.data.tasks.slice(0, allReviews ? undefined : 3).map((task) => {
            const owner = session.children.find(
              (profile) => profile.id === task.child_id,
            );
            return (
              <article className="review-row" key={task.id}>
                <div>
                  <strong>{task.title}</strong>
                  <small>
                    {owner?.display_name || "Family library"} ·{" "}
                    {humanize(task.status)}
                  </small>
                </div>
                <a href={task.href} className="btn secondary">
                  {task.required_action}
                </a>
              </article>
            );
          })
        ) : (
          <p>No reviews waiting{child ? ` for ${child.display_name}` : ""}.</p>
        )}
        {inbox.data && inbox.data.tasks.length > 3 && (
          <button
            className="btn secondary"
            aria-expanded={allReviews}
            onClick={() => setAllReviews(!allReviews)}
          >
            {allReviews
              ? "Show fewer reviews"
              : `See all ${inbox.data.tasks.length} reviews`}
          </button>
        )}
      </section>
      {child && has("content:approve") && <details className="panel"><summary>Prepare starter activities</summary><StarterPackReview key={child.id} child={child} onApplied={() => {inbox.refresh(); routineItems.refresh(); onRefresh();}} /></details>}
      <section>
        <div className="section-heading">
          <h2>Whose space are we opening?</h2>
        </div>
        <p className="muted">
          Opening a child’s space signs you out of parent access. Sign in again
          to return.
        </p>
        <div className="profile-grid">
          {session.children.map((person) => (
            <div className="stack" key={person.id}>
              <button
                className="profile-card"
                disabled={!canOpen}
                onClick={() => {
                  if (confirmLeaveDraft()) void onChild(person.id);
                }}
              >
                <div className="avatar">{avatarFor(person)}</div>
                <div>
                  <strong>{person.display_name}</strong>
                  <span>
                    {canOpen ? "Open my space" : "Parent access only"}
                  </span>
                </div>
                <ChevronRight size={20} />
              </button>
              {!child && toolAllowed(session, "preview") && (
                <a
                  className="text-link"
                  href={parentPath("children", person.id, "preview")}
                >
                  Preview {person.display_name}’s space
                </a>
              )}
            </div>
          ))}
        </div>
        {child && toolAllowed(session, "preview") && (
          <button
            className="btn secondary"
            onClick={() =>
              window.location.assign(
                parentPath("children", child.id, "preview"),
              )
            }
          >
            <Eye size={18} />
            Preview child space
          </button>
        )}
        {session.children.length === 0 && toolAllowed(session, "profiles") && (
          <a className="btn" href={parentPath("children")}>
            Add a child profile
          </a>
        )}
      </section>
      {has("settings:manage") && (
        <section className="panel stack">
          <h2>Upcoming routines</h2>
          <ErrorBox message={routineItems.error} />
          {routineItems.loading ? (
            <Loading />
          ) : routines.length ? (
            <ul>
              {routines.slice(0, 3).map((item) => (
                <li key={item.id}>
                  {item.title}
                  {item.reminder_time ? ` · ${item.reminder_time}` : ""}
                </li>
              ))}
            </ul>
          ) : (
            <p>No routines planned for this space.</p>
          )}
          <a
            className="text-link"
            href={parentPath("plan", child?.id, "family")}
          >
            Manage the family plan
          </a>
        </section>
      )}
    </div>
  );
}
export function ChildPreview({
  child,
  session,
}: {
  child: Child;
  session: Session;
}) {
  const modules = [
    "reading",
    "soccer",
    "journal",
    "routines",
    "projects",
    "discoveries",
    "games",
    "help",
    "rewards",
    "money",
  ].filter(
    (key) =>
      (key === "money"
        ? child.modules.money === true
        : child.modules[key] !== false) &&
      session.household.modules?.[key] !== false,
  );
  const coaches = (["reading", "soccer"] as const).filter((kind) =>
    modules.includes(kind),
  );
  return (
    <section
      className={`panel stack ${childShellClass(child).replace("app-shell", "")}`}
    >
      <span className="pill">Read-only parent preview</span>
      <h2>{child.display_name}’s Today preview</h2>
      <p>Good to see you, {child.display_name}.</p>
      {coaches.length > 0 && (
        <div className="coach-grid">
          {coaches.map((kind) => {
            const Icon = areaTheme(kind).icon;
            return (
              <article key={kind} className={`coach-card ${kind}`}>
                <div className="coach-art">
                  <Icon size={48} />
                </div>
                <div className="coach-copy">
                  <h3>{moduleLabel(child, kind)}</h3>
                </div>
              </article>
            );
          })}
        </div>
      )}
      {modules.length ? (
        <>
          <h3>Enabled activities</h3>
          <ul>
            {modules.map((key) => (
              <li key={key}>{moduleLabel(child, key)}</li>
            ))}
          </ul>
        </>
      ) : (
        <Empty title="Activities are paused">
          Enable activities in this child’s profile.
        </Empty>
      )}
    </section>
  );
}
