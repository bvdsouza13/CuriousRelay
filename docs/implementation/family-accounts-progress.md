# Family accounts and tenant isolation

Implemented browser first-run setup, atomic empty-family provisioning, resumable onboarding, hosted registration, email verification, password recovery, adult invitations and explicit family selection. Local setup requires an explicitly configured loopback origin, host and peer. It closes after the first account or household exists. Synthetic and real databases retain their own data mode. CLI demo seeding stays separate from browser onboarding.

Verification and recovery consume purpose-bound, expiring challenge hashes. The adult holding the verification link sets the final password. Verification and reset revoke account sessions, including child sessions. Captured email in tests uses an injected callback. The durable SMTP queue retries transient delivery errors with per-message backoff and closes permanently rejected addresses. Invitation reissue supersedes a prior pending invitation to the same address and family. Acceptance rechecks the inviter’s current membership and grants. A shared adult authenticates with their own credentials.

## Deployment configuration

Keep public signup closed during installation. Use an administrative connection for migrations and for these one-time operations on the intended database:

1. Back up the installation and run Alembic upgrade to head. Unresolvable legacy outbox ownership aborts the upgrade transaction for operator investigation. Browser provisioning creates an empty family.
2. Create three distinct PostgreSQL login roles for the API, identity service and worker. Each must be a non-owner without superuser, role-creation or bypass-RLS authority. Use the schema-owner connection for the role configuration command.
3. With the administrative database URL in the environment, run `uv run python scripts/configure_database_roles.py --runtime relay_app --identity relay_identity --worker relay_worker`. Substitute the provisioned role names. The command initializes the Procrastinate queue schema and installs workflow tables, role grants, tenant policies and narrow worker lookup functions. Keep the schema owner out of application service environments.
4. Set `RELAY_DATABASE_URL`, `RELAY_IDENTITY_DATABASE_URL` and `RELAY_WORKER_DATABASE_URL` to credentials for those three roles on the same installation. Configure `RELAY_DEMO=false`, a dedicated private media work directory, `RELAY_SECURE_COOKIES=true`, exact HTTPS allowed origins and a matching `RELAY_CANONICAL_ORIGIN`. Configure `RELAY_STORAGE_BACKEND=s3` and a private bucket with all four S3 public-access block settings enabled.
5. Configure `RELAY_MAIL_SENDER`, `RELAY_SMTP_HOST`, `RELAY_SMTP_PORT` (implicit TLS, normally 465) and relay credentials if required. Start the scheduler for delivery retries. Public account creation requires `RELAY_REGISTRATION_MODE=hosted`. Startup checks actual database roles and policies, S3 public-access settings, and TLS SMTP connectivity before serving signup.
6. To grant or revoke platform operator status, use the local administrative CLI's `grant-operator` or `revoke-operator` command with an administrative database connection. Both invalidate the adult's sessions. Household memberships and invitations grant family permissions only.

For an empty local installation, use `RELAY_REGISTRATION_MODE=local_first_run` and bind the API to loopback with forwarded headers disabled. Real families use a separate real database and private media directory. The isolated demo database is suitable for synthetic accounts. Existing families continue to use sign-in and the local recovery CLI.

For additional independent synthetic families on the same Mac, explicitly set `RELAY_REGISTRATION_MODE=local_signup` and restart the local launcher. This mode permits multiple accounts, preserves existing records, and immediately signs in the new parent without sending or verifying email. It is rejected for real databases or non-loopback origins, peers, or hosts. Hosted registration and its prerequisites are unchanged. The browser identifies this as local development; email recovery and adult invitations remain hosted features.

## Verification

Focused PostgreSQL tests exercise concurrent provisioning and registration, rollback after an account-library savepoint, legacy bootstrap/recovery, CSRF and loopback checks, email verification and reset expiry/replay, credential revocation, invitation replacement/acceptance, family switching, operator job/API denial and shared-adult erasure. The role test connects as separate non-owner runtime, identity and worker logins, registers two families, exercises HTTP uploads, media, job polling, a synthetic speech worker and a private export, then checks raw SQL visibility and pooled transaction reuse.

Browser and full-suite results are maintained in the implementation summary. Production SMTP delivery, real S3 credentials and an external deployment have not been exercised in this workspace.

The combined focused run of the account, RLS, migration, worker, lifecycle, catalog and retrieval regression files passed 132 tests against disposable local PostgreSQL databases.

Reproduce the 132-test focused run with `.venv/bin/pytest -q tests/test_{onboarding,registration,invitations,tenant_rls,auth,recovery,migrations,jobs,routine_jobs,lifecycle,catalog_operations,catalog_studio,retrieval}.py`. After retiring direct-password adult creation in every mode, the final run of `.venv/bin/pytest -q tests/test_{auth,registration,invitations,tenant_rls,migrations}.py` passed all 24 tests. The runtime-role test also exercised scheduler dispatch, workflow grants and a transactional worker speech authorization check. `.venv/bin/ruff check packages/domain services scripts tests evals` passed.
