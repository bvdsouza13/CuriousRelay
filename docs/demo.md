# Synthetic demonstration guide

## Recorded walkthrough and presenter mode

A scripted, narrated walkthrough lives in [`demo/`](../demo/). It starts its **own throwaway services** (embedded PostgreSQL in a temporary folder, API on port 8100, web on port 3100), signs in a generated parent, and creates a fictional child called Maya. It never touches your local family database or the app running on port 3000, and everything it creates is deleted when it stops.

**Watch it:** [curious-relay-walkthrough.mp4](demo/curious-relay-walkthrough.mp4) (4 min 25 s, 1280×800, spoken narration plus English subtitles; captions are also burned into the picture). The same captions are in [curious-relay-walkthrough.srt](demo/curious-relay-walkthrough.srt).

No sound? VS Code's built-in preview cannot decode the MP4's AAC audio. Open the MP4 in QuickTime Player or a browser, or open [curious-relay-walkthrough.webm](demo/curious-relay-walkthrough.webm) (VP9 + Opus), which plays with sound in VS Code too.

```sh
export PATH="$PWD/.tools/node/bin:$PATH"
npm run demo:record        # headless; rewrites docs/demo/curious-relay-walkthrough.mp4, .webm and .srt
npm run demo:present       # opens a visible browser and plays the same walkthrough at a slower pace
npm run demo:present:step  # visible browser that pauses at every chapter; press Resume in the Playwright Inspector
DEMO_VOICE=1 npm run demo:present   # presenter mode that also speaks each caption aloud
```

Narration is generated on this Mac by the built-in `say` voice (Samantha by default; set `DEMO_VOICE_NAME` or `DEMO_VOICE_RATE` to change it). No text is sent to an external speech service. Each caption stays on screen until its line finishes, and `scripts/finish_demo_video.py` mixes the lines into the video at their recorded times. On a machine without `say`, or with `DEMO_NARRATION=0`, the recording is silent with burned-in captions. `DEMO_PACE=1.5` slows typing and captions further. A small yellow dot shows the pointer, because Playwright videos do not draw the mouse.

| # | Chapter | What the audience sees | Point to make |
|---|---|---|---|
| 1 | Parent sign-in | Welcome screen, email and password | Cookie sessions with CSRF and exact-origin checks; no default passwords |
| 2 | Overview | Child cards, review inbox | Parents review everything before a child sees it |
| 3 | Starter pack | Grade 3 passage with questions and answers, preview, per-item acknowledgement, apply | Exact content hashes; one transaction with a household lock; safe to retry |
| 4 | LangGraph daily plan | Prepare for review → *Awaiting review* → reload → workflow steps → Save plan for Today | The graph pauses (`interrupt`) for the parent, survives reloads through a PostgreSQL checkpoint, and rechecks sources before saving |
| 5 | Child Today and reading | "Good to see you, Maya", one next step from the plan, reading coach | Child-scoped session; answer keys never reach the browser |
| 6 | Guided journal | Write, save, My Week, choose a highlight | Private; no AI service or search index; speech runs locally if enabled |
| 7 | Social practice | Social story, choose a response, reflection, finish | No scores, no right answer |
| 8 | Explore and My Goals | Building project card, add a wish | Append-only points ledger; rewards need parent approval |
| 9 | Back to parent | Parent access asks for credentials | A child cannot switch back to the parent view without them |

For the architecture and data-flow slides behind these chapters, use the rendered images in [`docs/diagrams/`](diagrams/), especially `architecture-runtime-containers.png`, `architecture-bounded-ai-layer.png`, `data-flow-langgraph-daily-plan-parent-reviewed.png` and `data-flow-where-each-kind-of-data-may-go.png`.

What the recording does **not** show: live YouTube playback, local speech recognition, a real GGUF model, Neo4j/Pinecone retrieval or a physical iPad. Those remain separate verification gates (see [status](status.md)). The seeded sample content is labeled pending human educational review.

## Manual walkthrough on your own installation

Use the separate `curious_relay_demo` database and `.local/media-demo` storage created by the local setup. Bootstrap your own caregiver credentials, then create synthetic child profiles in **Caregiver space → Profiles**. No caregiver account, real child, or family record is preloaded. Leave optional voice disabled until you deliberately test it with synthetic input.

The demonstration content is original and **pending human review**. Demo mode permits labeled samples for inspection; a real household requires approval of the exact immutable version. The catalog contains 12 soccer drills, 18 passages (12 starters plus three upper-elementary-interest and three middle-school-interest samples), 54 linked questions, four soccer layouts, and four reading organizers. It covers the requested initial skills and interests without claiming curriculum completeness or validated age/difficulty judgments. See [the catalog manifest](../content/demo/README.md).

## Suggested walkthrough

1. Sign in as your caregiver. Check household timezone and enabled modules. Add two fictional profiles to exercise sibling isolation, then enter one child's space. The child session has no caregiver privileges.
2. In **Today**, complete a sample routine and inspect the points history. Repeat the same completion to see duplicate protection. Configure a timezone-aware reminder from caregiver routines; it requires the scheduler and worker and appears in the app rather than sending a push notification or message.
3. In **Coaches → Soccer**, select a skill and realistic participant, equipment, duration, place, space, and age constraints. A no-match result is valid: the app does not silently relax constraints. Inspect the setup diagram and steps, record a practice, then return through caregiver authentication to confirm participation. Diagrams express setup and travel directions; they are not professional movement instruction.
4. In **Coaches → Reading**, choose a passage and independent or supported mode. Answer, skip, and request support deliberately. Independent completion tracks each question's assistance and prior exposure; free-text answers remain unresolved when deterministic scoring is insufficient. Private keys, rubrics, and future hints are withheld from ordinary question payloads. Participation rewards are distinct from accuracy.
5. In **My Space → My Journal**, type a synthetic reflection, save a draft, and deliberately save the entry. Check the named caregiver visibility statement. If the model and caregiver voice permission are enabled, record a synthetic sentence, review/edit the recognition preview, then include and save it. Cancel or type instead when speech is unavailable. Reauthenticate as caregiver to review permitted entries; the sibling cannot view them.
6. In **Explore**, inspect original project/discovery samples and caregiver-approved links. In **Goals & Rewards**, request a sample reward and review it as caregiver. No reward action moves real money. **Help & Talk** offers configurable phrases, not counseling or emergency monitoring.
7. In caregiver **Content review**, inspect an original lesson, its rights/permissions, and exact transcript version. Import/correct captions, approve the version, and exercise transcript seeking/replay. The separate original narration clip is synthetic demonstration media; the six catalog video slots intentionally remain unavailable. Do not describe them as verified instructional videos.
8. In caregiver **Money & Future**, use fabricated balances and import rows. Inspect preview/validation before committing an import, then inspect goal allocations and projection assumptions. These are arithmetic planning tools, not financial advice, verified account data, or bank connectivity. Child summaries require deliberate caregiver approval.

## Evidence and limitations

The current local speech check transcribed the original 26-word computer narration with zero word edits in 2.189 seconds on this Mac. Synthetic 12 dB noise and 0.8× resampling also had zero edits; 1.25× resampling inserted one word. Silence and noise-only samples returned empty text. Resampling changes pitch, and these narrow checks do not establish recognition quality for children, accents, overlapping speech, field noise/music, or actual iPad recording. [Clean report](verification/local-speech.json), [variation report](verification/speech-variations.json).

Automated browser checks use real isolated PostgreSQL/authentication/API services in Chromium and desktop WebKit tablet emulation. The headless WebKit media-clock limitation is documented separately; a physical iPad and live YouTube playback were not verified. See [browser verification](../tests/browser/README.md).

The retrieval report runs 14 fixed cases across vector-only, filtered-vector, and graph-vector baselines, for 42 rows. It explicitly uses local hashed lexical vectors and fixture extraction. Its graph paths and safety checks exercise contracts; they do not establish live Neo4j/Pinecone performance, semantic retrieval quality, teaching effectiveness, or human review. [Evaluation and result links](evaluation.md).

To demonstrate an outage, stop a local service or use an isolated test, then observe the unavailable/queued state. The app must not substitute a fake household, fake transcript, or pretend live retrieval. Restore services and let the durable scheduler reconcile work. Do not present fixture output or synthetic samples as a live provider response.
