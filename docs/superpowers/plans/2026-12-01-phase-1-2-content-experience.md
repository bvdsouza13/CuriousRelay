# Phase 1–2 Content and Experience Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver useful first sessions and restored personal journeys, with parent-managed soccer embeds and original/authorized reading across all grade levels.

**Architecture:** Extend the existing versioned catalog, private family data and review workflows. PostgreSQL remains canonical; private media uses the existing storage adapter. Pinecone/Neo4j remain optional derived indexes and are not required for these experiences.

**Tech Stack:** Existing Next.js/React/TypeScript, Python/FastAPI/Pydantic/SQLAlchemy/Alembic/PostgreSQL, Local Whisper, LangGraph, optional Pinecone/Neo4j, pytest and Playwright.

**Spec:** [Phase 1–2 design](../specs/2026-12-01-phase-1-2-content-experience-design.md).

## Execution record — completed 1 December 2026

The user authorized execution and then requested LangGraph workflows after the core build. The delivery checklist below records the completed scope. The original detailed task recipes remain below; their per-step boxes preserve the original instructions rather than asserting that every suggested commit or prescribed test order was used. No initial Git commit was made in this unborn, untracked repository. The [release verification](../../verification/phase-1-2-2026-12-01.md) is authoritative for commands, results and provider/device limits.

- [x] Task 1 — grade-aware reading, private assessment fields, strategies and IXL navigation.
- [x] Task 2 — parent video authoring, shared deliberate-load playback, permissions and manual outage fallback.
- [x] Task 3 — both original starter manifests, 85 review candidates and three routine templates.
- [x] Task 4 — exact preview, explicit review, atomic/idempotent activation and setup/Overview entry points.
- [x] Task 5 — eligible next actions, exact opening checks, local-day completion and existing visual tokens.
- [x] Task 6 — guided journal, accurate week view, chosen highlights and safe save/delete races.
- [x] Task 7 — reviewed social stories, illustrations, pinned sessions and revocation.
- [x] Task 8 — private contextual help, relationship cards and optional conversation practice.
- [x] Task 9 — illustrated building collections and wishes with preserved reward reservations.
- [x] Task 10 — canonical SQL and permission-checked optional indexes; private data exclusions and erasure.
- [x] Task 11 — complete API journeys, 368 passing backend tests, 76 distinct passing browser cases, client/build/lint checks, independent review and rollout/rollback documentation.
- [x] Added Task 12 — two durable LangGraph workflows with parent review, source freshness and recovery.

The unmocked YouTube check was attempted but playback could not be verified. Physical iPad/VoiceOver, evaluated GGUF inference and human educational approval remain explicit acceptance limits; they are not reported as completed tests.

## Global Constraints

- PostgreSQL is authoritative for identity, authorization, publication, content versions and activity state.
- Core phases 1–2 work when Pinecone, Neo4j, model providers and YouTube metadata lookup are unavailable.
- Each family remains private; all new child data participates in scoped export and erasure.
- External processing of private child data remains disabled; local speech remains optional per child.
- Parent-authored instructional content is household-private by default and child-visible only after exact-version approval.
- No automatic publication of demonstration content, new channel uploads or revised resources.
- Keep five child destinations and five parent destinations; use focused subcomponents.
- Grade suitability, age/content suitability and reading accessibility/challenge remain separate.
- Answer keys, scoring rubrics and unrevealed hints never enter child payloads or retrieval contexts.
- Preserve existing reading sessions, draft revisions, reservations, custom routines and family content.
- Read the installed Next.js guidance required by `apps/web/AGENTS.md` before editing frontend code.

## Review Focus

1. Old pinned reading sessions and missing grade metadata remain usable without silently claiming all-grade suitability — Task 1.
2. Metadata outage or absent transcript does not prevent manual video authoring; disabled external media blocks both legacy and catalog playback — Task 2.
3. Retrying activation never duplicates resources or overwrites customized family data — Task 4.
4. Weekly participation remains accurate with over 100 entries, timezone changes and daylight-saving boundaries — Task 6.
5. Retired content, deleted private relationships and stale asynchronous work cannot restore visibility across sessions or families — Tasks 7–11.

## Scope and sequence

Numbered phases 1 and 2 are in scope, plus the requested video/reading integration. Live sports news, discovery generation, My Future, finance expansion and restore UI remain outside this release. Existing bounded agents can use approved new content; no new general chat agent is required.

Execute Tasks 1 and 2 independently, then Task 3 and Task 4. Tasks 5 and 6 complete Phase 1. Tasks 7–9 deliver Phase 2 and can be developed in parallel after shared schemas are stable. Task 10 checks derived-index boundaries, and Task 11 verifies the complete release. Every task includes its own scoped tests and lifecycle handling; Task 11 is not the first security review.

All paths below are repository-relative. API paths include `/api`. Proposed names below are contracts, not claims that files already exist. Preserve existing conventions. For repository-wide API changes run `uv run python scripts/export_openapi.py` then `npm run generate:api` before frontend checks. Do not commit unrelated untracked files from this workspace; checkpoint only reviewed task changes if using git commits.

## File and data boundaries

| Area | Main files and responsibility |
|---|---|
| Grade/strategy catalog | New `packages/domain/curious_relay/reading_curriculum.py`; extend `coaches/schemas.py`, `api_catalog.py`, `api_coaches.py`, `coaches/reading.py` |
| Video normalization/playback | New `media_sources.py`, `api_video_resources.py`, `apps/web/components/VideoLibrary.tsx`, `YouTubePlayer.tsx`; adapt `api_lessons.py`, `CoachSources.tsx`, `TranscriptPlayer.tsx` |
| Starter provisioning | New `starter_packs.py`, `api_starter_packs.py`, `content/starter/manifest.json`, `StarterPackReview.tsx`; extend `api_onboarding.py` and `components/auth/FamilySetup.tsx` |
| Today/journal | New `next_activity.py`, `child/NextActivity.tsx`, `JournalWeek.tsx`; extend `api_family.py`, `api_journal.py`, `DiaryRecorder.tsx` |
| Personal journeys | New `social/schemas.py`, `api_social.py`, `models/social.py`, `SocialStoryEditor.tsx`, `SocialStoryPlayer.tsx`, `ContextualHelp.tsx`, `SupportCardEditor.tsx`, `RelationshipCards.tsx`, `BuildingCollection.tsx` |
| Shared boundaries | `services/api/main.py`, `models/__init__.py`, `lifecycle.py`, `integrations/canonical.py`, `integrations/retrieval.py`, `apps/web/lib/types.ts`, generated API types, existing review inbox |
| Migrations | New revision(s) under `infra/alembic/versions/`; extend existing migration/RLS tests. Use additive nullable metadata/defaults, never rewrite historical content hashes |

Canonical new instructional kinds: `reading_strategy`, `external_resource`, `social_story`, with strict typed payloads and explicit draft defaults. Reuse `ContentVersion` publication. Existing `source`, `passage`, `drill`, `video`, `visual` remain unchanged except additive validated metadata. Do not make new kinds indexable by default.

Private records: use explicitly scoped `Item` kinds for `journal_day`, `journal_highlight`, `support_card`, `relationship_card`; extend existing wish payloads. Never rely on `Item`'s default approval. Story sessions use a dedicated `StorySession` model with household/child/version/revision/status. Register all kinds/models with export/erasure and apply existing household/RLS/deletion barriers.

### Task 1: Grade-aware reading, strategies and IXL resources

**Files:** Create `reading_curriculum.py`, `apps/web/components/ReadingLibraryEditor.tsx`; modify the reading/catalog files in the map, `Coaches.tsx`, `CatalogStudio.tsx`; tests `tests/test_reading_curriculum.py`, `tests/test_question_validation.py`, `tests/browser/reading-library.spec.ts`.

**Interfaces:** `GradeCode = Literal["PK", "K", "1", …, "12"]`; `grade_order(code: GradeCode) -> int` maps PK=-1, K=0. `Passage` adds nullable `grade_min`, `grade_max` plus `strategy_version_ids: list[str]`; preserve legacy `pack`. Extend stable skill IDs with `vocabulary_context`, `compare_contrast`, `text_structure`, `author_purpose`, `perspective`, `theme`, `argument_evidence`. `ReadingStrategyPayload` contains `domain="reading"`, stage (`before|during|after`), original guidance, compatible skills, source/usage metadata. `ExternalResourcePayload` contains `provider="ixl"`, HTTPS URL, title, grade range, skills, access note, reviewed date/status. Existing catalog publication approves exact versions. Add optional `grade` filter to the existing passage route and `GET /api/coaches/reading/coverage` returning grade/skill draft and approved counts for parents, approved counts only for children.

- [ ] Write `test_legacy_session_and_grade_filter`, `test_private_assessment_fields_not_exposed`, `test_ixl_open_not_assessment`: old pinned versions load; unknown grade never matches all grades; grade and challenge are independent; reversed grades rejected; keys/rubrics/unrevealed hints absent; external navigation creates no score/points.
- [ ] Run `uv run pytest tests/test_reading_curriculum.py tests/test_question_validation.py -q`; confirm new expectations fail before implementation.
- [ ] Add strict schemas and backward-compatible filters; make strategy aids learning-mode only, track assistance, and preserve human review for free text. Authoring forms replace raw JSON for these paths; expose external provider and access notes. IXL links are curated, not a crawler or login integration.
- [ ] Run the focused tests and `npx playwright test tests/browser/reading-library.spec.ts`; require all configured projects passing. Check a resumed old session after publishing a revised passage.
- [ ] Review exact diff and update task status; selectively checkpoint if using commits.

### Task 2: Parent video library and consistent embedded playback

**Files:** Create `media_sources.py`, `api_video_resources.py`, `VideoLibrary.tsx`, `YouTubePlayer.tsx`; modify `api_catalog.py`, `api_lessons.py`, `CoachSources.tsx`, `TranscriptPlayer.tsx`, `Caregiver.tsx`; tests `tests/test_video_library.py`, `tests/browser/video-library.spec.ts`.

**Interfaces:** `normalize_youtube_url(url: str) -> YouTubeReference(provider_id, canonical_url)` accepts supported single-video forms, validates an 11-character ID, rejects channel/playlist-only URLs and HTML. `POST /api/caregiver/videos/preview {url}` returns normalized reference, optional metadata and `metadata_status: checked|unavailable`; failed lookup permits manual title/creator/duration. Existing catalog create/review routes persist the video. `GET /api/coaches/soccer/videos?skill=…` returns authorized standalone/linked cards. Both this and existing lesson/media endpoints use `PlaybackDescriptor {resource_id, version_id, provider, provider_id, playback_allowed, disabled_reason, start_ms?, end_ms?, transcript_version_id?}`.

- [ ] Write URL normalization, fake-domain/unsafe-scheme, duplicate-within-family, outage/manual fallback, no-transcript, revoked-version and two-family tests. Add `test_external_permission_blocks_lesson_and_catalog` and player tests asserting zero YouTube requests before explicit load, no autoplay, cleanup on child switch, and useful errors for 100/101/150/153.
- [ ] Run `uv run pytest tests/test_video_library.py -q` and the focused browser spec to establish failing behavior.
- [ ] Implement URL normalization and fixed-provider metadata lookup with bounded timeout; never fetch an arbitrary supplied host or accept returned embed HTML. Parent preview records metadata/availability as checked or unchecked, visually reviews exact segments and manually approves. API keys are optional; server-side Data API discovery is not a dependency.
- [ ] Extract shared player with optional transcript, privacy-enhanced host, valid origin/referrer, local pre-load placeholder and revalidation on route/resume plus at most 30-second polling while mounted. Destroy playback after detected revocation. Keep authored instructions available when offline or unavailable; no unrestricted external fallback for children. Preserve current private-upload rules.
- [ ] Run focused API/browser tests, then manually check a selected ZTHTraining embed from the actual app origin; record result separately from mocks. Record child-oriented-site designation as a hosted deployment prerequisite, not a claim already completed.
- [ ] Review changes and checkpoint only task files.

### Task 3: Original starter library and source manifest

**Files:** Create `content/starter/manifest.json` (section index), `content/starter/phase1.json`, `content/starter/reading/`, `content/starter/soccer/`; create `tests/test_starter_content.py`; add `scripts/validate_starter_content.py`. Tasks 7–9 introduce `content/starter/phase2.json` and their resources with the relevant schemas/handlers.

**Interfaces:** `StarterManifest {id, phase: 1|2, version, resources:[{id, kind, payload, usage_basis, source_url?, review_status, content_hash}], routines, collections}`. Every resource has a stable local ID and explicit status. Version hashes cover instructions, questions, associations and provenance. Phase 1 counts: 28 reading packs × four questions; eight strategies/six organizer types; six soccer cards; six ZTHTraining candidates; three routine templates. Tasks 7–9 supply four social stories, six support templates and eight building projects in the independently versioned Phase 2 section. All are drafts/pending review until actual review.

- [ ] Write manifest tests for unique/versioned IDs, exact question-to-passage binding, grade coverage, nonempty original text, private-key exclusion from public projections, valid source/usage fields and unresolved media associations. Validate only supported sections; requesting a section/kind without an implemented handler returns unavailable and cannot publish partial invalid content.
- [ ] Run `uv run pytest tests/test_starter_content.py -q`, confirming missing content/invalid cases fail.
- [ ] Author original or authorized materials and cite reference metadata. Avoid copying IXL exercises or ABCmouse prose. Resolve individual ZTHTraining candidate IDs from the supplied channel, check identity and playback, document age/equipment/segment review needs. Candidate titles/descriptions are not a substitute for visual review. Add verified IXL grade links for all 14 grade codes and a small selected comprehension link set.
- [ ] Run `uv run python scripts/validate_starter_content.py` and content tests. Review age/content suitability, ambiguous questions, evidence locations and accessibility independently of mechanical validation. Keep rejected/pending items visibly distinct; do not mark software validation as educational approval.
- [ ] Checkpoint reviewed content/schema changes; preserve source notes and unresolved review status.

### Task 4: Starter-pack preview/apply and parent setup checklist

**Files:** New `starter_packs.py`, `api_starter_packs.py`, `StarterPackReview.tsx`; modify `api_onboarding.py`, `FamilySetup.tsx`, parent overview/review inbox and router registration. Tests `tests/test_starter_packs.py`, `tests/browser/starter-experience.spec.ts`, `tests/browser-local-signup/signup.spec.ts`.

**Interfaces:** `POST /api/caregiver/starter-packs/preview {child_id, pack_id, version, selected_resource_ids, routine_template_ids}` → `StarterPackPreview {preview_hash, resources, routines, changes}`. `POST /api/caregiver/starter-packs/apply` takes the same selection, `preview_hash`, explicitly reviewed resource IDs and `request_key`, returning created/reused/skipped IDs. Snapshot includes exact dependency versions and child suitability. Persist a scoped apply receipt to provide idempotency; use household lock and existing publication/routine primitives.

- [ ] Write tests asserting same-key retry produces the same IDs, changed preview returns conflict, customized routine is preserved, no resources are published without explicit review, unavailable dependencies block only relevant selected items, and family B sees no family A changes.
- [ ] Run `uv run pytest tests/test_starter_packs.py -q`; confirm these behaviors fail before implementation.
- [ ] Implement transactional preview/apply without calling demo `seed_household`. Gate each section/kind through an explicit implemented-handler registry; unsupported requested content returns 422 before writes. Make all authoring/approval permissions server-enforced. Existing families can preview/apply without restarting onboarding; skip disabled modules. Add setup completion indicators based on actual approved content, not page visits.
- [ ] Run focused API tests and new-family browser tests using freshly registered households, then demonstrate signup → review → child preview → first usable activity.
- [ ] Checkpoint reviewed changes.

### Task 5: Today’s next activity and consistent visual hierarchy

**Files:** New `next_activity.py`, `apps/web/components/child/NextActivity.tsx`; modify `api_family.py`, `Supporting.tsx`, strings/types and `globals.css`. Tests `tests/test_next_activity.py`, extend `tests/browser/navigation.spec.ts` and visual layout coverage.

**Interfaces:** `choose_next_activity(db, principal, at: datetime) -> NextActivity | None`; result `{kind, resource_id, version_id?, title, reason, estimated_minutes?, route}` plus at most two alternatives in dashboard. Ordering: eligible paused reading → due unfinished routine → eligible approved activity. Server constructs allowlisted routes and rechecks permission/version when opening.

- [ ] Test timezones, disabled modules, revoked resources, completion advancing recommendations, empty content and delayed responses during child switching; opening an activity must not award points.
- [ ] Run `uv run pytest tests/test_next_activity.py -q` before implementation.
- [ ] Implement deterministic selection, clear next-action layout and useful parent setup empty states. Apply category color tokens across child activity cards and parent review cards, preserving Vivid/Quiet and existing focus/reduced-motion behavior.
- [ ] Run focused tests, navigation browser specs and portrait/landscape screenshots; check color is never the only status signal.
- [ ] Checkpoint reviewed changes.

### Task 6: Guided journal and accurate My Week

**Files:** Modify `api_journal.py`, `DiaryRecorder.tsx`, `lifecycle.py`; create `JournalWeek.tsx`, `tests/test_journal_week.py`, `tests/browser/journal-week.spec.ts`.

**Interfaces:** `GET /api/journal/week?week_start=YYYY-MM-DD` returns normalized Monday start, household timezone, seven `{date, entry_count, entry_ids}` records, current/previous distinct-day counts and explicitly selected highlights. Reuse draft/save endpoints. A child-private `journal_day` Item references the day's draft/entry IDs for resume; `journal_highlight` references an owned saved entry. Allow one-to-many saves without copying text into Item payloads. Add explicit highlight create/delete endpoints under `/api/journal/highlights`.

- [ ] Test over 100 entries, repeated same-day entries, Sunday/Monday, DST and changed timezone; skipped prompts, duplicate save/retry, stale transcription, partial save error and deletion of highlighted entries. Only selected highlights appear; no automatic mood fields.
- [ ] Run `uv run pytest tests/test_journal_week.py -q`, observing failing date-window behavior.
- [ ] Implement date-window SQL queries independent of feed pagination; guided entry uses existing prompt IDs and shows saved/unsaved status per section. Keep free entry and speech correction. Reuse existing permissions and add new Item kinds to lifecycle allowlists.
- [ ] Run focused API/browser tests and journal/lifecycle regressions. Verify an error leaves unsaved text visible and retry does not duplicate saved entries.
- [ ] Checkpoint reviewed changes. Phase 1 is ready only after Tasks 1–6 and their checks pass.

### Task 7: Social-story authoring, review and version-pinned player

**Files:** Create `social/schemas.py`, `api_social.py`, `models/social.py`, `SocialStoryEditor.tsx`, `SocialStoryPlayer.tsx`; extend catalog validation/publication, review inbox, router/model registration and lifecycle; migration under `infra/alembic/versions/`. Tests `tests/test_social_stories.py`, `tests/browser/social-practice.spec.ts`.

**Interfaces:** `SocialStoryPayload {title, situation, illustration_asset_id?, example, choices:[{id,label,response}]}` with 2–4 unique choices, no scores/answer key. `StorySession {id, household_id, child_id, story_version_id, revision, selected_choice_id?, status}` where status is `in_progress|paused|completed|skipped`. `POST /api/social/stories/{version_id}/sessions` starts/resumes; `PATCH /api/social/sessions/{id}` takes `revision` and `action: choose|pause|resume|finish|skip|restart` plus optional choice ID. Choice reveals authored reflection; restart clears selected choice and increments revision. Add nullable `ContentVersion.retirement_reason: superseded|withdrawn`; replacing a story sets superseded, explicit `POST /api/caregiver/social/stories/{version_id}/withdraw` sets withdrawn. New sessions require current approval; existing scoped sessions may read retired/superseded versions, never withdrawn or unclassified retired versions. Do not alter other content-kind behavior.

- [ ] Test draft invisibility, stale approval, invalid choice/revision, update versus explicit revocation, skip without penalty, no score field, two-family isolation, RLS and export/erasure of sessions and private story media.
- [ ] Run `uv run pytest tests/test_social_stories.py tests/test_migrations.py -q`, confirming new behavior fails initially.
- [ ] Implement bounded scenario player and parent form using exact-version review and explicit retirement reasons. Create `content/starter/social/` with four original starter stories and an independently versioned `content/starter/phase2.json`; enable the story handler in the starter registry. Ordinary revisions preserve pinned sessions while withdrawn versions block continuation. Do not grant social content indexing permission.
- [ ] Run focused API/browser tests plus RLS/lifecycle coverage; verify drafts cannot be reached by direct child URL/API.
- [ ] Checkpoint reviewed changes.

### Task 8: Contextual help and relationship conversation cards

**Files:** New `ContextualHelp.tsx`, `SupportCardEditor.tsx`, `RelationshipCards.tsx`; modify `Communication.tsx`, `api_social.py`, `api_supporting.py`, typed schemas, current HelpTalk composition and lifecycle. Tests `tests/test_contextual_help.py`, `tests/test_relationship_cards.py`; extend social-practice browser spec.

**Interfaces:** `SupportCard {label, icon, order, contexts, child_wording, adult_wording}`; `RelationshipCard {label, relationship_label?, interests}`; scoped CRUD under `/api/caregiver/social/support-cards` and `/api/caregiver/social/relationships`, child-approved reads under `/api/social`. `POST /api/social/compose-help {support_card_id, audience: child|adult, context?, trusted_adult_id?}` returns an editable phrase without storing it. Existing explicit saved-phrase route may receive optional relationship reference; new saves remain child-scoped.

- [ ] Test both audiences, omitted context/adult, scoped relationship lookup, save/edit/remove, no automatic persistence or external request, skipped conversation steps and deleted structured references. Confirm saved standalone phrases remain manageable after a relationship is removed.
- [ ] Run `uv run pytest tests/test_contextual_help.py tests/test_relationship_cards.py -q` before implementation.
- [ ] Implement local templates and parent editors, preserve prominent display and trusted-adult controls, add optional Ask → Listen → Share. Add six original editable support templates to the Phase 2 manifest and register their handler, incrementing that section's version. No messaging side effect, social grade or journal-derived interests. Add private kinds to export/erasure; exclude from indexing.
- [ ] Run focused API/browser and lifecycle tests; verify expected behavior through an actual parent approval → child use journey.
- [ ] Checkpoint reviewed changes.

### Task 9: Building collections and illustrated wishes

**Files:** New `BuildingCollection.tsx`; modify `Wishlist.tsx`, `Supporting.tsx`, `api_supporting.py`, source/wish validators and lifecycle; tests `tests/test_building_wishes.py`, `tests/browser/building-wishes.spec.ts`.

**Interfaces:** Extend current wish input with optional `category`, `product_url`, `illustration_asset_id`. Allowed categories: `space|robots|landmarks|sports|open_build|other`. Product URL is HTTPS reference only; no server-side product fetch. Asset ID must belong to the household and have an allowed sanitized image type. Existing reward link/cost/ledger APIs remain authoritative. A material wish revision has a review state separate from the linked approved reward and its existing reservation.

- [ ] Test unsafe URLs, unauthorized image IDs, changed product needing review, reward-price/reservation preservation, duplicate reward requests, accurate available/held points and scoped wish removal/export.
- [ ] Run `uv run pytest tests/test_building_wishes.py -q`, confirming failures before implementation.
- [ ] Add collection browsing and illustrations, project materials/steps, wishlist fields and explicit available/reserved progress. Create eight original projects under `content/starter/building/`, register their handler and increment the Phase 2 manifest version. Use local/authorized images; no arbitrary third-party image loading, purchase, scrape or automatic price update.
- [ ] Run API/browser tests and reward/supporting regressions. Verify changing a wish cannot rewrite an already requested reward.
- [ ] Checkpoint reviewed changes.

### Task 10: Ingestion and derived-index boundaries

**Files:** Modify `integrations/canonical.py`, `integrations/ingestion.py`, `integrations/retrieval.py`, `integrations/catalog_jobs.py`, relevant store projections only if needed, and lifecycle cleanup; tests `tests/test_retrieval.py`, `tests/test_catalog_operations.py`, `tests/test_lifecycle.py`, new `tests/test_phase12_index_boundaries.py`.

**Interfaces:** Extend existing allowlisted canonical projection for grade/strategy metadata; use exact version IDs and hashes. Reuse `has_indexing_grant()` and existing ingestion jobs; no new parallel indexing service. Strategy/skill relationships may be projected as metadata only after approval; private story/relationship/journal/wish kinds remain ineligible. Authorized transcript ingestion stays separate from URL embedding.

- [ ] Add tests that inspect actual adapter payloads for excluded answers/rubrics/hints/private text; malicious stale vector/graph hits and another-family candidates must be rejected. Index failure leaves SQL catalog usable; revocation blocks immediately and cleanup removes all destinations without stale-job resurrection.
- [ ] Run `uv run pytest tests/test_phase12_index_boundaries.py tests/test_retrieval.py -q` before projection changes.
- [ ] Extend only needed instructional projections/relationships, preserving exact grants, revision readiness and cleanup receipts. Leave external indexing disabled by default. Do not index IXL exercise text, YouTube media bytes or captions without authorization.
- [ ] Run focused tests and actual local Neo4j tests if that service is available; label adapter mocks versus real-store evidence. Pinecone/provider checks require configured credentials and separate results, not an implied pass.
- [ ] Checkpoint reviewed changes and update storage/ingestion documentation.

### Task 11: Complete journeys, regressions and delivery record

**Files:** All new browser specs, `tests/test_tenant_rls.py`, `tests/test_lifecycle.py`, `tests/test_migrations.py`, relevant client tests; create `docs/verification/phase-1-2-2026-12-01.md` and update `docs/status.md` after results exist.

- [ ] Test a freshly registered family through setup, review, first reading, approved video without transcript, practice confirmation, guided journal/week, social story/help/conversation, building wish and reward request. Use a second family to probe every new endpoint/media identifier and verify denial. Include double submission, stale tab, child switch, revoked content and deleted session references.
- [ ] Run `uv run pytest -q`; require all applicable tests passing and enumerate any intentionally skipped external-service checks.
- [ ] Regenerate API artifacts; run `npm run test:client`, `npm run typecheck`, `npm run lint`, `npm run build` separately and inspect each exit result.
- [ ] Run `npm run test:browser`, `npm run test:accounts`, `npm run test:setup`, `npm run test:local-signup`. Serialize shared-port browser suites. Fix failures and rerun affected suites; repeat broad checks only when fixes justify it.
- [ ] Inspect desktop/tablet portrait/landscape screenshots, keyboard navigation, screen-reader labels and reduced motion. On real iPad/Safari separately check YouTube playback, local speech microphone interruption, orientation and resuming. If hardware/provider access is unavailable, identify those specific unverified checks rather than claiming full coverage.
- [ ] Obtain an independent code review focused on tenancy, publication/revocation, grade/session compatibility and ledger preservation. Fix findings and run affected checks.
- [ ] Record exact commands/results, screenshots, approved versus pending content counts, provider/hardware limits and rollback steps. Provide feature flags for starter setup, new video library, guided journal and social practice; disabling a feature must preserve stored data and the previous flow. Do not drop new tables as rollback.

### Added Task 12: LangGraph workflows after the core release

**Files:** `agents/experience_workflows.py`, `api_experience_workflows.py`, `WorkflowStudio.tsx`, migration `20261201_experience_workflow.py`, workflow tests and hosted checkpoint RLS/expiry changes.

**Interfaces:** `POST /api/agents/workflows` accepts `daily_plan` or `story_draft`, selected child, a bounded goal and request key. List/get restore reviews; `POST /api/agents/workflows/{id}/decision` accepts `apply|reject` with the exact preview hash. Canonical private workflow records and child daily plans remain in PostgreSQL.

- [x] Build actual `StateGraph` authorization → bounded source collection → proposal → validation → parent-review interrupt, backed by PostgreSQL checkpoints.
- [x] Resume with `Command`, recheck current parent permissions and source fingerprints, and persist an idempotent result. Preserve rejection after stale input or failed apply.
- [x] Use local deterministic selection by default; permit an evaluated local GGUF selector only within the supplied reference set. No cloud key or external child-data processing required.
- [x] Save daily plans for the household-local date and use only currently eligible items on Today.
- [x] Save attributed social-story copies as private pending drafts, retain source lineage and require normal separate publication.
- [x] Keep checkpoints reference-only, apply household RLS, purge expired state and include workflows/dependent records in scoped erasure.
- [x] Verify reload/review/apply and child behavior for both workflows in Chromium/WebKit, plus failure, stale source, expiry and actual hosted-role database regressions.

## Acceptance summary

Phase 1: a private new family reaches a reviewed first activity; all-grade navigation and truthful coverage work; parents add videos without captions/API keys; child playback honors preferences; journal participation is accurate.

Phase 2: parent-created reviewed stories/help/relationship cards and illustrated building wishes work across both roles, with correct versions, permissions and reward accounting.

Neither release requires cloud AI or semantic indexing. Software completion, educational approval, live-provider behavior and physical-device testing are reported as separate facts.
