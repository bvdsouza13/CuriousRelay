# Curious Relay: a simpler family experience

Status: implemented locally, 30 November 2026, following the user’s instruction to complete all changes. Physical-device, participant and live-provider acceptance remain open; see the [verification report](../../verification/redesign-2026-11-30.md). The design rationale below is retained, with implemented screens at the end.

## Decisions and intent

The owner confirmed **separate private family accounts** and **Curious Relay as the product name, with family customization**. A household may call its space “AJ’s Academy.” One application provides distinct Parent and Child views, one family identity, one content library, one reward wallet per child, and connected activity histories. Keep Next.js/FastAPI and the tested domain services.

The requested outcome is fewer decisions, clearer role boundaries, browser account creation, and a vivid but readable visual system. Combining the experience means shared navigation, context and handoffs. Reading and soccer retain independent sessions and evidence; diary text, financial records and communication practice retain their separate privacy and permission rules.

## Evidence and limits

[Current-run reference capture](../../ux-review/2026-11-30/review.md) covers the earlier live welcome → child Home → parent password gate, and current Curious Relay sign-in. The protected parent interiors were inspected in source, not through an authenticated browser session. No physical iPad or full accessibility audit was performed. Current local sign-in was displayed at the user's existing 75% browser zoom; screenshot text size is not a typography measurement.

The earlier [AJ’s Academy source](https://github.com/bvdsouza13/AJs-Academy/blob/main/artifacts/ajs-academy/app.py) supplies useful warm illustrations, concrete activity names and encouraging copy. Its [visual system](https://github.com/bvdsouza13/AJs-Academy/blob/main/artifacts/ajs-academy/visuals.py) uses cream, sky and mint. Retain those qualities without repeating a nine-item, equally weighted Home menu or finance-first ordering.

Current parent navigation exposes 16 wrapping tabs, places Developer tools first, repeatedly selects a child in separate sections, and stores parent navigation in component state rather than URLs. The current sign-in page has no registration or recovery action. These are product design gaps even though the existing functional tests pass.

## Approaches considered

1. **Cosmetic refresh:** replace colors and improve spacing. Smallest change, but leaves fragmented parent tasks and account setup. Insufficient for this request.
2. **Recommended: reorganize the existing product.** Retain domain services, permissions and records; introduce role-specific shells, real routes, guided setup and connected journeys. Best balance of continuity and improvement. This is the proposed approach, not an approval inferred from the owner's branding answers.
3. **Rewrite as a single chatbot or Streamlit app:** reduces some interface scaffolding but requires rebuilding journeys, access controls and tablet interactions. It does not remove the database, background processing or family-isolation responsibilities.

## Shared entry and role model

Hosted entry offers **Create parent account**, **Sign in**, and a clearly isolated synthetic **Try a demo**. Account creation, not a role dropdown, establishes a new family. Adult invitations join an existing family. Children never register with an email address.

Hosted journey: Create parent account → verify email → name family → add child → choose interests/accessibility and enabled activities → choose optional voice permission → preview → open family overview or child space. Setup saves progress and can be resumed; optional settings can be skipped. No provider keys or server commands appear in family onboarding.

Local first-run journey: a loopback-only Create parent account form provisions the first family without requiring a mail provider. It must close atomically once an account exists, and must not falsely label email as verified. Hosted signup is a separate explicit mode; it is never the empty-server bootstrap exposed to the internet.

Parents have two deliberately distinct actions: **Preview child view** is read-only and retains parent scope; **Open child space** creates a child-scoped session and removes parent privileges. Returning to Parent view requires reauthentication. Do not implement an unrestricted role toggle, store a parent token in child client state, or let an avatar alone unlock a sibling's private journal. A parent selects the intended child; independent child access can be designed later without weakening this boundary.

## Parent view

Use five primary destinations with one persistent family/child context and URL-addressable details. Say “Parent” in ordinary copy; keep caregiver terminology in permissions where appropriate. The owner remains free to choose family labels.

| Destination | Contents |
|---|---|
| Overview | Setup checklist when incomplete; one review inbox; child summaries; upcoming routines; quick “Preview” and “Open child space” actions |
| Children | Per-child profile, interests, accessibility, coach choices, progress, practice history/media, permitted journals and communication starters |
| Family plan | Routines, reminders, goals, wishlist/rewards and points adjustments; optional permission-gated Money & Future |
| Library | Reading, soccer, projects, discoveries, games, sports updates, help phrases, money lessons, videos/transcripts; friendly create/import/review/publish forms |
| Settings | Family branding, adults/invitations, privacy, voice permissions, data export/deletion; advanced operations only for authorized operators |

**One review inbox, distinct decisions.** Cards say what needs attention, which child/resource it concerns, and the next action: “Confirm practice,” “Review a story,” “Review a reward request.” Each opens its original canonical review screen. Approval of a story must never imply reward approval or a finding that a child completed practice. Permission filtering also applies to counts and previews.

Developer/evaluation tools leave the main family navigation. Hosting keys are operator-managed. Parents can see plain availability (“Voice available,” “Content suggestions unavailable”) without seeing secrets, index names or model configuration. This requires backend authorization separation: replace owner wildcard/developer grants with explicit household permissions and add an independently provisioned platform-operator capability. Moving a menu item alone does not enforce that boundary.

## Child view

Retain five stable destinations, with shorter labels: **Today · Coaches · Explore · My Space · My Goals**. This preserves the explicit priority of Reading and Soccer and avoids hiding them inside a large general-interest collection.

Today shows a personal greeting, a continuation when one exists, equal Reading and Soccer entry cards, up to three visible routine steps, and one chosen-interest suggestion. It is a launchpad rather than another complete coach catalog. Children can choose another activity or pause. Do not force both coaches into a combined mission.

Coaches gives each coach one coherent session screen: goal, activity, help, progress and next action. Soccer keeps reviewed lesson video, synchronized transcript and practice steps together. Reading keeps the passage, question and permitted aids together. Source details use a title and “Why this activity”; raw IDs belong in advanced parent details.

Explore keeps recognizable interests from AJ’s Academy—building/LEGO, AI discoveries, approved games and sports—inside a searchable or browsable library with clear names. Money learning is optional and separate from parent financial documents. My Space contains diary and communication help with an always-available Help shortcut to the same destination. My Goals combines goals, wishlist and the existing reward wallet.

Use concrete actions: **Read a story**, **Start practice**, **Record my day**, **Build something**. One primary action per activity step. Make “Saved,” “Draft,” “Waiting for parent,” “Try again,” and “Available offline/unavailable” accurate and consistent. Preserve editable drafts through recoverable errors. Pending transcription is not a saved journal.

## Connected journeys

| Journey | Child action | Parent handoff | Shared result |
|---|---|---|---|
| Reading | Continue passage, answer, ask for help | Review unresolved response when appropriate | Same pinned session, support history and progress |
| Soccer | Watch/read steps, practise, report completion | Confirm or correct participation | Same practice record and idempotent reward |
| Diary | Record/type → review/edit → explicitly save | Read only if permitted | Journal with visible caregiver-access explanation; no automatic coaching use |
| Wishlist | Request a reviewed reward | Review reservation/redemption | One wallet and one reward status |
| Discovery/building | Choose approved content, complete optional activity | Prepare/review suggested material | One library item with its own activity type, not a reading score |

## Visual system: brighter, consistent, age-respectful

Use a shared **Sky & Mint** direction inspired by AJ’s Academy, with one brand color and stable subject accents. The following are proposed tokens, not a completed visual design. Parent screens use mostly neutral surfaces with compact accents. Child screens use larger illustrations and stronger tinted activity cards. A Quiet preference reduces illustration density and saturation without moving controls or changing permissions. Older learners can choose the quieter presentation independently of reading difficulty.

| Role | Proposed color | Usage |
|---|---|---|
| Warm background | `#FFF8EC` | Overall canvas |
| Ink | `#24364B` | Main text |
| Brand sea blue | `#176B92` | Primary action, selected navigation; white text |
| Sky / mint | `#CFE8F3` / `#BFE6D3` | Soft surfaces with ink text |
| Reading blue | `#2563EB` | Reading identity across child and parent screens |
| Soccer green | `#15803D` | Soccer identity across child and parent screens |
| Explore purple | `#6D28D9` | Building and discoveries |
| My Space coral | `#B84432` | Diary/help identity; distinguish error states by wording and icon |
| Goals gold | `#F4C95D` | Goals/reward highlights with ink text |

Calculated contrast of proposed white-on-brand is 5.91:1; ink-on-cream 11.67:1; white-on-reading/soccer/explore/coral 5.17/5.02/7.10/5.37:1; ink-on-gold 7.84:1. This checks these exact solid color pairs only. Real screens must also test muted text, hover/focus/disabled states, gradients, images and both appearance preferences. The original sea blue `#3E8FB0` with cream text is approximately 3.45:1, so it should not be copied as a normal-size text button pairing.

Use rounded sans-serif typography, readable body text, a consistent icon family and a small curated illustration set. Keep one component vocabulary for buttons, cards, fields, status labels, dialogs and empty states. Propose 48 CSS-pixel primary touch targets. Validate keyboard focus, VoiceOver, reflow/zoom, reduced motion and text sizing on actual devices. Color must always be accompanied by text/icon cues. See [contrast](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html), [target size](https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html) and [use of color](https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html); these checks do not constitute a full accessibility certification.

## Which portions will have agents?

Baseline before this redesign: both versions contained ordinary application logic plus some model calls. Curious Relay has fixed LangGraph workflows, deterministic coach filtering/scoring, local speech recognition and optional source-grounded excerpt selection. It did not contain a collaborating autonomous agent team. A model API call or queue worker alone is not an agent.

Proposed agents are bounded specialists inside existing activities; children do not navigate an “agent dashboard.” They can select from allowed tools and prepare a structured proposal with source/evidence, explanation, status and cancellation. A deterministic service validates permissions and effects.

| Proposed specialist | Permitted work | Boundary and fallback |
|---|---|---|
| Reading coach | Select approved passages/hints, propose a next practice step, explain evidence | No independent-mode answer leakage; no unsupported mastery labels; fixed scoring and human review remain authoritative |
| Soccer coach | Assemble a short practice from approved drills matching time/space/equipment, retrieve reviewed lesson segments | No claim that video viewing proves practice or skill; caregiver confirms participation; deterministic plan available |
| Parent planning assistant | Draft a weekly plan from explicitly enabled goals, routines and confirmed activity summaries | Preview/edit/apply; no automatic journal/financial access; local reasoning provider required for private inputs |
| Content curator | Find/prepare eligible instructional source material and draft library items | Parent checks rights, facts, suitability and exact content before publication; retrieval grants and quotas apply |

Prioritize the parent-facing curator/planning assistance before expanding child-facing generative dialogue. Communication help remains a deliberate, optional helper with editable possible interpretations; future model assistance is a separate privacy-reviewed extension, never a diagnosis or scored assessment.

External child-data processing remains disabled. The installed Whisper model is speech recognition, not a local reasoning model. Private-input agents require a separately configured and evaluated local reasoning provider; until then use deterministic planning/template fallbacks and accurately show availability. External model use is confined to eligible nonpersonal instructional content under existing exact-version grants. This plan does not silently enable cloud processing of children's answers, voice, diaries or family plans.

Authentication, permissions, balances/rewards, financial arithmetic, consent, saves, deletion and scheduling remain deterministic services. Agents propose; explicit authorized actions commit changes through those services. No general-purpose autonomous browser or shell tools are exposed to family agents.

## Registration for other families

Hosted registration must atomically provision an adult, a separate household, owner membership and resumable onboarding. Use an empty-family initializer and opt-in reviewed templates; do not copy AJ's records or call the demo seed indiscriminately. Add email verification, forgotten-password recovery, revocable adult invitations and family selection for an adult with multiple memberships. New invitees create their own passwords; existing adults authenticate before accepting a new membership. An invitation cannot replace an existing password or alter other family memberships. Public family owners do not receive platform-wide operator privileges.

Before public signup: enforce PostgreSQL RLS with a non-owner application role; add explicit tenant ownership to the outbox; test request, worker, media, retrieval, cache, export and deletion isolation. Identity lookup and worker claiming require narrowly scoped administrative paths. Tenant context must be applied again after a transaction commits. Family erasure must preserve a shared adult's other family memberships.

Mail delivery and a canonical HTTPS URL are deployment requirements for hosted verification/recovery/invitations. They are operator configuration, not settings every parent must supply. Local development uses captured test mail. Creating this plan does not send mail or expose registration publicly.

## Success criteria and scope boundaries

- New local parent reaches child setup entirely in the browser; no Terminal instructions in the family flow.
- Two hosted test families register independently and cannot discover or affect each other's records, jobs, files or search results.
- Parent navigation has five destinations; reviewable work appears in one inbox and preserves the selected child through routes/back/refresh.
- From Child Today, reading, soccer and diary are reachable within two taps; common activities have a clear continuation and save state.
- All existing modules have an explicit new home; a navigation refactor does not erase data or permission rules.
- Actual parent/child participants can find a next activity, approve practice and recover a draft without facilitator guidance; record task completion and confusion rather than asserting usability from passing code tests.
- Agents have measurable grounding/privacy/permission tests and an honest disabled/offline fallback.

This is an experience redesign with a deliberate expansion to multiple families. It does not include billing, schools, unrestricted child chat, a live family-data migration, public launch or replacement of the legacy app. Existing legacy family data stays in place; any later import needs a mapping, preview and backup.

## Implemented screen references

The 30 November 2026 implementation uses the Sky & Mint palette, original reading and soccer illustrations, and a separate Quiet appearance. These tablet landscape captures use a synthetic household. Layout verification also covers tablet portrait, phone, enlarged text and Quiet in Chromium and WebKit. Physical iPad and VoiceOver observation remain open.

- [Parent Overview](assets/streamlined-family/parent-overview-tablet-landscape.png)
- [Child Today](assets/streamlined-family/child-today-tablet-landscape.png)
- [Create parent account](assets/streamlined-family/create-account-tablet-landscape.png)
