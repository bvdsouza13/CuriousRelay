# Delivery status

Updated 1 December 2026 against the complete [source specification](source-specification.md) and the [Phase 1–2 plan](superpowers/plans/2026-12-01-phase-1-2-content-experience.md).
The remaining implementation milestones are built for the selected fresh, synthetic Mac installation.
The implementation and verification records distinguish local execution from hosted services, physical
hardware, and human educational review.

| Milestone | Delivered behavior | Main verification |
|---|---|---|
| Catalog and ingestion | Immutable caregiver authoring/revision/publication for drills, passage/question packs, sources, discoveries, visuals and video metadata; local text/Markdown/PDF/manifest imports; timed transcript sources with explicit activity associations and uncertain cues; exact-version retrieval grants | `test_catalog_studio.py`, `test_question_validation.py`, browser catalog journey |
| Retrieval and graph | Household/shared resource scopes, canonical permission rechecks, content/media/provenance relationships, local minimal learner projections, verified destination staging/cutover/rollback, ordinary coach source evidence and reviewed-media presentation | Retrieval and catalog suites, actual local Neo4j tests |
| Durable processing | Recoverable imports, generation and live evaluation; serialized household usage limits covering both queued work and ordinary live coach requests; cancellation, retries and removal fencing | Job, catalog and evidence-quota suites |
| Coach continuity | Per-coach caregiver choices and linked goals; suitable-age and difficulty controls; explainable suggestions from explicitly chosen interests and optional completed history; pause/resume/abandon; versioned question/aid/support/response history; preserved caregiver corrections | `test_coach_continuity.py`, evidence tests, browser coach journey |
| Family completion | Avatars, module names/order, English string resources, consented private journal photos and practice uploads, linked wishlists/shared rewards, editable communication practice, explicit interest removal, supporting-content review and fictional money lessons | Supporting API and browser suites |
| Lifecycle | Hash-confirmed scoped erasure, canonical tombstones, durable object/derived/checkpoint cleanup, original-media ZIP exports with integrity manifests/expiry, stale-export invalidation, concurrent request barriers and database/media restore rehearsal | Lifecycle, attachment and restore suites |
| Session integrity | Caregiver/child privilege separation, stale asynchronous response rejection, mutation ownership across profile/session changes, recent-auth and granular permission checks | Authentication/security suites and API-client/browser regressions |

See [verification](verification.md) for commands, actual results, and their limits. The
[remaining-milestones plan](superpowers/plans/2026-11-29-remaining-milestones.md) records the work streams.

## Streamlined family release

The [approved redesign](superpowers/specs/2026-11-30-streamlined-family-experience-design.md) is implemented locally. It adds five parent destinations, connected child journeys, original reading/soccer artwork, Vivid/Quiet appearance, browser first-run setup, separate family registration, verification/recovery/invitations, persistent child context, a unified review inbox and bounded proposals for planning, curation, reading and soccer. All previous modules have an explicit [navigation home](implementation/experience-ui-progress.md).

Tenant policies and separate runtime, identity and worker roles support hosted installation; ordinary parent owners cannot acquire platform operator rights. Hosted public signup is disabled until deployment prerequisites pass. The [new verification report](verification/redesign-2026-11-30.md) supersedes prior test counts and retains physical-device, real-provider and participant acceptance gates.

## Phase 1–2 content, experiences and LangGraph release

The [Phase 1–2 plan](superpowers/plans/2026-12-01-phase-1-2-content-experience.md) is implemented. New and existing parents can review child-specific starter activities from setup or Overview. Reading supports separate grade, age and challenge filters, exact strategy references, learning assistance, and reviewed IXL links. Parents can author and approve soccer embeds without captions or an API key. Today recommends eligible next steps, and the guided journal has accurate local-week participation and explicitly selected highlights.

Phase 2 adds reviewed social stories with resumable sessions, contextual help, private relationship practice, illustrated building projects and wishes that preserve existing reward reservations. The starter manifests contain 85 pending-review resources plus three routine templates: 28 passages with 112 questions, eight strategies, 19 IXL links, six soccer drills, six ZTH video candidates, four stories, six support cards and eight projects. The videos require separate visual review before publication.

After the core release, two LangGraph workflows were added under **Parent → Family plan → Routines & goals → Caregiver workflows**. Daily plans and attributed story drafts use bounded approved sources, PostgreSQL checkpoints, a durable parent-review interrupt and current-source validation at apply. Stories remain unpublished until separately approved. Selection uses local rules by default; cloud keys are unnecessary. PostgreSQL holds canonical private data; vector and graph indexes remain optional authorized projections.

See the [release verification](verification/phase-1-2-2026-12-01.md) for current test results and [storage, workflows and rollback](implementation/phase-1-2-data-and-workflows.md) for operational details. These results supersede the earlier release's counts.

## Parent supervisor

**Plan with Relay** adds one coordinating supervisor above the four existing specialist roles. Parents make and refine a request across reading, soccer, routines, discoveries and social stories. LangGraph runs bounded read-only delegations and persists clarification and review interrupts. Exact approval applies the displayed changes atomically. Children receive approved Today plans; story and discovery copies stay private until separately published.

The evaluated local Qwen3 model scored 53/55 on the synthetic routing set. A separate five-request paired graph comparison produced five valid first previews with the model and four with guided rules, with one scripted correction bringing rules to five. These development fixtures are not real-family outcome measurements. Local inference has no cloud fallback; guided rules mode is explicitly labeled. The feature defaults off for new deployments and requires the documented local artifact, interpreter and digest to use model reasoning.

See [the parent guide](supervisor.md), [local model setup](supervisor-model.md), and [verification and release limits](verification/parent-supervisor-2026-12-01.md). PostgreSQL remains canonical; optional vector and graph projections do not hold the supervisor conversation.

## Acceptance checks requiring the selected deployment or owner

- Physical iPad/Safari microphone capture, permission/interruption handling, orientation, accessibility,
  unreliable networks, and continuous media playback. Desktop browser engines and tablet viewports are not
  physical device evidence.
- Live Pinecone/OpenAI calls, live three-baseline semantic evaluation, a real S3-compatible bucket and its
  access/versioning policies, external video playback, hosted HTTPS, and deployment-specific resource limits.
  These services have concrete implementations and automated contract/failure tests; missing credentials
  prevent actual-provider verification. External child-data processing remains disabled.
- Docker/compose execution and hosted backup encryption, retention and erasure-ledger replay after restoring
  an older backup. Local PostgreSQL plus media restoration is tested separately.
- Human review of original educational samples, estimated reading accessibility, questions/rubrics,
  diagrams and video associations before real-child publication. The six identified ZTH candidates remain
  drafts until separate visual review. Software validation is not educational approval or a complete
  Pre-K–12 curriculum; the library has two sample passages per grade.
- Natural child speech, accents, multiple speakers and noisy soccer recordings. The actual local speech
  checks use original synthetic narration, silence, artificial noise and pace changes.

## Explicitly optional scope

Live broadcasts, cloud diary recognition, automatic inferred memory, fine-tuning, generated images,
combined missions, runtime-generated passage proposals, TTS, translations beyond English, external notifications and brokerage-specific import parsers
remain optional extensions. The selected installation uses in-app reminders, manual verified financial
inputs and a documented canonical CSV format. No payments, public deployment or real-family
migration was performed.
