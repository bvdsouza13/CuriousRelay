# Architecture

```mermaid
flowchart LR
  Browser[Next.js tablet interface] -->|same-origin cookie + CSRF| API[FastAPI permissions and rules]
  API --> PG[(PostgreSQL canonical records)]
  API --> Media[Protected local media / S3 adapter]
  Scheduler[Separate scheduler] -->|atomic outbox dispatch| Queue[(Procrastinate in PostgreSQL)]
  Queue --> Worker[Separate worker]
  Worker -->|recheck session, revision, consent| PG
  Worker --> Speech[Bounded local Whisper subprocess]
  Worker --> Media
  API --> Workflow[Bounded LangGraph workflow]
  Workflow --> Checkpoints[(Separate checkpoint schema)]
  Workflow --> Graph[Neo4j candidate paths]
  Workflow --> Vector[Pinecone eligible evidence]
  Graph --> Canonical[Current PostgreSQL version and grant checks]
  Vector --> Canonical
  Canonical --> Generation[Optional bounded generation]
```

Python owns canonical writes, permissions, exact monetary arithmetic and awards. Next.js owns presentation and a thin same-origin proxy. Generated OpenAPI route/input types check the client boundary; the frontend does not duplicate access or financial rules. The [family redesign](superpowers/specs/2026-11-30-streamlined-family-experience-design.md) adds browser first-run and hosted independent-family flows. Hosted registration requires configured HTTPS, private storage, mail and three tenant-safe database roles. It remains closed on the local demonstration installation after the first account is created.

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

Workflow checkpoints are resumable orchestration state, not the authoritative source of approval or permissions. Coach workflows revalidate the live session, canonical source/version and exact publication grant. The live ordinary coach UI still uses deterministic selection and scoring; GraphRAG evidence is currently an authenticated API/developer integration rather than a fully connected child presentation. No live graph/vector service was configured or tested.

## Delivery boundaries

Local mode uses PostgreSQL on a private Unix socket, protected local storage and loopback HTTP. The running frontend/API, worker and scheduler are separate processes. Later private hosting requires HTTPS and secure cookies, supervised services, private object storage, least-privilege database/storage credentials, and an exercised backup/deletion policy. Dockerfiles and CI definitions are supplied but have not run in their hosted environments. See [status](status.md) for required remaining scope rather than treating architecture boxes as verification claims.


## Redesigned family boundary

Role-specific URLs retain an authorized selected child and map all existing tools into five parent destinations. Read-only child preview uses parent data; opening Child space rotates privileges and returning requires credentials. Draft contents remain in memory; deliberate navigation prompts before abandoning unsaved work.

Bounded LangGraph specialists prepare scoped, expiring proposals. A local evaluated GGUF adapter runs in the durable worker under a deadline; absent that adapter the interface identifies deterministic selection. Explicit parent actions apply through canonical services. Auth, scores, reward settlement, private diary saves, deletion and scheduling remain deterministic services. [Implementation notes](implementation/agents-inbox-progress.md) state provider limits and actual evaluation evidence.
