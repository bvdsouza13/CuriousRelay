# Streamlined Family Experience Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make Curious Relay easy for a parent to join and configure, and for a child to use daily, with private family accounts, vivid consistent design and bounded specialist assistance.

**Architecture:** Refactor presentation around role-specific routes while preserving existing FastAPI domain rules and records. Add separate local-first-run and hosted registration modes, then enforce database and worker tenant isolation before enabling hosted registration. Agents return reviewable proposals through existing services; they never own authentication, scores, balances or deletion.

**Tech Stack:** Existing Next.js App Router/TypeScript, FastAPI, SQLAlchemy/Alembic/PostgreSQL, maintained account library, Procrastinate and LangGraph. Keep local speech and existing reviewed-content adapters.

**Spec:** [Streamlined family experience design](../specs/2026-11-30-streamlined-family-experience-design.md). The user subsequently authorized all changes and thorough testing. Separate private family accounts and Curious Relay with family customization are implemented locally. See the current verification report for evidence and remaining live/device gates.

## Global constraints

- Product name is Curious Relay; household display names are customizable.
- One app provides Parent and Child views. Opening a child session removes parent privileges; returning requires reauthentication.
- External child-data processing remains disabled. Whisper is not a reasoning model.
- Preserve exact-version content review, explicit journal saves, separate sibling records, immutable evidence and idempotent rewards.
- Existing legacy installation and family data stay unchanged; no migration or public deployment is part of implementing this plan locally.
- Hosted registration cannot be enabled before tenant isolation, verification/recovery mail and HTTPS prerequisites pass.
- Public family owners receive household permissions, not platform operator access.
- No default/shared password, browser-held API keys, automatic demo seeding into real families or silent feature disablement.

## Review focus

1. Shared tablet or second tab retains old parent/child/family data after scope changes: Tasks 2, 3 and 5 must reject stale reads/writes and clear client state.
2. Parent changes a child selector or navigates Back during an unsaved draft: Task 2 preserves or explicitly resolves drafts; it never applies edits to another child.
3. Repeated signup/invite/apply requests arrive concurrently or after a timeout: Tasks 3, 5 and 6 prove atomic, idempotent behavior without duplicate families/rewards/proposals.
4. Disabled modules, partial permissions or empty approved catalogs hide the apparent next step: Tasks 2 and 4 show actionable, scoped empty states and never expose unauthorized inbox counts.
5. Mail, model, microphone or network service fails: Tasks 3, 4, 5 and 6 retain local/manual paths, resumable setup/drafts and honest failure states.

## Delivery phases

| Phase | Outcome | Release condition |
|---|---|---|
| 1 | Visual direction and common components | Parent/child prototypes reviewed; palette and keyboard/touch behavior checked |
| 2 | Parent browser setup plus coherent navigation | Local new family can onboard; existing records and permission tests preserved |
| 3 | Connected child journeys and parent review inbox | Everyday reading/soccer/diary/reward tasks work without searching across tabs |
| 4 | Registration for separate families | Verification, recovery, invitations, family selection and isolation tested with two families |
| 5 | Bounded specialist helpers | Local/private and external/public provider boundaries, proposal review and fallback tested |
| 6 | Usability and hosted readiness | Real iPad and representative parent/child tasks observed; configured hosted services verified |

Tasks below are concrete engineering units. Tasks 2–3 can proceed in parallel after the visual contract; Task 5's isolation gates precede public rollout, regardless of UI completion. Each phase remains locally reviewable.

### Task 1: Shared visual system and reviewable screen designs

**Files:** modify `apps/web/app/globals.css`, `apps/web/components/ui.tsx`, `apps/web/lib/strings.ts`; create `apps/web/lib/design-tokens.ts` and approved illustration assets under `apps/web/public/`; add the selected visual references to this spec.

**Interfaces:** `areaTheme(area: 'reading' | 'soccer' | 'explore' | 'space' | 'goals')` returns the common icon/color identity. Appearance is `vivid | quiet`, independent of age, reading level and permissions. Existing stored theme preferences must map explicitly, without resetting them.

- [x] Prepare Parent Overview, Child Today and Create Account designs using the recommended Sky & Mint palette. Validate normal, large-text and Quiet examples; obtain one visual direction before replacing screens.
- [x] Define semantic tokens for surfaces, text, actions, subject accents, focus and status. Use the spec's exact palette pairs; avoid per-component arbitrary shades and normal-size text over untested gradients.
- [x] Update common button, field, card, empty/error state and dialog components. Use a consistent sans-serif family, labeled icons, visible focus and 48px primary targets; avoid needless motion.
- [x] Run `npm run typecheck`, `npm run lint`, `npm run build`; capture the three reference screens at tablet portrait/landscape and narrow mobile width. Check 200% text/zoom and overflow. No test should merely mirror a CSS class.
- [x] Record the chosen design and commit only task-owned implementation and reviewed assets once the build is being executed; never include browser chrome screenshots in distributable assets.

### Task 2: Parent and Child route shells with stable context

**Files:** modify `apps/web/components/RelayApp.tsx`, `Caregiver.tsx`, `Supporting.tsx`, `packages/api-client/index.ts`; create `apps/web/components/parent/ParentShell.tsx`, `ParentOverview.tsx`, `ChildContext.tsx`, `apps/web/components/child/ChildShell.tsx`, `apps/web/lib/navigation.ts`; replace or adapt `apps/web/app/[[...route]]/page.tsx` without conflicting catch-all routes. Test `tests/browser/navigation.spec.ts` and existing session/client suites.

**Interfaces:** parent paths `/parent`, `/parent/children/[id]`, `/parent/plan`, `/parent/library`, `/parent/settings`; nested details preserve child/resource IDs in authorized URLs. Child paths remain or redirect from current routes to Today, Coaches, Explore, My Space, My Goals. `ParentChildContext` is an authorized selector, never a permission claim. All fetches retain expected-session binding.

- [x] Add failing browser cases: refresh/back retains parent section and selected child; direct link to another family's child is denied; user with reduced permissions sees only allowed sections; stale sibling tab cannot mutate after switching role.
- [x] Replace 16 parent tabs with five destinations from the design. Group existing screens under them and maintain a complete old-to-new route/feature mapping. Move developer tools to operator-only advanced access, separate from ordinary family ownership. Task 5 supplies backend capability separation; until then hide the developer surface from ordinary parent navigation without claiming that relocation alone changes authorization.
- [x] Implement parent-scoped read-only child preview as a separate rendering mode. Read from authorized parent endpoints; render no child write actions and do not add a privilege-bypass flag to child endpoints. Actual Open child space keeps the existing token rotation and reauthentication boundary.
- [x] Make draft ownership explicit during navigation/child changes. Prevent silent loss and cross-child reuse; never persist private draft contents in URL or localStorage.
- [x] Run the new navigation cases in both browser engines plus `npm run test:client`, session-binding/auth tests and type/lint checks. Review mapped capabilities, not only destination count; commit the completed task during execution.

### Task 3: Local browser account creation and resumable family setup

**Files:** create `packages/domain/curious_relay/onboarding.py`, `api_onboarding.py`, `apps/web/components/auth/CreateParentAccount.tsx`, `FamilySetup.tsx`; modify `config.py`, `cli.py`, `api.py`, `api_identity.py`, `seed.py`, API schema/client and login UI; create focused `tests/test_onboarding.py` and `tests/browser/onboarding.spec.ts`.

**Interfaces:** `GET /api/auth/options` reports `registration_mode: closed | local_first_run | hosted` and available actions; `POST /api/auth/setup` accepts only email/password/display names/timezone/region/currency. `provision_family(...)` is the shared atomic account/household/membership service; `initialize_family(...)` creates an empty real family, distinct from demo seed. Store resumable onboarding progress in the household's explicit configuration.

- [x] Write failing tests for empty local browser setup, setup after an existing account, concurrent setup, rollback after account-library commits, forbidden permission/admin fields, invalid origin/CSRF, and closed/hosted mode refusal of local setup.
- [x] Extract bootstrap provisioning with its outer transaction/advisory lock. Preserve CLI recovery. Permit setup only in explicitly configured loopback first-run mode; do not trust a client status check or forwarded header alone. Issue a normal scoped session and broadcast the same session transition as login.
- [x] Add Create parent account → family name → child → interests/accessibility/activities → optional voice permission → preview. Separate chronological age from reading accessibility/difficulty. Save each step; allow optional steps later. Local emails remain unverified until actual verification.
- [x] Keep the demo clearly separate and synthetic. Existing installations show Sign in/recovery appropriate to their deployment; they must not expose first-run owner creation.
- [x] Run onboarding/auth/security/browser tests; verify keyboard focus, validation, retry and refresh-resume. Update README/operations/API contract and regenerate OpenAPI client; commit the task during execution.

### Task 4: Connected activities and a unified parent review inbox

**Files:** create `packages/domain/curious_relay/api_parent_overview.py`, `apps/web/components/parent/ReviewInbox.tsx`, `apps/web/components/child/Today.tsx`; adapt `Coaches.tsx`, `CoachSources.tsx`, `TranscriptPlayer.tsx`, `DiaryRecorder.tsx`, `Wishlist.tsx`, `EvidenceReview.tsx`, `CatalogStudio.tsx` and existing supporting screens. Add `tests/test_parent_overview.py`, `tests/browser/family-journeys.spec.ts`.

**Interfaces:** `GET /api/parent/overview?child_id=...` returns scoped summary and `ReviewTask {id, kind, child_id?, resource_id, title, status, href, required_action}`. Aggregation reads current records; existing type-specific endpoints remain the only authority for approval. Stable source titles replace raw version IDs in ordinary child copy.

- [x] Write API tests for inbox scope, granular permission filtering including counts, stale approvals, concurrent confirmations and no side effects from listing tasks.
- [x] Create Today with continuation, equal reading/soccer entries, up to three visible routine steps and one interest suggestion. Provide an accessible route to all remaining routines and activities; limits are presentation only.
- [x] Connect soccer video/cues/practice/report/parent confirmation and reading passage/question/help/review into consistent step layouts. Keep independent-mode aid restrictions and score provenance. Preserve pause/resume and saved-draft state.
- [x] Connect wishlist → parent review → one reward reservation/redemption status. Keep diary record/review/edit/explicit save and visible caregiver access; never mine it for coach recommendations.
- [x] Add browser journeys for each handoff, approved-content-empty/module-disabled cases, service failure and draft recovery. Verify image/large-text/quiet variants and both browser engines; run the existing award/evidence/journal regression suites. Commit during execution.

### Task 5: Hosted independent-family registration, recovery and invitations

**Files:** extend `onboarding.py`, `api_onboarding.py`, `models/identity.py`, `auth.py`, `api_identity.py`, `db.py`, `models/application.py`, `jobs.py`, lifecycle services, `services/api/main.py`, worker/scheduler; create `mail.py` and Alembic migration(s); add registration/reset/verify/invite/family-picker UI; add `tests/test_registration.py`, `test_invitations.py`, `test_tenant_rls.py` and two-family browser cases.

**Interfaces:** `/api/auth/register`, `/verification/request`, `/verification/confirm`, `/password/forgot`, `/password/reset` under auth; `/api/caregiver-invitations` plus revoke and `/api/auth/invitations/accept`. Challenges are expiring, one-use, purpose-bound token hashes. Mail uses a configured canonical origin and a local capture adapter in tests. Multiple active memberships produce a defined family-selection-required login result; no unrestricted family session is issued.

- [x] Add failing atomicity tests for duplicate/concurrent email registration, orphan prevention, unverified login, verification/reset replay/expiry, generic unknown-email responses, and reset revoking all caregiver/child sessions.
- [x] Add explicit `Outbox.household_id`, validate job/resource tenant consistency, use composite tenant constraints where appropriate, and tenant-scope application DB access. Add RLS `USING` and `WITH CHECK` policies with a non-owner/no-BYPASSRLS runtime role; keep narrow identity lookup, worker claim and migration roles separate. Reapply transaction-local context after every new transaction.
- [x] Prove direct SQL isolation under the actual runtime role, including missing context and pooled connection reuse after commit/rollback. Test two families across SQL, graph/vector requests, uploads/downloads, job polling, caches, exports and erasure. Erasure of one family must not disable a shared adult's other membership.
- [x] Implement email verification and recovery using the maintained password manager, throttling and durable delivery. No raw challenge tokens in logs/API responses. Hosted signup uses empty-family initialization and never inherits legacy/demo records.
- [x] Replace wildcard/developer grants in `models/identity.py` owner defaults with explicit household grants. Add separately provisioned platform-operator authorization in `auth.py` and enforce it on developer/evaluation/destination/operational APIs and jobs; migrating existing memberships must not infer operator status from family ownership. Add direct-API/job tests that a newly registered family owner cannot invoke operator functions, assign that capability, or grant it through an invitation. Preserve legitimate household settings/review rights.
- [x] Replace owner-chosen passwords for added adults with revocable email-bound invitations. New invitees create credentials; existing adults authenticate and add only the invited membership. Tests must prove an invite cannot reset an existing password, edit other memberships or grant operator authority. Validate invite permissions and inviter authority again at acceptance. Implement explicit household selection and reauthentication that retains the chosen family; rotate scope-bound tokens and clear browser state.
- [x] Run signup → captured verification → setup for two test families, recovery, invitation, expired/revoked link and cross-family rejection in Chromium/WebKit. Keep public signup disabled until HTTPS, mail delivery, runtime database roles and hosted storage pass deployment checks. Update operations/configuration; commit during execution.

### Task 6: Bounded specialist agents with clear user outcomes

**Files:** create `packages/domain/curious_relay/agents/{schemas,tools,runner,planner,curator,reading,soccer}.py`, dedicated API and worker integration, and `apps/web/components/AgentProposal.tsx`; reuse `integrations/workflows.py`, quotas/providers/canonical retrieval and domain write services. Add `tests/test_agent_tools.py`, `test_agent_privacy.py`, `test_agent_proposals.py` and fixed evaluation cases.

**Interfaces:** `AgentRequest {kind, goal, authorized_scope, input_refs, request_key}`; `AgentProposal {id, kind, source_refs, proposed_actions, explanation, review_status, expires_at}`. Server constructs authorized_scope. Define an `AgentReasoningProvider` with declared locality/eligible data classes; no provider credentials are client-visible. This is new capability beyond existing fixed excerpt generation.

- [x] Start with curator and parent planning prototypes on synthetic fixtures. Implement allowlisted tools such as read-approved-content, read-enabled-goals, propose-routine and propose-drill-plan; no arbitrary SQL, browser, shell or unconstrained network tools.
- [x] Test unauthorized tools, cross-family selectors, stale sources, prompt injection in retrieved content, fabricated evidence, duplicate apply, cancellation, time/request budget exhaustion and disabled provider. Private-input requests must fail closed before any external provider call.
- [x] Implement bounded LangGraph selection/tool/validation steps with explicit iteration/time/token limits, cancellation and auditable tool outcomes. Keep reasoning traces/private input out of broad logs; show a concise explanation and source references rather than internal deliberation.
- [x] Apply proposals only through explicit authorized parent actions and existing idempotent domain services. Reading and soccer agents may suggest eligible material but cannot award points, change mastery, bypass independent-mode aid rules, confirm practice or publish content.
- [x] Require a configured/evaluated local reasoning provider for private child/family inputs; use deterministic fallbacks until then. Public instructional curation may use existing eligible external adapters under exact grants. Do not route diary/answer/voice/finance records to external models.
- [x] Evaluate grounding, usefulness, source validity, isolation, cost and latency on fixed synthetic cases before child-facing expansion. Record actual local/live provider tests separately from fixtures; commit during execution.

### Task 7: Usability validation, regression and deployment handoff

**Files:** extend `tests/browser/`, existing backend/client suites, `docs/verification.md`, `docs/status.md`, `docs/operations.md`; create a short usability script and a single development launcher under `scripts/` with documented stop/status behavior.

- [x] Run the complete existing backend/client/browser suites after integration, plus type/lint/build/migration and runtime-role RLS checks. Add targeted cases from Tasks 1–6 without replacing the original permission/recovery tests.
- [ ] Observe a parent creating a family, adding a child, finding a review and returning from child preview; observe a child choosing/resuming reading, soccer and diary. Treat tap counts and completion rates as measurements, not guaranteed outcomes.
- [ ] Test physical iPad portrait/landscape, VoiceOver/keyboard, large text/zoom, reduced motion, denied/interrupted microphone, flaky network, app resume and caregiver reauthentication. Include a quieter age-respectful presentation. Desktop WebKit results do not substitute for these checks.
- [x] Make local start/stop/status one command for development. Hosted process supervision owns API/web/worker/scheduler startup; family onboarding never asks parents to run Terminal commands or manage provider keys.
- [ ] Before any public beta, verify configured real email flows, HTTPS/cookies, backup/restore and erasure replay, resource limits, model boundaries and operator access. Capture current implementation/screenshots and honest unverified gates, then prepare a concrete release review. Do not deploy or migrate legacy family data implicitly.

## Plan self-review

The design's onboarding, role separation, parent grouping, child priorities, connected journeys, color/accessibility, multi-family scope and agent boundaries map to Tasks 1–7. All five review-focus conditions have named owning tasks. No new framework or billing system is necessary. Actual deployment/email/local-reasoning selections remain operator choices with disabled fallbacks; they do not block local implementation and captured-mail tests. Visual direction remains proposed for review, and functionality is not represented as already changed.

Independent builder review completed on 30 November 2026. Its two material findings—backend platform/family authority separation and existing-account invitation semantics—are explicitly incorporated above.

## Execution status

Software implementation for Tasks 1–6, the local launcher and automated integration verification are complete. Commit substeps were intentionally not executed in the initially untracked checkout; no deployment or push was made. The final integration report records test results, saved screenshots, security-review fixes, and the existing local database/media backup. No public deployment, real provider credentials, legacy-app import or real-participant/device study was performed. Unchecked Task 7 acceptance items require those environments/participants and are not represented by fixture results.
