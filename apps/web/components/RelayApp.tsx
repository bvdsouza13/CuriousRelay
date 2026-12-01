"use client";
import { useEffect, useRef, useState, useTransition } from "react";
import { usePathname, useRouter } from "next/navigation";
import {
  ApiError,
  auth,
  clearSessionClient,
  errorMessage,
  type Session,
  type FamilySelection,
} from "@curious-relay/api-client";
import {
  ChevronRight,
  LogOut,
  Menu,
  MessageCircle,
  ShieldCheck,
  X,
} from "lucide-react";
import type { CoachProgress, Dashboard } from "@/lib/types";
import {
  en,
  strings,
  avatarFor,
  moduleLabel,
  moduleOrder,
} from "@/lib/strings";
import {
  DemoNotice,
  Empty,
  ErrorBox,
  Loading,
  PageHeading,
  PointsPill,
  icons,
  useResource,
} from "./ui";
import { ReadingCoach, SoccerCoach } from "./Coaches";
import DiaryRecorder from "./DiaryRecorder";
import ConfiguredCoachCards from "./ConfiguredCoachCards";
import { useDraftGuard, confirmLeaveDraft } from "@/lib/draft-navigation";
import ParentShell from "./parent/ParentShell";
import { currentParentRoute, parentPath } from "@/lib/navigation";
import { childShellClass } from "./child/ChildShell";
import Caregiver from "./Caregiver";
import AuthEntry from "./auth/AuthEntry";
import {
  setupFamily,
  type FamilyAccountInput,
} from "./auth/CreateParentAccount";
import { Explore, GoalsRewards, HelpTalk, Today } from "./Supporting";

const navigation = [
  { id: "today", label: en.navigation.today, path: "/today", modules: [] },
  {
    id: "coaches",
    label: en.navigation.coaches,
    path: "/coaches",
    modules: ["reading", "soccer"],
  },
  {
    id: "explore",
    label: en.navigation.explore,
    path: "/explore",
    modules: ["projects", "discoveries", "games", "soccer", "money"],
  },
  {
    id: "space",
    label: en.navigation.space,
    path: "/my-space",
    modules: ["journal", "help"],
  },
  {
    id: "goals",
    label: en.navigation.goals,
    path: "/goals",
    modules: ["rewards"],
  },
];
const paths: Record<string, string> = {
  today: "/today",
  coaches: "/coaches",
  reading: "/coaches/reading",
  soccer: "/coaches/soccer",
  explore: "/explore",
  space: "/my-space",
  goals: "/goals",
  help: "/help",
  caregiver: "/parent",
};
function areaFromPath(path: string) {
  if (
    path === "/caregiver" ||
    path === "/parent" ||
    path.startsWith("/parent/")
  )
    return "caregiver";
  return (
    Object.entries(paths).find(([, value]) => value === path)?.[0] || "today"
  );
}
export default function RelayApp() {
  const [session, setSession] = useState<Session | null>(null);
  const [initializing, setInitializing] = useState(true);
  const [transitioning, setTransitioning] = useState(false);
  const [navigating, startNavigation] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const [reauth, setReauth] = useState(false);
  const [offline, setOffline] = useState(false);
  const router = useRouter();
  const pathname = usePathname();
  const generation = useRef(0);
  const refreshRequest = useRef<AbortController | null>(null);
  const authenticating = useRef(false);
  useEffect(() => {
    const ticket = ++generation.current;
    const controller = new AbortController();
    refreshRequest.current = controller;
    auth
      .me(controller.signal)
      .then((value) => {
        if (generation.current === ticket && !controller.signal.aborted)
          setSession(value);
      })
      .catch((err) => {
        if (generation.current !== ticket || controller.signal.aborted) return;
        if (err instanceof ApiError && err.status === 401) setSession(null);
        else setError(errorMessage(err));
      })
      .finally(() => {
        if (generation.current === ticket && !controller.signal.aborted)
          setInitializing(false);
      });
    const restored = (event: PageTransitionEvent) => {
      if (event.persisted) window.location.reload();
    };
    window.addEventListener("pageshow", restored);
    const network = () => setOffline(!navigator.onLine);
    const expired = () => {
      generation.current += 1;
      refreshRequest.current?.abort();
      clearSessionClient();
      setSession(null);
      setReauth(false);
      setTransitioning(false);
      setInitializing(false);
      setError("Your session ended. Sign in again to continue.");
    };
    window.addEventListener("online", network);
    window.addEventListener("offline", network);
    window.addEventListener("relay-auth-expired", expired);
    return () => {
      generation.current += 1;
      refreshRequest.current?.abort();
      window.removeEventListener("pageshow", restored);
      window.removeEventListener("online", network);
      window.removeEventListener("offline", network);
      window.removeEventListener("relay-auth-expired", expired);
    };
  }, []);
  const beginTransition = (preserveBinding = false) => {
    const ticket = ++generation.current;
    refreshRequest.current?.abort();
    clearSessionClient(preserveBinding);
    return ticket;
  };
  const acceptSession = (value: Session, ticket: number, parentDestination = "/parent") => {
    if (generation.current !== ticket) return;
    clearSessionClient(true);
    setError(null);
    setReauth(false);
    startNavigation(() => {
      setSession(value);
      router.push(value.principal.role === "caregiver" ? parentDestination : "/today");
    });
  };
  const authenticate = async (
    email: string,
    password: string,
    caregiver = false,
    householdId?: string,
  ): Promise<FamilySelection | void> => {
    if (authenticating.current)
      throw new ApiError(409, "Please wait for the current sign-in request.");
    authenticating.current = true;
    const ticket = beginTransition();
    try {
      const value = await (caregiver
        ? auth.reauth(email, password, householdId || session?.household.id)
        : auth.login(email, password, householdId));
      if ("family_selection_required" in value) return value;
      let destination = "/parent";
      if (caregiver && session?.household.id === value.household.id) {
        const childId = session.principal.child_id || currentParentRoute(pathname, window.location.search).childId;
        const allowedChild = childId && value.children.some(child => child.id === childId);
        if (session.principal.role === "caregiver" && pathname.startsWith("/parent") && (!childId || allowedChild))
          destination = pathname + window.location.search;
        else if (allowedChild) destination = parentPath("overview", childId);
      }
      acceptSession(value, ticket, destination);
    } finally {
      authenticating.current = false;
    }
  };
  const createAccount = async (input: FamilyAccountInput) => {
    if (authenticating.current)
      throw new ApiError(409, "Please wait for the current request.");
    authenticating.current = true;
    const ticket = beginTransition();
    try {
      acceptSession(await setupFamily(input), ticket);
    } finally {
      authenticating.current = false;
    }
  };
  const logout = async () => {
    if (authenticating.current) return;
    authenticating.current = true;
    const ticket = beginTransition(true);
    setTransitioning(true);
    setSession(null);
    setReauth(false);
    setError(null);
    try {
      await auth.logout();
      if (generation.current === ticket) clearSessionClient();
    } catch (err) {
      if (generation.current === ticket)
        setError(
          `The screen is cleared, but the service could not confirm sign-out. ${errorMessage(err)}`,
        );
    } finally {
      authenticating.current = false;
      if (generation.current === ticket) {
        setTransitioning(false);
        router.push("/");
      }
    }
  };
  const selectChild = async (id: string) => {
    if (authenticating.current) return;
    authenticating.current = true;
    const ticket = beginTransition(true);
    setTransitioning(true);
    setSession(null);
    setError(null);
    try {
      const value = await auth.child(id);
      acceptSession(value, ticket);
    } catch (err) {
      if (generation.current === ticket) setError(errorMessage(err));
    } finally {
      authenticating.current = false;
      if (generation.current === ticket) setTransitioning(false);
    }
  };
  const refresh = () => {
    if (authenticating.current) return;
    const ticket = generation.current;
    refreshRequest.current?.abort();
    const controller = new AbortController();
    refreshRequest.current = controller;
    auth
      .me(controller.signal)
      .then((value) => {
        if (generation.current === ticket && !controller.signal.aborted)
          setSession(value);
      })
      .catch((err) => {
        if (generation.current !== ticket || controller.signal.aborted) return;
        if (err instanceof ApiError && err.status === 401) {
          beginTransition();
          setSession(null);
          setReauth(false);
        }
        setError(errorMessage(err));
      });
  };
  if (initializing || transitioning || navigating)
    return (
      <div
        style={{ minHeight: "100vh", display: "grid", placeItems: "center" }}
      >
        <div className="stack">
          <Brand />
          <Loading />
        </div>
      </div>
    );
  if (!session)
    return (
      <AuthEntry
        onAuthenticate={(email, password, family) =>
          authenticate(email, password, false, family)
        }
        onSetup={createAccount}
        outerError={error}
      />
    );
  return (
    <>
      {offline && (
        <div className="notice error" role="status" style={{ borderRadius: 0 }}>
          You are offline. Private family content is not cached. Keep the app
          open to preserve unsaved writing.
        </div>
      )}
      <AuthenticatedApp
        key={`${session.household.id}:${session.principal.role}:${session.principal.child_id || session.principal.caregiver_id}`}
        session={session}
        area={areaFromPath(pathname)}
        error={error}
        onNavigate={(area) => window.location.assign(paths[area] || "/today")}
        onLogout={() => void logout()}
        onReauth={() => setReauth(true)}
        onChild={selectChild}
        onRefresh={refresh}
      />
      {reauth && (
        <ReauthDialog
          onClose={() => {
            if (!authenticating.current) setReauth(false);
          }}
          onAuthenticate={async (email, password) => {
            await authenticate(email, password, true);
          }}
        />
      )}
    </>
  );
}
function Brand({ name = "Curious Relay" }: { name?: string }) {
  return (
    <div className="brand">
      <span className="brand-mark" aria-hidden="true" />
      {name}
    </div>
  );
}
function ReauthDialog({
  onClose,
  onAuthenticate,
}: {
  onClose: () => void;
  onAuthenticate: (email: string, password: string) => Promise<void>;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    ref.current?.querySelector<HTMLInputElement>("input")?.focus();
    const key = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
      if (event.key === "Tab") {
        const nodes = ref.current?.querySelectorAll<HTMLElement>(
          "button:not(:disabled),input,a[href]",
        );
        if (!nodes?.length) return;
        const first = nodes[0],
          last = nodes[nodes.length - 1];
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first.focus();
        }
      }
    };
    document.addEventListener("keydown", key);
    return () => {
      document.removeEventListener("keydown", key);
      previous?.focus();
    };
  }, [onClose]);
  return (
    <div className="modal-backdrop">
      <div
        ref={ref}
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="reauth-heading"
      >
        <div className="row spread">
          <ShieldCheck size={26} />
          <button
            className="icon-button"
            onClick={onClose}
            aria-label="Close parent sign-in"
            disabled={busy}
          >
            <X size={22} />
          </button>
        </div>
        <h2 id="reauth-heading">Parent access</h2>
        <p className="muted" style={{ marginTop: 10 }}>
          Sign in again to manage profiles, content, and family settings.
        </p>
        <form
          className="stack"
          onSubmit={async (e) => {
            e.preventDefault();
            setBusy(true);
            setError(null);
            try {
              await onAuthenticate(email, password);
              setPassword("");
            } catch (err) {
              setError(errorMessage(err));
            } finally {
              setBusy(false);
            }
          }}
        >
          <ErrorBox message={error} />
          <div className="field">
            <label htmlFor="reauth-email">Parent email</label>
            <input
              id="reauth-email"
              autoComplete="username"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </div>
          <div className="field">
            <label htmlFor="reauth-password">Parent password</label>
            <input
              id="reauth-password"
              autoComplete="current-password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>
          <button className="btn" disabled={busy}>
            {busy ? "Verifying…" : "Open parent view"}
          </button>
        </form>
      </div>
    </div>
  );
}
function AuthenticatedApp({
  session,
  area,
  error,
  onNavigate,
  onLogout,
  onReauth,
  onChild,
  onRefresh,
}: {
  session: Session;
  area: string;
  error: string | null;
  onNavigate: (area: string) => void;
  onLogout: () => void;
  onReauth: () => void;
  onChild: (id: string) => Promise<void>;
  onRefresh: () => void;
}) {
  useDraftGuard();
  const [mobile, setMobile] = useState(false);
  const [spaceTab, setSpaceTab] = useState("journal");
  const labels = strings(session.household.language);
  const caregiver = session.principal.role === "caregiver";
  const profile = session.children.find(
    (item) => item.id === session.principal.child_id,
  );
  const child = profile
    ? {
        ...profile,
        modules: Object.fromEntries(
          [
            ...new Set([
              ...Object.keys(profile.modules),
              ...Object.keys(session.household.modules || {}),
            ]),
          ].map((module) => [
            module,
            (module === "money"
              ? profile.modules[module] === true
              : profile.modules[module] !== false) &&
              session.household.modules?.[module] !== false,
          ]),
        ),
      }
    : undefined;
  const dashboard = useResource<Dashboard>(caregiver ? null : "/dashboard");
  const progress = useResource<CoachProgress>(caregiver ? null : "/progress");
  const navArea = ["reading", "soccer"].includes(area) ? "coaches" : area;
  const nav = (value: string) => {
    if (!confirmLeaveDraft()) return;
    setMobile(false);
    onNavigate(value);
  };
  const allowed = (module: string) =>
    module === "money"
      ? child?.modules.money === true
      : child?.modules[module] !== false;
  const displayArea = caregiver ? "caregiver" : area;
  const title = caregiver
    ? "Parent view"
    : moduleLabel(
        child,
        navArea,
        navigation.find((item) => item.id === navArea)?.label || "Your space",
      );
  const blocked =
    !caregiver &&
    ((area === "reading" && !allowed("reading")) ||
      (area === "soccer" && !allowed("soccer")) ||
      (area === "help" && !allowed("help")) ||
      (area === "explore" &&
        !navigation
          .find((item) => item.id === "explore")
          ?.modules.some(allowed)) ||
      (area === "goals" && !allowed("rewards")));
  return (
    <div className={childShellClass(child)}>
      <a className="skip-link" href="#main-content">
        {labels.navigation.skip}
      </a>
      <aside
        className={`sidebar ${mobile ? "mobile-open" : ""}`}
        aria-label={labels.navigation.main}
      >
        <button
          className="icon-button mobile-close"
          aria-label={labels.navigation.close}
          onClick={() => setMobile(false)}
        >
          <X size={21} />
        </button>
        <Brand />
        <p className="brand-tag">{session.household.display_name}</p>
        <nav className="nav-list">
          {caregiver ? (
            <ParentShell session={session} />
          ) : (
            [...navigation]
              .sort(
                (a, b) => moduleOrder(child, a.id) - moduleOrder(child, b.id),
              )
              .filter(
                (item) => !item.modules.length || item.modules.some(allowed),
              )
              .map((item) => {
                const Icon = icons[item.id as keyof typeof icons];
                return (
                  <button
                    key={item.id}
                    className={`nav-item ${navArea === item.id ? "active" : ""}`}
                    aria-current={navArea === item.id ? "page" : undefined}
                    onClick={() => nav(item.id)}
                  >
                    <Icon size={20} />
                    {moduleLabel(child, item.id, item.label)}
                  </button>
                );
              })
          )}
        </nav>
        <div className="sidebar-foot">
          {!caregiver && (
            <button
              className="nav-item"
              style={{ width: "100%" }}
              onClick={() => {
                if (confirmLeaveDraft()) onReauth();
              }}
            >
              <ShieldCheck size={19} />
              {labels.navigation.caregiverAccess}
            </button>
          )}
          <button
            className="nav-item"
            style={{ width: "100%" }}
            onClick={() => {
              if (confirmLeaveDraft()) onLogout();
            }}
          >
            <LogOut size={19} />
            {labels.navigation.signOut}
          </button>
          <div className="child-badge">
            <div className="avatar">
              {caregiver ? "P" : child ? avatarFor(child) : ""}
            </div>
            <div>
              <strong>{caregiver ? "Parent" : child?.display_name}</strong>
              <small>
                {caregiver ? "Family settings & support" : "A space to grow"}
              </small>
            </div>
          </div>
        </div>
      </aside>
      <div className="main-wrap">
        <header className="topbar">
          <div className="row">
            <button
              className="icon-button mobile-menu"
              aria-label={
                mobile ? labels.navigation.close : labels.navigation.open
              }
              aria-expanded={mobile}
              onClick={() => setMobile((v) => !v)}
            >
              {mobile ? <X size={21} /> : <Menu size={21} />}
            </button>
            <div className="mobile-brand">
              <Brand />
            </div>
            <div className="breadcrumb">
              {session.household.display_name}
              <ChevronRight size={13} />
              <strong>{title}</strong>
            </div>
          </div>
          <div className="topbar-actions">
            {!caregiver && dashboard.data?.points && (
              <PointsPill value={dashboard.data.points.available} />
            )}{" "}
            {!caregiver && allowed("help") && (
              <button className="help-button" onClick={() => nav("help")}>
                <MessageCircle size={18} />
                <span>{labels.navigation.help}</span>
              </button>
            )}
          </div>
        </header>
        {session.principal.demo && <DemoNotice />}
        <main id="main-content" className="content" tabIndex={-1}>
          <ErrorBox message={error || dashboard.error} />
          {displayArea === "caregiver" ? (
            <Caregiver
              session={session}
              onChild={onChild}
              onRefresh={onRefresh}
              onReauth={onReauth}
            />
          ) : blocked ? (
            <Empty title="This activity is paused">
              Your caregiver can enable it in your profile settings.
            </Empty>
          ) : !child ? (
            <Empty title="Choose a child profile">
              Open parent access to choose a profile.
            </Empty>
          ) : (
            <>
              {area === "today" && (
                <Today
                  child={child}
                  dashboard={dashboard.data}
                  progress={progress.data}
                  timezone={session.household.timezone}
                  onNavigate={nav}
                  onRefresh={dashboard.refresh}
                />
              )}{" "}
              {area === "coaches" && (
                <>
                  <PageHeading
                    eyebrow="Coaches"
                    title="Two coaches. Your choice."
                  >
                    Choose the skill you want to build. Each coach has its own
                    path.
                  </PageHeading>
                  <ConfiguredCoachCards
                    child={child}
                    progress={progress.data}
                    onNavigate={nav}
                  />
                </>
              )}
              {area === "reading" && (
                <ReadingCoach
                  onBack={() => nav("coaches")}
                  onAward={() => {
                    dashboard.refresh();
                    progress.refresh();
                  }}
                />
              )}{" "}
              {area === "soccer" && (
                <SoccerCoach onBack={() => nav("coaches")} />
              )}{" "}
              {area === "explore" && <Explore child={child} />}{" "}
              {area === "space" && (
                <>
                  <div className="tabs" role="tablist" aria-label="My Space">
                    {allowed("journal") && (
                      <button
                        role="tab"
                        aria-selected={spaceTab === "journal"}
                        style={{ order: moduleOrder(child, "journal") }}
                        className={`tab ${spaceTab === "journal" ? "active" : ""}`}
                        onClick={() => setSpaceTab("journal")}
                      >
                        {moduleLabel(child, "journal")}
                      </button>
                    )}
                    {allowed("help") && (
                      <button
                        role="tab"
                        aria-selected={spaceTab === "help"}
                        style={{ order: moduleOrder(child, "help") }}
                        className={`tab ${spaceTab === "help" ? "active" : ""}`}
                        onClick={() => {
                          if (confirmLeaveDraft()) setSpaceTab("help");
                        }}
                      >
                        {moduleLabel(child, "help")}
                      </button>
                    )}
                  </div>
                  {spaceTab === "journal" && allowed("journal") ? (
                    <DiaryRecorder />
                  ) : allowed("help") ? (
                    <HelpTalk />
                  ) : (
                    <Empty title="My Space is paused">
                      Your caregiver can enable your journal and communication
                      tools.
                    </Empty>
                  )}
                </>
              )}{" "}
              {area === "help" && <HelpTalk />}{" "}
              {area === "goals" && (
                <GoalsRewards
                  onAward={() => {
                    dashboard.refresh();
                    progress.refresh();
                  }}
                />
              )}{" "}
              {area === "caregiver" && (
                <div className="panel stack">
                  <h2>Parent access needs a sign-in</h2>
                  <p>Ask a caregiver to sign in to open family settings.</p>
                  <button
                    className="btn"
                    onClick={() => {
                      if (confirmLeaveDraft()) onReauth();
                    }}
                  >
                    Parent sign-in
                  </button>
                </div>
              )}
            </>
          )}
        </main>
      </div>
    </div>
  );
}
