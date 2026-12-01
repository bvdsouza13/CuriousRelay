# Curious Relay design

Status: implementation design based on the supplied specification and owner answers on November 29, 2026. The [original specification](../../source-specification.md) is authoritative.

## Owner decisions

- Start fresh with synthetic data; no AJ import or changes to an existing installation.
- Develop on this Mac; prepare for a hosted server later. No public deployment or GitHub push.
- Local speech recognition first. External processing of child data stays disabled.
- English initially; one household with multiple children; separate Reading and Soccer Coaches; recorded lessons/embeds, not live broadcasts.

## Review

The specification is coherent but describes a substantial product, not a small chatbot. Its most important dependency is a shared authorization, versioning, media and job foundation. Diary recognition and lesson recognition share an adapter, but never share publication or indexing permissions. Participation and learning evidence remain different records. PostgreSQL is authoritative; graph/vector results are only candidates until checked against canonical records.

The first pilot includes both complete coaches, typed and dictated journals, authorized synchronized lesson transcripts, caregiver configuration/review, and a shared points/rewards service. Full requested scope additionally includes GraphRAG/evaluation and all supporting modules. Optional generated passages, combined missions, illustrations and live streams do not block the initial pilot.

## Approach

Selected implementation recommendation: local-first vertical increments using the required full stack. Each increment connects UI, API, persistence and relevant tests. Independent domain/provider work may proceed concurrently after interfaces are fixed.

Alternatives considered: building all infrastructure before any journey makes recorder and review risks surface too late; cloud-first speech adds unresolved child-data processing dependencies; a UI-only prototype fails the required working workflows. Neither is appropriate here.

## Deployment and code boundaries

Browser → same-origin reverse proxy → Next.js presentation and FastAPI `/api` endpoints. Python owns permissions and all business decisions. PostgreSQL owns application records, jobs and outbox. A separate worker performs bounded media processing and indexing. A separate scheduler enqueues timezone-aware occurrences and cleanup. Neo4j and Pinecone are optional at runtime, required integration implementations in phase 4. No silent substitution of fixture providers.

```
apps/web                         Next.js App Router + TypeScript + Tailwind
packages/api-client              generated OpenAPI types and typed HTTP wrapper
services/api                    FastAPI entry point
services/worker                 durable worker entry point
services/scheduler              scheduler entry point
packages/domain/curious_relay    shared Python models, rules, adapters, workflows
infra                           Compose, proxy, migrations and service setup
content/demo                    original synthetic catalogs/manifests/diagrams
tests                           unit, PostgreSQL integration and browser tests
evals                           fixed cases and actual execution reports
docs                            operating guide, coverage and verification evidence
```

## Identity and authorization

Use FastAPI Users local accounts with its SQLAlchemy/database session strategy and cookie transport, plus explicit CSRF middleware. The project is in maintenance mode; pin a tested version, monitor security updates and reassess before hosting. No self-written cryptography, browser tokens or second Next.js identity system. First caregiver is created by an interactive local administrative command, with owner-supplied credentials. No public registration or shared default password. Test credentials are generated and isolated in test storage.

Sessions have a household membership, role, optional child selector, absolute expiry and idle expiry. Transition to child mode revokes the caregiver session and issues a child-scoped session. Returning to caregiver mode requires credential verification. Sensitive actions require recent reauthentication. Every API loads scope and permissions from the session and membership. Module disablement is enforced in API dependencies. Child-readable responses omit hidden answers, rubrics, caregiver financial data and other children's records. CSRF, Origin checks, login limits and cookie settings are verified, including failure cases.

## Canonical records and transactions

Model household, caregiver, permission-bearing membership, child, preferences, module settings, consent, explicit memory, journal, draft, media, transcription job, content identity/version, source, approval, transcript/version/cue, coach profiles, attempts, assistance/exposure, practice/confirmation/observation, completion, versioned award rule, points ledger, reward reservation/request, goals, routines, projects, financial imports and normalized records.

Content versions are immutable. Approval references the exact payload hash and media/transcript versions. Corrections append new history. Initial authored samples are pending human review in real households; the distinct demo database can display them as unreviewed demonstrations. Publishing a resource locally does not require cloud indexing. Index readiness is tracked separately.

Award and redemption transactions lock a child's wallet, enforce unique event/rule keys and use an append-only integer ledger. New profiles default to five points per qualifying coach activity; reading correctness does not affect eligibility. Soccer requires caregiver confirmation. Reserve reward points on request, release on rejection/cancellation, settle once on fulfillment. Keep balance, reserved and available distinct. No money transfer.

Authoritative mutations and outbox events commit together. The dispatcher may enqueue twice; consumers must be idempotent. Job results include a generation/fencing token and expected version; canceled, expired, deleted, superseded or unauthorized jobs cannot commit late results.

## Speech and media

First portable Python backend: faster-whisper with a pinned locally installed model, CPU/int8 initially; compare whisper.cpp Metal on the Mac if latency warrants. Both require measured accuracy/latency before real-child rollout. No automatic model download during a child request. Cloud routes remain disabled until provider-specific contractual and effective privacy controls are verified. Model/engine absent → explicit unavailable status and typing, never fixture transcription.

Browser recorder requests microphone only on tap, detects MIME support, awaits final data, enforces bounds, releases tracks/object URLs and preserves text. Upload → durable job → editable recognition draft → explicit acceptance/save. Optimistic draft revisions prevent late work from overwriting edits. Default raw audio expires after acceptance/discard; abandoned/failed audio expires within 24 hours. Cleanup failures remain visible and retryable. Temporary audio is excluded from backups; retained journal text follows the household retention policy.

Lesson acquisition accepts authorized SRT, WebVTT, untimed text and owned/licensed originals. Validate type, duration, cue ordering/bounds, rights and processing/display/indexing scope. Plain text stays untimed. Transcription creates an unapproved draft. Review edits create a new version. Only exact approved versions appear in real-child lessons. Local HTML video and the documented YouTube player API supply playback time/seek; transcript absence leaves written instructions usable. Platform captions, stored transcripts and paraphrases have distinct labels and records.

Use protected local storage outside public assets, with opaque keys and a concrete private S3 adapter. Delivery checks active authorization, including range requests. FFmpeg inputs are local validated files, with protocol restrictions, deadlines and cleanup. Uploaded data never supplies shell commands or arbitrary remote fetch destinations.

## Coach behavior

Soccer selection deterministically checks target skill, participants, all equipment, duration, area, location, suitability and challenge. Unknown requirements fail eligibility. No heading drills or invented adaptations. Reviewed SVG diagrams must agree with equipment/player counts. A child requests confirmation; an authenticated caregiver confirms physical practice and a single award transaction follows.

Reading pins passage/question/rubric versions. One question at a time. Learning and independent-check modes differ in aid exposure; per-question assistance and prior exposure determine evidence labels. Constrained answers use deterministic checks; ambiguous open answers stay unresolved or caregiver-reviewed. Finish requires at least one response/action and every other item answered or explicitly skipped. Entirely skipped sessions receive no participation award. Listening-supported and repeat attempts are separately reported.

Seed target: 12 soccer drills, 12 starter passages plus 3 upper-elementary-interest and 3 middle-school-interest passages, 3 questions each (54); 8 soccer skills, 6 reading skills, the 6 specified interests; 4 soccer diagrams and 4 reading organizers; 3 video slots per coach with honest pending/unavailable states. No fabricated professional review or comprehensive K–8 claim.

## Retrieval and workflows

Use parameterized Neo4j templates; actual graph paths select candidate activities/evidence. Pinecone receives compatible application-generated embeddings in server-derived coach/household namespaces. Revalidate candidate ownership, consent, visibility, approval, exact version and tombstones in PostgreSQL before including it in a response. Hidden answers and private diary/attempt/financial data never enter shared indexes.

Separate GenerationProvider, EmbeddingProvider, TranscriptionProvider, optional ImageProvider and MediaStore contracts. Implement an OpenAI-compatible text/embedding adapter against documented endpoints; cloud credentials and consent are independent of adapter installation. Record embedding space identity/dimensions/metric/chunker; changes require a new destination, verified cutover and rollback. LangGraph orchestrates bounded coach retrieval and content review, not ordinary writes. PostgreSQL checkpoints contain minimal references and expire by policy (initial proposal: 7 days for inactive coach runs; publication audit lives separately).

## Supporting modules

Routines use local calendar occurrence IDs, with explicit DST policy: run once per occurrence; skip nonexistent local reminder instants and choose the first instance of repeated local times. In-app reminders first, no unconfigured external delivery. Games have their own schedules/permissions and do not consume points by default. Projects/wishlists reuse approvals/rewards. Discoveries and sports following display dated reviewed sources and honest stale/unavailable states. Help & Talk uses editable phrases and optional interpretation, without assessment or diagnosis. Financial CSV previews preserve originals and classify every row; Decimal/currency calculations require adequate data. Education and general savings remain distinct, with transparent contribution assumptions and allocation checks.

## Verification boundaries

Unit tests and isolated provider doubles validate rules; PostgreSQL integration tests validate locks and retry races; Playwright checks real authenticated flows. Desktop WebKit and iPad viewports do not count as physical iPad microphone verification. Actual local speech tests use authorized nonprivate recordings; provider accuracy is reported as observed errors/correction effort, not invented confidence. Live cloud checks and paid calls require separate authorization.

Evaluation fixes ≥14 cases before execution and compares vector-only, filtered-vector and graph-plus-vector under disclosed budgets. JSON/CSV results identify mode, corpus/config versions, latency and failures. A fixture run never establishes live retrieval quality. Final handoff lists implemented/verified, implemented/unverified, disabled, pending-review and not-built capabilities separately.

## Environment observations and remaining inputs

The workspace began empty. Mac is arm64 with 16 GiB RAM. Python 3.9.6 and uv are available; Node, Docker, PostgreSQL and FFmpeg were not found on PATH or the standard install paths checked. Establish project-local toolchains where feasible; runtime absence must remain an explicit verification gap. Use current compatible package versions and commit resolved lockfiles during setup.

Later owner inputs: first-caregiver credentials entered locally; approved instructional media/content; actual iPad test participation; hosting target and secrets; supported financial export examples; any future cloud processing approval. None requires real private data for initial implementation. No migration is pending because the owner chose a fresh installation.

## Official references checked

- [Next.js installation and runtime requirements](https://nextjs.org/docs/app/getting-started/installation)
- [Microphone secure-context requirements](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia)
- [Procrastinate stalled-job recovery](https://procrastinate.readthedocs.io/en/stable/howto/production/retry_stalled_jobs.html)
- [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence)
- [Pinecone data modeling](https://docs.pinecone.io/guides/index-data/data-modeling)
- [whisper.cpp](https://github.com/ggml-org/whisper.cpp)
