import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import ts from "typescript";

// Execute the production client without introducing a separate test transpiler.
const source = await readFile(
  new URL("../packages/api-client/index.ts", import.meta.url),
  "utf8",
);
const { outputText } = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
});
const { api, clearSessionClient } = await import(
  `data:text/javascript;base64,${Buffer.from(outputText).toString("base64")}`
);

function deferred() {
  let resolve;
  const promise = new Promise((complete) => { resolve = complete; });
  return { promise, resolve };
}

test("a mutation waiting for CSRF cannot write old child text into a new session", async (t) => {
  clearSessionClient();
  const oldCSRF = deferred();
  let csrfRequests = 0;
  let child = "first-child";
  const phrases = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    if (url === "/api/auth/csrf") {
      csrfRequests += 1;
      if (csrfRequests === 1) return oldCSRF.promise;
      return Response.json({ csrf_token: "current-token" });
    }
    assert.equal(url, "/api/communication/phrases");
    assert.equal(options.method, "POST");
    phrases.push({ child, ...JSON.parse(options.body) });
    return Response.json({ id: "saved-phrase" });
  });
  const oldRequest = api("/communication/phrases", {
    method: "POST", body: JSON.stringify({ text: "First child's private words" }),
  }).then((result) => ({ result }), (error) => ({ error }));

  clearSessionClient();
  child = "second-child";
  await api("/communication/phrases", {
    method: "POST", body: JSON.stringify({ text: "Second child's own words" }),
  });
  oldCSRF.resolve(Response.json({ csrf_token: "old-token" }));
  const outcome = await oldRequest;
  assert.equal(outcome.error?.name, "AbortError");
  assert.deepEqual(phrases, [{ child: "second-child", text: "Second child's own words" }]);
});

for (const stage of ["response", "body"]) {
  test(`private ${stage} arriving after a session change is discarded`, async (t) => {
    clearSessionClient();
    const delayed = deferred();
    const waiting = deferred();
    const privateData = { entries: [{ text: "Previous child's journal" }] };
    t.mock.method(globalThis, "fetch", async () => {
      if (stage === "response") {
        waiting.resolve();
        return delayed.promise;
      }
      const response = Response.json(privateData);
      response.json = () => { waiting.resolve(); return delayed.promise; };
      return response;
    });
    const oldRequest = api("/journal").then((result) => ({ result }), (error) => ({ error }));
    await waiting.promise;
    clearSessionClient();
    delayed.resolve(stage === "response" ? Response.json(privateData) : privateData);
    const outcome = await oldRequest;
    assert.equal(outcome.error?.name, "AbortError");
    assert.equal(outcome.result, undefined);
  });
}

test("mutations retain the originating session binding after accepting a session", async (t) => {
  clearSessionClient();
  let boundSession;
  t.mock.method(globalThis, "fetch", async (url, options) => {
    if (url === "/api/me")
      return Response.json({}, { headers: { "X-Relay-Session": "original-session" } });
    if (url === "/api/auth/csrf")
      return Response.json({ csrf_token: "csrf-token" });
    boundSession = options.headers.get("X-Relay-Session");
    return Response.json({ id: "saved-phrase" });
  });
  await api("/me");
  clearSessionClient(true);
  await api("/communication/phrases", { method: "POST", body: JSON.stringify({ text: "Private words" }) });
  assert.equal(boundSession, "original-session");
});

test("an obsolete session response cannot replace the current request binding", async (t) => {
  clearSessionClient();
  const oldIdentity = deferred();
  let identityRequests = 0;
  let boundSession;
  t.mock.method(globalThis, "fetch", async (url, options) => {
    if (url === "/api/me") {
      identityRequests += 1;
      return identityRequests === 1 ? oldIdentity.promise : Response.json({}, {
        headers: { "X-Relay-Session": "current-session" },
      });
    }
    if (url === "/api/auth/csrf") return Response.json({ csrf_token: "csrf-token" });
    boundSession = options.headers.get("X-Relay-Session");
    return Response.json({ id: "saved-phrase" });
  });
  const obsolete = api("/me").catch((error) => error);
  clearSessionClient();
  await api("/me");
  clearSessionClient(true);
  oldIdentity.resolve(Response.json({}, { headers: { "X-Relay-Session": "obsolete-session" } }));
  assert.equal((await obsolete).name, "AbortError");
  await api("/communication/phrases", { method: "POST", body: JSON.stringify({ text: "Current words" }) });
  assert.equal(boundSession, "current-session");
});

test("session changes notify sibling tabs and discard their pending private responses", async (t) => {
  const browser = new EventTarget();
  const announcements = [];
  browser.localStorage = { setItem: (key, value) => announcements.push({ key, value }) };
  const originalWindow = Object.getOwnPropertyDescriptor(globalThis, "window");
  Object.defineProperty(globalThis, "window", { value: browser, configurable: true });
  t.after(() => {
    if (originalWindow) Object.defineProperty(globalThis, "window", originalWindow);
    else delete globalThis.window;
  });
  const client = await import(
    `data:text/javascript;base64,${Buffer.from(outputText).toString("base64")}#browser`
  );
  const privateResponse = deferred();
  let expiredEvents = 0;
  browser.addEventListener("relay-auth-expired", () => { expiredEvents += 1; });
  t.mock.method(globalThis, "fetch", async (url) => {
    if (url === "/api/auth/csrf") return Response.json({ csrf_token: "csrf-token" });
    if (url === "/api/auth/login") return Response.json({}, {
      headers: { "X-Relay-Session": "nonsecret-new-session-id" },
    });
    if (url === "/api/auth/logout") return new Response(null, { status: 204 });
    assert.equal(url, "/api/journal");
    return privateResponse.promise;
  });
  await client.api("/auth/login", { method: "POST", body: JSON.stringify({ email: "synthetic@example.com", password: "synthetic-test-value" }) });
  assert.equal(announcements.length, 1);
  assert.match(announcements[0].value, /^[a-f0-9-]{36}$/);
  assert.equal(expiredEvents, 0);
  const pending = client.api("/journal").catch((error) => error);
  browser.dispatchEvent(Object.assign(new Event("storage"), { key: "unrelated-storage-key" }));
  assert.equal(expiredEvents, 0);
  browser.dispatchEvent(Object.assign(new Event("storage"), { key: announcements[0].key }));
  assert.equal(expiredEvents, 1);
  privateResponse.resolve(Response.json({ entries: [{ text: "Old private journal" }] }));
  assert.equal((await pending).name, "AbortError");
  await client.api("/auth/logout", { method: "POST" });
  assert.equal(announcements.length, 2);
});


test("browser account setup binds subsequent requests to its new session", async (t) => {
  clearSessionClient();
  let binding;
  t.mock.method(globalThis, "fetch", async (url, options) => {
    if (url === "/api/auth/csrf") return Response.json({ csrf_token: "csrf" });
    if (url === "/api/auth/setup") return Response.json({ principal: { role: "caregiver" } }, { headers: { "X-Relay-Session": "setup-session" } });
    binding = options.headers.get("X-Relay-Session");
    return Response.json({ step: "child" });
  });
  await api("/auth/setup", { method: "POST", body: JSON.stringify({ email: "new@example.com" }) });
  clearSessionClient(true);
  await api("/onboarding");
  assert.equal(binding, "setup-session");
});

for (const path of ["/auth/child", "/auth/logout", "/me"]) {
  test(`active session operation ${path} carries its originating binding`, async (t) => {
    clearSessionClient();
    let binding;
    let establishing = true;
    t.mock.method(globalThis, "fetch", async (url, options) => {
      if (url === "/api/auth/csrf") return Response.json({ csrf_token: "csrf" });
      if (establishing) { establishing = false; return Response.json({}, { headers: { "X-Relay-Session": "original-scope" } }); }
      binding = options.headers.get("X-Relay-Session");
      return Response.json({}, { headers: { "X-Relay-Session": "response-scope" } });
    });
    await api("/me");
    clearSessionClient(true);
    await api(path, path === "/me" ? {} : { method: "POST", body: JSON.stringify({ child_id: "synthetic" }) });
    assert.equal(binding, "original-scope");
  });
}
