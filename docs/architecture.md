# Architecture

Regenerated 1 December 2026 from the current code, the [Phase 1–2 release](verification/phase-1-2-2026-12-01.md) and the [data and workflow design](implementation/phase-1-2-data-and-workflows.md). Data movement is described separately in [data flow](data-flow.md). Rendered copies of every diagram are in [`docs/diagrams/`](diagrams/).

Boxes describe the implementation. They are not verification claims: dashed boxes are optional adapters that are disabled by default or were not exercised against a live service. See [status](status.md) for the open acceptance gates.

## 1. System context

```mermaid
flowchart LR
  Parent([Parent / invited caregiver])
  Child([Child])
  subgraph Relay["Curious Relay — one private installation"]
    App[Tablet web app<br/>Parent view + Child view]
  end
  YouTube[YouTube privacy-enhanced embed<br/>loaded only on deliberate tap]
  IXL[IXL practice links<br/>external navigation only]
  Optional[Optional derived services<br/>Neo4j · Pinecone · OpenAI · S3 · SMTP]

  Parent -->|password session| App
  Child -->|child-scoped session<br/>entered by a parent| App
  App -.->|approved video ID only| YouTube
  App -.->|reviewed URL| IXL
  App -.->|approved public instructional text only<br/>never child data| Optional

  classDef ext stroke-dasharray: 5 4
  class YouTube,IXL,Optional ext
```

Each family is an isolated household. Private child data (journals, speech, answers, wishes, money, relationship cards) never leaves the installation; `RELAY_EXTERNAL_PROCESSING_ENABLED=true` is rejected by configuration validation.

## 2. Runtime containers

```mermaid
flowchart TB
  UI["Browser · Next.js 16 / React 19<br/>ParentShell · ChildShell"]
  Proxy["Same-origin entry<br/>Next.js /api/* rewrite (local) · Caddy TLS (hosted)"]
  API["FastAPI<br/>identity · sessions · CSRF · RLS scope<br/>domain routers · feature-flagged Phase 1–2 routers<br/>LangGraph workflows"]

  subgraph PG["PostgreSQL — the only authority"]
    Canon[("Canonical schema<br/>households · content versions<br/>ledgers · journals · RLS")]
    Outbox[("Outbox events")]
    Ckpt[("LangGraph checkpoints<br/>IDs + hashes only")]
  end
  Media[("Private media<br/>local files · S3 adapter")]

  Scheduler["Scheduler · 10 s tick<br/>dispatch · reconcile · reminders · cleanup"]
  Queue[("Procrastinate queue in PostgreSQL<br/>speech · catalog · agents · routines")]
  Worker["Worker<br/>rechecks session, revision, consent, grant"]

  Whisper["faster-whisper<br/>local speech"]
  Extract["Source extraction<br/>120 s, CPU/memory caps"]
  GGUF["Evaluated GGUF selector<br/>optional, 30 s"]
  Derived["Neo4j · Pinecone · OpenAI<br/>derived projections, off by default"]

  UI -->|cookie + CSRF| Proxy --> API
  API -->|state change| Canon
  API -->|same transaction| Outbox
  API -->|interrupt / resume| Ckpt
  API --> Media
  Outbox -->|claimed each tick| Scheduler
  Scheduler -->|enqueue opaque ID| Queue
  Queue -->|at-least-once delivery| Worker
  Worker -.->|recheck, then guarded effect| Canon
  Worker --> Whisper
  Worker --> Extract
  Worker --> GGUF
  Worker -.->|exact-version grant only| Derived

  classDef ext stroke-dasharray: 5 4
  class Derived,GGUF ext
```

| Process | Entry point | Owns |
|---|---|---|
| Web | `apps/web` (`npm run dev`, port 3000) | Presentation, draft state in memory, thin same-origin `/api` proxy. No permission or money rules. |
| API | `services/api/main.py` (port 8000) | Authentication, authorization, canonical writes, exact arithmetic, protected media, LangGraph runs. |
| Worker | `services/worker/main.py` | Durable speech, catalog/import, agent proposal and reminder tasks. Never trusts queue delivery as completion. |
| Scheduler | `services/scheduler/main.py` | Outbox dispatch, stalled-queue recovery, reconciliation, reminders, expiry and orphan cleanup. |

`./scripts/relay start` supervises all four plus the embedded PostgreSQL on a private Unix socket.

## 3. Backend domain map

```mermaid
flowchart LR
  subgraph Access["Access"]
    auth["auth · api_identity<br/>sessions, invitations, recovery"]
    onboarding["api_onboarding<br/>first-run setup, local signup"]
  end
  subgraph Family["Family & child"]
    family["api_family<br/>profiles, modules, appearance"]
    next["api_next_activity<br/>Today's next step"]
    overview["api_parent_overview<br/>review inbox"]
  end
  subgraph Learning["Learning"]
    coaches["api_coaches · coach_profiles<br/>reading + soccer"]
    catalog["api_catalog · api_lessons<br/>immutable versions, transcripts"]
    starter["api_starter_packs<br/>reviewed manifests → child"]
    video["api_video_resources<br/>YouTube metadata"]
  end
  subgraph Personal["Personal journeys"]
    journal["api_journal · journal_views<br/>diary, guided day, My Week"]
    social["api_social<br/>stories, help, relationship cards"]
    supporting["api_supporting<br/>photos, practice media, wishes"]
  end
  subgraph Value["Goals & money"]
    rewards["rewards · ledger<br/>event keys, reservations"]
    money["api_money<br/>Decimal planning, CSV import"]
  end
  subgraph AI["Bounded AI"]
    agents["api_agents<br/>planner · curator · reading · soccer"]
    expwf["api_experience_workflows<br/>daily plan · story draft"]
    evidence["api_evidence · integrations<br/>GraphRAG adapters"]
  end
  subgraph Ops["Data lifecycle"]
    lifecycle["api_lifecycle<br/>export, erasure, tombstones"]
    memory["api_memory<br/>chosen memories"]
  end
```

The four Phase 1–2 routers (`starter_packs`, `social`, `video_resources`, `journal_views`) are mounted behind `RELAY_*_ENABLED` flags so they can be hidden without dropping data.

## 4. Bounded AI layer

Three kinds of LangGraph `StateGraph` run in the product. None decides permissions, scores, rewards or what private data enters an index; each ends in a canonical service call.

```mermaid
flowchart LR
  subgraph EW["Experience workflow — daily plan / story draft<br/>agents/experience_workflows.py"]
    direction LR
    a1[authorize] --> a2[collect_bounded_tools] --> a3[compose_proposal]
    a3 -->|empty| aEnd((end))
    a3 --> a4[validate_preview] --> a5{{parent_review<br/>interrupt}}
    a5 -->|Command: apply / reject<br/>re-authorize + re-validate| aEnd
  end

  subgraph SA["Specialist proposal agent — planner · curator · reading · soccer<br/>agents/runner.py"]
    direction LR
    b1[select_tool] --> b2[retrieve ≤16 rows]
    b2 -->|no rows, tools left| b1
    b2 --> b3[choose<br/>deterministic or GGUF] --> b4[validate reference] --> bEnd((end))
  end

  subgraph PW["Catalog publication<br/>integrations/workflows.py"]
    direction LR
    c1[prepare exact hash] --> c2{{review<br/>interrupt}} --> cEnd([publish / reject])
  end

  EW --> Ckpt[("PostgreSQL checkpointer")]
  PW --> Ckpt
```

- **Selection** defaults to deterministic local rules. An operator may configure an evaluated local GGUF file (`RELAY_AGENT_GGUF` + matching SHA-256); it can only pick an index from a supplied list. No cloud model key is needed.
- **Limits**: specialist runs have an eight-step recursion limit, 16 candidates per tool, 30 requests per household per rolling hour and 24-hour proposal expiry. Experience-workflow checkpoints expire after 24 hours.
- **Tracing** to LangSmith is disabled around private workflows.

## 5. Hosted topology (prepared, not yet deployed)

```mermaid
flowchart LR
  iPad[iPad Safari] -->|HTTPS| Caddy[Caddy · tls internal<br/>nosniff · same-origin referrer]
  Caddy -->|/api/*| API[FastAPI :8000]
  Caddy -->|everything else| Web[Next.js :3000]
  API -->|runtime role| PG[(PostgreSQL + RLS)]
  API -->|identity role| PG
  Worker[Worker + Scheduler] -->|worker role<br/>per-household scope| PG
  API --> S3[(Private S3 bucket<br/>AES256, demo/ and real/ prefixes)]
  Worker --> S3
  Worker -->|scheduler tick, SMTP| Mail[Verification + invitation mail]
```

Hosted registration stays closed until HTTPS, private storage, mail and the three tenant-safe database roles (`scripts/configure_database_roles.py`) pass configuration checks. Dockerfiles, `infra/compose.yaml` and CI are supplied but have not run in a hosted environment.

## Separate speech purposes

```mermaid
flowchart LR
  Recording[Child recording] --> DraftJob[Private diary job + draft revision]
  DraftJob --> Review[Recognition preview]
  Review --> Edit[Child edits / deliberately includes text]
  Edit --> Save[Explicit journal save]
  Save --> Cleanup[Raw media cleanup]
  Owned[Owned/licensed lesson media] --> LessonJob[Lesson transcription job]
  Captions[Authorized SRT / VTT / text] --> Version[Immutable transcript version]
  LessonJob --> Version
  Version --> Approval[Caregiver exact-version review]
  Approval --> Playback[Protected lesson / synchronized cues]
```

Diary recordings and text have no path into the educational catalog or derived indexes. Untimed text never acquires invented cue times. Recognition alone is neither a saved journal nor an approved transcript. Original demo media is synthetic and visibly labeled.

## Authority and retries

Canonical records include explicit ownership, child scope where applicable, immutable content identifiers and version hashes, draft revisions, job generations, approval actors, source rights and ledger event keys. Worker effects recheck current state; durable queue delivery is not treated as exactly once. Wallet locks and unique event keys protect concurrent awards; reward reservations protect available points. Outbox events commit with the state they describe.

Workflow checkpoints are resumable orchestration state, not the authoritative source of approval or permissions. Coach workflows revalidate the live session, canonical source/version and exact publication grant. The live ordinary coach UI still uses deterministic selection and scoring; GraphRAG evidence is an authenticated API/developer integration rather than a fully connected child presentation. Local Neo4j was exercised; no live Pinecone/OpenAI service was configured or tested.

## Family boundary

Role-specific URLs retain an authorized selected child and map all tools into five parent destinations (Overview, Children, Family plan, Library, Settings) and five child destinations (Today, Coaches, Explore, My Space, My Goals). Read-only child preview uses parent data; opening a child space rotates privileges and returning requires parent credentials. Draft contents remain in memory; deliberate navigation prompts before abandoning unsaved work.

## Delivery boundaries

Local mode uses PostgreSQL on a private Unix socket, protected local storage and loopback HTTP. Later private hosting requires HTTPS and secure cookies, supervised services, private object storage, least-privilege database/storage credentials, and an exercised backup/deletion policy. See [status](status.md) for required remaining scope rather than treating architecture boxes as verification claims.
