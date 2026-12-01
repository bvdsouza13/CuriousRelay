# Local signup — 30 November 2026

The user requested enabling signup on the existing Mac development installation. Their chosen account model remains a separate private family per new parent. The existing account and records must remain intact.

## Implementation choice

The existing first-run mode intentionally closes after any account or family exists. Hosted registration requires real storage, verified email and deployment configuration. Keep both contracts and add an explicit `local_signup` mode for synthetic local development. Reusing the existing `/api/auth/setup` session flow avoids a second client authentication path.

Local signup requires a demo/test database and loopback origins, host and connection. Accounts remain email-unverified. Requests use the existing CSRF protection, validation and throttling; email serialization and the provisioning transaction prevent duplicate families. Duplicate email returns a sign-in suggestion without changing the existing password. Each successful signup receives its own empty family and owner permissions, with no platform-operator grants.

The frontend exposes Create parent account and explains immediate local sign-in without email verification. The local launcher disables proxy-header trust; both API and web bind to loopback. Public hosting remains a separately configured deployment.

## Delivery checklist

- Add failing regressions for existing-account preservation, family isolation, duplicate races, email state, invalid configuration, CSRF, throttling and request boundaries.
- Implement the explicit mode and frontend handling.
- Exercise actual PostgreSQL and Chromium/WebKit signup journeys.
- Enable only the registration-mode key in the existing private `.env`, restart and check the running app.
- Record final verification evidence below.

## Verification

- New regressions failed before implementation (closed options, rejected local signup, missing setting and forwarded-header flag).
- Full backend suite: **278 passed, no skips**, 67.28 seconds, including actual PostgreSQL, local speech and graph checks. Command: `RELAY_RUN_LOCAL_SPEECH=1 RELAY_RUN_LOCAL_GRAPH=1 uv run pytest -q --tb=short`.
- Local signup browser journeys: **2 passed**, Chromium and WebKit, 9.8 seconds. Tests create two families, reject duplicate email, enforce child isolation, preserve original sign-in and confirm no email delivery.
- Existing hosted account journeys: **2 passed**, 17.0 seconds. Existing first-run journeys: **2 passed**, distinct fresh installations, 5.7/5.6 seconds.
- API client: **10 passed**. TypeScript, ESLint, Ruff and production Next.js build passed.
- The running installation advertises `local_signup`; a fresh browser opened the Create parent account form successfully. The smoke check did not create a persistent account.
- Only the registration-mode key in the private `.env` changed. The app was restarted. Before/after checks confirm the existing account, family, membership and child records are unchanged.

Logs are in `.local/local-signup-*.log`; the live signup screenshot is `.local/local-signup-ready.png`. This is local development signup without mailbox ownership verification. No SMTP messages were sent or public deployment enabled. Physical-device and hosting checks from the main release remain separate.
