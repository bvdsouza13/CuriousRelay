"use client";
import { useEffect, useState } from "react";
import { ArrowRight, BookOpen, ShieldCheck, Volleyball } from "lucide-react";
import {
  api,
  errorMessage,
  type FamilySelection,
} from "@curious-relay/api-client";
import { ErrorBox, Loading, Status } from "../ui";
import CreateParentAccount, {
  type FamilyAccountInput,
} from "./CreateParentAccount";

type Options = {
  registration_mode: "closed" | "local_first_run" | "local_signup" | "hosted";
  actions: string[];
};
type Mode =
  | "login"
  | "create"
  | "forgot"
  | "verify"
  | "reset"
  | "invite"
  | "sent";
export default function AuthEntry({
  onAuthenticate,
  onSetup,
  outerError,
}: {
  onAuthenticate: (
    email: string,
    password: string,
    householdId?: string,
  ) => Promise<FamilySelection | void>;
  onSetup: (input: FamilyAccountInput) => Promise<void>;
  outerError: string | null;
}) {
  const [options, setOptions] = useState<Options | null>(null);
  const [entry] = useState(() => {
    const url = new URL(window.location.href);
    const action = url.searchParams.get("action");
    const mode: Mode =
      action === "verify" || action === "reset" || action === "invite"
        ? action
        : "login";
    return {
      mode,
      token:
        new URLSearchParams(url.hash.slice(1)).get("token") ||
        url.searchParams.get("token") ||
        "",
    };
  });
  const [mode, setMode] = useState<Mode>(entry.mode);
  const [token, setToken] = useState(entry.token);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [selection, setSelection] = useState<FamilySelection | null>(null);
  const [householdId, setHouseholdId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    api<Options>("/auth/options", { signal: controller.signal })
      .then(setOptions)
      .catch((err) => {
        if (!controller.signal.aborted) setError(errorMessage(err));
      });
    const url = new URL(window.location.href);
    const action = url.searchParams.get("action");
    if (action === "verify" || action === "reset" || action === "invite") {
      url.hash = "";
      url.searchParams.delete("token");
      window.history.replaceState(
        window.history.state,
        "",
        url.pathname + url.search,
      );
    }
    return () => controller.abort();
  }, []);
  const changeMode = (value: Mode) => {
    setMode(value);
    setError(null);
    setMessage(null);
    setPassword("");
    setConfirm("");
    setSelection(null);
  };
  const title =
    mode === "forgot"
      ? "Reset your password"
      : mode === "reset"
        ? "Choose a new password"
        : mode === "verify"
          ? "Verify your email"
          : mode === "invite"
            ? "Join your family space"
            : mode === "sent"
              ? "Check your email"
              : "Welcome to your relay.";
  return (
    <main className="login-page">
      <section className="login-story">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true" />
          Curious Relay
        </div>
        <div className="login-copy">
          <p className="eyebrow">Practice. Explore. Make it yours.</p>
          <h1>
            Big curiosity.
            <br />
            Small, steady steps.
          </h1>
          <p className="lede">
            A welcoming space to build skills, follow interests, and find your
            own way forward.
          </p>
          <div className="login-coaches">
            <div className="login-mini">
              <BookOpen size={30} />
              <span>Reading Coach</span>
            </div>
            <div className="login-mini">
              <Volleyball size={30} />
              <span>Soccer Coach</span>
            </div>
          </div>
        </div>
        <div className="login-footer">
          A private family space. Made for your pace.
        </div>
      </section>
      <section className="login-form-wrap">
        <div className="login-form">
          <span className="pill">
            <ShieldCheck size={14} />
            Parent access
          </span>
          {mode === "create" ? (
            <CreateParentAccount
              local={
                options?.registration_mode === "local_signup"
                  ? "signup"
                  : options?.registration_mode === "local_first_run"
                    ? "first_run"
                    : false
              }
              onSetup={onSetup}
              onRegistered={(value) => {
                setEmail(value);
                changeMode("sent");
              }}
              onBack={() => changeMode("login")}
            />
          ) : (
            <>
              <h2 style={{ marginTop: 20 }}>{title}</h2>
              <p>
                {mode === "login"
                  ? "Sign in to your family, then choose Parent or Child space."
                  : mode === "sent"
                    ? "If this address can receive an account link, it will arrive shortly. Check your spam folder too."
                    : mode === "invite"
                      ? "Already have an account? Use its current password. New parents choose their own password of at least 12 characters."
                      : mode === "verify"
                        ? "Set the password you want to use, then verify your email. Only the password you choose here will sign in to this account."
                        : "Your family records will stay in your private space."}
              </p>
              <ErrorBox message={error || outerError} />
              {message && <Status>{message}</Status>}
              {mode !== "sent" && (
                <form
                  className="stack"
                  onSubmit={async (event) => {
                    event.preventDefault();
                    setError(null);
                    setMessage(null);
                    if ((mode === "reset" || mode === "verify") && password !== confirm) {
                      setError("Passwords do not match. Please try again.");
                      return;
                    }
                    setBusy(true);
                    try {
                      if (mode === "login") {
                        const result = await onAuthenticate(
                          email,
                          password,
                          householdId || undefined,
                        );
                        if (result) setSelection(result);
                        else setPassword("");
                      } else if (mode === "forgot") {
                        await api("/auth/password/forgot", {
                          method: "POST",
                          body: JSON.stringify({ email }),
                        });
                        changeMode("sent");
                      } else if (mode === "verify") {
                        await api("/auth/verification/confirm", {
                          method: "POST",
                          body: JSON.stringify({ token, password }),
                        });
                        setToken("");
                        changeMode("login");
                        setMessage("Email verified. You can now sign in.");
                      } else if (mode === "reset") {
                        await api("/auth/password/reset", {
                          method: "POST",
                          body: JSON.stringify({ token, password }),
                        });
                        setToken("");
                        changeMode("login");
                        setMessage(
                          "Password updated. Sign in with your new password.",
                        );
                      } else if (mode === "invite") {
                        await api("/auth/invitations/accept", {
                          method: "POST",
                          body: JSON.stringify({
                            token,
                            email,
                            password,
                            ...(displayName
                              ? { display_name: displayName }
                              : {}),
                          }),
                        });
                        setToken("");
                        changeMode("login");
                        setMessage(
                          "Invitation accepted. Sign in to choose your family.",
                        );
                      }
                    } catch (err) {
                      setError(errorMessage(err));
                    } finally {
                      setBusy(false);
                    }
                  }}
                >
                  {(mode === "login" ||
                    mode === "forgot" ||
                    mode === "invite") && (
                    <div className="field">
                      <label htmlFor="login-email">Email address</label>
                      <input
                        autoFocus
                        id="login-email"
                        type="email"
                        autoComplete="username"
                        value={email}
                        onChange={(event) => {
                          setEmail(event.target.value);
                          setSelection(null);
                          setHouseholdId("");
                        }}
                        required
                      />
                    </div>
                  )}
                  {mode === "invite" && (
                    <div className="field">
                      <label htmlFor="invite-name">
                        Your name (new accounts)
                      </label>
                      <input
                        id="invite-name"
                        value={displayName}
                        onChange={(event) => setDisplayName(event.target.value)}
                        autoComplete="name"
                        maxLength={100}
                      />
                    </div>
                  )}
                  {(mode === "login" ||
                    mode === "reset" ||
                    mode === "verify" ||
                    mode === "invite") && (
                    <div className="field">
                      <label htmlFor="login-password">Password</label>
                      <input
                        id="login-password"
                        type="password"
                        autoComplete={
                          (mode === "reset" || mode === "verify") ? "new-password" : "current-password"
                        }
                        minLength={(mode === "reset" || mode === "verify") ? 12 : 1}
                        value={password}
                        onChange={(event) => setPassword(event.target.value)}
                        required
                      />
                    </div>
                  )}
                  {(mode === "reset" || mode === "verify") && (
                    <div className="field">
                      <label htmlFor="reset-confirm">Confirm password</label>
                      <input
                        id="reset-confirm"
                        type="password"
                        autoComplete="new-password"
                        value={confirm}
                        onChange={(event) => setConfirm(event.target.value)}
                        required
                        minLength={12}
                      />
                    </div>
                  )}
                  {selection && (
                    <div className="field">
                      <label htmlFor="login-family">Choose your family</label>
                      <select
                        id="login-family"
                        required
                        value={householdId}
                        onChange={(event) => setHouseholdId(event.target.value)}
                      >
                        <option value="">Choose a family…</option>
                        {selection.families.map((family) => (
                          <option key={family.id} value={family.id}>
                            {family.display_name}
                          </option>
                        ))}
                      </select>
                    </div>
                  )}
                  <button
                    className="btn"
                    disabled={
                      busy ||
                      (["verify", "reset", "invite"].includes(mode) && !token)
                    }
                  >
                    {busy
                      ? "Please wait…"
                      : mode === "forgot"
                        ? "Send reset link"
                        : mode === "reset"
                          ? "Save new password"
                          : mode === "verify"
                            ? "Verify email"
                            : mode === "invite"
                              ? "Accept invitation"
                              : "Sign in"}
                    <ArrowRight size={18} />
                  </button>
                  {["verify", "reset", "invite"].includes(mode) && !token && (
                    <p role="status">
                      This link is incomplete or has already been handled. Open
                      the original email link again.
                    </p>
                  )}
                </form>
              )}
              {mode === "login" ? (
                <div className="stack" style={{ marginTop: 18 }}>
                  {!options && !error && <Loading />}
                  {options?.actions.some(
                    (action) => action === "setup" || action === "register",
                  ) && (
                    <button
                      className="btn secondary"
                      onClick={() => changeMode("create")}
                    >
                      Create parent account
                    </button>
                  )}
                  {options?.actions.includes("password_reset") && (
                    <button
                      className="btn ghost"
                      onClick={() => changeMode("forgot")}
                    >
                      Forgot password?
                    </button>
                  )}
                  {options?.actions.includes("verify") && (
                    <button
                      className="btn ghost"
                      disabled={busy || !email}
                      onClick={async () => {
                        setBusy(true);
                        setError(null);
                        try {
                          await api("/auth/verification/request", {
                            method: "POST",
                            body: JSON.stringify({ email }),
                          });
                          changeMode("sent");
                        } catch (err) {
                          setError(errorMessage(err));
                        } finally {
                          setBusy(false);
                        }
                      }}
                    >
                      Resend verification email
                    </button>
                  )}
                  {options &&
                    !options.actions.some(
                      (action) => action === "setup" || action === "register",
                    ) && (
                      <p className="login-detail">
                        Sign in with your parent account or accept an invitation
                        from your family.
                      </p>
                    )}
                </div>
              ) : (
                <button
                  className="btn secondary"
                  style={{ marginTop: 18 }}
                  disabled={busy}
                  onClick={() => changeMode("login")}
                >
                  Back to sign in
                </button>
              )}
            </>
          )}
        </div>
      </section>
    </main>
  );
}
