# Private data lifecycle and restore procedure

The Data controls caregiver tab supports one profile, one content resource and its
versions, financial records, or the entire household. These controls operate on the
current installation only. Tests use disposable synthetic PostgreSQL databases and
private temporary directories; they never erase an existing family installation.

## Exact erasure and recovery

1. A recent caregiver sign-in and `data:delete` permission are required. Content
   deletion also requires content approval permission; finance requires finance
   permission. Profile/household deletion includes journals and financial data and
   therefore requires those permissions plus profile management. Household deletion
   also requires caregiver management.
   Financial erasure permanently closes this installation's financial scope: reads,
   new accounts and legacy imports return HTTP 410. Reopening it is not an implemented
   operation. Profile erasure includes accounts explicitly shared with that child,
   their financial goals and related allocations; the concrete preview includes them.
2. The server saves a concrete record selection, counts and SHA-256 digest. A preview
   expires after 15 minutes. Confirmation requires the exact digest and the displayed
   `ERASE <operation ID>` text. A record change invalidates that preview. A repeated
   request key identifies the same intent; changing its scope is rejected.
3. Confirmation creates permanent household/profile/content/financial tombstones,
   revokes affected child sessions, invalidates job generations and previous household
   archives, and scrubs or removes canonical private records in a single transaction.
   Existing point/practice/history snapshots in that scope are erased as well. Module
   deactivation remains a separate reversible operation.
4. The background reconciler independently removes original and derivative media,
   private archive objects, captured graph/vector projections and workflow checkpoints.
   Every cleanup category records completion or failure. Provider exceptions are
   replaced with a neutral message, since they may contain private URLs or payloads.
   Three automatic attempts are followed by explicit retry from Data controls. A
   failed destination never changes a deletion report to complete.
5. Household/profile ID shells, tombstones and operation receipts remain. They contain
   the minimum IDs, digests and storage/derived cleanup references needed to prevent
   late workers restoring data and to finish cleanup. Household caregiver membership
   and account identity remain so authorized caregivers can read/retry the report;
   caregiver accounts may also belong to other households. Other application routes
   stop serving an erased household. These controls do not claim global account erasure.

The worker scheduler calls `reconcile_lifecycle(settings)`. Recovery of an expired
worker lease rotates its generation before rescheduling. A late export or speech
result must still match the current generation and current permission. Successful
cleanup steps are not repeated during retry, while underlying deletes are idempotent.
The media adapter's current-object deletion does **not** mean remote object versions,
provider logs, caches outside the application, retained backups, or files a person
already downloaded were deleted. Previously used unavailable external destinations
keep cleanup pending. Live Neo4j/Pinecone/S3 deletion must be verified separately with
an explicitly authorized configured deployment.

Authenticated requests take a shared PostgreSQL household advisory barrier, while
confirmed erasure takes the exclusive barrier before authentication and mutation.
An already authorized write finishes first, causing its older deletion preview to
be rejected as stale. Requests entering after erasure recheck tombstones before their
handlers run. The request barrier uses an autocommit dedicated connection and
session-level locks, so it does not hold an old database snapshot across workflow
schema setup. External worker publication uses the same household barrier and still
rechecks its generation. This is tested with actual concurrent PostgreSQL lock waiting.

## Private archive packaging

`POST /api/lifecycle/exports` creates a durable job using an idempotency request key.
The worker writes `records.json`, approved-scope original media bytes under fixed
`media/<UUID>.bin` paths, and `manifest.json` into a private ZIP. The manifest records
SHA-256 and byte size for every JSON/media member and links bytes to canonical media
IDs and MIME types. Original filenames and opaque object-store keys are not ZIP paths.
Stored media bytes must match their canonical hashes before publication. Packages are
limited to 512 MiB of media; larger households should export profiles separately.

`data:export` alone does not grant journal or financial access. Journal text, photos
and recordings require explicit inclusion and journal reading permission. Finance
requires its own explicit inclusion and permission. Profile exports exclude sibling
records. Credential hashes, sessions, storage keys, internal requests, checkpoint
state, traces and provider prompts are excluded. The compatibility record-only export
uses the same filtering; use the new workflow to receive actual media bytes.

The authenticated download rechecks current membership, granular permissions, source
record state and archive integrity. Source changes or ordinary journal deletion make
an old package unavailable for a new download. No presigned URL is issued. Responses
use `no-store`. Exports expire after 24 hours and storage failures during expiry or
superseded-worker cleanup remain retryable. Already downloaded files cannot be recalled.

## Backup retention policy to configure before deployment

There is no configured production backup provider, encryption key, retention schedule
or proof of remote-version deletion in this repository. A deployment operator must
select and verify these before processing real household data:

- Encrypt backups using the installation's established backup system or an OS-encrypted
  volume; keep its recovery key separate and access controlled. Do not store recovery
  keys, production credentials or actual exports in Git. The local synthetic test
  archive is intentionally temporary and is **not** evidence of encrypted backup operation.
- Record a finite retention period and actual expiry jobs for database snapshots,
  original/derived media, versioned objects and external-store/provider backups. Record
  the successful expiry evidence, including failures and retry ownership.
- Preserve the current erasure journal/tombstones in an independently retained recovery
  ledger. Restoring an earlier backup must not resurrect data erased since that backup.
- Keep optional derived stores out of the authoritative restore path; rebuild only from
  current approved, permitted canonical data after erasure reconciliation.

## Isolated restore runbook

1. Stop writers and workers for the backup snapshot window. Take a PostgreSQL custom
   dump and copy the referenced original/derivative private media. Record ID/key, MIME
   type, byte size and SHA-256 in a private manifest. Verify each copied object against
   `media.sha256` and `media.size`. Include tombstones and incomplete cleanup receipts.
2. Restore into a **new**, isolated database and media root with no public ingress,
   no provider credentials and no worker scheduling. Never point a rehearsal at the
   source database or its media directory. Validate every relative opaque object key;
   reject paths outside the destination root and symlinks.
3. Delete all restored `access_tokens`; rotate deployment credentials/secrets through
   the actual secret manager. Cancel restored in-flight operations, rotate generation
   IDs and clear leases. Do not replay external tasks merely because they were queued
   in an old backup.
4. Compare backup age with the current independently retained erasure ledger. Import
   newer tombstones/cleanup receipts and reapply their erasures while still isolated.
   Stop if that ledger is missing or ambiguous. Restore packages and historical media
   are not permitted to become accessible merely because they existed in the backup.
5. Verify database ownership counts, original/derivative media existence and every hash.
   Confirm erased IDs cannot be read, child sessions are revoked, financial/journal
   permissions work and the original installation remains unchanged. Reconcile retained
   export packages and expired audio. Record the evidence and any remaining gaps.
6. Only after a reviewed restore passes, select the restored installation for service,
   issue fresh sessions and enable approved jobs/integrations. Keep the former recovery
   point according to the documented retention policy, then verify its expiry.

Executed local regression command:

```sh
uv run pytest tests/test_lifecycle.py tests/test_lifecycle_backup.py tests/test_backup.py -q
```

`test_lifecycle_backup.py` actually dumps synthetic PostgreSQL, copies original and
simulated derivative media with a manifest, restores to a distinct disposable database
and media root, verifies every stored hash, revokes restored sessions and confirms the
source login still works. It establishes that local harness only. Production restoration,
remote backup encryption/retention and post-backup erasure-ledger replay remain operational
acceptance checks until executed against the selected deployment.
