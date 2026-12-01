# Privacy and data boundaries

Curious Relay keeps household state in its configured PostgreSQL database and private media store. The local development setup uses an isolated synthetic database and local files. It is not a declaration of regulatory compliance or a guarantee about a future hosting operator. Real use needs an operator-chosen retention, backup, access, and incident-response policy.

## Identity and visibility

Caregivers sign in with passwords handled by FastAPI Users and server-stored session tokens. Browser cookies are HTTP-only; CSRF and exact-origin checks protect state changes. Entering child mode revokes/replaces the caregiver session with a child-scoped session. Returning to caregiver controls requires caregiver credentials. A profile selector does not carry caregiver authority.

Every child record is scoped to its household and child. Sibling journals, raw financial records, caregiver controls, private answer keys, evaluation diagnostics, and internal retrieval paths are not child-facing data. Caregiver permissions are separate; protected changes require recent authentication. The default session lifetime is 12 hours, with 30-minute caregiver and two-hour child idle expiry. Operators may configure those intervals. Local administrator recovery revokes all sessions belonging to the recovered caregiver.

The journal explains which caregivers can read saved entries. It is a private household journal, not a promise of secrecy from authorized caregivers. Drafts and recognition previews remain distinct from saved entries. Typing, recording, skipping a prompt, and saving are separate actions; recognition does not auto-save an entry or earn points for emotional content. Supportive phrasing does not diagnose a child or infer a mental-health condition.

## Voice, local processing, and external services

Voice is optional. Both the deployment's local-speech setting and the individual child's caregiver-enabled voice preference must permit it. The browser records only after an explicit action. The local worker processes bounded recorded batches; the child reviews and edits the result before including it in a saved entry. Cancellation, draft edits, consent revocation, deleted media, and stale session/revision state prevent an old recognition job from being applied.

`RELAY_EXTERNAL_PROCESSING_ENABLED=true` is rejected. There is no enabled cloud route for child audio, journal text, reading responses, private memories, or financial documents. Installing a model or configuring provider credentials does not create consent or override the purpose checks. Local speech and public-catalog integration have separate switches.

Optional live catalog integration can send only explicitly approved shared public educational content through its scoped provider path. Canonical PostgreSQL identity, version, approval, and publication-grant checks run before processing and again before results are served. Neo4j and Pinecone are derived stores, not sources of authorization. Provider keys are never browser variables. Tracing is disabled in the setup environment; do not enable external traces carrying household data.

Loading an approved YouTube lesson is an explicit browser action and connects to YouTube. Transcript-only use remains possible when playback is unavailable. External links and media providers can observe ordinary connection metadata under their own policies; local processing does not mean an optional external player is offline.

## Stored information and retention

| Information | Current behavior |
| --- | --- |
| Saved journals and drafts | Stored in PostgreSQL until explicit deletion/discard workflows; no automatic journal-age expiry. |
| Diary recordings | Expire after 24 hours. Save/discard/cancel workflows request cleanup earlier; scheduler retries cleanup. |
| Recognition job results | Invalidated when source media expires or is deleted; obsolete/canceled generations cannot apply. |
| Lesson media and approved transcripts | Retained until their explicit removal/retirement workflow; rights and display/processing permissions are separate. |
| Orphan local objects | Scheduler removes valid UUID-named, unreferenced objects older than a 24-hour grace period; it does not follow symlinks. |
| Coach workflow checkpoints | Identifier/status state in a separate PostgreSQL schema; seven-day expiry for coach threads. |
| Publication workflow checkpoints | Thirty-day fallback expiry; scheduler deletes expired thread state. |
| Chosen memories | Explicit caregiver-entered interests, preferences, goals, or facts, with provenance and correction history; deletable. |
| Financial records/imports | Private caregiver records; children receive only deliberately approved summaries. No bank login or transfer execution. |
| Backups | No automatic backup service or retention schedule is implemented. The operator must supply and enforce both. |

Expiry marks data inaccessible and queues/retries removal; deletion from storage requires a running scheduler and a working storage backend. A stopped scheduler can delay physical cleanup. Private files use opaque keys and protected API delivery. S3 object version retention and backups can preserve earlier copies; their expiry is an operator responsibility. The application does not provide end-to-end encryption against a database or host administrator.

No journal-to-profile extraction is implemented. Chosen memory records are deliberately entered through the dedicated caregiver controls; corrections retain provenance until deletion. Journals, recognition text, financial imports, and reading answers are not catalog retrieval memory or vector-index input.

## Export, deletion, and support

Authorized household export returns canonical JSON records and requires the appropriate export, journal, and finance permissions. Media bytes require separate authorized downloads. It is sensitive data and should be encrypted before sharing. Journal deletion clears the linked draft, cancels jobs, clears recognition results, and requests source-media cleanup. Memory deletion clears its stored values/history. Content retirement prevents stale derived indexes from making the version visible again.

Deleting live data does not erase an already retained backup. Operators must document backup expiry and reapply deletion requests after restoring an older backup. The current build does not claim a universal one-click household/account erasure workflow; do not substitute raw database deletion without a reviewed dependency and media-cleanup procedure.

Keep credentials, database URLs, raw media, user prompts, financial values, and authorization headers out of logs and bug reports. Browser test traces are retained on failure under ignored `.local` paths and can contain synthetic credentials; never distribute traces from real households. Report issues with a synthetic reproduction and a status/error category. See [operations](operations.md) for recovery and backup instructions.
