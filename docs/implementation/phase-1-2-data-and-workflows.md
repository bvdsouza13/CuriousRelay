# Phase 1–2 data and workflows

Curious Relay keeps PostgreSQL authoritative for families, permissions, exact content versions, sessions, approvals and points. These features run without a vector database, graph database, cloud model or YouTube API key.

| Data | Stored or ingested | Retrieval/index behavior |
|---|---|---|
| Reading passages and questions | Server-side starter manifests; reviewed versions in PostgreSQL | Child responses omit answers, rubrics and unrevealed hints. Optional authorized, household-level passage projection excludes assessment keys. |
| Grade and strategy metadata | Explicit grade range, challenge and age range; exact strategy version references | Grade codes can appear on an authorized passage graph node. Child-scoped starter records and strategies remain local SQL. |
| IXL practice | Curated HTTPS URLs, grade/skill tags and parent review date | External navigation only. No scraping, account integration, score import or exercise storage. |
| Soccer videos | Provider ID, canonical URL, creator, reviewed availability and optional segment metadata in SQL | Player loads only on request and checks current permissions. No video download or transcript ingestion from embedding. |
| Authorized instructional transcripts | Separate existing ingestion and exact-version approval flow | Indexing requires the existing explicit processing grant and canonical checks. |
| Journal entries, guided-day groups and highlights | Private SQL; attachments through private media storage | No vector or remote graph ingestion. Highlights reference explicitly selected entries and disappear on deletion. |
| Social stories and sessions | Exact story versions plus scoped revision-checked sessions | No external indexing. Ordinary supersession preserves a pinned session; withdrawal blocks continuation. Copied drafts retain source version/hash and are included in source erasure. |
| Help and relationship cards | Private, parent-reviewed SQL records | Local templates compose editable text. Composition does not save or send a message. |
| Building projects | Reviewed SQL content and original app-hosted illustrations | No external product fetches. |
| Wishes and rewards | Private wish details/images, existing authoritative reward and wallet records | Material edits require review and preserve existing reward reservations. Product URLs are references only. |

## Starter activation

Versioned manifests contain 28 original passages with 112 questions, eight strategies, 19 IXL links, six soccer practices, six ZTH Training video candidates, three routine templates, four social stories, six help templates and eight building projects. These are review candidates, not educational approvals.

A parent selects resources and individual routine tasks, inspects the exact preview, and checks each included resource and dependency. Apply binds the selection to the child’s settings and current content hashes. SQL transactions, household locks and request receipts make retries idempotent and preserve customized content. Missing strategy dependencies skip affected passages; a duplicate family video is reported without exposing a sibling’s draft. Video candidates enter the video editor as drafts for separate visual playback review.

Starter resources are scoped to the selected child. Revisions preserve that scope. Existing families can prepare activities from Overview; new families can do it before opening the first child session.

## LangGraph workflows

In **Parent → Family plan → Routines & goals**, select a child and use **Caregiver workflows**:

- **Daily plan:** inspect eligible, approved activities; choose an order from a short bounded set; show the proposed plan; pause for parent review; recheck permissions, preferences and exact sources; save a child-specific plan for the household-local date. Today uses only still-eligible items.
- **Social-story draft:** select an approved template, prepare an attributed private copy, pause for parent review, and create an unpublished draft. The parent edits and approves it in Library → Social stories. Withdrawing or erasing source content blocks dependent copies.

Both are actual LangGraph `StateGraph` flows with PostgreSQL checkpoints and `interrupt`/`Command` review continuation. Reloading the page preserves the review. Checkpoints contain opaque references, hashes and state; private goals and review snapshots stay in the scoped SQL workflow record. Current permission is checked at each transition. Daily-plan approval locks and fingerprints the underlying routine, passage, reading session and drill records, including changes that do not alter their visible titles. Story drafting checks the entire source lineage and private illustration readiness. A failed apply remains rejectable. Applied decisions are idempotent, 24-hour expiry purges checkpoint state, and erasure includes dependent workflow data.

Selection uses deterministic local rules by default. An operator-evaluated local GGUF provider can select only a supplied reference. It cannot invent an operation or bypass review. No cloud model key is required; this release does not claim freeform model-authored stories. Existing planning, curation, reading and soccer proposal agents remain available.

## Rollout and rollback

Server flags default to `true`: `RELAY_STARTER_SETUP_ENABLED`, `RELAY_VIDEO_LIBRARY_ENABLED`, `RELAY_GUIDED_JOURNAL_ENABLED`, and `RELAY_SOCIAL_PRACTICE_ENABLED`. Set a flag to `false` and restart the services to hide its new experience and reject its gated routes. Existing records remain intact. Ordinary journal writing, reading and existing lesson playback remain available. Re-enable to resume saved state.

Apply additive migrations with `uv run --env-file .env alembic upgrade head`. Keep the added schema when rolling back UI exposure; do not drop story sessions or rewrite existing content hashes. Hosted installations use the runtime/identity/worker role setup and checkpoint RLS policy from `scripts/configure_database_roles.py`; migration `20261201_workflows` updates an existing checkpoint policy.

Source references: [IXL ELA](https://www.ixl.com/ela), [ABCmouse comprehension strategies](https://www.abcmouse.com/learn/advice/reading-comprehension-strategies/29464), and [ZTH Training](https://www.youtube.com/@ZTHTraining). Starter passages, guidance and diagrams are original; provider references do not grant indexing rights. Actual video suitability/playback and educational review are separate from software validation.
