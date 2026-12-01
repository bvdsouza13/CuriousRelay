# Build progress — 29 November 2026

The owner selected a new synthetic installation on this Mac, later hosting, local speech first, and no
external child-data processing. The supplied source attachment and any prior family installation remain
unchanged. Nothing was published or pushed to GitHub.

| Phase | Delivered |
|---|---|
| 1 — Foundation | Next.js/FastAPI/PostgreSQL, maintained account/session machinery, child privilege drop, permissions, private storage, durable PostgreSQL queue, scheduler and migrations |
| 2 — Priority speech/transcripts | Real local recorded speech, revisioned review-before-save diary workflow, authorized caption/media import, exact transcript review and synchronized playback |
| 3 — Independent coaches | Constraint-checked soccer, confirmed participation, reading packs/filters/assistance, explicit finish/pause/resume/abandon, caregiver defaults/goals, transparent suggestions and additive corrections |
| 4 — Graph/workflows/evaluation | Immutable content studio, source/transcript ingestion, Neo4j/Pinecone/provider adapters, scoped source evidence, provenance, durable AI operations/quotas, embedding migrations and separate developer evaluation controls |
| 5 — Family modules | Routines/reminders, goals/shared rewards/wishlists, photos/practice media, communication tools, profile personalization, reviewed supporting content and exact financial planning |
| 6 — Lifecycle/handoff | Scoped erasure/export, retry reporting, request/provider write fencing, local database/media restoration, cross-session integrity checks and expanded tests/runbooks |

The final verification record is in [verification](verification.md). The
[delivery status](status.md) lists operational/device/human-review gates separately from implementation.
New workflow guides: [family workflows](family-workflows.md) and
[lifecycle and restore](lifecycle-and-restore.md).

Independent review prompted regression fixes for publication races, removed learner facts, late derived
writes, transcript associations, invalid question packs, quota bypasses, related attachment cleanup,
limited-caregiver wishlist access and stale requests crossing session changes. Those checks supplement
existing permissions, consent, disabled-module, retention, CSV/financial concurrency and worker recovery tests.

Implementation followed the owner's request to finish the planned phases without repeated approval gates.
Paid/live cloud calls, public deployment and future real-data migration remain separate owner actions.
Synthetic test credentials are isolated; the owner's first account uses the hidden-prompt bootstrap command.
