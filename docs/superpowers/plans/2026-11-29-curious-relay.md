# Curious Relay Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans or superpowers:subagent-driven-development to implement this plan task-by-task. Track actual evidence; never mark a phase complete because files exist.

**Goal:** Build a private, accessible household application with independent Reading and Soccer Coaches, diary dictation, authorized synchronized lesson transcripts and the supporting modules in the source specification.

**Architecture:** Next.js presents one same-origin application; FastAPI owns permissions and rules. PostgreSQL is canonical, with a durable worker/scheduler and outbox; Neo4j/Pinecone are derived and fail independently of core family workflows.

**Tech Stack:** Next.js App Router, TypeScript, Tailwind, Python/FastAPI, SQLAlchemy/Alembic/PostgreSQL, FastAPI Users, Procrastinate, LangGraph, Neo4j, Pinecone, local Whisper, protected filesystem/S3 storage.

**Spec:** [Source specification](../../source-specification.md), [implementation design](../specs/2026-11-29-curious-relay-design.md).

## Execution status — 29 November 2026

All six phases now have their required local implementation and automated checks. Checked items mean the scoped local implementation/check exists; they do not imply physical iPad, live cloud, human content review or production acceptance. See [verification](../../verification.md) for actual commands/results and [delivery status](../../status.md) for the remaining external/device acceptance gates.

## Global constraints

- “Keep the two coach experiences independent.”
- “Do not expose database or AI credentials to the browser.”
- “Never invent successful provider calls, current news, account records, or completed verification.”
- “Do not make production data processing depend on an unverified privacy flag.”
- “Do not publish, deploy publicly, or push to GitHub without the owner’s separate approval.”
- Owner chose fresh synthetic data, local Mac development/later hosting, local speech first and disabled external child-data processing.

## Review focus

1. Session/profile changes during a media request must immediately stop authorization and reject late result writes (tasks 1, 3).
2. Worker death or duplicate delivery must not duplicate awards, cues or publications (tasks 2–6).
3. Edited/retired content must stop new retrieval while pinned historical attempts remain intelligible (tasks 4–8).
4. Repeated local dates/times and concurrent completion must produce one allowed award/occurrence (tasks 2, 9).
5. Browser speech support, silent audio and missing models must yield honest recoverable states (tasks 3, 11).

## Delivery map

| Phase | Working deliverable | Exit evidence |
|---|---|---|
| 1 | Authenticated household/profile shell, review foundation, protected storage, shared points and durable jobs | Login/CSRF/role and sibling tests; PostgreSQL schema; shell in portrait/landscape |
| 2 | Diary capture/review/save and authorized lesson transcripts | Real local STT separately recorded; caption import/review/seek; cleanup/retry/stale-revision tests |
| 3 | Independent complete coach journeys and original catalog | Soccer confirmation/one award; reading assistance/exposure/finish; hidden-answer checks |
| 4 | Real graph/vector integrations, LangGraph and evaluation | Actual paths, canonical revalidation, readiness/recovery; JSON/CSV evaluation with mode labels |
| 5 | Supporting family modules and Money & Future | Configurable routines/games/help/projects/discoveries/goals; deterministic imports/projections |
| 6 | Release verification, documentation and demo | Started app, browser checks, test evidence, actual graph counts and explicit remaining gaps |

Phases 1–3 establish the pilot; phase 4 and required phase-5 modules remain full product scope. Optional extensions follow core verification. No elapsed-time estimate substitutes for a gate.

## Task 1 — Secure runnable foundation (phase 1)

**Files:** `pyproject.toml`, `uv.lock`, `package.json`, `package-lock.json`, `infra/compose.yaml`, `infra/Caddyfile`, `packages/domain/curious_relay/{config,db,models,auth}.py`, `services/api/main.py`, `infra/alembic/`, `apps/web/app/`, `packages/api-client/`, `tests/test_auth.py`.

**Interfaces:** `create_app(settings: Settings) -> FastAPI`; `require_principal(request) -> Principal` (household_id, caregiver_id, role, child_id, permissions); `require_module(principal, module)`; `/api/auth/*`, `/api/me`, `/api/children`, `/api/settings`. All later endpoints use these dependencies.

- [x] Write authorization tests for anonymous rejection, CSRF, failed-login throttling, expiry, child privilege drop, reauthentication and sibling ID manipulation; run to establish failures.
- [x] Resolve/pin supported runtimes/dependencies and lockfiles; add a local-only first-caregiver command and no public registration.
- [x] Implement canonical identities/memberships/profile/module settings and Alembic migration; create separate demo/real DB and storage configurations.
- [x] Generate OpenAPI types; build accessible login/profile selection, five-area navigation, equally prominent coach cards and caregiver entry. Add recorder and transcript UI entry points immediately.
- [x] Run auth tests, API-schema validation, frontend type/lint/build and authenticated layout checks. Missing runtime evidence remains outstanding.

## Task 2 — Media, points and recoverable work (phase 1)

**Files:** `packages/domain/curious_relay/{storage,jobs,outbox,rewards,scheduler}.py`, `services/{worker,scheduler}/main.py`, `tests/test_rewards.py`, `tests/test_jobs.py`, `tests/test_storage.py`.

**Interfaces:** `MediaStore.put/open/delete`; `award_completion(principal, completion_id) -> AwardResult`; `request_reward/principal confirmation`; `enqueue_event(session, event)`; job payloads carry canonical IDs, expected version, purpose and generation token only.

- [x] Test duplicate/concurrent awards, reward reservation/release/settlement, wallet isolation and day boundaries against PostgreSQL; test traversal, revocation and oversized uploads.
- [x] Implement immutable integer ledger and versioned rules (new household default 5); protected filesystem/S3 stores; authorization on reads/ranges.
- [x] Install Procrastinate schema and worker, outbox dispatcher, bounded retry/stall recovery and separate scheduler. Fence late result writes; apply app idempotency even when the queue redelivers.
- [x] Verify worker termination/restart, concurrent attempts, deletion during work and storage orphan reconciliation. Run relevant test suites.

## Task 3 — Real recorded diary dictation (phase 2)

**Files:** `packages/domain/curious_relay/{journal,transcription}.py`, `packages/domain/curious_relay/providers/whisper.py`, `apps/web/components/DiaryRecorder.tsx`, `apps/web/app/my-space/`, `tests/test_journal.py`, `tests/browser/journal.spec.ts`.

**Interfaces:** `TranscriptionProvider.capabilities`, `transcribe(request: TranscriptionRequest) -> TranscriptionResult`; `/api/journal/drafts`, `/api/journal/recordings`, `/api/jobs/{id}`, `/api/journal/entries`; draft operations require expected revision.

- [x] Test text preservation, explicit-save requirement, foreign child denial, cancel/edit/re-record race, empty speech, denied consent, missing backend and cleanup failure.
- [x] Implement a real local timestamp-capable Whisper adapter with explicit model availability; fixtures remain test/demo-only.
- [x] Implement MIME detection, final recording event handling, size/time bounds, upload/job polling, editable recognition preview, deliberate replace/append and explicit save. Stop tracks/clear state on profile/logout/unmount.
- [x] Add recovery of uploaded drafts, 24-hour expiry of abandoned raw recordings, tracked cleanup of originals/temp files and safe error statuses.
- [x] Run service/browser tests and actual local inference; separately document the unexecuted physical iPad acceptance checks.

## Task 4 — Authorized synchronized lesson transcripts (phase 2)

**Files:** `packages/domain/curious_relay/{captions,lessons,publication}.py`, `apps/web/components/TranscriptPlayer.tsx`, `apps/web/app/caregiver/review/`, `tests/test_transcripts.py`, `tests/browser/transcripts.spec.ts`, `content/demo/media/`.

**Interfaces:** `parse_captions(bytes, format, duration_ms) -> list[Cue]`; `publish_version(principal, version_id, expected_hash)`; separate transcript/media/approval/index states. Cue IDs are stable within immutable versions; times are integer milliseconds.

- [x] Test SRT/VTT parsing, malformed/unordered/out-of-bounds/overlap cues, untimed text, permissions, duplicate transcription, stale approval and deletion races.
- [x] Implement authorized caption import and owned-media transcription jobs; record provenance and permitted uses; validate containers and bound conversion.
- [x] Implement caregiver synchronized review/correction and exact-version approval, plus local HTML video and documented YouTube player adapters.
- [x] Implement current-cue highlight, pause auto-scroll, jump/replay and unavailable/unsynchronized states. Keep text instructions usable independently.
- [x] Verify local demonstrator with genuinely aligned original authored media; label it synthetic and pending human review for real use. Test source/rate/seek changes and diary/catalog separation.

## Task 5 — Independent Soccer Coach (phase 3)

**Files:** `packages/domain/curious_relay/coaches/soccer.py`, `apps/web/app/coaches/soccer/`, `apps/web/components/DrillDiagram.tsx`, `content/demo/soccer.json`, `tests/test_soccer.py`.

**Interfaces:** `select_drills(principal, constraints: SoccerConstraints) -> SelectionResult`; `request_practice_confirmation`, `confirm_practice`; all use task-1 authorization and task-2 rewards.

- [x] Test all hard constraints including unknowns, no eligible activity, wrong-coach data, unapproved/retired content, self-confirmation and duplicate caregiver confirmation.
- [x] Implement target skill/time/participants/equipment/space/location selection, why-it-fits, steps/cues/citations, optional media and truthful fallbacks.
- [x] Add 12 original drills covering 8 skills and 4 validated diagrams; no heading. Preserve content versions and actual confirmation actor.
- [x] Add optional contextual observations and evidence-based progress/goals without mastery claims. Run full soccer/rewards tests and browser journey.

## Task 6 — Independent Reading Coach (phase 3)

**Files:** `packages/domain/curious_relay/coaches/reading.py`, `apps/web/app/coaches/reading/`, `content/demo/reading.json`, `tests/test_reading.py`.

**Interfaces:** `start_reading(principal, selection) -> SessionView`; `submit_answer(...expected_version)`; `request_hint`; `finish_reading`. Child payload models omit answer/rubric fields.

- [x] Test server-side answer secrecy including OpenAPI response serialization; passage/question version mismatch; learning versus independent help; repeated exposure; skipped/abandoned completion and participation regardless of correctness.
- [x] Implement one question at a time, sequencing/retelling, exact-answer checks, unresolved open answers, progressive help and provenance of caregiver corrections.
- [x] Add 12 starter + 3 upper-elementary-interest + 3 middle-school-interest passages with 54 questions and 4 organizers; record suitability separately from accessibility/challenge and review status.
- [x] Add separate reading progress and transparent goals; connect deliberate qualifying finish to one shared award. Run reading/rewards tests and browser journey.

## Task 7 — Providers, ingestion and actual GraphRAG (phase 4)

**Files:** `packages/domain/curious_relay/providers/`, `packages/domain/curious_relay/{retrieval,ingestion,workflows}.py`, `infra/neo4j/`, `scripts/{graph_counts,ingest,reconcile}.py`, `tests/test_retrieval.py`.

**Interfaces:** independent typed generation/embedding/image interfaces; `retrieve_evidence(principal, coach, eligible_ids, query) -> EvidenceBundle` containing actual paths/canonical version IDs; `run_coach_workflow` and `run_publication_workflow`.

- [x] Test wrong scope/domain, stale/deleted versions, unsupported citations, answer leakage, incompatible embedding spaces, partial indexing and disabled providers.
- [x] Implement real Neo4j constraints/upserts/parameterized path queries, Pinecone SDK queries/upserts with server-derived namespaces, and concrete generation/embedding HTTP adapters. Do not use DB existence checks as traversal.
- [x] Implement approved Markdown/text/PDF/manifest extraction, section chunking, outbox-driven indexing, freshness/readiness verification, tombstones, reconciliation and embedding cutover/rollback.
- [x] Implement bounded LangGraph coach/publication flows with minimal PostgreSQL checkpoints, authorization on resume/history and 7-day inactive coach-state cleanup.
- [x] Verify deterministic explicit demo traversal through the same contracts; separately record live Neo4j, Pinecone and model verification only if performed with authorization.

## Task 8 — Evaluation (phase 4)

**Files:** `evals/cases.json`, `evals/run.py`, `evals/results/`, `tests/test_evaluation.py`, `docs/evaluation.md`.

**Interfaces:** `run_suite(mode, corpus_version, config) -> EvaluationReport`; JSON and CSV share run ID, cases and failures.

- [x] Fix 10 coach cases plus 4 multimedia cases with expected evidence/outcomes before running.
- [x] Implement vector-only, filtered-vector and graph-plus-vector comparisons with shared corpus/model settings and explicit candidate/context/call budgets.
- [x] Measure constraints, expected evidence, citation validity, support rubric, no-result behavior and latency; distinguish automatic/human/model checks.
- [x] Execute available modes, export actual JSON/CSV and actual graph counts; label fixture checks as logic verification only.

## Task 9 — Supporting daily modules (phase 5)

**Files:** `packages/domain/curious_relay/{routines,explore,communication,goals}.py`, `apps/web/app/{today,explore,my-space,goals}/`, `tests/test_family_modules.py`.

**Interfaces:** scoped CRUD services using task-1 permissions, task-2 occurrences/rewards and task-4 publication.

- [x] Test disabled modules, reordered names, schedule/DST duplicates, game access without wallet changes, wishes/reservations and unsupported external content.
- [x] Implement editable routine templates/preview, in-app reminders, journal history/weekly participation, Help & Talk phrases and trusted adults, project saving, wishlists and approved links.
- [x] Implement reviewed discoveries, dated sports-following items, approved games/schedules and child-friendly goals; stale/offline/source-unavailable states stay explicit.
- [x] Add export/deletion and explicit interests/memory correction; never derive memory automatically from journals. Verify core features during graph/vector/generation outages.

## Task 10 — Money & Future (phase 5)

**Files:** `packages/domain/curious_relay/{finance,imports}.py`, `apps/web/app/caregiver/money/`, `tests/test_finance.py`, `docs/imports.md`.

**Interfaces:** `preview_import(bytes, format, currency) -> ImportPreview`; `apply_import(preview_hash)`; Decimal-based projection inputs/results with explicit assumptions.

- [x] Test valid/invalid/duplicate/unsupported/incomplete rows, unsupported current holdings/return claims, currency mismatches, allocation double-counting and zero/negative growth boundaries.
- [x] Implement a documented canonical CSV format plus any concrete supported provider format; retain originals separately and preview before apply.
- [x] Implement caregiver verified balances, holdings only with adequate data, separate education/general account allocations and transparent contribution projections; child sees approved summaries only.
- [x] Include fictional money lessons independent of real accounts, dated cost inputs and configurable education paths. Run financial tests; label unsupported formats and unknown official cost sources.

## Task 11 — Operational and device verification (phase 6)

**Files:** `README.md`, `.env.example`, `docs/{operations,privacy,verification,coverage,demo,pilot}.md`, `tests/browser/`, CI configuration.

- [x] Run all available unit/integration suites, generated-client checks, lint/type/build and authenticated Playwright journeys in tablet portrait/landscape.
- [x] Start available services, inspect redacted logs, run retention/export/delete/backup-recovery checks and separate missing infrastructure from code failures.
- [ ] Perform physical iPad microphone tests with the owner when available; do not relabel emulated tests as device evidence.
- [x] Record actual content/review coverage, integration status, dependencies, setup/secrets, recovery, five-minute demo and optional privacy-respecting pilot metrics. No automatic private-content analytics.
- [x] Conduct an independent code review; resolve material findings with regression tests. Keep unverified and unimplemented work visible in a status ledger.

## Later optional extensions

Runtime passage proposals with human review; combined missions with separate evidence/awards; additional providers; reviewed image generation; optional realtime diary speech; authorized genuine live-stream transcription. None is claimed by the recorded-media release.

## Spec coverage

Sections 1–5 → tasks 1–2 and 11; sections 6–7 → tasks 2–6 and 9–10; sections 8–10 → tasks 2–4 and 7; sections 11–12 → all phase gates and task 11; sections 13–16 → tasks 5–7; sections 17–18 → tasks 7–8; sections 19–20 → tasks 3–4; section 21 → task 11. Migration is intentionally not executed because the owner selected a fresh installation.

Completion follow-up: remaining implementation is tracked in `2026-11-29-remaining-milestones.md` and delivered in this workspace. The physical iPad item remains an owner/device acceptance check. Hosted provider, deployment and human content review gates are recorded in `docs/status.md`.
