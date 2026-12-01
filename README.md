# Curious Relay

Curious Relay is a private family application for reading, soccer practice, routines, reflection and parent planning. Parent view has **Overview, Children, Family plan, Library and Settings**. Child view has **Today, Coaches, Explore, My Space and My Goals**. Family branding, Vivid/Quiet presentation and text size are customizable. PostgreSQL owns permissions, reviewed content, activity and balances.

This local build includes browser setup, independent family registration, verification/recovery, invitations, a scoped review inbox and four bounded specialist workflows. Phase 1–2 adds reviewed starter content across Pre-K–12, parent-managed soccer videos, guided journaling, social practice, building wishes, and two persisted LangGraph workflows for daily plans and private story drafts. Hosted signup remains closed until its database roles, HTTPS, mail and private storage pass configuration checks. Local speech stays local; external processing of child data remains disabled. The reasoning helpers use deterministic local rules until an evaluated local GGUF provider is configured. See [current delivery status](docs/status.md), [Phase 1–2 verification](docs/verification/phase-1-2-2026-12-01.md) and [data and workflow design](docs/implementation/phase-1-2-data-and-workflows.md).

## Start on a Mac

Use Python 3.12 with `uv`, and Node 22 or later. This workspace has an ignored Node toolchain under `.tools/node/bin`. From the repository root:

```sh
export PATH="$PWD/.tools/node/bin:$PATH"
uv sync --extra speech
npm ci
./scripts/relay start
```

Open **http://localhost:3000**. The launcher starts the local PostgreSQL installation, applies migrations, and supervises API, web, worker and scheduler. An empty local installation offers **Create parent account**. Setup creates an empty family, without importing demonstration records. Existing installations show Sign in. There are no default passwords. The existing account is preserved through upgrades.

To create additional independent families during local development, set `RELAY_REGISTRATION_MODE=local_signup` in `.env`, then run `./scripts/relay stop` and `./scripts/relay start`. The sign-in screen offers **Create parent account** even when other accounts exist. This explicit mode requires a synthetic/demo database and loopback access. It signs the new parent in immediately without sending or verifying email. Each account starts with its own empty family; existing accounts and passwords are preserved. Hosted registration still uses `hosted` mode and verified email.

```sh
./scripts/relay status
./scripts/relay stop
```

Stop preserves saved data and the database. The launcher only stops processes it owns. Private logs are under `.local/dev-runtime/`. It refuses to replace another development session occupying its ports. New local setup uses synthetic/demo mode by default; real families need a separate real database and private media directory. See [family account deployment configuration](docs/implementation/family-accounts-progress.md).

Optional operator CLI bootstrap/recovery remains available; family users do not need Terminal commands. Local speech needs an installed model and explicit parent permission per child; typing remains available. The original demonstration content requires human educational review before real use. Physical iPad, actual hosted services and live GGUF reasoning remain separate verification gates.

## Verify and operate

```sh
uv run pytest -q
uv run ruff check packages/domain services tests scripts evals
PATH="$PWD/.tools/node/bin:$PATH" npm run test:client
PATH="$PWD/.tools/node/bin:$PATH" npm run typecheck
PATH="$PWD/.tools/node/bin:$PATH" npm run lint
PATH="$PWD/.tools/node/bin:$PATH" npm run build
PATH="$PWD/.tools/node/bin:$PATH" npm run test:browser
PATH="$PWD/.tools/node/bin:$PATH" npm run test:accounts
uv run python -m evals.run --mode local_fixture
```

For the full local service checks with the installed model and test graph running, use `RELAY_RUN_LOCAL_SPEECH=1 RELAY_RUN_LOCAL_GRAPH=1 uv run pytest -q`. See [graph setup and verification](docs/catalog-retrieval-operations.md).

Python tests use isolated PostgreSQL databases, never a SQLite substitute. Browser tests start their own synthetic services and need Playwright's Chromium and WebKit installations (`npx playwright install chromium webkit` on this Mac). The evaluation command produces explicitly labeled local lexical-fixture results; it does not measure live semantic retrieval quality.

- [Operations](docs/operations.md): setup, configuration, queues, password recovery, backup/restore, and hosting boundaries.
- [Privacy](docs/privacy.md): caregiver visibility, external-processing limits, retention, deletion, and explicit memory.
- [Architecture](docs/architecture.md) and [data flow](docs/data-flow.md): components, LangGraph workflows and where each kind of data may go. Rendered diagrams are in [docs/diagrams](docs/diagrams/).
- [Demo](docs/demo.md): a recorded, narrated walkthrough (`npm run demo:record`), a live presenter mode (`npm run demo:present`) and a manual walkthrough.
- [Family workflows](docs/family-workflows.md), [catalog and retrieval](docs/catalog-retrieval-operations.md), [erasure/export/restore](docs/lifecycle-and-restore.md).
- [API contract](docs/api-contract.md), [original specification](docs/source-specification.md), [implementation plan](docs/superpowers/plans/2026-11-29-curious-relay.md).

For forgotten credentials, stop the API and follow the local administrator recovery procedure in the operating guide. Do not edit password hashes directly. Keep `.env`, `.local`, database copies, uploaded media, model files, and browser traces out of source control.
