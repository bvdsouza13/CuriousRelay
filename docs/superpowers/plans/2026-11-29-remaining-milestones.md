# Complete the remaining Curious Relay milestones

Authority: the complete source specification, owner choices (fresh synthetic data, Mac now/hosting later, local speech first, no external child-data processing), and the explicit request to finish all remaining milestones and test functionality.

No code gap will be described as a missing-credential limitation. Local and service-adapter tests remain separate from physical-device, real-provider and human educational review evidence. Public deployment, pushing code and paid provider calls are outside existing authorization.

## Work streams and acceptance

1. **Catalog and retrieval:** typed immutable authoring/version review for drills, passage/question packs, sources, discoveries and media; approved file/transcript ingestion; scoped graph projections; operational embedding destinations; coach evidence UI; durable imports/generation, quotas and live evaluation runner. Prove exact-version, permission, privacy, retries, rollback and stale-index behaviors with real PostgreSQL and contract tests; run locally available actual services.
2. **Coach continuity:** caregiver defaults/goals; relevant authorized preferences/history in transparent next suggestions; explicit pause/resume/abandon; append-only timed question/aid exposure, support and score provenance; corrected soccer participation. Prove award idempotence and evidence distinctions. Connect child/caregiver UI and browser tests.
3. **Family completion:** module labels/order, avatars and usable localization resources; optional validated private photos/practice media; wishlist-to-reward journey; ambiguous-language possibilities and editable conversation practice. Enforce consent, scope, retention and disabled modules on API, not only UI.
4. **Lifecycle:** preview/hash-confirmed, recoverable scoped erasure for content/financial/profile/household data; original-file export packages and media manifests; derived/checkpoint cleanup; explicit backup boundaries. Test privacy, races and partial cleanup failures with real services where available.
5. **Operations and acceptance:** test all new journeys plus baseline suites, real local speech, worker loss, migrations, database/media restore, resource bounds, service outages and source revocation. Review changes independently, fix material findings, update completion/status/verification records and operating guides.

## Ownership and shared interfaces

- Retrieval agent: integrations, catalog API, jobs/worker/scheduler and evaluation. New models isolated. Provides lifecycle queue hooks and private learner-projection hooks.
- Family agent: supporting API and family UI, navigation/personalization/localization; mounts root/lifecycle caregiver panels. Root coordinates dependencies and protected legacy media paths.
- Lifecycle agent: dedicated lifecycle model/API/services and console; provides `is_erased` guard. Root integrates auth/scoped-read guards and migrations.
- Root: coach progression/API/UI, catalog/evidence presentation, shared router/model/migration coordination, actual local service tests, final integration/review.

Ruling: existing build branch is the isolated development workspace; all existing files are preserved. No reset or destructive migration is needed. Delegation overrides the inline execution skill's default because the developer requires proactive parallel work. User authorization covers continued implementation and local synthetic testing; no repeated phase approval is needed.

## Progress

- [x] Catalog/retrieval/durable AI implementation and tests
- [x] Coach continuity and presentation implementation and tests
- [x] Family completion and tests
- [x] Data lifecycle/export/recovery implementation and tests
- [x] Full integrated tests and independent review
- [x] Actual-service/device verification ledger and final handoff

See [verification](../../verification.md) for final automated results and [delivery status](../../status.md) for the explicit physical iPad, hosted-provider and human educational acceptance gates. Completion of the ledger records those limitations; it does not claim they were executed.
