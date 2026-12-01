# Phases 1–2: useful first sessions and personal journeys

Date: 1 December 2026. Status: implementation proposal; no application changes in this planning task.

## Intent and scope

Deliver every item in numbered phases 1 and 2 of the [comparison](../../ux-review/2026-12-01/comparison.md), plus the requested soccer-video and all-grade reading-resource work. Phase 1 means starter content/setup, clear next activity, guided daily journal and weekly view. Phase 2 means social-story author/player, contextual help, relationship conversation cards and illustrated building wishes. The comparison's P1/P2 priority labels do not redefine these numbered phases.

User decisions: retain Curious Relay with family customization and separate private families; develop on this Mac for later hosting; local speech first; ZTHTraining is a preferred soccer-video source; parents can add more videos; IXL is external linked practice, while in-app passages are original or licensed. The supplied ABCmouse article informs reading supports.

Out of this release: discovery generation, live sports feeds and My Future (numbered phase 3); deeper finance and browser restore (phase 4); general AI chat, automatic technique assessment, TTS, automated IXL score synchronization and automatic channel-wide publication. Existing features remain available.

## Architecture choice

Recommended: extend the current Next.js/React, FastAPI and PostgreSQL application. Keep Pinecone and Neo4j as optional derived stores, accessed through existing adapters. This reuses working family/session isolation, versioned publication, rewards and local speech.

Alternatives considered: requiring vector/graph for all content would add dependencies without improving ordinary grade/skill filtering; introducing pgvector would create a second vector stack while Pinecone adapters already exist. Neither is needed for these phases. The user selected the scope and resource approach; this storage recommendation is the implementation proposal.

## Global constraints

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

## Existing implementation to reuse

The catalog has immutable versions, explicit publication, exact activity/video associations and bounded text/file imports. Catalog video cards currently link out; a separate lesson player already embeds YouTube but its import path requires captions. Unify these paths instead of requiring fake transcripts. Apply external-video permission to both routes.

Current samples contain 18 passages, 54 questions, 12 drills and 8 visuals pending human review. Reading supports three broad packs and six skills, not grade-by-grade curriculum coverage. Routine templates already have preview/apply behavior. `seed_household()` provisions demo state and must not initialize real families.

Journal prompts, local speech and weekly participation already exist. Weekly counting currently uses the latest 100 entries; the new view must query complete date ranges independently of history pagination. Rewards already reserve points and require parent decisions.

## Phase 1 experience

### Parent setup and starter pack

Extend setup with a checklist: child preferences → choose activities/routines → review selected resources → child preview. Existing families can launch the same flow from the parent overview. Do not modify existing settings or activate resources merely by visiting it.

Starter manifests have independently versioned Phase 1 and Phase 2 sections. Phase 1 contains reading, strategies, external links, soccer/video candidates and routines. Phase 2 content is introduced with its implemented story, support and building handlers; unsupported kinds cannot be previewed/applied and receive a clear unavailable response. Preview shows actual content, rights/source, suitability, questions and answers to the parent, and what will be added. Apply rechecks permissions, selected versions and preview hash in one transaction, is idempotent, and reports created/reused/skipped resources. Publication uses existing exact-version review; keep author/source review distinct from each family's activation. A changed manifest requires a new preview. Never overwrite customized content.

Proposed initial content targets (implementation defaults, not complete curricula):

| Collection | Initial target |
|---|---|
| Reading | 28 original/authorized passage packs: two per grade from Pre-K through grade 12, four questions per pack (112 total); one narrative and one informational item per grade |
| Reading supports | Eight original strategy cards and six reusable organizer/prompt types |
| Soccer | Six short original practice cards covering close control, turning, passing, receiving, shooting and spatial awareness; equipment/space/age variants where needed |
| Video candidates | Six individually selected ZTHTraining candidates for review, linked to skills or drills only when the association is justified |
| Daily routines | Morning, after-school and evening templates, with parent-selectable tasks |
| Phase 2 personal journeys | Four illustrated social-story starters, six editable support templates and eight original building projects |

An unsuitable or unavailable video is replaced during curation; never silently change the source channel. Coverage shows draft/approved counts by grade and skill. Pending content remains labeled and unavailable to ordinary child sessions. Existing samples may contribute after review, revision and explicit grade assignment; do not blindly relabel every sample across all grades.

### Reading and IXL

Introduce stable grade codes `PK`, `K`, `1` through `12`, explicit grade ranges and a versioned local skill/strategy taxonomy. Keep the old pack field as a backward-compatible collection label. Missing grade metadata means unclassified, not suitable for every grade. Keep older pinned sessions readable.

Add original supports for previewing/predicting, retelling/sequencing, story mapping, identifying problems/solutions, main idea/evidence, KWL, context clues/chunking and comparing perspectives. The [ABCmouse article](https://www.abcmouse.com/learn/advice/reading-comprehension-strategies/29464) is aimed at young learners; use it as a teaching-design reference, not as a complete high-school progression or a passage bank. Older-grade content needs separate review of complexity, evidence, argument and perspective.

Learning mode offers before/during/after-reading supports. Record used supports as assistance. Independent mode does not quietly reveal hints or answer-supporting organizers. Free-text answers remain unscored until reviewed. Pre-K/K read-with-an-adult activities are recorded as assisted listening/reading, not proof of independent decoding.

Store IXL resource links with provider, title, grade range, local skill IDs, access note, review date and URL. Provide grade links for all 14 levels, plus selected comprehension skill links verified during implementation. Opening IXL is an external action; do not embed its exercises, store its questions/answers, collect its credentials, infer completion or award assessment points. [IXL's comprehension directory](https://www.ixl.com/ela/reading-comprehension) spans Pre-K through twelfth grade. Its public ELA page redirected to an unrelated locale in one extraction, so verify the intended English destination when curating links.

### Parent-managed soccer videos

Parent path: Library → Soccer → Add video → paste a YouTube video URL → preview → supply/review metadata → optionally mark a segment and associate a drill → approve. No raw JSON or pasted iframe HTML. Manual entry works without a YouTube API key; optional metadata lookup may prefill fields but cannot approve content. Missing lookup data remains editable/unchecked.

Normalize supported watch, short-link, shorts and embed URLs to a validated provider ID and canonical watch URL. Reject channel/playlist URLs as individual videos, deceptive hosts, unsupported schemes and arbitrary HTML. ZTHTraining is a source collection, not an authorization to publish every upload. Check the returned channel identity where available; unverified attribution requires parent confirmation. The channel was inspected; individual playback/suitability was not certified during planning.

Store creator/channel, title, language, duration, reviewed age suitability, skills, approval, availability history and optional segment boundaries. A general skill video may stand alone; an exact drill demonstration requires visual review of that segment and exact drill-version association. A transcript is optional. Parent notes remain notes; only independently authorized captions/text may be imported/indexed.

Use a shared player for both catalog videos and legacy lessons. Recheck current permission/version when requesting playback. No external player, script or thumbnail request before deliberate load; use local placeholders beforehand. No autoplay. Use privacy-enhanced embedding, preserve attribution, stop/destroy the player on child/session changes and show written instructions when media fails. Revocation is rechecked on navigation/resume and periodically while mounted; no new loads after permission withdrawal, with a documented maximum 30-second active-player polling interval.

The [YouTube embedding guidance](https://support.google.com/youtube/answer/171780) requires child-oriented sites to self-designate and describes privacy-enhanced mode and Referer requirements. Include that deployment step. It does not guarantee an ad-free or tracking-free player. Preserve a valid origin-only Referer, without sending child identifiers in URLs. Handle removed/private, embedding-disabled and missing-client-identity errors; metadata saying embeddable is not a playback guarantee. [Player reference](https://developers.google.com/youtube/iframe_api_reference), [video status reference](https://developers.google.com/youtube/v3/docs/videos).

Do not download/rehost YouTube video files. Automatic channel discovery through the Data API is optional later; the required six-candidate collection and parent URL entry do not depend on it.

### Today and journal

Today chooses one authorized next activity: resumable eligible reading, then due unfinished routine, then a suitable approved activity; show a reason, approximate duration where known and up to two alternatives. Reuse existing constraints and selected preferences, not journal-derived interests. Opening is not completion; no eligible content leads to a useful parent setup action.

The journal adds an optional guided flow over existing prompts, with skip, review, explicit save and clearly retained unsaved sections after an error. Each prompt keeps revision-controlled drafts and deliberate inclusion of speech. Do not replace the existing free-entry path. Resume grouping can use a child-private `journal_day` Item holding local date and draft/entry references, not duplicate journal text.

My Week uses the household timezone and Monday-start weeks, queries all entries in the requested seven-day interval plus the preceding interval, and counts distinct participation days. Multiple entries on one day count once for participation. Child-selected highlights reference saved entries; no sentiment, diagnosis or inferred mood. Recompute dates when timezone changes; historical entries remain unchanged. Deleting an entry removes its highlight references.

## Phase 2 experience

### Social stories

Use immutable `social_story` content with title, situation, optional owned/licensed illustration, nonjudgmental example and two to four response choices. Initial player is a bounded single-situation path: choose → see authored reflection → finish/retry; no general branching graph editor. Include pause, skip and restart, with no correct-answer score or points for a particular response.

Four original starter situations: joining an activity, asking for a break, clarifying confusing words and handling a changed plan. Parent can create/edit/preview/approve/revise/retire. A child session pins the exact story version and has optimistic revision checks. Add a persistent nullable `retirement_reason` to content versions: `superseded` for ordinary story replacement, `withdrawn` for explicit withdrawal. New story sessions require the current approved version; an existing scoped session may continue its pinned `retired/superseded` version, but never a withdrawn version. Retired versions without an explicit supersession reason are unavailable. Preserve existing behavior for other content kinds. Private scenarios are excluded from semantic indexing.

### Contextual help and conversation

Extend current prominent phrase display. Parent edits support cards with icon/order, contexts and separate wording for another child or an adult. Child optionally chooses a context and trusted-adult label, edits the composed phrase, displays it and explicitly saves it. It sends no message. Keep neutral wording and allow no context/no adult selection.

Relationship cards contain an explicit label and voluntarily entered shared interests, without contact details or inferred personality. Use them in optional Ask → Listen → Share practice and saved starters. No evaluation of social success, hidden inference, or mandatory sequence. Removing a card removes structured references; explicitly saved standalone phrases remain editable/deletable and the UI explains that distinction.

### Building and wishes

Explore gains named building collections (space, robots, landmarks, sports and open-ended builds), original instructions/materials and owned/licensed illustrations. My Goals shows wishes with category, optional product URL, approved image and reward progress. A URL is a reference, not a price/purchase integration. Do not fetch arbitrary product pages or remote images; use uploaded sanitized images or local illustrations.

Keep existing points ledger and reservations. Show available versus reserved points and the approved reward target. Editing wish identity, product link or image returns those details to review without silently changing an existing reward price or reservation. Parent may explicitly relink a reward. No automatic ordering, price scraping or invented product availability.

## Storage and ingestion

| Data | Canonical store | Vector index | Graph |
|---|---|---|---|
| Identity, routines, preferences, rewards | PostgreSQL | No | No new learner projection |
| Diaries, answers, relationship cards, wishes, story sessions | PostgreSQL with household/child scope | No | No |
| Uploaded authorized files and private images/audio | Private local media store now; S3-compatible object store later; metadata/hashes in PostgreSQL | No raw files | No private media |
| Passages, drills, original strategy text | Versioned PostgreSQL | Optional approved nonpersonal instructional text | Optional version/skill/source relationships |
| Questions, answer keys, rubrics, unrevealed hints | PostgreSQL, server-only assessment fields | No | No answer-bearing properties |
| YouTube videos | PostgreSQL URL/ID/metadata; bytes remain on YouTube | Optional authorized transcript or reviewed instructional notes | Optional video/segment/drill/skill references |
| IXL links | PostgreSQL metadata and skill mapping | Unnecessary | Optional external-resource link |
| Private social stories and support templates | PostgreSQL | Disabled | Unnecessary |

Ingestion: add URL/text/file → validate and establish usage basis → canonical draft → bounded local extraction if needed → parent review → immutable publication → immediate SQL-based availability. Optional indexing follows only with an exact-version grant for eligible instructional text. Preserve scope/version/hash metadata, graph/vector read-back checks, canonical rechecks on retrieval, and durable revocation cleanup. The graph describes relationships; vector search finds semantically similar instructional passages. Neither decides access.

Use an explicit projection allowlist; never embed a full passage payload containing questions/keys. The existing reading/soccer retrieval allowlist must not expand merely because new social content uses the same version table. A shared publisher catalog may supply templates, but family activation/customization stays isolated.

## UI and agents

Keep Today / Coaches / Explore / My Space / My Goals. Social and journal belong in My Space, building in Explore, wishes in My Goals. Parent work uses the existing overview, library and review inbox. Apply cream/navy base and blue reading, green soccer, lavender journal, coral building and gold goals consistently; use icons/text alongside color. Preserve Vivid/Quiet, keyboard focus, reduced motion and touch-friendly controls.

No new model dependency is required. Existing planner/coach proposals may select newly approved resources using current rules. Future agent authoring remains draft-only. No agent decides permissions, rewards, scoring or what private family data enters an index.

## Definition of done

A fresh family can review a pack, activate chosen resources, enter child mode and complete a first activity. A parent can add and approve a real video URL without captions; the child can deliberately play it when allowed. All grade filters and IXL links work, with accurate coverage. Guided journal/weekly counts, social stories/help/conversation and building wishes work end-to-end. Cross-family requests, stale versions, permission withdrawal, retries and deletion have explicit tests. Existing regression suites pass.

Automated browser mocks do not establish live YouTube playback or physical iPad behavior. Record separate checks of an approved ZTHTraining candidate on desktop and a real iPad, including permission changes, portrait/landscape and caption availability. Educational content remains pending review until a parent/reviewer actually approves it; report software delivery and content review separately.

## Source and implementation references

- [ZTHTraining channel](https://www.youtube.com/@ZTHTraining): preferred source, individual review required.
- [IXL ELA](https://www.ixl.com/ela) and [comprehension directory](https://www.ixl.com/ela/reading-comprehension): external practice.
- [ABCmouse strategies](https://www.abcmouse.com/learn/advice/reading-comprehension-strategies/29464): original support-design reference.
- Local: `api_catalog.py`, `api_lessons.py`, `api_journal.py`, `api_family.py`, `api_supporting.py`, `coaches/schemas.py`, `integrations/`, `lifecycle.py`, `TranscriptPlayer.tsx`, `CoachSources.tsx`, `FamilySetup.tsx`.
