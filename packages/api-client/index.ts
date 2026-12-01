/** Same-origin HTTP client. Authentication and all decisions belong to FastAPI. */
import type { components, paths } from "./schema";
export type { components, paths } from "./schema";
type ExpandParams<Path extends string> =
  Path extends `${infer Before}{${string}}${infer After}`
    ? `${Before}${string}${ExpandParams<After>}`
    : Path;
type RelativeRoutes = {
  [Route in keyof paths]: Route extends `/api${infer Relative}`
    ? ExpandParams<Relative>
    : never;
}[keyof paths];
/** A removed/renamed OpenAPI route is a compile error in consumers. */
export type ApiPath = RelativeRoutes | `${RelativeRoutes}?${string}`;
/** Mutation payloads are checked against FastAPI's generated input schemas. */
export function jsonBody<Name extends keyof components["schemas"]>(
  schema: Name,
  value: components["schemas"][Name],
): string {
  void schema;
  return JSON.stringify(value);
}
export type Child = {
  id: string;
  display_name: string;
  age_range: string;
  reading_level: string;
  interests: string[];
  preferences: Record<string, unknown>;
  modules: Record<string, boolean>;
};
export type Household = {
  id: string;
  display_name: string;
  timezone: string;
  region: string;
  currency: string;
  language: string;
  modules?: Record<string, boolean>;
};
export type Principal = {
  household_id: string;
  caregiver_id: string;
  role: "caregiver" | "child";
  child_id: string | null;
  permissions: string[];
  demo: boolean;
  platform_operator?: boolean;
};
export type Session = {
  principal: Principal;
  household: Household;
  children: Child[];
};
export type FamilySelection = { family_selection_required: true; families: { id: string; display_name: string }[] };
export type LoginResult = Session | FamilySelection;
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}
let sessionGeneration = 0;
let sessionBinding: string | null = null;
let csrfToken: string | null = null;
let csrfPending: Promise<string> | null = null;
const sessionChangeKey = "relay-session-change";
export function clearSessionClient(preserveSession = false) {
  sessionGeneration += 1;
  if (!preserveSession) sessionBinding = null;
  csrfToken = null;
  csrfPending = null;
}
function expireBrowserSession() {
  clearSessionClient();
  if (typeof window !== "undefined")
    window.dispatchEvent(new Event("relay-auth-expired"));
}
function announceSessionChange() {
  if (typeof window === "undefined") return;
  try {
    // No credentials or family data enter storage; this only clears sibling tabs.
    window.localStorage.setItem(sessionChangeKey, crypto.randomUUID());
  } catch {
    // Request binding still rejects stale tabs when browser storage is disabled.
  }
}
if (typeof window !== "undefined")
  window.addEventListener("storage", (event) => {
    if (event.key === sessionChangeKey) expireBrowserSession();
  });
async function csrf(): Promise<string> {
  if (csrfToken) return csrfToken;
  const ticket = sessionGeneration;
  if (!csrfPending)
    csrfPending = fetch("/api/auth/csrf", {
      credentials: "same-origin",
      cache: "no-store",
    })
      .then(async (response) => {
        if (!response.ok)
          throw new ApiError(
            response.status,
            "The private family service is unavailable. Please try again.",
          );
        const data = (await response.json()) as { csrf_token: string };
        if (sessionGeneration === ticket) csrfToken = data.csrf_token;
        return data.csrf_token;
      })
      .finally(() => {
        if (sessionGeneration === ticket) csrfPending = null;
      });
  return csrfPending;
}
export async function api<T>(
  path: ApiPath,
  options: RequestInit = {},
): Promise<T> {
  const requestGeneration = sessionGeneration;
  const ensureCurrentSession = () => {
    if (requestGeneration !== sessionGeneration)
      throw new DOMException(
        "The session changed during this request.",
        "AbortError",
      );
  };
  const method = (options.method ?? "GET").toUpperCase();
  const headers = new Headers(options.headers);
  if (sessionBinding && (!path.startsWith("/auth/") || path === "/auth/child" || path === "/auth/logout"))
    headers.set("X-Relay-Session", sessionBinding);
  if (options.body && !(options.body instanceof FormData))
    headers.set("Content-Type", "application/json");
  if (!["GET", "HEAD", "OPTIONS"].includes(method))
    headers.set("x-csrftoken", await csrf());
  // CSRF retrieval may finish after sign-out or a profile switch. Never send
  // the previous session's payload with the browser's replacement cookie.
  ensureCurrentSession();
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      ...options,
      method,
      headers,
      credentials: "same-origin",
      cache: "no-store",
    });
  } catch (error) {
    ensureCurrentSession();
    if (error instanceof DOMException && error.name === "AbortError")
      throw error;
    throw new ApiError(
      0,
      "The family service could not be reached. Your work has not been submitted.",
    );
  }
  ensureCurrentSession();
  if (!response.ok) {
    let message = "That request could not be completed.";
    try {
      const body = await response.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (response.status === 422)
        message = "Please check the fields and try again.";
    } catch {}
    ensureCurrentSession();
    if (response.headers.get("X-Relay-Session-Changed") === "true")
      expireBrowserSession();
    if (response.status === 401) {
      message = "Please sign in again to continue.";
      if (
        requestGeneration === sessionGeneration &&
        !path.startsWith("/auth/") &&
        path !== "/me" &&
        typeof window !== "undefined"
      )
        window.dispatchEvent(new Event("relay-auth-expired"));
    }
    if (response.status >= 500 && response.status !== 503)
      message = "The family service is unavailable. Please try again shortly.";
    throw new ApiError(response.status, message);
  }
  if (response.status === 204) {
    if (path === "/auth/logout") announceSessionChange();
    return undefined as T;
  }
  const result = (await response.json()) as T;
  ensureCurrentSession();
  if (["/me", "/auth/login", "/auth/reauth", "/auth/child", "/auth/setup"].includes(path)) {
    sessionBinding = response.headers.get("X-Relay-Session");
    if (path !== "/me" && sessionBinding) announceSessionChange();
  }
  return result;
}
export const auth = {
  me: (signal?: AbortSignal) => api<Session>("/me", { signal }),
  login: (email: string, password: string, household_id?: string) =>
    api<LoginResult>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password, ...(household_id ? { household_id } : {}) }),
    }),
  reauth: (email: string, password: string, household_id?: string) =>
    api<LoginResult>("/auth/reauth", {
      method: "POST",
      body: JSON.stringify({ email, password, ...(household_id ? { household_id } : {}) }),
    }),
  child: (child_id: string) =>
    api<Session>("/auth/child", {
      method: "POST",
      body: jsonBody("ChildSelection", { child_id }),
    }),
  logout: () => api<void>("/auth/logout", { method: "POST" }),
};
export function errorMessage(error: unknown) {
  return error instanceof Error
    ? error.message
    : "Something went wrong. Please try again.";
}
