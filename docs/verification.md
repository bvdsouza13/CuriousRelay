# Current verification

The [30 November redesign report](verification/redesign-2026-11-30.md) records the latest implementation, test results and remaining device/provider gates. The evidence below is retained as the original milestone baseline; its counts and old caregiver-console screenshots are historical.

## Original milestone baseline — 29 November 2026

Checks use synthetic records and authentic application sessions. No authentication bypass, private family data, paid model call, public deployment or physical iPad was used. The current [delivery status](status.md) distinguishes delivered functionality from unavailable deployment/device verification.

The [original run ledger](verification/milestone-run-2026-11-29.json) records the historical automated counts and unexecuted acceptance checks.

| Check | Executed evidence |
|---|---|
| Python/PostgreSQL plus actual local services | `RELAY_RUN_LOCAL_SPEECH=1 RELAY_RUN_LOCAL_GRAPH=1 uv run pytest -q --tb=short`: **234 passed in 48.08 seconds, no skips**, after the final reviewed-visual relationship change. |
| Actual local speech and worker loss | Included real local inference, timestamped lesson approval, a SIGKILL/restart of the worker/inference process group, unchanged typed draft and no automatic journal save. |
| Actual local Neo4j | Real schema/upsert/traversal/scope/deletion checks and removal of corrected private learner facts while preserving another child. No Pinecone/OpenAI calls. |
| API-client integrity | `npm run test:client`: six passed, covering delayed CSRF/response/body handling, expected session binding and sibling-tab invalidation. |
| Browser journeys | **34 passed in 1.3 minutes** across Chromium and desktop WebKit tablet viewports with real isolated PostgreSQL/API authentication. New checks cover coach defaults/pause/support/evidence, immutable catalog authoring/review/import, developer evaluation, cross-tab identity, family workflows and lifecycle controls. |
| Frontend checks | TypeScript, ESLint and optimized Next.js build passed. Production build used `.next/verification` alongside the dev server. |
| Python static checks | Ruff passed across domain, services, tests, scripts, evaluations and all Alembic migrations. |
| Migrations | Fresh PostgreSQL upgrade/check/downgrade passes with the real queue. Running demo is at the lifecycle migration with no schema drift. |
| Database and media restore | Actual synthetic `pg_dump`/`pg_restore` to a distinct database plus original/derivative media copy and hash manifest verification; restored sessions revoked and source session preserved. |
| S3 adapter | SDK protocol tests cover encrypted put, download/materialization permissions, scoped expiration listing, deletion and normalized failures. This is a protocol fixture, not a real bucket. |
| Evaluation | 14 fixed cases × three explicit lexical-fixture baselines, with JSON/CSV evidence. Live runner and quota/cancellation paths are implemented but no live semantic provider evaluation ran. |
| Started services | Updated loopback API, frontend, scheduler and worker. API reports demo mode; frontend HTTP 200; unauthenticated private API HTTP 401. Owner account uses the hidden-prompt bootstrap command. |


The observed runtime was Python 3.12.15, Node 24.22.3, and PostgreSQL 18.6 on this Apple Silicon Mac. Resolved dependency versions are in the lockfiles. The CI workflow and Dockerfiles are supplied but not executed on GitHub or a container runtime.

After the full browser run, visual inspection found a crowded erasure-preview layout. The controls now stack with a full-width confirmation field and properly spaced buttons/checkboxes. Both affected browser journeys passed again (**2 passed**), and the saved data-control screenshots were refreshed.

## Speech evidence and recovery boundaries

[Clean speech](verification/local-speech.json) transcribed an original 26-word computer narration with zero word edits in about 2.2 seconds. [Noise/pace cases](verification/speech-variations.json) found zero edits in the artificial 12 dB noise and slower cases, one insertion in the faster resampled case, and empty results for silence and noise-only inputs. No correctness confidence is fabricated. This is a tiny artificial input set, not natural child-speech evaluation.

The restart test launches the real worker and inference child, observes processing, kills that isolated process group, advances the test's lease/heartbeat timestamps, runs the scheduler and restarts a real worker. The second attempt reaches review-ready while preserving typed text and saving no journal entry. It tests actual process loss and durable recovery, but not a host crash or a naturally elapsed 330-second lease. Separate tests cover stale/canceled results, consent/session revocation, bounded false-success recovery and cleanup of crash-leftover work directories.

## Visual and device evidence

Synthetic screenshots were captured after real sign-in and inspected for readable content, layout, answer-aid boundaries and overflow:

- [Today, landscape Chromium](verification/today-chromium-tablet.png)
- [Today, portrait WebKit](verification/today-webkit-tablet.png)
- [Caregiver console](verification/caregiver-chromium-tablet.png)
- [Reading organizer](verification/reading-organizer-chromium-tablet.png)
- [Transcript player](verification/transcript-chromium-tablet.png)
- [Catalog studio, portrait WebKit](verification/catalog-webkit-tablet.png)
- [Data controls, landscape Chromium](verification/lifecycle-chromium-tablet.png)

Chromium's HTML media clock advanced and replay stopped at the intended cue boundary. On this Mac, headless WebKit did not advance its clock despite reporting playable/buffered media; its test explicitly verifies seeking and the timeupdate boundary, not continuous playback. See [browser test details](../tests/browser/README.md). Physical Safari microphone permissions, interrupted recording, device/network loss, orientation/accessibility, live YouTube and actual iPad media playback remain open acceptance checks.

Hosted Pinecone/OpenAI/S3 services, external player behavior, hosted HTTPS, Docker/compose execution, deployment-specific backup encryption/retention and erasure-ledger replay, physical iPad acceptance and human educational review remain unexecuted. Local Neo4j and local database/media restore checks are actual service tests. No fixture success is presented as a hosted-service result.

## Review-driven regressions

Independent reviews led to tests and fixes for atomic publication/retirement, removed learner graph facts,
late index writes after revocation, all-destination cleanup, transcript/activity associations, duplicate
question IDs and unusable answer keys, live-request quota bypass, related private attachment erasure,
limited-caregiver wishlist writes, cross-tab/session races, and explicitly reviewed visual skill/source
relationships. Fault cases use real PostgreSQL transaction
ordering with controlled provider doubles where external credentials are absent. The original educational
samples remain pending real human review.

Source extraction uses a separate bounded process. Input, page/text size, CPU and wall-clock limits are
checked; memory limits are applied only where the host OS supports them. The worker records that fact.
This Mac's unsupported address-space limit is not represented as a verified hard memory cap.
