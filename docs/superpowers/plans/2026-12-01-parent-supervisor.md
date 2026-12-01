# Parent Supervisor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Let a parent make and refine one request that delegates to multiple existing specialists and produces one explicitly reviewed plan or set of private drafts.

**Architecture:** Add a model-driven supervisor in a custom LangGraph workflow above restricted, read-only specialist adapters. Preserve deterministic validation and transaction-controlled writes behind parent review. PostgreSQL stores private run records and reference-only checkpoints; the existing queue runs bounded local inference.

**Tech Stack:** Existing Next.js/React/TypeScript, FastAPI/Pydantic/SQLAlchemy, PostgreSQL/Alembic, LangGraph/PostgresSaver, Procrastinate, pytest and Playwright; an evaluated local structured-output model adapter.

**Spec:** [Proposed parent-supervisor design](../specs/2026-12-01-parent-supervisor-design.md). Read it before execution. **Implemented and verified on 1 December 2026.** Parent-only interaction was selected by the user; the remaining details are recommendations.

## Global Constraints

- Parent requests first; children receive only approved plans or separately published content.
- No cloud processing of private child data, automatic publication, points awards, payments or messages.
- Preserve all four existing specialist entry points and both existing experience workflows.
- Planning tools are read-only. Only the deterministic apply service can write reviewed effects.
- PostgreSQL is canonical; vector and Neo4j services are optional, with existing grants and filters.
- Plan for household-local today only; past/future dates are rejected and midnight invalidates a pending apply until a fresh preview. Require current parent `settings:manage` and `content:approve` capabilities and recent authentication.
- Request goal is 1–1,000 characters; optional minutes are 1–180. At most six parent prompts/clarification turns per run, four model decisions, six tool calls, 16 candidates per tool and six effects per revision. A delegation decision may batch one to three calls executed sequentially; the server assigns task IDs. Structured preview-only edits do not call inference.
- Model-call limits: 6,000 input and 1,000 output tokens, 30-second timeout. Planning deadline: 120 seconds; recursion limit: 32; run expiry: 24 hours; shared household request limit: 30/hour. Consumed budgets survive replay.
- Context excludes raw journal text, hidden assessment fields, auth credentials and caregiver-only memory. Checkpoints contain references/hashes/counters only.
- Unknown durations remain unknown until explicitly supplied as parent estimates; never claim a hard time budget is satisfied by incomplete durations.
- Begin with sequential specialist reads and one local inference worker. Any later parallel reads use separate scoped sessions.
- Keep unrelated working-tree changes intact. Current unrelated edits include architecture/data-flow documents and diagrams; do not overwrite or stage them with this feature.
- Read `apps/web/AGENTS.md` and the installed Next.js guidance before frontend edits. Serialize production builds/type generation and browser servers; shared-port browser suites also run sequentially.

## Review Focus

1. Existing endpoints commit internally: supervisor planning must not create routines/drafts; combined apply must be atomic — Tasks 1 and 4.
2. A time-bounded request has missing duration metadata, conflicting restrictions or no eligible source: report/clarify without fabricated suitability — Tasks 1, 3 and 5.
3. A second parent tab, permission withdrawal, source edit or day change invalidates an old proposal: preserve reject/cancel and prevent stale apply — Tasks 2 and 4.
4. A worker restarts after a tool or write commit: reuse receipts, maintain budgets and prevent duplicate effects or cancelled-run resurrection — Tasks 2, 4 and 6.
5. A model returns injected instructions, forbidden tools, cross-family IDs, invalid JSON or endless delegations: enforce allowlists and stop safely — Tasks 3 and 6.

## File and interface map

| Files | Responsibility |
|---|---|
| New `packages/domain/curious_relay/agents/supervisor_schemas.py` | Strict request, decision, delegation, result, effect and review schemas |
| New `agents/specialist_services.py`; existing `agents/tools.py`, `api_agents.py`, `api_experience_workflows.py`, `next_activity.py` | Extract read-only eligibility/proposals; preserve current endpoint behavior and Today shortlist |
| New `agents/supervisor.py`, `agents/supervisor_provider.py`, `agents/supervisor_model_worker.py` | Graph, restricted decision protocol and local structured-output inference |
| New `supervisor_service.py`, `supervisor_actions.py`, `api_supervisor.py` | Authorize, persist/revise, validate and atomically apply reviewed bundles |
| New `agents/supervisor_worker.py`; existing `jobs.py` | Opaque-ID queue dispatch, execution lease, retries and cancellation fencing |
| Existing `api_family.py`, `api_catalog.py` | Extract flush-only authoring primitives without changing current endpoint transactions |
| New additive migration; existing `scripts/configure_database_roles.py`, `integrations/workflows.py`, `lifecycle.py` | Run/step uniqueness, checkpoint RLS, expiry, export/erasure |
| New `apps/web/components/SupervisorStudio.tsx`; existing `Caregiver.tsx`, feature/config files, generated API types | Parent entry, status, clarification, exact preview, revision/apply/reject; child result via existing Today |
| New `tests/test_supervisor_*.py`, `tests/browser/supervisor.spec.ts`, `evals/supervisor_cases.json`, `evals/supervisor_benchmark.py` | Service, durability, privacy, browser and actual-model evidence |

All unqualified Python file paths above are under `packages/domain/curious_relay/`. Proposed HTTP paths include `/api`.

### Task 1: Read-only specialist contracts and transaction boundaries

**Files:** Create `agents/supervisor_schemas.py`, `agents/specialist_services.py`, `supervisor_actions.py`, `tests/test_supervisor_specialists.py`; modify `agents/tools.py`, `api_agents.py`, `api_experience_workflows.py`, `api_family.py`, `api_catalog.py`, `next_activity.py` only at extraction seams.

**Interfaces:** `propose_specialist(db, principal, child_id, delegation) -> SpecialistResult`; `eligible_activity_pool(db, principal, at, limit=16) -> list[Candidate]`; existing Today still selects at most three cards. `SupervisorDecision` is `delegate|clarify|finish`. `ProposedEffect` is a discriminated union of `save_daily_plan|add_routine|create_story_draft|create_discovery_draft`. Candidates bind source kind/ID/version/hash and duration metadata; routine fingerprints include their whole authoritative payload. `create_routine_record(...)`, `create_private_draft_record(...)` flush and return rows without committing; wrapper endpoints retain their current commits.

- [x] Add `test_multi_specialist_reads_have_no_side_effects`, `test_sibling_and_family_candidates_rejected`, `test_unknown_duration_not_fabricated`, `test_candidate_pool_does_not_change_today_shortlist`, and `test_parent_transaction_can_rollback_all_new_records`. Assert zero new routines/drafts after reading proposals and no hidden assessment/diary text in outputs.
- [x] Run `uv run pytest tests/test_supervisor_specialists.py -q` and capture the missing-contract failures.
- [x] Implement the schemas and pure adapters, extracting rather than invoking committing API handlers. Reuse current grade/age/challenge, soccer constraints and source-lineage eligibility. Add the approved-story adapter as a workflow tool.
- [x] Run the new suite plus `tests/test_agent_proposals.py`, `tests/test_agent_tools.py`, `tests/test_agent_privacy.py`, `tests/test_experience_workflows.py`, `tests/test_next_activity.py`, `tests/test_social_stories.py`, `tests/test_supporting.py` and `tests/test_reading_curriculum.py`. Require compatibility and rollback assertions to pass.
- [x] Review the scoped change and commit only this task's files once authorized to execute.

### Task 2: Durable supervisor run, queue and bounded graph

**Files:** Create `agents/supervisor.py`, `agents/supervisor_worker.py`, `supervisor_service.py`, `api_supervisor.py`, `tests/test_supervisor_runs.py`, `tests/test_supervisor_worker.py`, `infra/alembic/versions/20261201_supervisor.py`; update router registration, jobs, checkpoint role policy and cleanup/lifecycle registration.

**Interfaces:** `build_supervisor_graph(services, provider, checkpointer)` uses reference-only `SupervisorState`. Canonical Items are `supervisor_workflow` and `supervisor_step`, with database-enforced unique household request keys and `(run_id, revision, task_id)` step identities. Run states: `queued|running|awaiting_input|awaiting_review|applied|rejected|cancelled|expired|failed`. `POST /api/agents/supervisor/runs` returns a run ID/status (202 for queued work); list/get are parent-scoped. `POST /runs/{id}/messages` accepts text, expected revision and request key, creates a new revision, and invalidates the old preview. `POST /runs/{id}/cancel` fences all later work. The worker uses current live caregiver session and capability checks.

- [x] Add tests for a two-specialist execution trace, request-key conflict, scoped list/get, parent-only access, worker restart, duplicate step delivery, cancellation mid-call, expiry, parent-session revocation and persisted budgets. Inspect actual checkpoint rows for reference-only state.
- [x] Run the new tests to establish failing behavior, then implement graph transitions `authorize → decide → delegate → observe → decide → validate → parent_review`. Add a clarification interrupt for `clarify`; deterministic fake providers exercise the graph before real-model integration.
- [x] Add canonical run/step uniqueness and explicit checkpoint RLS owner-kind support through both provisioning and additive migration. Initialize the checkpointer before taking application write locks, after the owner record is committed.
- [x] Register outbox dispatch/recovery and a stable per-run/revision lease. Store tool receipts before marking completion; reuse them on replay. Never send prompt text in job arguments or tracing.
- [x] Run run/worker tests, actual non-owner role checks, `tests/test_migrations.py`, `tests/test_tenant_rls.py`, lifecycle and worker restart regressions. Require cancellation/restart/expiry to fence late writes.
- [x] Review and commit the task's files.

### Task 3: Evaluated local supervisor reasoning

**Files:** Create `agents/supervisor_provider.py`, `agents/supervisor_model_worker.py`, `tests/test_supervisor_provider.py`, `evals/supervisor_cases.json`, `evals/supervisor_benchmark.py`; extend configuration/example settings and operator documentation. Keep `agents/provider.py`'s existing selector protocol backward compatible.

**Interfaces:** `SupervisorReasoningProvider.decide(context, *, timeout) -> SupervisorDecision`. Context contains the bounded parent request/clarifications, permitted tool descriptions and sanitized observations. Add `RELAY_SUPERVISOR_GGUF` and `RELAY_SUPERVISOR_EVALUATED_SHA256`; keep all new reasoning local. Grammar/structured output is parsed through the strict schema and validated again by application code. A server-controlled rules fallback reports `mode="rules"`; successful actual inference reports `mode="local_model"`.

- [x] Add fake-provider tests for valid decomposition, tool-result-driven follow-up, clarification, malformed JSON, invented refs/tools, injection in source titles, excessive calls/tokens and timeout. Assert no external request and no privileged fields entering model context.
- [x] Run tests and capture failure, then implement the richer provider and resource/token budgets in an isolated local execution process. The existing four-token selector is not reused as the supervisor planner.
- [x] Benchmark candidate local artifacts with synthetic data on the Mac. Record artifact/digest, license, hardware, cold/warm latency, routing accuracy and resource use before choosing the evaluated configuration.
- [x] Run at least 50 synthetic selection/decomposition cases plus adversarial cases. Gate model-driven rollout on ≥90% expected routing/clarification, zero accepted authorization/action/constraint violations, enforced deadlines and a recorded real multi-specialist inference run. If the artifact fails, retain the rules mode and report the unmet model milestone honestly.
- [x] Review provider behavior, configuration and evaluation evidence; commit the tested adapter and reproducible fixtures, excluding model binaries and private inputs.

### Task 4: Unified preview, edits and atomic parent approval

**Files:** Extend `supervisor_service.py`, `supervisor_actions.py`, `api_supervisor.py`; create `tests/test_supervisor_review.py`; extend source lifecycle cleanup tests.

**Interfaces:** `validate_bundle(db, principal, run, plan) -> ReviewedPreview`; `apply_bundle(db, principal, run_id, revision, preview_hash, request_key) -> ApplyReceipt`. `POST /runs/{id}/preview` accepts only schema-allowed edits plus expected revision and returns a new revision/hash. `POST /runs/{id}/decision` accepts `apply|reject`, revision, hash and request key. The hash binds every selected effect, source payload/version, profile/module settings, duration allocations and household-local plan date. One bundle transaction writes all effects and its receipt; model/worker code cannot invoke this endpoint with caregiver authority.

- [x] Add stale source/profile/permission/day, duplicate apply, simultaneous tab revision, fail-on-second-effect rollback, crash-after-commit retry and failed-apply-then-reject tests. Assert source edits invisible on card titles still invalidate review.
- [x] Run tests to demonstrate failures, then implement deterministic merge/validation and flush-only action application under current authorization, deletion barriers and source locks.
- [x] Ensure model explanations cannot assert unmet constraints are satisfied. Any missing required specialist result is visibly incomplete; a parent may explicitly create a new smaller preview, but it cannot silently become a complete plan.
- [x] Ensure story/discovery outputs remain pending publication, preserve exact lineage and are child-scoped. Published sources withdrawn after draft creation revoke relevant descendants through existing rules.
- [x] Run review, routine/reward, catalog, social-story, lifecycle and original experience-workflow suites. Confirm no score/award/publication changes occur during planning or applying a daily plan.
- [x] Review and commit the task's files.

### Task 5: Parent supervisor experience and child result

**Files:** Create `apps/web/components/SupervisorStudio.tsx`, `tests/browser/supervisor.spec.ts`; update `Caregiver.tsx`, feature metadata, generated OpenAPI/client types and documentation. Reuse existing design tokens and child Today components.

**Interfaces:** UI polls the scoped run/status API, sends revision-bound clarification/edit/decision requests, and aborts stale requests on child/session change. Entry is Parent → Family plan → Routines & goals → Plan with Relay. The child receives only existing daily-plan/draft-publication outputs.

- [x] Write browser journeys for a mixed reading/soccer request, a clarification turn, persisted reload, edit/review/apply, approved child Today, and a story draft requiring separate publication. Add restricted-parent and child API denial, forced failure with retained input, keyboard focus and mobile/tablet reflow assertions.
- [x] Implement the entry form, concise progress, source-linked preview, known/unknown duration display, incomplete-result handling, edit/reject/apply and recovery. Show whether local-model or rules mode produced the proposal.
- [x] Regenerate OpenAPI/client types; run frontend type checks and lint. Run the new browser spec in Chromium and WebKit, with real service fixtures and controlled model responses.
- [x] Inspect phone, tablet portrait/landscape and Quiet/large-text layouts. Keep private goals and raw model prompts out of browser logs and public error messages.
- [x] Review and commit the task's files.

### Task 6: End-to-end evaluation, privacy and gradual release

**Files:** Extend `tests/test_supervisor_lifecycle.py`, supervisor/browser/tenant suites, feature configuration, `docs/status.md`; create `docs/verification/parent-supervisor-2026-12-01.md` with the actual execution date/results when built.

**Interfaces:** `RELAY_SUPERVISOR_ENABLED=false` initially. Disabling blocks start/message/preview/apply, cancels queued planning and preserves GET/cancel/reject for authorized parents; existing child plans/drafts and specialist features remain available. Export omits internal traces/auth-session IDs and returns user-visible plan data. Erasure removes/fences run, step, checkpoint and queue state.

- [x] Test two newly registered families and sibling isolation through every supervisor endpoint, tool result, preview and referenced media; test no private content in vector/graph/provider payloads or checkpoints.
- [x] Exercise an actual worker crash and cancellation during inference; retry after an apply commit; remove a source/child while planning; disable the feature during a pending review. Require deterministic authorization and no duplicated effects.
- [x] Run full Python tests with local graph/speech opt-ins when installed; separately report actual local supervisor-model results. Run manifest validation, Ruff, API generation, client tests, type generation, type checks, lint and production build. Then run all four browser suites with serialized build/test output and shared ports.
- [x] Compare the supervisor with the current guided planner on the synthetic mixed-request set. Record required parent corrections, valid-plan rate, latency and resource use; do not claim improvement from architecture alone.
- [x] Obtain independent review of scope enforcement, private context, transaction/replay behavior and model evaluation. Fix findings and rerun affected checks.
- [x] Enable only after actual-model and functional gates pass. Record retained provider/device limitations, user instructions, exact commits, and flag rollback. Commit only reviewed supervisor files; publish only within the user's execution/publication authorization.

## Completion definition

Done means a parent can ask once, the model-driven supervisor genuinely selects and coordinates multiple permitted specialists, a revision can be resumed after reload/restart, and one exact approval safely applies the result to the child's existing experience. A new router name, an unevaluated model, fake-provider tests alone, or a diagram is not completion of the requested architecture.

Execution results and retained deployment/device limits: [verification report](../../verification/parent-supervisor-2026-12-01.md). Local model reasoning is enabled on the selected Mac; new deployments remain disabled by default.
