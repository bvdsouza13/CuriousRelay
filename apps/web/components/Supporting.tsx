"use client";
import { confirmLeaveDraft, usePrivateDraft } from "@/lib/draft-navigation";
import NextActivity from "./child/NextActivity";
import BuildingCollection from "./BuildingCollection";
import Wishlist from "./Wishlist";
import ConfiguredCoachCards from "./ConfiguredCoachCards";
import Communication from "./Communication";
import ContextualHelp from "./ContextualHelp";
import SocialStoryPlayer from "./SocialStoryPlayer";
import { moduleLabel, moduleOrder } from "@/lib/strings";
import { useRef, useState } from "react";
import { api, type Child } from "@curious-relay/api-client";
import {
  ArrowRight,
  Check,
  Compass,
  Hammer,
  Leaf,
  MessageCircle,
  Trophy,
} from "lucide-react";
import type {
  CoachProgress,
  Dashboard,
  GenericItem,
  Points,
} from "@/lib/types";
import {
  Empty,
  ErrorBox,
  Loading,
  PageHeading,
  Status,
  humanize,
  useAction,
  useResource,
} from "./ui";

export function Today({
  child,
  dashboard,
  progress,
  timezone,
  onNavigate,
  onRefresh,
}: {
  child: Child;
  dashboard: Dashboard | null;
  progress: CoachProgress | null;
  timezone: string;
  onNavigate: (area: string) => void;
  onRefresh: () => void;
}) {
  const action = useAction();
  const name = child.display_name;
  const [allRoutines, setAllRoutines] = useState(false);
  const canExplore =
    ["projects", "discoveries", "games", "soccer"].some(
      (key) => child.modules[key] !== false,
    ) || child.modules.money === true;
  return (
    <>
      <PageHeading
        eyebrow="Today"
        title={`Good to see you, ${name}.`}
        action={
          <span className="date-tag">
            {new Date().toLocaleDateString("en", {
              weekday: "long",
              month: "long",
              day: "numeric",
              timeZone: timezone,
            })}
          </span>
        }
      >
        What would you like to try today? This is your space to begin.
      </PageHeading>
      <NextActivity dashboard={dashboard} />
      <div className="section-heading">
        <h2>Your coaches</h2>
        <p>One small step is a good start</p>
      </div>
      <ConfiguredCoachCards
        child={child}
        progress={progress}
        onNavigate={onNavigate}
      />
      <div className="home-bottom">
        <section className="panel" id="today-routines" tabIndex={-1}>
          <div className="section-heading">
            <h2>{moduleLabel(child, "routines")}</h2>
            <Leaf size={20} color="#7e9573" />
          </div>
          <ErrorBox message={action.error} />
          {child.modules.routines === false ? (
            <p className="muted">Routines are paused for your profile.</p>
          ) : !dashboard ? (
            <Loading />
          ) : dashboard.routines.length ? (
            dashboard.routines
              .slice(0, allRoutines ? undefined : 3)
              .map((item) => (
                <div
                  key={item.id}
                  className={`routine-item ${item.completed ? "done" : ""}`}
                >
                  <button
                    aria-label={
                      item.completed
                        ? `${item.title} completed`
                        : `Complete ${item.title}`
                    }
                    disabled={item.completed || action.busy}
                    onClick={async () => {
                      const value = await action.run(() =>
                        api<Points>(`/routines/${item.id}/complete`, {
                          method: "POST",
                          body: "{}",
                        }),
                      );
                      if (value) onRefresh();
                    }}
                  >
                    <span className="routine-circle">
                      {item.completed && <Check size={15} />}
                    </span>
                  </button>
                  <span className="title">{item.title}</span>
                  <span className="routine-points">
                    {item.completed ? "Done" : `${item.points} pts`}
                  </span>
                </div>
              ))
          ) : (
            <p className="muted">
              Your caregiver can add a few helpful routines here.
            </p>
          )}
          {dashboard &&
            child.modules.routines !== false &&
            dashboard.routines.length > 3 && (
              <button
                className="btn secondary"
                aria-expanded={allRoutines}
                onClick={() => setAllRoutines(!allRoutines)}
              >
                {allRoutines
                  ? "Show fewer routines"
                  : `See all ${dashboard.routines.length} routines`}
              </button>
            )}
        </section>
        <div className="stack">
          {canExplore && (
            <div className="nudge">
              <div className="nudge-icon">
                <Compass size={24} />
              </div>
              <div>
                <h3>
                  {child.interests[0]
                    ? `Explore your interest in ${child.interests[0]}`
                    : "Explore an activity"}
                </h3>
                <p>
                  Make something, discover an idea, or find an approved game.
                </p>
                <button
                  className="text-link"
                  onClick={() => onNavigate("explore")}
                >
                  Take a look{" "}
                  <ArrowRight
                    size={15}
                    style={{ display: "inline", marginLeft: 5 }}
                  />
                </button>
              </div>
            </div>
          )}
          {child.modules.journal !== false && (
            <div
              className="nudge"
              style={{ background: "#f3eee2", borderColor: "#e5dcc8" }}
            >
              <div
                className="nudge-icon"
                style={{ background: "#e9dfc9", color: "#9a7c4f" }}
              >
                <MessageCircle size={23} />
              </div>
              <div>
                <h3>A thought worth keeping?</h3>
                <p>Write it down or say it in your own words.</p>
                <button
                  className="text-link"
                  onClick={() => onNavigate("space")}
                >
                  Open my journal{" "}
                  <ArrowRight
                    size={15}
                    style={{ display: "inline", marginLeft: 5 }}
                  />
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
      {child.modules.routines !== false && (
        <TodayReminders timezone={timezone} onRefresh={onRefresh} />
      )}
      <div className="footer-note">
        <Leaf size={14} />
        Build skills. Follow your curiosity. Go at your pace.
      </div>
    </>
  );
}

function TodayReminders({
  timezone,
  onRefresh,
}: {
  timezone: string;
  onRefresh: () => void;
}) {
  const reminders = useResource<{
    items: { id: string; routine_id: string; title: string; due_at: string }[];
  }>("/reminders");
  const action = useAction();
  return (
    <section className="panel stack" style={{ marginTop: 24 }}>
      <div className="row spread">
        <h2>A gentle reminder</h2>
        <button className="btn ghost" onClick={reminders.refresh}>
          Check reminders
        </button>
      </div>
      <ErrorBox message={reminders.error || action.error} />
      {reminders.data?.items.length ? (
        reminders.data.items.map((item) => (
          <div className="row spread" key={item.id}>
            <span>
              {item.title}{" "}
              <small>
                ·{" "}
                {new Date(item.due_at).toLocaleTimeString("en", {
                  hour: "numeric",
                  minute: "2-digit",
                  timeZone: timezone,
                })}
              </small>
            </span>
            <button
              className="btn secondary"
              disabled={action.busy}
              onClick={async () => {
                const result = await action.run(() =>
                  api(`/routines/${item.routine_id}/complete`, {
                    method: "POST",
                    body: "{}",
                  }),
                );
                if (result) {
                  reminders.refresh();
                  onRefresh();
                }
              }}
            >
              I did this
            </button>
          </div>
        ))
      ) : (
        <p className="muted">No reminders are waiting.</p>
      )}
    </section>
  );
}

const exploreKinds = [
  { id: "project", title: "Create & Build", module: "projects" },
  { id: "discovery", title: "Discover & Learn", module: "discoveries" },
  { id: "game", title: "Approved games", module: "games" },
  { id: "sports", title: "Sports following", module: "soccer" },
  { id: "money_lesson", title: "Money learning", module: "money" },
];
export function Explore({ child }: { child: Child }) {
  const enabled = [...exploreKinds]
    .sort((a, b) => moduleOrder(child, a.module) - moduleOrder(child, b.module))
    .filter((kind) =>
      kind.module === "money"
        ? child.modules.money === true
        : child.modules[kind.module] !== false,
    );
  const [kind, setKind] = useState(enabled[0]?.id || "project");
  const [selected, setSelected] = useState<GenericItem | null>(null);
  const [notes, setNotes] = useState("");
  const [message, setMessage] = useState("");
  usePrivateDraft(!!notes);
  const content = useResource<{ items: GenericItem[]; demo: boolean }>(
    `/explore?kind=${encodeURIComponent(kind)}`,
  );
  const projects = useResource<{
    items: { id: string; title: string; notes?: string }[];
  }>(child.modules.projects !== false ? "/projects" : null);
  const action = useAction();
  return (
    <>
      <PageHeading
        eyebrow="Explore"
        title="Where will your curiosity take you?"
      >
        A little making, a little discovering. Choose something that feels like
        you.
      </PageHeading>
      <div className="tabs" role="tablist" aria-label="Explore categories">
        {enabled.map((item) => (
          <button
            key={item.id}
            role="tab"
            aria-selected={kind === item.id}
            className={`tab ${kind === item.id ? "active" : ""}`}
            onClick={() => {
              if (!confirmLeaveDraft()) return;
              setNotes("");
              setKind(item.id);
              setSelected(null);
              setMessage("");
            }}
          >
            {moduleLabel(child, item.module, item.title)}
          </button>
        ))}
      </div>
      <ErrorBox message={content.error || action.error} />
      {kind === "money_lesson" && <ApprovedMoneySummary />}
      {kind === "project" && child.modules.projects !== false && <BuildingCollection />}
      {message && <Status>{message}</Status>}
      {selected ? (
        <div className="panel stack">
          <button
            className="btn secondary"
            onClick={() => {
              if (confirmLeaveDraft()) {
                setNotes("");
                setSelected(null);
              }
            }}
          >
            Back to discoveries
          </button>
          <span className="pill">{humanize(selected.kind)}</span>
          <h2>{selected.title}</h2>
          <p>{selected.description}</p>
          {selected.provenance && <small>{selected.provenance}</small>}
          {selected.materials && (
            <p>Materials: {selected.materials.join(", ")}</p>
          )}
          {selected.source_date && (
            <small>Source reviewed: {selected.source_date}</small>
          )}
          {selected.steps && (
            <ol className="drill-steps">
              {selected.steps.map((step, i) => (
                <li key={i}>{step}</li>
              ))}
            </ol>
          )}
          {selected.url && /^https?:\/\//.test(selected.url) && (
            <a
              className="btn secondary"
              href={selected.url}
              target="_blank"
              rel="noopener noreferrer"
            >
              Open approved resource ↗
            </a>
          )}
          {kind === "project" && (
            <>
              <div className="field">
                <label htmlFor="project-notes">My project notes</label>
                <textarea
                  id="project-notes"
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="What did you make or discover?"
                />
              </div>
              <button
                className="btn"
                disabled={action.busy}
                onClick={async () => {
                  const value = await action.run(() =>
                    api("/projects", {
                      method: "POST",
                      body: JSON.stringify({ title: selected.title, notes }),
                    }),
                  );
                  if (value) {
                    setMessage("Your project was saved.");
                    setNotes("");
                    projects.refresh();
                  }
                }}
              >
                Save my project
              </button>
            </>
          )}
        </div>
      ) : content.loading ? (
        <Loading />
      ) : content.data?.items.length ? (
        <div className="grid-three">
          {content.data.items.map((item) => (
            <article className="panel catalog-card" key={item.id}>
              {kind === "project" ? (
                <Hammer size={25} />
              ) : (
                <Compass size={25} />
              )}
              <span className="pill">{humanize(item.kind)}</span>
              <h2>{item.title}</h2>
              <p>{item.description}</p>
              {item.source_date && (
                <small>Reviewed source · {item.source_date}</small>
              )}
              <button
                className="btn secondary"
                onClick={() => {
                  setSelected(item);
                  setNotes("");
                  setMessage("");
                }}
              >
                Explore this
                <ArrowRight size={17} />
              </button>
            </article>
          ))}
        </div>
      ) : (
        <Empty title="Something good is on its way">
          Reviewed resources appear here when your caregiver makes them
          available. Current news and sports updates are only shown when a dated
          source is available.
        </Empty>
      )}
      {kind === "project" && projects.data?.items.length ? (
        <section className="panel stack" style={{ marginTop: 25 }}>
          <h2>Things I have made</h2>
          {projects.data.items.map((project) => (
            <article key={project.id} className="subtle-card">
              <h3>{project.title}</h3>
              <p style={{ whiteSpace: "pre-wrap" }}>{project.notes}</p>
            </article>
          ))}
        </section>
      ) : null}
    </>
  );
}

export function HelpTalk() {
  const content = useResource<{
    phrases: { id: string; title: string; text: string }[];
    trusted_adults: string[];
  }>("/help");
  const [selected, setSelected] = useState("");
  const [phraseRevision, setPhraseRevision] = useState(0);
  const displayed = useRef<HTMLDivElement>(null);
  const showWords = (text: string) => {
    setSelected(text);
    requestAnimationFrame(() => displayed.current?.focus());
  };
  return (
    <>
      <PageHeading
        eyebrow="My Space / Help & Talk"
        title="Find the words you need."
      >
        You can ask for help, take a break, or let someone know how you feel.
      </PageHeading>
      <ErrorBox message={content.error} />
      {content.loading ? (
        <Loading />
      ) : (
        <div className="stack">
          {selected && (
            <div className="panel stack" role="status" ref={displayed} tabIndex={-1}>
              <MessageCircle size={28} />
              <p
                style={{ fontSize: "1.8rem", fontFamily: "var(--font-serif)" }}
              >
                {selected}
              </p>
              <small>
                You can show these words to a trusted adult. Nothing has been
                sent.
              </small>
            </div>
          )}
          <div className="grid-two">
            {content.data?.phrases.map((phrase) => (
              <button
                className="panel catalog-card"
                style={{ textAlign: "left" }}
                key={phrase.id}
                onClick={() => showWords(phrase.text)}
              >
                <MessageCircle size={25} />
                <h3>{phrase.title}</h3>
                <p>{phrase.text}</p>
              </button>
            ))}
          </div>
          <section className="panel stack">
            <h2>People I can go to</h2>
            {content.data?.trusted_adults.length ? (
              <div className="row">
                {content.data.trusted_adults.map((name) => (
                  <span className="pill" key={name}>
                    {name}
                  </span>
                ))}
              </div>
            ) : (
              <p className="muted">
                Your caregiver can add the trusted adults you can talk with.
              </p>
            )}
            <p>When you need help right now, find a trusted adult nearby.</p>
          </section>
          <ContextualHelp onDisplay={showWords} onSave={() => setPhraseRevision((value) => value + 1)} />
          <SocialStoryPlayer />
          <Communication refreshKey={phraseRevision} />
        </div>
      )}
    </>
  );
}

export function GoalsRewards({ onAward }: { onAward: () => void }) {
  const requestKeys = useRef(new Map<string, string>());
  const goals = useResource<{
    items: {
      id: string;
      title: string;
      target: number;
      current: number;
      progress_source?: string;
      progress_note?: string;
      progress_date?: string | null;
      unit: string;
      kind: string;
    }[];
  }>("/goals");
  const wallet = useResource<Points>("/wallet");
  const rewards = useResource<{
    items: { id: string; title: string; points: number }[];
    requests: { id: string; title: string; points: number; status: string }[];
  }>("/rewards");
  const action = useAction();
  const [message, setMessage] = useState("");
  return (
    <>
      <PageHeading eyebrow="Goals & Rewards" title="Small steps add up.">
        Keep your goals in sight, and choose something to look forward to.
      </PageHeading>
      <ErrorBox
        message={goals.error || wallet.error || rewards.error || action.error}
      />
      {message && <Status>{message}</Status>}
      <div className="stack">
        <div className="panel row spread">
          <div className="row">
            <Trophy size={28} />
            <div>
              <h2>{wallet.data?.available ?? "—"} points available</h2>
              <p className="muted">
                {wallet.data?.balance ?? "—"} total ·{" "}
                {wallet.data?.reserved ?? "—"} held for reward requests
              </p>
            </div>
          </div>
          <small>One shared wallet for your activities</small>
        </div>
        <Wishlist
          points={wallet.data}
          onChange={() => {
            rewards.refresh();
            wallet.refresh();
            onAward();
          }}
        />
        <section>
          <div className="section-heading">
            <h2>My goals</h2>
          </div>
          {goals.data?.items.length ? (
            <div className="grid-two">
              {goals.data.items.map((goal) => (
                <article className="panel" key={goal.id}>
                  <span className="pill">{humanize(goal.kind)}</span>
                  <h3 style={{ marginTop: 12 }}>{goal.title}</h3>
                  <p className="muted">
                    {goal.current} of {goal.target} {goal.unit}
                    {goal.progress_source === "caregiver_recorded"
                      ? " · caregiver recorded"
                      : " · recorded progress"}
                  </p>
                  {goal.progress_note && (
                    <p className="muted">{goal.progress_note}</p>
                  )}
                  {goal.progress_date && (
                    <small>Source date: {goal.progress_date}</small>
                  )}
                  <div
                    className="goal-track"
                    role="progressbar"
                    aria-label={goal.title}
                    aria-valuenow={Math.min(goal.current, goal.target)}
                    aria-valuemin={0}
                    aria-valuemax={goal.target}
                  >
                    <div
                      className="goal-fill"
                      style={{
                        width: `${goal.target > 0 ? Math.min(100, (100 * goal.current) / goal.target) : 0}%`,
                      }}
                    />
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <Empty title="Make a goal your own">
              Your caregiver can help add a goal for something you want to
              practice.
            </Empty>
          )}
        </section>
        <section>
          <div className="section-heading">
            <h2>Something to look forward to</h2>
          </div>
          {rewards.data?.items.length ? (
            <div className="grid-three">
              {rewards.data.items.map((reward) => (
                <article className="panel catalog-card" key={reward.id}>
                  <Trophy size={24} />
                  <h3>{reward.title}</h3>
                  <span className="pill">{reward.points} points</span>
                  <button
                    className="btn secondary"
                    disabled={action.busy}
                    onClick={async () => {
                      if (!requestKeys.current.has(reward.id))
                        requestKeys.current.set(reward.id, crypto.randomUUID());
                      const value = await action.run(() =>
                        api(`/rewards/${reward.id}/request`, {
                          method: "POST",
                          body: JSON.stringify({
                            request_key: requestKeys.current.get(reward.id),
                          }),
                        }),
                      );
                      if (value) {
                        requestKeys.current.delete(reward.id);
                        setMessage(
                          "Your reward request is with your caregiver. The points are held until a decision.",
                        );
                        rewards.refresh();
                        wallet.refresh();
                        onAward();
                      }
                    }}
                  >
                    Request this reward
                  </button>
                </article>
              ))}
            </div>
          ) : (
            <Empty title="Your reward shelf">
              Your caregiver can add rewards that matter to you.
            </Empty>
          )}
        </section>
        {!!rewards.data?.requests.length && (
          <section className="panel stack">
            <h2>My requests</h2>
            {rewards.data.requests.map((request) => (
              <div className="row spread" key={request.id}>
                <span>
                  {request.title} · {request.points} points
                </span>
                <span className="pill">{humanize(request.status)}</span>
              </div>
            ))}
          </section>
        )}
      </div>
    </>
  );
}

function ApprovedMoneySummary() {
  const content = useResource<{
    items: {
      id: string;
      title: string;
      summary: string;
      purpose: string;
      balance?: { amount: string; currency: string; as_of: string };
    }[];
  }>("/money/summary");
  return (
    <div className="stack" style={{ marginBottom: 24 }}>
      <ErrorBox message={content.error} />
      {content.data?.items.map((item) => (
        <article className="panel stack" key={item.id}>
          <span className="pill">
            Family-approved summary · {humanize(item.purpose)}
          </span>
          <h3>{item.title}</h3>
          <p>{item.summary}</p>
          {item.balance && (
            <p>
              {item.balance.currency} {item.balance.amount}
              <br />
              <small>
                Caregiver-verified balance as of {item.balance.as_of}
              </small>
            </p>
          )}
        </article>
      ))}
    </div>
  );
}
