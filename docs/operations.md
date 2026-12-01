> Current entry point: `./scripts/relay start`, `status`, and `stop` supervise the complete local installation. First-run parent setup is in the browser; existing users sign in. Hosted email, tenant roles and independent-family setup are documented in [family accounts](implementation/family-accounts-progress.md). Directly assigning another adult a password through the API has been retired; use invitations.

# Operations

## Runtime and first setup

Run from the repository root. Python is pinned to the 3.12 series; `uv.lock` and `package-lock.json` record the dependency resolutions. Node 22+ is required; this Mac's ignored `.tools/node/bin` contains the local toolchain. `uv sync --extra speech` installs the local speech dependencies but does not download a model.

Follow the root README to install dependencies, start the embedded development PostgreSQL, apply Alembic migrations, and bootstrap the first caregiver. `scripts.local_setup` uses a Unix socket on this Mac, creates `curious_relay_demo`, generates the application secret, and preserves existing configuration. This development database uses local trust authentication; protect the Mac user account and filesystem. It is not a remotely accessible production database recipe.

`uv run --env-file .env …` loads the environment without printing secrets or sourcing a database URL as shell code. `Settings` does not automatically read `.env`. Run `alembic upgrade head` before using new application code; the worker initializes its maintained Procrastinate schema separately. CLI bootstrap can seed the synthetic demonstration installation; browser account creation always uses an empty-family initializer. If sample seeding fails, the account may already exist: sign in or recover it, rather than trying to create another first caregiver.

## Processes and checks

| Process | Command | Responsibility |
| --- | --- | --- |
| API | `uv run --env-file .env uvicorn services.api.main:create_app --factory --host 127.0.0.1 --port 8000` | Authentication, authorization, canonical state, protected media |
| Worker | `uv run --env-file .env python -m services.worker.main` | Durable speech, catalog, and reminder tasks |
| Scheduler | `uv run --env-file .env python -m services.scheduler.main` | Outbox dispatch, recovery/reconciliation, reminders, retention cleanup |
| Web | `PATH="$PWD/.tools/node/bin:$PATH" npm run dev` | Next.js on port 3000; same-origin `/api` forwarding |

Use `--once` on the worker or scheduler to drain currently available work or perform one scheduler tick. These commands still perform real configured work; do not use them against a real household as fixture tests. The scheduler normally ticks every ten seconds. Stop processes with Ctrl-C; run `scripts.local_setup` again after a restart to bring back the existing local database.

`GET http://127.0.0.1:8000/health` reports API process health and demo/real mode; it is not a database, worker, model, or cloud readiness check. A job can remain queued when the worker or scheduler is stopped. Restart both and inspect the canonical job status. An opt-in actual process-loss check (`RELAY_RUN_LOCAL_SPEECH=1 uv run pytest tests/test_worker_restart.py -q`) killed an isolated real worker/inference process group, advanced test lease/heartbeat timestamps, and recovered with a restarted real worker. This is not a host-crash test.

The queue is not the completion authority: operation revisions, generations, session authorization, content versions, and tombstones are rechecked. Expired leases and false-success delivery are reconciled with bounded attempts; terminal failures remain failures. Do not “fix” a pending job by marking it successful in SQL.

## Configuration boundaries

| Setting | Meaning |
| --- | --- |
| `RELAY_DATABASE_URL` | PostgreSQL URL. Demo names contain `demo` or begin `relay_test_`; real names must not. |
| `RELAY_SECRET_KEY` | Private generated value of at least 32 characters. Never put it in frontend configuration. |
| `RELAY_DEMO` | Explicit demo mode, default true. |
| `RELAY_MEDIA_ROOT` | Private media directory; real mode refuses a path containing `demo`. |
| `RELAY_ALLOWED_ORIGIN` | Exact browser origin, local default `http://localhost:3000`. `RELAY_ALLOWED_ORIGINS` accepts a JSON list. |
| `RELAY_SECURE_COOKIES` | False only for loopback development; non-loopback access requires true and HTTPS origins. |
| `RELAY_TRANSCRIPTION_ENABLED` | Global local-speech switch; individual child `voice_enabled` permission is also required. |
| `RELAY_WHISPER_MODEL_PATH` | Explicit local model directory containing `model.bin`; no automatic inference-time download. |
| `RELAY_EXTERNAL_PROCESSING_ENABLED` | Must remain false. True is rejected in this release. |
| `RELAY_STORAGE_BACKEND` | `local` by default; `s3` requires `RELAY_S3_BUCKET`, with optional `RELAY_S3_ENDPOINT_URL`. |
| `API_INTERNAL_URL` | Server-side Next.js API destination; default `http://127.0.0.1:8000`. |
| `LANGSMITH_TRACING`, `LANGCHAIN_TRACING_V2` | Keep false; private content must not enter external traces. |

Create separate database, media, secrets, and environment files for real and demo use. A demo database's label is not a transformation that makes real child data synthetic. Do not place real journals or financial documents there. For a future real environment, use `RELAY_DEMO=false`, a separate database such as `curious_relay`, and a private media path without `demo`; do not change the flag on the existing demo database.

Private S3 storage uses the server's AWS credential chain, server-side AES256 encryption requests, and distinct `curious-relay/demo/` and `curious-relay/real/` prefixes. Configure a private bucket, least-privilege permissions, encrypted transport, and lifecycle/versioning policies appropriate to deletion requirements before enabling it. The adapter is wired into runtime storage, but real S3 compatibility, policy enforcement, and restore behavior have not been verified here. The original bootstrap demo media currently targets local storage; use the verified local demo path.

## Local speech

Run `uv run python -m scripts.install_speech_model` to explicitly download the pinned public model, then configure its path. This workspace's verification used `Systran/faster-whisper-base.en` at revision `3d3d5dee26484f91867d81cb899cfcf72b96be6c`, under `.local/models/faster-whisper-base.en`; model weights are ignored and are not part of a clone. Enable the global switch, restart API and worker, and deliberately enable voice on each selected synthetic profile. It is not enabled automatically by model installation.

The provider uses CPU inference and supports recorded batches, timestamped segments, and explicit errors. It does not offer realtime streaming or a correctness confidence score. MIME type, actual media container, decoded duration, size, and purpose are checked. Missing model/dependencies or unsupported inputs must leave typing available. See [the actual clean-speech report](verification/local-speech.json) and [the synthetic noise/pace report](verification/speech-variations.json). These are not child-speech or physical iPad validation.

## Local password recovery

Recovery requires trusted shell access to the application environment and its database. There is no public password-reset endpoint or shared recovery password.

1. Stop all API instances and avoid concurrent administration. This prevents an already authenticated in-flight login from issuing a new session after revocation. Stop other application processes for a predictable maintenance window.
2. Select the intended demo or real environment file; never use a test fixture's credentials for a household.
3. Run `uv run --env-file .env python -m curious_relay.cli recover-caregiver`.
4. Enter the caregiver email and a new password twice at the hidden prompts. A terminal that cannot hide input is refused; passwords are not accepted in command arguments.
5. Restart the services and sign in with the new password. Existing browser sessions must sign in again.

Recovery uses FastAPI Users' maintained password manager. The password change, deletion of every token for that caregiver—including child-mode sessions—and removal of that account's login throttle commit atomically. Other caregivers' sessions and global IP throttles are preserved. A shared IP throttle may still require its ordinary lockout interval. Recovery does not reactivate a disabled caregiver or change permissions. Database errors are reported without printing configuration or credentials. PostgreSQL tests cover rollback after the manager's internal commit and all-session revocation.

## Backup and restore runbook

There is **no automatic backup service or configured backup retention schedule** in this repository. Before real use, the operator must set an encrypted backup destination, access policy, expiry schedule, and deletion procedure, and verify a restore. Export JSON is a user-data export, not a complete backup: it omits credentials, queue state, and media bytes.

For a coherent local backup, stop API, worker, and scheduler so database and media cannot change between copies. Keep PostgreSQL running for `pg_dump`. Use a PostgreSQL client matching the server's major version. The embedded development installation exposes its bundled tools at `embedded_postgres.postgres_server.POSTGRES_BIN_PATH`; do not copy a running PostgreSQL data directory as a backup.

The following local-development example writes a database dump and retained-media copy under an ignored private directory. It does not encrypt them: put the destination on an encrypted volume or encrypt the completed archive before moving it off-device. It reads credentials from the selected environment and passes them through subprocess environment variables, not command arguments.

```sh
uv run --env-file .env python - <<'PY'
import os, shutil, subprocess
from datetime import datetime, timezone
from pathlib import Path
from embedded_postgres.postgres_server import POSTGRES_BIN_PATH
from sqlalchemy.engine import make_url
from curious_relay.config import Settings
from curious_relay.models.application import Media
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

settings = Settings()
if settings.storage_backend != 'local':
    raise SystemExit('Use the configured object-store backup procedure for S3.')
url = make_url(settings.database_url)
target = Path('.local/backups') / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
target.mkdir(parents=True, mode=0o700)
env = dict(os.environ, PGDATABASE=url.database or '', PGUSER=url.username or '',
           PGPASSWORD=url.password or '', PGHOST=url.query.get('host', url.host or ''),
           PGPORT=str(url.query.get('port') or url.port or 5432))
subprocess.run([str(POSTGRES_BIN_PATH / 'pg_dump'), '--format=custom', '--no-owner',
                '--file', str(target / 'database.dump')], env=env, check=True)
(target / 'media').mkdir(mode=0o700)
engine = create_engine(settings.database_url, hide_parameters=True)
with Session(engine) as db:
    keys = list(db.scalars(select(Media.key).where(Media.purpose != 'diary', Media.deleted_at.is_(None))))
for key in keys:
    shutil.copy2(settings.media_root / key, target / 'media' / key)
engine.dispose()
(target / 'database.dump').chmod(0o600)
print('Local backup completed; verify and encrypt it before transfer.')
PY
```

The example excludes raw diary audio from the media backup. Database snapshots still contain saved journal text and any in-flight draft/recognition text; protect and expire those backups accordingly.

Record the application commit, migration revision, database major version, storage mode, model provenance, and date alongside the encrypted backup. Store the runtime secrets separately in an appropriate secret manager. Do not include browser traces or model caches merely because they live under `.local`.

Restore into an **empty, isolated target**, never over the running household: create a fresh PostgreSQL database and media root, configure a separate environment file, then use `pg_restore --no-owner --no-acl --exit-on-error --dbname=<target-database> <dump>` with connection credentials in protected environment/service configuration. Restore matching media bytes to that environment's media root. Keep public catalog processing and tracing disabled. Apply migrations with the matching code, then verify health, sign-in, child isolation, journal/media access, balances, and queue reconciliation. Remove restored access tokens before allowing browser access, or recover each caregiver while APIs are stopped. Do not resume old sessions copied from the backup. Retire the isolated restore only after checking the data and recording the result.

Restoring an older backup can resurrect previously deleted data. Preserve deletion records outside the backup, reapply deletions before access, and expire the backup under the operator's retention policy. Object storage with versioning requires deletion of retained versions according to that policy; deleting the current key alone is insufficient. A synthetic PostgreSQL pg_dump/pg_restore rehearsal was executed against a separate disposable target, including post-restore token revocation and confirmation that the source remained accessible (`tests/test_backup.py`). This does not verify encrypted off-device backup, production media restoration, S3 version recovery or a configured expiry schedule.

## Catalog retrieval and evaluation

Live public-catalog integration is separately gated by `RELAY_CATALOG_EXTERNAL_ENABLED`, `RELAY_NEO4J_URI`, `RELAY_NEO4J_USER`, `RELAY_NEO4J_PASSWORD`, `RELAY_NEO4J_DATABASE`, `RELAY_PINECONE_API_KEY`, `RELAY_PINECONE_HOST`, and `RELAY_OPENAI_API_KEY`. Embeddings use `RELAY_EMBEDDING_MODEL` and `RELAY_EMBEDDING_DIMENSIONS`; generation requires an explicit `RELAY_GENERATION_MODEL`. Provider keys are server-only. The non-prefixed names in third-party service examples are not substitutes for these application settings.

Even when configured, indexing requires exact-version approval and a separate authorized shared-public-catalog grant. Child records, journals, responses, private household uploads, and financial data are blocked by purpose and scope. Never enable catalog processing as a workaround for private speech processing. Missing live configuration returns unavailable; only an explicit demo request from a demo principal selects the fixture path. See [evaluation](evaluation.md) and [Neo4j setup](../infra/neo4j/README.md). No paid/live provider calls were needed for the checked-in fixture results.

## Containers and later hosting

The backend and frontend Dockerfiles are unbuilt deployment recipes; Docker is unavailable in this development session. `infra/compose.yaml` describes optional PostgreSQL and Neo4j services, not a full production deployment. No hosting, TLS, database migration, or cloud storage rollout has been executed.

For an eventual container build, use repository-root context: `docker build -f services/api/Dockerfile -t curious-relay-api .` and `docker build -f apps/web/Dockerfile --build-arg API_INTERNAL_URL=http://api:8000 -t curious-relay-web .`. Next.js rewrites are generated at build time, so set the API destination during that build. The backend image also runs worker and scheduler via their Python modules. Supply secrets only at runtime, mount private writable media and read-only model storage, run migrations as an explicit administrative step, and run all three backend processes against the same PostgreSQL database and storage. The image has no caregiver account or model weights.

Before exposing a host, verify HTTPS, exact origins, secure cookies, reverse-proxy behavior, least-privilege database/storage identities, private object access, backup recovery, process supervision, and independent scheduler operation. Test actual iPad Safari permission prompts, interruptions, speaker output, supported recording formats, and privacy cleanup. Browser emulation is not evidence for these device behaviors.
