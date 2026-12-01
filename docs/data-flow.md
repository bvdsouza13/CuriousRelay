# Data flow

How information moves through Curious Relay, generated 1 December 2026 from the current code and the [privacy](privacy.md), [catalog and retrieval](catalog-retrieval-operations.md) and [Phase 1–2 data](implementation/phase-1-2-data-and-workflows.md) documents. Component boxes are explained in [architecture](architecture.md). Rendered images are in [`docs/diagrams/`](diagrams/).

The rule behind every diagram: **PostgreSQL is the only authority.** Queues, checkpoints, graph and vector stores hold references or projections that are always rechecked against canonical rows before anything is shown or applied.

## 1. Where each kind of data may go

```mermaid
flowchart LR
  subgraph Instructional["Reviewed instructional content"]
    I1["Passages · strategies"]
    I2["Drills · visuals · video metadata"]
    I3["Authorized lesson transcripts"]
    I4["Questions<br/>keys · rubrics · hints server-only"]
  end

  IXL["IXL<br/>external link"]
  YT["YouTube embed<br/>video ID, deliberate tap"]
  Pine[("Pinecone<br/>nonpersonal instructional text")]
  Neo[("Neo4j<br/>version / skill / source relationships")]

  I1 -.->|reviewed URL| IXL
  I2 -.->|approved video| YT
  I1 -->|exact-version grant| Pine
  I3 -->|grant, certain cues only| Pine
  I1 -->|exact-version grant| Neo
  I2 -->|exact-version grant| Neo
  I4 -->|structural IDs only| Neo

  subgraph PrivateZone["Never indexed, never sent to a cloud service"]
    Private["<b>Private household data</b><br/>journals · drafts · highlights<br/>diary recordings · photos · practice uploads<br/>reading answers · scores<br/>wishes · rewards · wallet ledger<br/>money records · imports<br/>social sessions · relationship cards<br/>chosen memories"]
    Whisper["Local Whisper subprocess"]
    Private -->|diary audio, local only| Whisper
    Whisper -->|preview for child review| Private
  end

  classDef ext stroke-dasharray: 5 4
  classDef priv fill:#fdf0ec,stroke:#a4553c
  class Neo,Pine,YT,IXL ext
  class Private priv
```

| Data | Canonical store | Vector | Graph | Leaves the installation? |
|---|---|---|---|---|
| Identity, routines, preferences, rewards | PostgreSQL | No | No | No |
| Journals, answers, wishes, stories, relationship cards | PostgreSQL, household + child scope | No | No | No |
| Diary audio, photos, practice video | Private media (local / S3), hash in PostgreSQL | No | No | No (S3 is operator-controlled private storage) |
| Passages, drills, strategy text | Versioned PostgreSQL | Optional, exact grant | Optional relationships | Only to configured index, only if granted |
| Answer keys, rubrics, unrevealed hints | PostgreSQL, server-only fields | Never | Never | No |
| YouTube videos | Provider ID + reviewed metadata | Only an authorized transcript | Optional references | Browser loads the player on a deliberate tap |
| IXL practice | URL + grade/skill tags | No | Optional link | Browser navigation only |

## 2. A request, end to end

Every state change follows the same path. The outbox row commits in the same transaction as the change it describes, so async work cannot run for a change that rolled back.

```mermaid
sequenceDiagram
  autonumber
  actor U as Parent or child
  participant W as Next.js (browser + /api rewrite)
  participant A as FastAPI
  participant DB as PostgreSQL
  participant S as Scheduler
  participant Q as Procrastinate queue
  participant K as Worker

  U->>W: Tap "Save" / "Apply"
  W->>A: POST /api/... (HTTP-only session cookie, x-csrftoken, exact Origin)
  A->>DB: Load session → caregiver or child principal
  A->>DB: set_config('relay.household_id') — RLS scope
  A->>A: Check role, module, recent-auth, revision / payload hash
  A->>DB: BEGIN · canonical write + audit + outbox event · COMMIT
  A-->>W: 200 with new revision
  W-->>U: Updated view
  S->>DB: Tick (10 s) · claim outbox rows
  S->>Q: Enqueue opaque operation ID
  Q->>K: Deliver (at least once)
  K->>DB: Recheck session, revision, consent, grant, tombstones
  alt still valid
    K->>DB: Apply effect with generation token
  else stale or revoked
    K->>DB: Mark obsolete — no effect
  end
```

## 3. Content: from source to a child's screen

```mermaid
flowchart TB
  subgraph In["Ways content enters"]
    M[Starter manifests<br/>85 pending-review resources]
    PA[Parent authoring<br/>Catalog studio · video URL]
    IM[Source import<br/>Markdown / text / PDF / JSON]
    CAP[Authorized captions<br/>SRT / VTT / text]
  end

  IM -->|source_import job, bounded local extraction| Draft
  M --> Preview
  PA --> Draft
  CAP --> Draft

  Draft[Draft version<br/>immutable payload + SHA-256 hash] --> Review{{Parent reviews the exact hash<br/>publication LangGraph interrupt}}
  Review -->|approve| Pub[Published version<br/>previous version retired]
  Review -->|reject| Rej[Rejected — stays private]

  Preview[Child-specific starter preview<br/>per-resource acknowledgement] -->|apply: household lock,<br/>preview hash, request receipt| Pub

  Pub --> Child[Child session<br/>keys, rubrics, hints stripped]
  Pub --> Today[Today: next eligible activity]
  Pub -.->|exact processing grant<br/>+ nonpersonal confirmation| Index[Neo4j / Pinecone projection<br/>read-back receipt]
  Index -.->|candidate IDs| Recheck[Canonical recheck<br/>version · grant · scope]
  Recheck -.-> Evidence[Cited coach evidence]
  Pub -->|retire / withdraw / erase| Cleanup[Durable removal fan-out<br/>verify graph + vector absence]

  classDef ext stroke-dasharray: 5 4
  class Index,Recheck,Evidence ext
```

Exact-version approval means a changed payload produces a new hash that needs its own review. A child session pins the version it started with; ordinary supersession keeps it readable, withdrawal does not.

## 4. LangGraph daily plan (parent-reviewed)

The same shape drives the social-story draft workflow; only the bounded tool set and the `persist` step differ.

```mermaid
sequenceDiagram
  autonumber
  actor P as Parent
  participant UI as Family plan → Caregiver workflows
  participant API as api_experience_workflows
  participant G as LangGraph StateGraph
  participant CP as Checkpoint schema
  participant DB as Canonical PostgreSQL
  actor C as Child

  P->>UI: "What should it help with?" → Prepare for review
  UI->>API: POST start (kind = daily_plan, child)
  API->>DB: Scoped workflow record (private goal text)
  API->>G: invoke(thread = workflow_id)
  G->>DB: authorize — live session + child permission
  G->>DB: collect_bounded_tools — approved, eligible routines / passages / drills
  G->>G: compose_proposal — deterministic order (or evaluated GGUF picks a supplied ref)
  G->>DB: validate_preview — fingerprint and lock exact sources
  G->>CP: parent_review → interrupt(preview_hash)
  API-->>UI: Awaiting review
  Note over UI,CP: Reload-safe: checkpoint holds only IDs, hashes, status
  P->>UI: Save plan for Today
  UI->>API: POST decision = apply, preview_hash
  API->>G: Command(resume)
  G->>DB: re-authorize + re-validate sources unchanged
  G->>DB: persist — child plan for household-local date
  API-->>UI: Applied
  C->>DB: Today reads plan, shows only still-eligible items
```

A failed apply stays rejectable, repeated decisions are idempotent, and the scheduler purges checkpoint state after 24 hours. Erasing a source removes dependent workflow data.

## 5. Private journal and optional local speech

```mermaid
flowchart LR
  Start[Child opens My Space → journal] --> D[Draft created<br/>revision 1]
  D -->|type| E[Edit draft<br/>revision n+1]
  D -->|record, if global switch<br/>+ parent voice permission| R[Recording in private media<br/>24 h expiry]
  R -->|outbox → speech queue| T[Local Whisper subprocess]
  T -->|worker rechecks draft revision,<br/>consent, session| PV[Recognition preview]
  PV -->|child edits and deliberately includes| E
  E -->|Save entry| S[(Saved journal entry)]
  S --> W[My Week: distinct days<br/>in household timezone]
  S -->|child chooses| H[Weekly highlight reference]
  S --> CG[Authorized caregivers may read<br/>siblings never]
  R -->|save, discard, cancel or expiry| X[Raw media deleted<br/>scheduler retries]
```

Recognition never auto-saves and never earns points. Journal text, recognition results and photos have no route to retrieval indexes or external services.

## 6. Points, wishes and rewards

```mermaid
flowchart LR
  Done[Routine / practice confirmed] -->|unique event key| L[(Append-only ledger)]
  L --> Wal[Wallet<br/>balance · reserved · available]
  Wish[Child adds a wish] --> Link{{Parent links an approved reward}}
  Link --> Req[Child requests reward<br/>request key]
  Req -->|wallet lock, reserve points once| Wal
  Req --> Dec{{Parent decision}}
  Dec -->|fulfilled| L
  Dec -->|rejected / canceled| Rel[Release reservation]
  Rel --> Wal
  WishEdit[Child edits wish] -->|clears link for fresh review,<br/>keeps existing reservation| Link
```

Opening an activity, viewing IXL, playing a video or choosing a social-story response never creates points.

## 7. Export and erasure

```mermaid
flowchart LR
  Ask[Parent requests export or erasure<br/>recent auth + permission] --> Hash[Confirm scope hash]
  Hash --> Barrier[Request barrier<br/>blocks concurrent writes]
  Barrier -->|export| Zip[ZIP: canonical JSON + original media<br/>integrity manifest, expiry]
  Barrier -->|erasure| Tomb[Canonical tombstones]
  Tomb --> Fan[Durable cleanup jobs]
  Fan --> MediaDel[Private media objects]
  Fan --> DerivedDel[Graph / vector projections<br/>verified absent]
  Fan --> CkptDel[Workflow checkpoints<br/>dependent stories and plans]
```

A store that cannot be verified keeps the deletion pending. Deleting live data does not erase an operator's existing backups; see [lifecycle and restore](lifecycle-and-restore.md).
