"use client";
import { useState } from "react";
import {
  api,
  jsonBody,
  type Child,
  type Household,
  type Session,
} from "@curious-relay/api-client";
import { Check, Plus, ShieldCheck } from "lucide-react";
import type {
  CoachProgress,
  Cue,
  GenericItem,
  Lesson,
  ReviewItem,
} from "@/lib/types";
import TranscriptPlayer from "./TranscriptPlayer";
import MoneyPlanning from "./MoneyPlanning";
import MemoryPreferences from "./MemoryPreferences";
import EvidenceReview from "./EvidenceReview";
import FamilyPersonalization from "./FamilyPersonalization";
import JournalPhotos from "./JournalPhotos";
import { WishlistReview, WalletCorrection } from "./Wishlist";
import { CommunicationReview } from "./Communication";
import CoachPreferences from "./CoachPreferences";
import CatalogStudio from "./CatalogStudio";
import DeveloperTools from "./DeveloperTools";
import LifecycleConsole from "./LifecycleConsole";
import { en } from "@/lib/strings";
import {
  Empty,
  ErrorBox,
  Loading,
  PageHeading,
  Status,
  formatDate,
  humanize,
  useAction,
  useResource,
} from "./ui";

import { usePathname } from "next/navigation";
import {
  parentSections,
  currentParentRoute,
  toolAllowed,
  toolLabels,
  parentPath,
} from "@/lib/navigation";
import { markSaved } from "@/lib/draft-navigation";
import ChildContext from "./parent/ChildContext";
import ParentOverview, { ChildPreview } from "./parent/ParentOverview";
import AdultInvitations from "./auth/AdultInvitations";
import AgentProposal from "./AgentProposal";
import WorkflowStudio from "./WorkflowStudio";
import SupervisorStudio from "./SupervisorStudio";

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
];
export default function Caregiver({
  session,
  onChild,
  onRefresh,
  onReauth,
}: {
  session: Session;
  onChild: (id: string) => Promise<void>;
  onRefresh: () => void;
  onReauth: () => void;
}) {
  const pathname = usePathname();
  const route = currentParentRoute(pathname, window.location.search);
  const [editChild, setEditChild] = useState<Child | null | undefined>(
    undefined,
  );
  const permissions = session.principal.permissions;
  const can = (...values: string[]) =>
    permissions.includes("*") || values.some((v) => permissions.includes(v));
  const group = Object.hasOwn(parentSections, route.section)
    ? parentSections[route.section]
    : null;
  const selected =
    session.children.find((item) => item.id === route.childId) ||
    (!route.childId && route.section !== "overview"
      ? session.children[0]
      : undefined);
  if (route.childId && !selected)
    return (
      <Empty title="Child profile unavailable">
        Choose a child from your family’s Overview.
      </Empty>
    );
  const tools = group?.tools.filter((tool) => toolAllowed(session, tool)) || [];
  const tab = route.tool || tools[0];
  if (!group || !tab || !tools.some((item) => item === tab))
    return (
      <Empty title="Section unavailable">
        Return to Overview to see your available activities.
      </Empty>
    );
  const childrenProfiles = selected ? [selected] : [];
  return (
    <>
      <PageHeading
        eyebrow={session.household.display_name}
        title={group.label}
        action={
          <button className="btn secondary" onClick={onReauth}>
            <ShieldCheck size={17} />
            Verify access
          </button>
        }
      >
        {route.section === "overview"
          ? "Choose a space or review what needs your attention."
          : undefined}
      </PageHeading>
      <div data-navigation-control>
        <ChildContext
          childrenProfiles={session.children}
          allChildren={route.section === "overview"}
          value={selected?.id || ""}
          onChange={(id) =>
            window.location.assign(parentPath(route.section, id, route.tool))
          }
        />
      </div>
      {tools.length > 1 && (
        <nav className="tabs" aria-label={group.label + " tools"}>
          {tools
            .filter((tool) => tool !== "preview" || selected)
            .map((tool) => (
              <a
                key={tool}
                className={`tab ${tab === tool ? "active" : ""}`}
                aria-current={tab === tool ? "page" : undefined}
                href={parentPath(route.section, selected?.id, tool)}
              >
                {toolLabels[tool]}
              </a>
            ))}
        </nav>
      )}
      {tab === "home" && (
        <ParentOverview
          session={session}
          child={selected}
          onChild={onChild}
          onRefresh={onRefresh}
        />
      )}
      {tab === "preview" && selected && (
        <ChildPreview child={selected} session={session} />
      )}
      {tab === "adults" && <AdultInvitations session={session} />}
      {tab === "family" && (
        <AgentProposal kind="planner" childId={selected?.id} />
      )}
      {tab === "family" && selected && (session.principal.permissions.includes("*") ||
        (["content:approve", "approve_content"].some(permission => session.principal.permissions.includes(permission)) &&
        ["settings:manage", "manage_settings"].some(permission => session.principal.permissions.includes(permission)))) && <><SupervisorStudio key={`supervisor-${selected.id}`} childId={selected.id} timezone={session.household.timezone} /><WorkflowStudio key={selected.id} childId={selected.id} /></>}
      {tab === "catalog" && (
        <AgentProposal kind="curator" childId={selected?.id} />
      )}
      {tab === "profiles" &&
        (editChild !== undefined ? (
          <ProfileForm
            key={editChild?.id || "new"}
            child={editChild}
            onDone={() => {
              setEditChild(undefined);
              onRefresh();
            }}
          />
        ) : (
          <section className="stack">
            <div className="row spread">
              <h2>Child profiles</h2>
              <button className="btn" onClick={() => setEditChild(null)}>
                <Plus size={17} />
                Add a profile
              </button>
            </div>
            <div className="grid-two">
              {childrenProfiles.map((child) => (
                <article className="panel stack" key={child.id}>
                  <h3>{child.display_name}</h3>
                  <p className="muted">
                    Age range: {child.age_range}
                    <br />
                    Reading accessibility: {child.reading_level}
                  </p>
                  <div className="row">
                    {child.interests.map((interest) => (
                      <span className="pill" key={interest}>
                        {interest}
                      </span>
                    ))}
                  </div>
                  <button
                    className="btn secondary"
                    onClick={() => setEditChild(child)}
                  >
                    Edit profile
                  </button>
                </article>
              ))}
            </div>
          </section>
        ))}
      {tab === "review" && <ContentReview />}
      {tab === "coach-preferences" && (
        <CoachPreferences childrenProfiles={childrenProfiles} />
      )}
      {tab === "coach-preferences" &&
        selected &&
        can("settings:manage", "manage_settings") &&
        selected.modules.routines !== false &&
        session.household.modules?.routines !== false &&
        (["reading", "soccer"] as const)
          .filter(
            (kind) =>
              selected.modules[kind] !== false &&
              session.household.modules?.[kind] !== false,
          )
          .map((kind) => (
            <details className="panel" key={kind}>
              <summary>
                {kind === "reading" ? "Reading" : "Soccer"} practice suggestion
              </summary>
              <AgentProposal kind={kind} childId={selected.id} />
            </details>
          ))}
      {tab === "catalog" && <CatalogStudio session={session} />}
      {tab === "developer" && <DeveloperTools />}
      {tab === "data" && <LifecycleConsole />}
      {tab === "communication" && (
        <CommunicationReview childrenProfiles={childrenProfiles} />
      )}
      {tab === "evidence" && (
        <EvidenceReview childrenProfiles={childrenProfiles} />
      )}
      {tab === "memory" && (
        <MemoryPreferences childrenProfiles={childrenProfiles} />
      )}
      {tab === "progress" && (
        <CaregiverProgress childrenProfiles={childrenProfiles} />
      )}
      {tab === "approvals" && (
        <div className="stack">
          <Approvals
            childId={selected?.id}
            practicesAllowed={can("confirm_practice")}
            rewardsAllowed={can("rewards:approve", "approve_rewards")}
          />
          {can("rewards:approve", "approve_rewards") && (
            <>
              <WishlistReview childrenProfiles={childrenProfiles} />
              <WalletCorrection childrenProfiles={childrenProfiles} />
            </>
          )}
        </div>
      )}
      {(tab === "family" || tab === "activities") && (
        <FamilyItems
          childrenProfiles={childrenProfiles}
          library={tab === "activities"}
        />
      )}{" "}
      {tab === "settings" && (
        <HouseholdSettings
          household={session.household}
          onRefresh={onRefresh}
          exportAllowed={
            can("data:export", "export_data") &&
            can("journals:read", "view_journals") &&
            can("finance:manage")
          }
        />
      )}{" "}
      {tab === "journals" && (
        <JournalReview
          childrenProfiles={childrenProfiles}
          canDelete={can("data:delete", "delete_data")}
        />
      )}{" "}
      {tab === "finance" && (
        <Finance
          currency={session.household.currency}
          childrenProfiles={childrenProfiles}
        />
      )}
    </>
  );
}

function ProfileForm({
  child,
  onDone,
}: {
  child: Child | null;
  onDone: () => void;
}) {
  const [name, setName] = useState(child?.display_name || "");
  const [age, setAge] = useState(child?.age_range || "8–10");
  const [reading, setReading] = useState(
    child?.reading_level || "caregiver to configure",
  );
  const [interests, setInterests] = useState(child?.interests.join(", ") || "");
  const [enabled, setEnabled] = useState<Record<string, boolean>>(
    child?.modules ||
      Object.fromEntries(modules.map((name) => [name, name !== "money"])),
  );
  const [personalization, setPersonalization] = useState<
    Record<string, unknown>
  >(child?.preferences || {});
  const [voice, setVoice] = useState(child?.preferences.voice_enabled === true);
  const [textSize, setTextSize] = useState(
    String(child?.preferences.text_size || "standard"),
  );
  const [theme, setTheme] = useState(
    String(child?.preferences.theme || "vivid"),
  );
  const action = useAction();
  return (
    <form
      className="panel stack"
      onSubmit={async (event) => {
        event.preventDefault();
        const value = await action.run(() =>
          api(child ? `/children/${child.id}` : "/children", {
            method: child ? "PATCH" : "POST",
            body: JSON.stringify({
              display_name: name,
              age_range: age,
              reading_level: reading,
              interests: interests
                .split(",")
                .map((v) => v.trim())
                .filter(Boolean),
              modules: enabled,
              preferences: {
                ...personalization,
                voice_enabled: voice,
                text_size: textSize,
                theme,
              },
            }),
          }),
        );
        if (value) onDone();
      }}
    >
      <h2>
        {child
          ? `Edit ${child.display_name}’s profile`
          : "A space of their own"}
      </h2>
      <ErrorBox message={action.error} />
      <div className="grid-two">
        <div className="field">
          <label htmlFor="profile-name">Display name</label>
          <input
            id="profile-name"
            required
            maxLength={100}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor="profile-age">Age range for suitable topics</label>
          <input
            id="profile-age"
            value={age}
            onChange={(e) => setAge(e.target.value)}
            placeholder="For example, 8–10"
          />
        </div>
        <div className="field">
          <label htmlFor="profile-reading">Reading accessibility</label>
          <input
            id="profile-reading"
            value={reading}
            onChange={(e) => setReading(e.target.value)}
            placeholder="For example, short paragraphs"
          />
          <small>Set this separately from age.</small>
        </div>
        <div className="field">
          <label htmlFor="profile-interests">Chosen interests</label>
          <input
            id="profile-interests"
            value={interests}
            onChange={(e) => setInterests(e.target.value)}
            placeholder="Space, music, making things"
          />
          <small>
            Separate interests with commas. Journals are never used to infer
            these.
          </small>
        </div>
        <div className="field">
          <label htmlFor="profile-text">Text size</label>
          <select
            id="profile-text"
            value={textSize}
            onChange={(e) => setTextSize(e.target.value)}
          >
            <option value="standard">Standard</option>
            <option value="large">Large</option>
          </select>
        </div>
        <div className="field">
          <label htmlFor="profile-theme">Visual density</label>
          <select
            id="profile-theme"
            value={theme}
            onChange={(e) => setTheme(e.target.value)}
          >
            <option value="quiet">Quiet</option>
            {theme === "illustrated" && (
              <option value="illustrated">Vivid (existing preference)</option>
            )}
            <option value="vivid">Vivid</option>
          </select>
        </div>
      </div>
      <FamilyPersonalization
        preferences={personalization}
        onChange={setPersonalization}
        name={name}
        enabled={enabled}
      />
      <fieldset>
        <legend>Enabled activities</legend>
        <div className="grid-three">
          {modules.map((module) => (
            <label className="checkbox" key={module}>
              <input
                type="checkbox"
                checked={enabled[module] ?? module !== "money"}
                onChange={(e) =>
                  setEnabled((value) => ({
                    ...value,
                    [module]: e.target.checked,
                  }))
                }
              />
              {humanize(module)}
            </label>
          ))}
        </div>
      </fieldset>
      <div className="subtle-card">
        <label className="checkbox">
          <input
            type="checkbox"
            checked={voice}
            onChange={(e) => setVoice(e.target.checked)}
          />
          Allow local journal speech processing
        </label>
        <p className="muted">
          When the local speech service is available, recordings can become
          editable text. The child reviews the words and explicitly saves an
          entry. External child-data processing is disabled. Authorized
          caregivers can read saved entries.
        </p>
      </div>
      <div className="row">
        <button className="btn" disabled={action.busy} type="submit">
          Save profile
        </button>
        <button className="btn secondary" type="button" onClick={onDone}>
          Back to profiles
        </button>
      </div>
    </form>
  );
}
function HouseholdSettings({
  household,
  onRefresh,
  exportAllowed,
}: {
  household: Household;
  onRefresh: () => void;
  exportAllowed: boolean;
}) {
  const [name, setName] = useState(household.display_name);
  const [zone, setZone] = useState(household.timezone);
  const [region, setRegion] = useState(household.region);
  const [currency, setCurrency] = useState(household.currency);
  const [moduleSettings, setModuleSettings] = useState<Record<string, boolean>>(
    household.modules ||
      Object.fromEntries(modules.map((name) => [name, name !== "money"])),
  );
  const [saved, setSaved] = useState(false);
  const action = useAction();
  return (
    <form
      className="panel stack"
      onSubmit={async (e) => {
        e.preventDefault();
        const form = e.currentTarget;
        const value = await action.run(() =>
          api("/settings", {
            method: "PATCH",
            body: JSON.stringify({
              display_name: name,
              timezone: zone,
              region,
              currency,
              language: "en",
              modules: moduleSettings,
            }),
          }),
        );
        if (value) {
          markSaved(form);
          setSaved(true);
          onRefresh();
        }
      }}
    >
      <h2>Make the academy yours</h2>
      <ErrorBox message={action.error} />
      {saved && <Status>Household settings saved.</Status>}
      <div className="grid-two">
        <div className="field">
          <label htmlFor="brand-name">Academy display name</label>
          <input
            id="brand-name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
          />
        </div>
        <div className="field">
          <label htmlFor="timezone">Household time zone</label>
          <input
            id="timezone"
            value={zone}
            onChange={(e) => setZone(e.target.value)}
            required
          />
          <small>For example, America/New_York.</small>
        </div>
        <div className="field">
          <label htmlFor="region">Region</label>
          <input
            id="region"
            value={region}
            onChange={(e) => setRegion(e.target.value)}
            required
          />
        </div>
        <div className="field">
          <label htmlFor="currency">Currency code</label>
          <input
            id="currency"
            maxLength={3}
            pattern="[A-Z]{3}"
            value={currency}
            onChange={(e) => setCurrency(e.target.value.toUpperCase())}
            required
          />
        </div>
      </div>
      <p className="muted">
        Interface language: English. Other translations are not available yet.
      </p>
      <fieldset>
        <legend>Activities available in this household</legend>
        <div className="grid-three">
          {modules.map((module) => (
            <label className="checkbox" key={module}>
              <input
                type="checkbox"
                checked={moduleSettings[module] ?? module !== "money"}
                onChange={(e) =>
                  setModuleSettings((value) => ({
                    ...value,
                    [module]: e.target.checked,
                  }))
                }
              />
              {humanize(module)}
            </label>
          ))}
        </div>
        <small>
          Each child’s profile also needs to enable an activity. Money learning
          is optional.
        </small>
      </fieldset>
      <div>
        <button className="btn" disabled={action.busy}>
          Save settings
        </button>
      </div>
      {exportAllowed && (
        <div className="subtle-card stack">
          <h3>Your household records</h3>
          <p className="muted">
            Download an authorized private export of household records,
            including saved journal and financial records. Keep the downloaded
            file somewhere private. Media files are delivered separately.
          </p>
          <div>
            <button
              type="button"
              className="btn secondary"
              disabled={action.busy}
              onClick={async () => {
                const value = await action.run(() =>
                  api<Record<string, unknown>>("/caregiver/export"),
                );
                if (!value) return;
                const url = URL.createObjectURL(
                  new Blob([JSON.stringify(value, null, 2)], {
                    type: "application/json",
                  }),
                );
                const link = document.createElement("a");
                link.href = url;
                link.download = `curious-relay-export-${new Date().toISOString().slice(0, 10)}.json`;
                link.click();
                window.setTimeout(() => URL.revokeObjectURL(url), 1000);
              }}
            >
              Download private export
            </button>
          </div>
        </div>
      )}
    </form>
  );
}

function ReviewPayload({ payload }: { payload: Record<string, unknown> }) {
  return (
    <div className="review-payload">
      <dl>
        {Object.entries(payload).map(([key, value]) => (
          <div key={key}>
            <dt>{humanize(key)}</dt>
            <dd>
              {typeof value === "string" || typeof value === "number" ? (
                String(value)
              ) : (
                <pre>{JSON.stringify(value, null, 2)}</pre>
              )}
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
function ReviewCard({
  item,
  onRefresh,
  lesson,
}: {
  item: ReviewItem;
  onRefresh: () => void;
  lesson?: Lesson;
}) {
  const [reviewed, setReviewed] = useState(false);
  const [edit, setEdit] = useState(false);
  const [cues, setCues] = useState<Cue[]>(
    Array.isArray(item.payload.cues) ? (item.payload.cues as Cue[]) : [],
  );
  const action = useAction();
  return (
    <article className="panel stack">
      <div className="row spread">
        <div>
          <span className="pill">
            {humanize(item.kind)} · version {item.version}
          </span>
          <h3 style={{ marginTop: 10 }}>{item.title}</h3>
        </div>
        <span className="pill">{humanize(item.status)}</span>
      </div>
      <ReviewPayload payload={item.payload} />
      {lesson && <TranscriptPlayer lesson={lesson} />}
      <ErrorBox message={action.error} />
      {cues.length > 0 && (
        <>
          <button className="btn secondary" onClick={() => setEdit(!edit)}>
            {edit ? "Close cue editor" : "Correct transcript cues"}
          </button>
          {edit && (
            <div className="stack">
              {cues.map((cue, index) => (
                <div className="subtle-card stack" key={cue.id}>
                  <div className="grid-two">
                    <div className="field">
                      <label htmlFor={`cue-start-${item.id}-${index}`}>
                        Start (milliseconds)
                      </label>
                      <input
                        id={`cue-start-${item.id}-${index}`}
                        type="number"
                        min={0}
                        value={cue.start_ms}
                        onChange={(e) =>
                          setCues((v) =>
                            v.map((c, i) =>
                              i === index
                                ? { ...c, start_ms: Number(e.target.value) }
                                : c,
                            ),
                          )
                        }
                      />
                    </div>
                    <div className="field">
                      <label htmlFor={`cue-end-${item.id}-${index}`}>
                        End (milliseconds)
                      </label>
                      <input
                        id={`cue-end-${item.id}-${index}`}
                        type="number"
                        min={0}
                        value={cue.end_ms}
                        onChange={(e) =>
                          setCues((v) =>
                            v.map((c, i) =>
                              i === index
                                ? { ...c, end_ms: Number(e.target.value) }
                                : c,
                            ),
                          )
                        }
                      />
                    </div>
                  </div>
                  <div className="field">
                    <label htmlFor={`cue-text-${item.id}-${index}`}>
                      Words in this cue
                    </label>
                    <textarea
                      id={`cue-text-${item.id}-${index}`}
                      value={cue.text}
                      onChange={(e) =>
                        setCues((v) =>
                          v.map((c, i) =>
                            i === index ? { ...c, text: e.target.value } : c,
                          ),
                        )
                      }
                    />
                  </div>
                </div>
              ))}
              <button
                className="btn"
                disabled={action.busy}
                onClick={async () => {
                  const version = item.transcript_version_id || item.id;
                  if (typeof version !== "string") {
                    action.setError(
                      "This review item has no transcript version. Reopen its lesson before editing.",
                    );
                    return;
                  }
                  const lessonId =
                    item.lesson_id || item.canonical_id || lesson?.id;
                  if (!lessonId) {
                    action.setError(
                      "Reload this lesson before editing its transcript.",
                    );
                    return;
                  }
                  const value = await action.run(() =>
                    api(`/caregiver/lessons/${lessonId}/transcript`, {
                      method: "PATCH",
                      body: JSON.stringify({
                        expected_version_id: version,
                        cues,
                      }),
                    }),
                  );
                  if (value) onRefresh();
                }}
              >
                Save as a new review version
              </button>
            </div>
          )}
        </>
      )}
      <label className="checkbox">
        <input
          type="checkbox"
          checked={reviewed}
          onChange={(e) => setReviewed(e.target.checked)}
        />
        I have reviewed this exact version for suitability and accuracy.
      </label>
      <div className="row">
        <button
          className="btn"
          disabled={!reviewed || action.busy}
          onClick={async () => {
            const value = await action.run(() =>
              api(`/caregiver/review/${item.id}/approve`, {
                method: "POST",
                body: JSON.stringify({ payload_hash: item.payload_hash }),
              }),
            );
            if (value) onRefresh();
          }}
        >
          <Check size={17} />
          Approve this version
        </button>
        <button
          className="btn secondary"
          disabled={action.busy}
          onClick={async () => {
            const value = await action.run(() =>
              api(`/caregiver/review/${item.id}/reject`, {
                method: "POST",
                body: JSON.stringify({ payload_hash: item.payload_hash }),
              }),
            );
            if (value) onRefresh();
          }}
        >
          Reject this version
        </button>
      </div>
    </article>
  );
}
function ContentReview() {
  const resource = new URLSearchParams(window.location.search).get("resource");
  const content = useResource<{ items: ReviewItem[] }>("/caregiver/review");
  const [importing, setImporting] = useState(false);
  const lessons = useResource<{ items: Lesson[] }>("/lessons");
  const refresh = () => {
    content.refresh();
    lessons.refresh();
  };
  return (
    <div className="stack">
      <div className="row spread">
        <h2>Reviewed content, exact versions</h2>
        <button
          className="btn secondary"
          onClick={() => setImporting(!importing)}
        >
          <Plus size={18} />
          Add authorized lesson
        </button>
      </div>
      <p className="muted">
        Approval applies to the content and media version shown. Changes require
        another review before a real child can use them.
      </p>
      <ErrorBox message={content.error} />
      {importing && (
        <LessonImport
          onDone={() => {
            refresh();
            setImporting(false);
          }}
        />
      )}
      {content.loading ? (
        <Loading />
      ) : content.data?.items.length ? (
        content.data.items
          .filter((item) => !resource || item.id === resource)
          .map((item) => (
            <ReviewCard
              key={`${item.id}:${item.payload_hash}`}
              item={item}
              onRefresh={refresh}
              lesson={lessons.data?.items.find(
                (lesson) => lesson.transcript_version_id === item.id,
              )}
            />
          ))
      ) : (
        <Empty title="Review queue is clear">
          New content and transcript revisions appear here before publication.
        </Empty>
      )}
    </div>
  );
}
function LessonImport({ onDone }: { onDone: () => void }) {
  const [type, setType] = useState("captions");
  const action = useAction();
  return (
    <form
      className="panel stack"
      onSubmit={async (e) => {
        e.preventDefault();
        const data = new FormData(e.currentTarget);
        const value = await action.run(() =>
          api(
            type === "media"
              ? "/caregiver/lessons/media"
              : "/caregiver/lessons/import",
            { method: "POST", body: data },
          ),
        );
        if (value) onDone();
      }}
    >
      <h3>Add a lesson you are authorized to use</h3>
      <ErrorBox message={action.error} />
      <div className="field">
        <label htmlFor="lesson-kind">Source</label>
        <select
          id="lesson-kind"
          value={type}
          onChange={(e) => setType(e.target.value)}
        >
          <option value="captions">
            Authorized caption or transcript file
          </option>
          <option value="media">
            Owned or licensed audio/video for local transcription
          </option>
        </select>
      </div>
      <div className="grid-two">
        <div className="field">
          <label htmlFor="lesson-title">Lesson title</label>
          <input id="lesson-title" name="title" required />
        </div>
        <div className="field">
          <label htmlFor="lesson-rights">Rights and permitted use</label>
          <input
            id="lesson-rights"
            name="rights_basis"
            required
            placeholder="Describe ownership or the license"
          />
        </div>
        {type === "captions" && (
          <>
            <div className="field">
              <label htmlFor="lesson-format">Transcript format</label>
              <select id="lesson-format" name="format">
                <option value="vtt">WebVTT</option>
                <option value="srt">SRT</option>
                <option value="txt">Untimed plain text</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="lesson-duration">
                Matching media duration (milliseconds)
              </label>
              <input
                id="lesson-duration"
                name="duration_ms"
                type="number"
                min="1"
                required
              />
            </div>
            <div className="field">
              <label htmlFor="lesson-media">
                Protected media ID (optional)
              </label>
              <input id="lesson-media" name="media_id" />
            </div>
            <div className="field">
              <label htmlFor="lesson-youtube">
                Authorized YouTube video ID (optional)
              </label>
              <input id="lesson-youtube" name="provider_id" />
            </div>
          </>
        )}
      </div>
      <div className="field">
        <label htmlFor="lesson-file">
          {type === "media"
            ? "Audio or video file"
            : "Caption or transcript file"}
        </label>
        <input
          id="lesson-file"
          type="file"
          name="file"
          accept={type === "media" ? "audio/*,video/*" : ".vtt,.srt,.txt"}
          required
        />
      </div>
      <p className="muted">
        Only upload media you have permission to process and display.
        Transcription output remains unapproved until reviewed. Plain text stays
        unsynchronized.
      </p>
      <div>
        <button className="btn" disabled={action.busy}>
          {action.busy ? "Submitting…" : "Add to review"}
        </button>
      </div>
    </form>
  );
}

function Approvals({
  childId,
  practicesAllowed,
  rewardsAllowed,
}: {
  childId?: string;
  practicesAllowed: boolean;
  rewardsAllowed: boolean;
}) {
  const resource = new URLSearchParams(window.location.search).get("resource");
  const practices = useResource<{
    items: {
      id: string;
      child_id: string;
      child_name: string;
      drill_title: string;
      duration_minutes: number;
      status: string;
      created_at: string;
    }[];
  }>(practicesAllowed ? "/caregiver/practices" : null);
  const rewards = useResource<{
    requests: {
      id: string;
      child_id: string;
      title: string;
      points: number;
      status: string;
    }[];
  }>(rewardsAllowed ? "/caregiver/rewards" : null);
  const matches = (item: { child_id: string; id: string }) =>
    (!childId || item.child_id === childId) &&
    (!resource || item.id === resource);
  const practiceRows = practices.data?.items.filter(matches) || [];
  const rewardRows = rewards.data?.requests.filter(matches) || [];
  const action = useAction();
  return (
    <div className="stack">
      <ErrorBox message={practices.error || rewards.error || action.error} />
      {practicesAllowed && (
        <>
          <h2>Physical practice confirmations</h2>
          <p className="muted">
            Confirm practice you observed or have checked with the child.
            Confirmation records participation, not mastery.
          </p>
          {practices.loading ? (
            <Loading />
          ) : practiceRows.length ? (
            practiceRows.map((item) => (
              <article className="panel row spread" key={item.id}>
                <div>
                  <h3>{item.drill_title}</h3>
                  <p className="muted">
                    {item.child_name} · {item.duration_minutes} minutes ·{" "}
                    {formatDate(item.created_at)}
                  </p>
                </div>
                {item.status === "pending" ? (
                  <button
                    className="btn"
                    disabled={action.busy}
                    onClick={async () => {
                      const value = await action.run(() =>
                        api(`/caregiver/practices/${item.id}/confirm`, {
                          method: "POST",
                          body: "{}",
                        }),
                      );
                      if (value) practices.refresh();
                    }}
                  >
                    Confirm physical practice
                  </button>
                ) : (
                  <span className="pill">{humanize(item.status)}</span>
                )}
              </article>
            ))
          ) : (
            <Empty title="No practice waiting">
              Soccer practice requests will appear here for your confirmation.
            </Empty>
          )}
        </>
      )}
      {rewardsAllowed && (
        <>
          <h2>Reward requests</h2>
          {rewardRows.length ? (
            rewardRows.map((item) => (
              <article key={item.id} className="panel stack">
                <h3>{item.title}</h3>
                <span className="pill">
                  {item.points} points · {humanize(item.status)}
                </span>
                <div className="row">
                  {(item.status === "requested"
                    ? ["approve", "reject", "cancel"]
                    : item.status === "approved"
                      ? ["cancel", "fulfill"]
                      : []
                  ).map((decision) => (
                    <button
                      className="btn secondary"
                      key={decision}
                      disabled={action.busy}
                      onClick={async () => {
                        const value = await action.run(() =>
                          api(`/caregiver/rewards/${item.id}/decision`, {
                            method: "POST",
                            body: JSON.stringify({ action: decision }),
                          }),
                        );
                        if (value) rewards.refresh();
                      }}
                    >
                      {humanize(decision)}
                    </button>
                  ))}
                </div>
              </article>
            ))
          ) : (
            <Empty title="No reward requests">
              Points are reserved when a child requests a reward and settled by
              the reward service.
            </Empty>
          )}
        </>
      )}
    </div>
  );
}

function FamilyItems({
  childrenProfiles,
  library,
}: {
  childrenProfiles: Child[];
  library: boolean;
}) {
  const options = library
    ? [
        ["phrase", "Help & Talk phrase"],
        ["project", "Making project"],
        ["discovery", "Approved discovery"],
        ["game", "Approved game"],
        ["sports", "Dated sports update"],
        ["money_lesson", "Money learning example"],
      ]
    : [
        ["routine", "Daily routine"],
        ["reward", "Reward"],
        ["goal", "Goal"],
      ];
  const params = new URLSearchParams(window.location.search);
  const resource = params.get("resource");
  const [kind, setKind] = useState(
    options.find(([id]) => id === params.get("kind"))?.[0] || options[0][0],
  );
  const [child, setChild] = useState(childrenProfiles[0]?.id || "");
  const [title, setTitle] = useState("");
  const [details, setDetails] = useState("");
  const [points, setPoints] = useState(5);
  const [target, setTarget] = useState(5);
  const [current, setCurrent] = useState(0);
  const [progressNote, setProgressNote] = useState("");
  const [progressDate, setProgressDate] = useState("");
  const [message, setMessage] = useState("");
  const [editing, setEditing] = useState<GenericItem | null>(null);
  const [url, setUrl] = useState("");
  const [unit, setUnit] = useState("practices");
  const [sourceDate, setSourceDate] = useState("");
  const [provenance, setProvenance] = useState("");
  const [materials, setMaterials] = useState("");
  const [steps, setSteps] = useState("");
  const [startHour, setStartHour] = useState(8);
  const [endHour, setEndHour] = useState(19);
  const [reviewed, setReviewed] = useState(false);
  const [reminderTime, setReminderTime] = useState("");
  const [weekdays, setWeekdays] = useState<number[]>([0, 1, 2, 3, 4, 5, 6]);
  const requiresReview = [
    "project",
    "discovery",
    "game",
    "sports",
    "money_lesson",
  ].includes(kind);
  const content = useResource<{ items: GenericItem[] }>(
    `/caregiver/items?kind=${kind}`,
  );
  const action = useAction();
  return (
    <div className="stack">
      {kind === "routine" && (
        <RoutineTemplates
          key={child}
          childId={child}
          onApplied={() => {
            content.refresh();
            setMessage(
              "Template added; existing customized tasks were preserved.",
            );
          }}
        />
      )}
      <form
        className="panel stack"
        onSubmit={async (event) => {
          event.preventDefault();
          const form = event.currentTarget;
          const payload = {
            ...editing?.payload,
            description: details,
            text: details,
            points,
            target,
            unit,
            kind: "general",
            ...(kind === "goal"
              ? {
                  current,
                  progress_note: progressNote,
                  progress_date: progressDate || null,
                  progress_source: "caregiver_recorded",
                }
              : {}),
            ...(url ? { url } : {}),
            ...(sourceDate ? { source_date: sourceDate } : {}),
            ...(requiresReview
              ? {
                  provenance,
                  materials: materials.split("\n").filter(Boolean),
                  steps: steps.split("\n").filter(Boolean),
                }
              : {}),
            ...(kind === "game" ? { allowed_hours: [startHour, endHour] } : {}),
            ...(kind === "routine"
              ? { reminder_time: reminderTime, weekdays }
              : {}),
          };
          const value = await action.run(() =>
            api(
              editing
                ? `/caregiver/items/${editing.id}`
                : kind === "goal"
                  ? "/goals"
                  : "/caregiver/items",
              {
                method: editing ? "PATCH" : "POST",
                body: JSON.stringify(
                  editing
                    ? { title, payload }
                    : kind === "goal"
                      ? {
                          title,
                          target,
                          unit,
                          kind: "general",
                          current,
                          progress_note: progressNote,
                          progress_date: progressDate || null,
                          child_id: child,
                        }
                      : { kind, title, payload, child_id: child },
                ),
              },
            ),
          );
          if (value) {
            markSaved(form);
            setTitle("");
            setDetails("");
            setEditing(null);
            setUrl("");
            setSourceDate("");
            setCurrent(0);
            setProgressNote("");
            setProgressDate("");
            setReviewed(false);
            setMessage("Your family item was saved.");
            content.refresh();
          }
        }}
      >
        <h2>
          {library
            ? "Prepare a family activity"
            : "Build a rhythm that fits your family"}
        </h2>
        <ErrorBox message={action.error || content.error} />
        {message && <Status>{message}</Status>}
        <div className="grid-two">
          <div className="field">
            <label htmlFor="item-kind">What would you like to add?</label>
            <select
              id="item-kind"
              disabled={!!editing}
              value={kind}
              onChange={(e) => {
                setKind(e.target.value);
                setMessage("");
                setReviewed(false);
              }}
            >
              {options.map(([id, label]) => (
                <option key={id} value={id}>
                  {label}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="item-child">Child profile</label>
            <select
              id="item-child"
              disabled={!!editing}
              value={child}
              onChange={(e) => setChild(e.target.value)}
            >
              {childrenProfiles.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.display_name}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="item-title">{en.form.title}</label>
            <input
              id="item-title"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              required
            />
          </div>
          {kind === "goal" ? (
            <div className="field">
              <label htmlFor="item-target">Target</label>
              <input
                id="item-target"
                type="number"
                min="1"
                value={target}
                onChange={(e) => setTarget(Number(e.target.value))}
              />
            </div>
          ) : (
            <div className="field">
              <label htmlFor="item-points">Points</label>
              <input
                id="item-points"
                type="number"
                min="0"
                value={points}
                onChange={(e) => setPoints(Number(e.target.value))}
              />
            </div>
          )}
          {kind === "goal" && (
            <>
              <div className="field">
                <label htmlFor="item-current">Recorded progress</label>
                <input
                  id="item-current"
                  type="number"
                  min="0"
                  step="1"
                  value={current}
                  onChange={(e) => setCurrent(Number(e.target.value))}
                  required
                />
                <small>
                  Caregiver recorded. This number is not projected or
                  automatically counted.
                </small>
              </div>
              <div className="field">
                <label htmlFor="item-progress-note">
                  Progress source or note
                </label>
                <input
                  id="item-progress-note"
                  maxLength={1000}
                  value={progressNote}
                  onChange={(e) => setProgressNote(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="item-progress-date">
                  Progress source date (optional)
                </label>
                <input
                  id="item-progress-date"
                  type="date"
                  value={progressDate}
                  onChange={(e) => setProgressDate(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="item-unit">Goal unit</label>
                <input
                  id="item-unit"
                  value={unit}
                  onChange={(e) => setUnit(e.target.value)}
                  required
                />
              </div>
            </>
          )}
          {["discovery", "game", "sports"].includes(kind) && (
            <div className="field">
              <label htmlFor="item-url">Reviewed HTTPS resource link</label>
              <input
                id="item-url"
                type="url"
                pattern="https://.*"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                required
              />
            </div>
          )}
          {["discovery", "sports", "money_lesson"].includes(kind) && (
            <div className="field">
              <label htmlFor="source-date">Source date</label>
              <input
                id="source-date"
                type="date"
                value={sourceDate}
                onChange={(e) => setSourceDate(e.target.value)}
                required
              />
            </div>
          )}
          {kind === "game" && (
            <>
              <div className="field">
                <label htmlFor="game-start">
                  Daily access starts (household hour)
                </label>
                <input
                  id="game-start"
                  type="number"
                  min="0"
                  max="23"
                  value={startHour}
                  onChange={(e) => setStartHour(Number(e.target.value))}
                />
              </div>
              <div className="field">
                <label htmlFor="game-end">
                  Daily access ends (household hour)
                </label>
                <input
                  id="game-end"
                  type="number"
                  min="1"
                  max="24"
                  value={endHour}
                  onChange={(e) => setEndHour(Number(e.target.value))}
                />
              </div>
            </>
          )}
          {kind === "routine" && (
            <div className="field">
              <label htmlFor="routine-reminder-time">
                In-app reminder time (household local time)
              </label>
              <input
                id="routine-reminder-time"
                type="time"
                value={reminderTime}
                onChange={(e) => setReminderTime(e.target.value)}
              />
              <small>Leave blank for no scheduled reminder.</small>
            </div>
          )}
        </div>
        {kind === "routine" && (
          <fieldset>
            <legend>Routine weekdays</legend>
            <div className="row">
              {[
                "Monday",
                "Tuesday",
                "Wednesday",
                "Thursday",
                "Friday",
                "Saturday",
                "Sunday",
              ].map((label, index) => (
                <label className="checkbox" key={label}>
                  <input
                    type="checkbox"
                    checked={weekdays.includes(index)}
                    onChange={(e) =>
                      setWeekdays((previous) =>
                        e.target.checked
                          ? [...previous, index]
                          : previous.filter((day) => day !== index),
                      )
                    }
                  />
                  {label}
                </label>
              ))}
            </div>
          </fieldset>
        )}
        <div className="field">
          <label htmlFor="item-details">
            Words, instructions, or description
          </label>
          <textarea
            id="item-details"
            value={details}
            onChange={(e) => setDetails(e.target.value)}
          />
        </div>
        {requiresReview && (
          <div className="stack">
            <label className="field">
              Source and content description
              <input
                maxLength={2000}
                value={provenance}
                onChange={(e) => setProvenance(e.target.value)}
                placeholder="Sourced facts, original instructions, or fictional learning example"
              />
            </label>
            <label className="field">
              Materials (one per line)
              <textarea
                value={materials}
                onChange={(e) => setMaterials(e.target.value)}
              />
            </label>
            <label className="field">
              Steps or challenge (one per line)
              <textarea
                value={steps}
                onChange={(e) => setSteps(e.target.value)}
              />
            </label>
          </div>
        )}
        {requiresReview && (
          <label className="checkbox">
            <input
              type="checkbox"
              checked={reviewed}
              onChange={(e) => setReviewed(e.target.checked)}
            />
            I reviewed this resource for accuracy, suitability, and authorized
            use.
          </label>
        )}
        <div className="row">
          <button
            className="btn"
            disabled={action.busy || !child || (requiresReview && !reviewed)}
          >
            {editing ? "Save changes" : "Save family item"}
          </button>
          {editing && (
            <button
              className="btn secondary"
              type="button"
              onClick={() => {
                setEditing(null);
                setTitle("");
                setDetails("");
                setCurrent(0);
                setProgressNote("");
                setProgressDate("");
                setUrl("");
                setReviewed(false);
              }}
            >
              Cancel editing
            </button>
          )}
        </div>
      </form>
      {content.data?.items
        .filter(
          (item) =>
            (!item.child_id || item.child_id === child) &&
            (!resource || item.id === resource),
        )
        .map((item) => (
          <article className="panel" key={item.id}>
            <h3>{item.title}</h3>
            {item.status === "pending_review" && requiresReview && (
              <div className="notice info">
                <p>
                  Sample content awaiting caregiver review. Read the description
                  and steps before approving this exact version.
                </p>
                <button
                  className="btn secondary"
                  disabled={action.busy}
                  onClick={async () => {
                    const result = await action.run(() =>
                      api(`/caregiver/items/${item.id}/approve`, {
                        method: "POST",
                        body: JSON.stringify({
                          payload_hash: item.payload_hash,
                        }),
                      }),
                    );
                    if (result) {
                      setMessage(
                        "Reviewed content approved for this exact version.",
                      );
                      content.refresh();
                    }
                  }}
                >
                  Approve reviewed sample
                </button>
              </div>
            )}
            {item.provenance && <small>{item.provenance}</small>}
            {item.steps && (
              <ol>
                {item.steps.map((step, index) => (
                  <li key={index}>{step}</li>
                ))}
              </ol>
            )}
            {kind === "goal" && (
              <p className="muted">
                Caregiver recorded: {Number(item.payload?.current ?? 0)} of{" "}
                {Number(item.payload?.target ?? 0)}{" "}
                {String(item.payload?.unit || "")}
              </p>
            )}
            <p className="muted">
              {item.description ||
                String(item.payload?.description || item.payload?.text || "")}
            </p>
            <button
              className="text-link"
              onClick={() => {
                setEditing(item);
                setReminderTime(String(item.payload?.reminder_time || ""));
                setWeekdays(
                  Array.isArray(item.payload?.weekdays)
                    ? (item.payload.weekdays as number[])
                    : [0, 1, 2, 3, 4, 5, 6],
                );
                setTitle(item.title);
                setProvenance(String(item.payload?.provenance || ""));
                setMaterials(
                  Array.isArray(item.payload?.materials)
                    ? item.payload.materials.join("\n")
                    : "",
                );
                setSteps(
                  Array.isArray(item.payload?.steps)
                    ? item.payload.steps.join("\n")
                    : "",
                );
                setDetails(
                  item.description ||
                    String(
                      item.payload?.description || item.payload?.text || "",
                    ),
                );
                setPoints(Number(item.payload?.points ?? 5));
                setTarget(Number(item.payload?.target ?? 5));
                setCurrent(Number(item.payload?.current ?? 0));
                setProgressNote(String(item.payload?.progress_note || ""));
                setProgressDate(String(item.payload?.progress_date || ""));
                setUnit(String(item.payload?.unit || "practices"));
                setUrl(String(item.payload?.url || ""));
                setSourceDate(String(item.payload?.source_date || ""));
                setReviewed(false);
                setMessage("");
              }}
            >
              Edit {item.title}
            </button>
          </article>
        ))}
    </div>
  );
}
function JournalReview({
  childrenProfiles,
  canDelete,
}: {
  childrenProfiles: Child[];
  canDelete: boolean;
}) {
  const [child, setChild] = useState(childrenProfiles[0]?.id || "");
  const content = useResource<{
    items: { id: string; text: string; created_at: string }[];
  }>(
    child ? `/caregiver/journals?child_id=${encodeURIComponent(child)}` : null,
  );
  const [deleting, setDeleting] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  const action = useAction();
  return (
    <div className="stack">
      <div className="field">
        <label htmlFor="journal-child">Journal owner</label>
        <select
          id="journal-child"
          value={child}
          onChange={(e) => setChild(e.target.value)}
        >
          {childrenProfiles.map((item) => (
            <option value={item.id} key={item.id}>
              {item.display_name}
            </option>
          ))}
        </select>
      </div>
      <ErrorBox message={content.error || action.error} />
      {message && <Status>{message}</Status>}
      <p className="muted">
        Children are told that authorized caregivers can read saved entries and
        see attached photos. Journals are kept separate from coaching and
        discovery.
      </p>
      {content.data?.items.length ? (
        content.data.items.map((item) => (
          <article className="panel stack" key={item.id}>
            <time dateTime={item.created_at}>
              {formatDate(item.created_at)}
            </time>
            <p style={{ whiteSpace: "pre-wrap" }}>{item.text}</p>
            <JournalPhotos entryId={item.id} readOnly />
            {canDelete &&
              (deleting === item.id ? (
                <div className="notice info" style={{ display: "block" }}>
                  <p>
                    Delete this saved entry? It will be removed from the
                    journal. Retained backups follow the household backup
                    policy.
                  </p>
                  <div className="row" style={{ marginTop: 12 }}>
                    <button
                      className="btn danger"
                      disabled={action.busy}
                      onClick={async () => {
                        const result = await action.run(() =>
                          api<{ backup_note: string }>(
                            `/caregiver/journals/${item.id}`,
                            { method: "DELETE" },
                          ),
                        );
                        if (result) {
                          setMessage(`Entry deleted. ${result.backup_note}`);
                          setDeleting(null);
                          content.refresh();
                        }
                      }}
                    >
                      Delete this entry
                    </button>
                    <button
                      className="btn secondary"
                      onClick={() => setDeleting(null)}
                    >
                      Keep entry
                    </button>
                  </div>
                </div>
              ) : (
                <button
                  className="text-link"
                  onClick={() => setDeleting(item.id)}
                >
                  Delete saved entry
                </button>
              ))}
          </article>
        ))
      ) : (
        <Empty title="No saved entries to show">
          Only saved entries authorized for this caregiver appear here.
        </Empty>
      )}
    </div>
  );
}
function Finance({
  currency,
  childrenProfiles,
}: {
  currency: string;
  childrenProfiles: Child[];
}) {
  const action = useAction();
  const [preview, setPreview] = useState<Record<string, unknown> | null>(null);
  const [projection, setProjection] = useState<Record<string, unknown> | null>(
    null,
  );
  const [message, setMessage] = useState("");
  return (
    <div className="stack">
      <ErrorBox message={action.error} />
      {message && <Status>{message}</Status>}
      <MoneyPlanning currency={currency} childrenProfiles={childrenProfiles} />
      <div className="notice info">
        Caregiver planning only. Scenarios use explicit assumptions and are not
        guarantees or personalized investment advice.
      </div>
      <form
        className="panel stack"
        onSubmit={async (e) => {
          e.preventDefault();
          const value = await action.run(() =>
            api<Record<string, unknown>>("/caregiver/finance/preview", {
              method: "POST",
              body: new FormData(e.currentTarget),
            }),
          );
          if (value) setPreview(value);
        }}
      >
        <h2>Preview a supported CSV</h2>
        <p className="muted">
          Review valid, incomplete, duplicate, and unsupported rows before
          applying an import. Transactions alone do not establish current
          holdings or returns.
        </p>
        <div className="field">
          <label htmlFor="finance-file">Account CSV</label>
          <input
            id="finance-file"
            type="file"
            name="file"
            accept=".csv"
            required
          />
        </div>
        <div>
          <button className="btn secondary" disabled={action.busy}>
            Preview file
          </button>
        </div>
      </form>
      {preview && (
        <section className="panel stack">
          <h2>Import preview</h2>
          <ReviewPayload payload={preview} />
          <button
            className="btn"
            disabled={action.busy}
            onClick={async () => {
              const value = await action.run(() =>
                api("/caregiver/finance/import", {
                  method: "POST",
                  body: JSON.stringify({
                    preview_id: preview.preview_id || preview.id,
                    preview_hash: preview.preview_hash || preview.hash,
                  }),
                }),
              );
              if (value) {
                setPreview(null);
                setMessage("The reviewed import was applied.");
              }
            }}
          >
            Apply reviewed import
          </button>
        </section>
      )}
      <form
        className="panel stack"
        onSubmit={async (e) => {
          e.preventDefault();
          const data = new FormData(e.currentTarget);
          const value = await action.run(() =>
            api<Record<string, unknown>>("/caregiver/finance/projection", {
              method: "POST",
              body: JSON.stringify({
                ...Object.fromEntries(data),
                years: Number(data.get("years")),
                currency,
              }),
            }),
          );
          if (value) setProjection(value);
        }}
      >
        <h2>A savings scenario</h2>
        <div className="grid-three">
          {[
            {
              name: "starting_balance",
              label: `Starting balance (${currency})`,
              value: "0",
            },
            {
              name: "monthly_contribution",
              label: `Monthly contribution (${currency})`,
              value: "50",
            },
            { name: "years", label: "Years", value: "5" },
            {
              name: "annual_growth",
              label: "Annual growth (decimal, 0.03 = 3%)",
              value: "0.03",
            },
            {
              name: "annual_inflation",
              label: "Annual inflation (decimal)",
              value: "0.02",
            },
          ].map((item) => (
            <div className="field" key={item.name}>
              <label htmlFor={item.name}>{item.label}</label>
              <input
                id={item.name}
                name={item.name}
                type="number"
                step="any"
                defaultValue={item.value}
                required
              />
            </div>
          ))}
        </div>
        <div>
          <button className="btn secondary" disabled={action.busy}>
            Calculate scenario
          </button>
        </div>
      </form>
      {projection && (
        <section className="panel stack">
          <h2>Scenario result</h2>
          <ReviewPayload payload={projection} />
        </section>
      )}
    </div>
  );
}

function CaregiverProgress({
  childrenProfiles,
}: {
  childrenProfiles: Child[];
}) {
  const [child, setChild] = useState(childrenProfiles[0]?.id || "");
  const progress = useResource<CoachProgress>(
    child ? `/caregiver/progress?child_id=${encodeURIComponent(child)}` : null,
  );
  return (
    <div className="stack">
      <div className="field">
        <label htmlFor="progress-child">Child profile</label>
        <select
          id="progress-child"
          value={child}
          onChange={(e) => setChild(e.target.value)}
        >
          {childrenProfiles.map((item) => (
            <option key={item.id} value={item.id}>
              {item.display_name}
            </option>
          ))}
        </select>
      </div>
      <ErrorBox message={progress.error} />
      <div className="grid-two">
        <section className="panel stack">
          <h2>Reading Coach</h2>
          {progress.data?.reading ? (
            <>
              <h3>
                {progress.data.reading.completed_sessions} completed sessions
              </h3>
              <p>
                {progress.data.reading.independent_answers} independent answers
                <br />
                {progress.data.reading.assisted_answers} supported answers
                <br />
                {progress.data.reading.repeat_answers} repeat answers
              </p>
              <p className="muted">
                These are recorded practice counts. Assistance and repeated
                exposure stay separate from independent evidence.
              </p>
            </>
          ) : (
            <p className="muted">
              Reading progress is unavailable or the coach is paused.
            </p>
          )}
        </section>
        <section className="panel stack">
          <h2>Soccer Coach</h2>
          {progress.data?.soccer ? (
            <>
              <h3>
                {progress.data.soccer.confirmed_practices} confirmed practices
              </h3>
              {Object.entries(progress.data.soccer.by_skill).map(
                ([skill, count]) => (
                  <div className="row spread" key={skill}>
                    <span>{humanize(skill)}</span>
                    <span className="pill">{count} practices</span>
                  </div>
                ),
              )}
              <p className="muted">
                A caregiver confirmed participation. These counts are not a
                claim of physical skill mastery.
              </p>
            </>
          ) : (
            <p className="muted">
              Soccer progress is unavailable or the coach is paused.
            </p>
          )}
        </section>
      </div>
    </div>
  );
}

function RoutineTemplates({
  childId,
  onApplied,
}: {
  childId: string;
  onApplied: () => void;
}) {
  const templates = useResource<{
    items: { name: string; title: string; count: number }[];
  }>("/caregiver/routine-templates");
  const [name, setName] = useState("");
  const [preview, setPreview] = useState<{
    name: string;
    timezone: string;
    preview_hash: string;
    items: {
      title: string;
      payload: { reminder_time: string; points: number };
    }[];
  } | null>(null);
  const action = useAction();
  const selected = name || templates.data?.items[0]?.name;
  return (
    <section className="panel stack">
      <h3>A routine template, made yours</h3>
      <p className="muted">
        Preview the tasks and reminder times before adding them. Existing
        customizations are preserved.
      </p>
      <ErrorBox message={templates.error || action.error} />
      <div className="row">
        <div className="field" style={{ flex: 1 }}>
          <label htmlFor="routine-template">Editable starter template</label>
          <select
            id="routine-template"
            value={selected || ""}
            onChange={(e) => {
              setName(e.target.value);
              setPreview(null);
            }}
          >
            {templates.data?.items.map((item) => (
              <option key={item.name} value={item.name}>
                {item.title} · {item.count} tasks
              </option>
            ))}
          </select>
        </div>
        <button
          className="btn secondary"
          disabled={!selected || !childId || action.busy}
          onClick={async () => {
            if (!selected) return;
            const value = await action.run(() =>
              api<NonNullable<typeof preview>>(
                `/caregiver/routine-templates/${selected}/preview`,
                {
                  method: "POST",
                  body: jsonBody("TemplateInput", { child_id: childId }),
                },
              ),
            );
            if (value) setPreview(value);
          }}
        >
          Preview template
        </button>
      </div>
      {preview && (
        <div className="subtle-card stack">
          <p>Times use {preview.timezone}.</p>
          {preview.items.map((item, index) => (
            <div className="row spread" key={index}>
              <span>{item.title}</span>
              <span className="pill">
                {item.payload.reminder_time} · {item.payload.points} points
              </span>
            </div>
          ))}
          <div>
            <button
              className="btn"
              disabled={action.busy}
              onClick={async () => {
                const value = await action.run(() =>
                  api(`/caregiver/routine-templates/${preview.name}/apply`, {
                    method: "POST",
                    body: jsonBody("TemplateInput", {
                      child_id: childId,
                      preview_hash: preview.preview_hash,
                    }),
                  }),
                );
                if (value) {
                  setPreview(null);
                  onApplied();
                }
              }}
            >
              Add this reviewed template
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
