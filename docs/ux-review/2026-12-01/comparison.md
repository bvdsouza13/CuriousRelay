# Curious Relay compared with AJ’s Academy

Reviewed 1 December 2026. This is a feature and experience comparison, with proposed work; it does not claim those additions have been implemented.

**Recommendation:** retain Curious Relay’s Next.js/React and FastAPI foundation, restore the strongest specific AJ’s Academy journeys, and make a new family’s first session useful. AJ’s has broader interest-based experiences; Relay has stronger reading, family separation, evidence controls and local processing. A framework rewrite would not resolve the observed content and workflow gaps.

## Evidence and limits

- Inspected the live [AJ’s Academy app](https://ajsacademy.replit.app/): Home, LEGO, Social Skills, Practice stories, My week, AI Discoveries, Arcade, College Dream and the Parent password gate.
- Inspected the running local Curious Relay child Explore and Today screens. The observed family had no daily routines and the selected approved-games category was empty. This is evidence about that family/category, not proof that the entire content catalog is empty.
- Read current AJ’s Academy source through the GitHub connector and compared it with local Relay source. AJ’s protected parent interiors are **source-verified only**. No password was entered or bypassed.
- No diaries, financial records, rewards, permissions or content were submitted or changed. No paid AI call or import was exercised. This was not a fresh full regression test, accessibility certification, or physical-iPad test.
- The final attempt to capture Relay Coaches timed out; no Coaches screenshot or live functional claim is based on it. Coach comparisons below are source-based.
- Captures are current-run evidence, saved locally. They include browser chrome and local profile labels; review before sharing outside the household. Relay was displayed at 75% browser zoom, so screenshots are not a controlled typography comparison.

## Child features and gaps

**P1** = next experience release; **P2** = follow-on; **P3** = optional extension. These are proposed priorities, not delivery estimates.

| Feature | AJ’s Academy | Curious Relay now / limitation | Proposed addition | Technical concept |
|---|---|---|---|---|
| Daily home | Nine illustrated destinations, time-of-day reminders and small-win metrics | Five stable areas, coach cards, resume/routines/reminders; observed routines empty | **P1:** parent-previewed starter pack, morning/after-school/evening routines and one clear next activity | Onboarding, task sequencing, scheduled state |
| Reading | No equivalent passage/comprehension workflow found in reviewed legacy app | Choice/order/written questions, hints, independent/learning modes, pause/resume; written answers await review; read-aloud support flag is not speech playback | **P1:** larger reviewed reading library; **P2:** optional local text-to-speech | Versioned assessment, assistance tracking, speech synthesis |
| Soccer learning | Three fixed drills, pictures, steps and approved videos | More detailed age/time/equipment/space selection, diagrams and transcript support; no technique grading | **P1:** small ready-to-use practice shelf; **P2:** progressive practice plans | Constraint-based recommendations, structured media |
| Practice evidence | Clip/effort note; once-daily participation points | Sanitized optional uploads and parent-confirmed points; cannot verify technique automatically | **P2:** practice gallery and parent feedback | Media sanitization, human confirmation |
| Daily diary | Three prompts, same-day editing/history; optional cloud transcription | Same three prompts already available, plus drafts, local speech preview/correction, explicit save, history/photos; no real-time voice conversation | **P1:** group existing prompts into an optional guided daily entry and review | Structured journaling, local speech recognition |
| Weekly diary | Participation comparison and grouped reflections; word counts are not an emotional assessment | Weekly participation already returned by API but not surfaced in the diary UI | **P1:** My Week calendar, participation comparison and child-selected highlights | Date aggregation, reflective dashboard |
| LEGO and projects | LEGO categories, external store/search links, product URL/category and wish progress; no live price comparison/purchases | Generic Create & Build projects and wish/reward linking | **P1:** named building collection, illustrated wishes, product/source links and progress | Structured catalog, linked goals |
| AI discoveries | Article → short story → three-step experiment → reflection; reviewed content seen live | General discovery cards and bounded curator drafts; no equally complete activity flow | **P1:** “Read → Try → Reflect” activity and parent authoring flow | Structured generation, source provenance, reviewed publication |
| Sports following | Team/player selection with RSS headlines in source | Reviewed authored sports cards; no live feed | **P2:** favorite teams/players and fetched headlines queued for parent review | RSS ingestion, freshness, moderation |
| Help requests | Context, support need and trusted adult produce separate child/adult scripts | Large phrase display, trusted adults and saved starters already exist; choosing a phrase sends nothing | **P1:** contextual request builder with audience-specific wording | Local templates, accessible communication |
| Conversation practice | Ask → Listen → Share and person-specific interest cards | Child interests and saved editable starters; no comparable guided flow | **P1:** relationship cards and optional conversation steps | Explicit preference relationships, guided practice |
| Social stories | Illustrated approved scenarios with choices, skip/stop/restart; live library was empty | No equivalent scenario player or story builder | **P1:** reviewed starter stories and parent-authored scenarios | Scenario state machine, structured authoring |
| Meaning interpretation | Optional cloud text/image interpretation and consented audio path in source | Local text templates/idioms; cannot determine another person’s intent; no image/audio interpretation | **P2:** richer curated examples; **P3:** evaluated local reasoning/OCR | Ephemeral processing, cautious interpretation, consent boundaries |
| Arcade | External arcade with timed unlock and parent exceptions; gate controls only the Academy link | Reviewed game links with weekday/hour rules already implemented | **P2:** visible temporary unlock expiry and a clearer arcade destination | Time-limited access, external-resource launch |
| Points, rewards, wishes | Participation points and wish pricing/progress | Reserved/available balances and approve/reject/cancel/fulfill states; no purchase or automatic fulfillment | **P2:** illustrated reward journey, optional dated price-to-points helper | Transactional ledger, idempotency, human approval |
| College and future | Named schools, dream-school concept, child-oriented future goals; live finance was explicitly demo | Generic money lessons, goals and explicitly shared summaries; planning mainly parent-facing | **P2:** child-owned “My Future” with school/career/other aspirations | Selective sharing, scenario modeling |

Legacy child evidence: [app.py](https://github.com/bvdsouza13/AJs-Academy/blob/main/artifacts/ajs-academy/app.py), [content.py](https://github.com/bvdsouza13/AJs-Academy/blob/main/artifacts/ajs-academy/content.py). Retrieved app blob: `874c823ebf6f5b12fe71907ca589db032efb976b`; content blob: `a70c61e467a6a3fa3857e755f7dc9d9d90cd2e77`. Provider-dependent source paths are not evidence that those providers work in the live deployment today.

## Parent features and gaps

| Feature | AJ’s Academy source | Curious Relay now / limitation | Proposed addition | Technical concept |
|---|---|---|---|---|
| Accounts and family separation | Single-family state and one parent password | Separate family registration, adult memberships, child-scoped sessions and parent reauthentication | Preserve Relay; complete deployment-specific email/domain setup for hosted use | Multi-tenancy, authorization, authentication |
| Parent navigation | Nine management categories | Five destinations, persistent child context, unified review inbox | **P1:** setup checklist that takes a parent from signup to a usable child day | Progressive disclosure, workflow orchestration |
| Learning oversight | Simpler activity records | Versioned reading evidence, assistance history, practice confirmation and corrections | **P2:** understandable weekly factual progress view | Event aggregation, provenance |
| Social customization | Support choices with icons/order, child/adult phrasing and relationship interests | Basic phrases, trusted adults and interest controls | **P1:** visual support editor and relationship cards | Structured forms, scoped content |
| Social-story authoring | Starter/custom scenarios, examples and three choices; draft/approve/edit/remove | No equivalent structured author/player | **P1:** parent-reviewed story builder with editable choices | State machines, publication workflow |
| Discovery authoring | Find article/paste excerpt, generate editable story/challenge/reflection, approve | General catalog imports/review and limited curator proposals | **P1:** source → draft → review → publish editor | Retrieval, structured generation, human review |
| Game permissions | Weekend unlock, weekday exception, Lock now | Module availability plus days/hours | **P2:** “allow until” session override with expiry | Scoped time-limited permission |
| Reward pricing | Verified product price/link/date, conversion suggestion and manual override | Approved point cost, reservations and fulfillment; no price conversion aid | **P2:** optional dated calculator; retain explicit parent pricing | Exact-decimal arithmetic, audit trail |
| Broker import | Fidelity/Schwab presets, column mapping, row errors, duplicates and append/replace preview | One canonical CSV format with validation/preview | **P2, if finance is central:** broker mapping wizard and saved templates | ETL, schema mapping, reconciliation |
| Investment performance | Dated balances, positions/opening lots and ledger reconciliation; realized/unrealized results and money-weighted return | Verified balances/allocations/projections; holdings and returns explicitly unavailable | **P2, separate optional module:** statement-backed performance and reports | Deterministic finance calculations, evidence validation |
| College planning | Named schools, residency/cost categories and sourced dated baselines | Generic institution/path assumptions | **P2:** maintained school-cost comparison and aspiration links; legacy baselines are not current quotes | Sourced reference data, scenario modeling |
| Company exploration | Optional historical price/news integration outside demo mode | No equivalent market explorer | **P3:** educational company explorer, only if useful to the family | External data ingestion, historical visualization |
| Export and restore | Browser ZIP download/upload, validation, preview and full-family replacement | Scoped exports/erasure; restore is an operational process | **P2:** family-bound restore preview and deletion-ledger reconciliation | Backup integrity, tenancy, durable cleanup |
| Speech and privacy | Optional cloud paths through Replit/OpenAI | Local speech enabled; external processing of private child data disabled | Preserve local defaults; improve record/transcript feedback | Local inference, explicit consent |

Parent source evidence: [application](https://github.com/bvdsouza13/AJs-Academy/blob/main/artifacts/ajs-academy/app.py), [statement normalization](https://github.com/bvdsouza13/AJs-Academy/blob/main/artifacts/ajs-academy/statement_import.py), [mapping UI](https://github.com/bvdsouza13/AJs-Academy/blob/main/artifacts/ajs-academy/statement_import_views.py), [performance calculations](https://github.com/bvdsouza13/AJs-Academy/blob/main/artifacts/ajs-academy/account_performance.py), [school data](https://github.com/bvdsouza13/AJs-Academy/blob/main/artifacts/ajs-academy/schools.py), [backup](https://github.com/bvdsouza13/AJs-Academy/blob/main/artifacts/ajs-academy/backup.py), [single-family storage/auth](https://github.com/bvdsouza13/AJs-Academy/blob/main/artifacts/ajs-academy/store.py).

## Experience and color direction

The live AJ’s experience gives LEGO, social support, discoveries and future aspirations recognizable names and dedicated screens. Relay already has attractive reading/soccer artwork and simpler navigation, but generic catalog sections and empty categories weaken the sense of an activity the child can start now.

Keep Relay’s five child destinations. Put a single next activity plus short alternatives on Today; use named collections under Explore rather than adding many navigation items. Keep journal, help and conversation together in My Space; put wishes, progress and future aspirations in My Goals. Give parents a setup checklist and a review inbox; keep detailed settings behind those tasks.

Proposed consistent palette: warm cream background, dark navy text, reading blue, soccer green, journal lavender, creation coral, and goal/reward gold. Apply the same category accents to parent review cards. Use color as reinforcement alongside icons and text, never as the only status signal. Preserve existing Vivid/Quiet preferences and reduced-motion support; add illustrations to concrete activities rather than enlarging every card. Contrast, keyboard order, screen-reader labels and iPad touch behavior still require dedicated validation.

## Where agents fit

Relay already has four bounded proposal workflows (planner, reading, soccer, curator), using LangGraph orchestration and constrained tools. In the inspected local configuration they use deterministic selection; this is not four general conversational tutors. Local model selection and external retrieval/generation are separate configuration-dependent capabilities.

| Workflow | Appropriate next agent role | Keep deterministic / reviewed |
|---|---|---|
| Daily planning | Propose a small sequence from approved activities, goals and available time | Parent applies plan; child can skip; no inferred diary-based profile |
| Discovery curation | Prepare an editable, sourced story/experiment/reflection draft | Source checks, parent approval, publication permissions |
| Reading and soccer | Explain eligible recommendations and propose progressions | Scoring rules, age/equipment limits, confirmation and evidence |
| Social stories | Help a parent draft scenarios and alternative responses | Parent edits/approves; no social diagnosis or compulsory “correct” response |
| Parent summary | Summarize recorded activity and explicitly selected highlights | Facts tied to source records; no emotion/intent inference from diaries |
| Finance, rewards and identity | Explain existing results if later desired | Calculations, balances, permissions, isolation and approvals stay ordinary application logic |

## Proposed delivery order and acceptance checks

| Phase | Deliverable | Acceptance evidence |
|---|---|---|
| 1 — Useful first session | Parent-previewed starter activities/routines, setup checklist, clear next activity, guided diary and weekly participation UI | Fresh signup → private family → child setup → approve starter content → complete first activity; correct calendar/timezone handling; second family cannot see records |
| 2 — Restore personal journeys | Social-story author/player, contextual help, conversation cards, LEGO/building wishes and illustrated progress | Drafts invisible to child; approve/revise/revoke; skip/resume; no unintended messages; wish/points consistency; keyboard and tablet layout |
| 3 — Curated discovery and aspirations | Story/try/reflect format, richer curator draft review, reviewed sports feed, My Future, temporary game unlock | Failed/stale sources handled; no unapproved publication; clear external link behavior; expiry/timezone checks; child sees only permitted summaries |
| 4 — Optional deeper parent tools | Broker mapping/performance, sourced college costs, family restore UI, factual weekly digest | Invalid/duplicate/ambiguous imports rejected; reconciliation fixtures; precise arithmetic; cross-family restore rejection; erasure-ledger replay; digest evidence checks |

Do not automatically publish synthetic samples to solve empty states. Make starter content easy for the parent to inspect and activate, with genuinely reviewed content available for real use. Preserve current family isolation, local speech defaults, exact content versions and reward reservations throughout.

## Screenshot walkthrough

Navigation only; the order below is the observation sequence, not a scripted functional test. The images were visually inspected during the review (Today was inspected from its saved image).

| Step | Surface and observed result | Current-run screenshot |
|---|---|---|
| 1 | AJ’s Home: illustrated destination grid and repeating exploration actions | Home (local `01-ajs-home.png`) |
| 2 | LEGO: named categories, external resource links, wish fields | LEGO (local `02-ajs-lego.png`) |
| 3 | Social Skills: contextual support choices and dedicated practice tabs | Social (local `03-ajs-social.png`) |
| 4 | Practice stories: parent-approval empty state; no completed story tested | Stories (local `04-ajs-practice-stories.png`) |
| 5 | My week: participation and grouped reflections; empty current data | Weekly diary (local `05-ajs-diary-week.png`) |
| 6 | AI Discoveries: populated reviewed story, three-step challenge, reflection and original source | Discoveries (local `06-ajs-discoveries.png`) |
| 7 | Arcade: locked external link with explicit scope limitation | Arcade (local `07-ajs-arcade.png`) |
| 8 | College Dream: named school and interests; financial demo label and disabled save | College (local `08-ajs-college.png`) |
| 9 | Parent: password gate reached; protected content not inspected live | Parent gate (local `09-ajs-parent-gate.png`) |
| 10 | Relay Explore: empty approved-games category in the current family | Explore (local `10-relay-explore.png`) |
| 11 | Relay Today: reading/soccer illustrations, empty routine area, interest and journal shortcuts | Today (local `11-relay-today.png`) |

### Representative observed screens

AJ’s dedicated discovery journey:

Local capture: AJ’s discovery story with challenge and reflection (`06-ajs-discoveries.png`; retained locally and excluded from Git).

AJ’s contextual communication interface:

Local capture: AJ’s social support interface (`03-ajs-social.png`; retained locally and excluded from Git).

Relay’s current daily home:

Local capture: Curious Relay Today with illustrated coaches and routine empty state (`11-relay-today.png`; retained locally and excluded from Git).

Relay’s observed content empty state:

Local capture: Curious Relay approved-games empty state (`10-relay-explore.png`; retained locally and excluded from Git).

## Local source map

- Navigation and roles: `apps/web/components/RelayApp.tsx`
- Today, Explore, help, rewards and summaries: `apps/web/components/Supporting.tsx`
- Reading/soccer: `apps/web/components/Coaches.tsx`; `packages/domain/curious_relay/coaches/`
- Journal: `apps/web/components/DiaryRecorder.tsx`; `packages/domain/curious_relay/api_journal.py` (`weekly_participation`)
- Communication and wishes: `apps/web/components/Communication.tsx`; `apps/web/components/Wishlist.tsx`
- Game weekdays/hours: `packages/domain/curious_relay/api_family.py`
- Finance limitations: `packages/domain/curious_relay/api_money.py`; `packages/domain/curious_relay/finance.py`
- Proposal orchestration: `packages/domain/curious_relay/agents/`
- Prior delivery/test limits: `docs/status.md`; `docs/verification/`

The earlier inventory should be corrected to label weekly diary UI, social stories, contextual support, person-specific conversation practice, dedicated LEGO wishes, article-to-experiment discoveries and team/player following as **features to restore from AJ’s Academy**. Game schedules, large help text, voice journals, uploads, basic wishlists and coach provenance already exist in Relay and should not be presented as missing.
