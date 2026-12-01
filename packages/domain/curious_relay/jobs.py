"""Durable operations above Procrastinate's at-least-once delivery semantics.

The operations table is authoritative. Every attempt receives a new generation;
only its current, authorized generation may publish. Queue success is never used
as evidence that an operation completed.
"""

import asyncio
import fcntl
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from dataclasses import asdict
from datetime import timedelta
from pathlib import Path

import procrastinate
import psycopg
from botocore.exceptions import BotoCoreError, ClientError
from procrastinate.schema import SchemaManager
from sqlalchemy import create_engine, or_, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from .api_common import payload_hash
from .db import TenantSession
from .integrations.catalog_jobs import (
    CATALOG_TASK_NAME,
    dispatch_catalog_event,
    reconcile_catalog_operations,
    run_catalog_operation,
)
from .integrations.queue_recovery import delivery_history, delivery_is_terminal_failure
from .integrations.routine_jobs import (
    REMINDER_TASK_NAME,
    dispatch_reminder_event,
    reconcile_reminders,
    register_task,
)
from .models.application import ContentVersion, Draft, Job, Lesson, Media, Outbox, now, uid
from .models.identity import AccessToken, Caregiver, ChildProfile, Household, Membership
from .storage import LocalMediaStore, media_store
from .worker_scope import current_household, scoped_job, worker_household, worker_scalar

TASK_NAME = "curious_relay.process_operation"
MAX_ATTEMPTS = 3
LEASE_SECONDS = 330
PROCESS_TIMEOUT = 300


class RetryableOperationError(RuntimeError):
    pass


class SpeechUnavailable(RuntimeError):
    pass


def postgres_dsn(settings):
    return make_url(settings.database_url).set(drivername="postgresql").render_as_string(hide_password=False)


@contextmanager
def transaction(settings):
    engine = create_engine(settings.database_url, pool_pre_ping=True, hide_parameters=True)
    try:
        with (
            TenantSession(
                engine, info={"household_id": current_household.get()}, expire_on_commit=False
            ) as session,
            session.begin(),
        ):
            yield session
    finally:
        engine.dispose()


def _locked_operation(db, operation_id):
    snapshot = db.get(Job, operation_id)
    if snapshot is None:
        return None, None
    from .lifecycle import acquire_household_barrier

    acquire_household_barrier(db, snapshot.household_id)
    resource_type = Draft if snapshot.kind == "diary_transcription" else Lesson
    # Match API edit ordering: resource first, operation second.
    resource = db.scalar(
        select(resource_type).where(resource_type.id == snapshot.resource_id).with_for_update()
    )
    operation = db.scalar(
        select(Job).where(Job.id == operation_id).with_for_update().execution_options(populate_existing=True)
    )
    return operation, resource


def _guard(db, settings, operation, resource):
    if not settings.transcription_enabled or resource is None:
        return "canceled"
    if resource.household_id != operation.household_id:
        return "canceled"
    household = db.scalar(
        select(Household).where(Household.id == operation.household_id).with_for_update(read=True)
    )
    if not household or household.demo != settings.demo:
        return "canceled"
    module = "journal" if operation.kind == "diary_transcription" else "soccer"
    if not household.modules.get(module, False):
        return "canceled"
    child = None
    if operation.kind == "diary_transcription":
        # Profile updates/deactivation lock the child before revoking its sessions.
        child = db.scalar(
            select(ChildProfile).where(ChildProfile.id == operation.child_id).with_for_update(read=True)
        )
    token_query = select(AccessToken).where(AccessToken.id == operation.auth_session_id)
    if settings.worker_database_url:
        locked = db.scalar(text("SELECT public.relay_lock_job_actor(:id)"), {"id": operation.auth_session_id})
        if not locked:
            return "canceled"
    else:
        token_query = token_query.with_for_update(read=True)
    session = db.scalar(token_query) if operation.auth_session_id else None
    if session is None or session.household_id != operation.household_id:
        return "canceled"
    idle = settings.caregiver_idle_seconds if session.role == "caregiver" else settings.child_idle_seconds
    if (
        session.created_at + timedelta(seconds=settings.session_lifetime_seconds) <= now()
        or session.last_seen_at + timedelta(seconds=idle) <= now()
    ):
        return "canceled"
    caregiver = db.get(Caregiver, session.user_id)
    member_query = select(Membership).where(
        Membership.caregiver_id == session.user_id,
        Membership.household_id == operation.household_id,
        Membership.active.is_(True),
    )
    membership = db.scalar(
        member_query if settings.worker_database_url else member_query.with_for_update(read=True)
    )
    if not membership or not caregiver or not caregiver.is_active:
        return "canceled"
    media = db.scalar(select(Media).where(Media.id == operation.media_id).with_for_update(read=True))
    if (
        not media
        or media.deleted_at
        or media.household_id != operation.household_id
        or (media.expires_at and media.expires_at <= now())
    ):
        return "canceled"
    if operation.kind == "diary_transcription":
        if (
            not child
            or not child.active
            or child.household_id != operation.household_id
            or not child.preferences.get("voice_enabled", False)
            or not child.modules.get("journal", False)
            or resource.child_id != child.id
            or media.child_id != child.id
            or media.purpose != "diary"
        ):
            return "canceled"
        if session.role == "child" and session.child_id != child.id:
            return "canceled"
        if session.role == "caregiver" and not (
            {"*", "view_journals", "journals:read"} & set(membership.permissions)
        ):
            return "canceled"
        if resource.status != "editing" or resource.revision != operation.revision:
            return "stale"
    elif operation.kind == "lesson_transcription":
        if session.role != "caregiver" or not (
            {"*", "approve_content", "content:approve"} & set(membership.permissions)
        ):
            return "canceled"
        if (
            resource.status in {"deleted", "retired"}
            or not resource.permissions.get("processing", False)
            or not resource.rights_basis
            or media.purpose not in {"lesson", "lesson_original"}
        ):
            return "canceled"
        if resource.revision != operation.revision or resource.media_id != operation.media_id:
            return "stale"
    else:
        return "canceled"
    return None


def _invalidate(operation, status):
    operation.status = status
    operation.generation = uid()
    operation.result = {}
    operation.lease_until = None


def claim_operation(settings, operation_id):
    with transaction(settings) as db:
        operation, resource = _locked_operation(db, operation_id)
        if operation is None or operation.status != "queued":
            return None
        if operation.lease_until and operation.lease_until > now():
            return None
        invalid = _guard(db, settings, operation, resource)
        if invalid:
            _invalidate(operation, invalid)
            return None
        if operation.attempts >= MAX_ATTEMPTS:
            operation.status = "failed"
            operation.error = (
                "Processing could not finish after three attempts. Upload a new recording to retry."
            )
            return None
        operation.status = "processing"
        operation.generation = uid()
        operation.attempts += 1
        operation.lease_until = now() + timedelta(seconds=LEASE_SECONDS)
        operation.error = None
        media = db.get(Media, operation.media_id)
        return {
            "generation": operation.generation,
            "media_key": media.key,
            "kind": operation.kind,
            "max_seconds": 180 if operation.kind == "diary_transcription" else 3600,
        }


def complete_operation(settings, operation_id, generation, result):
    with transaction(settings) as db:
        operation, resource = _locked_operation(db, operation_id)
        if (
            not operation
            or operation.status != "processing"
            or operation.generation != generation
            or not operation.lease_until
            or operation.lease_until <= now()
        ):
            return False
        invalid = _guard(db, settings, operation, resource)
        if invalid:
            _invalidate(operation, invalid)
            return False
        recognized = result.get("text", "").strip()
        if not recognized:
            raise ValueError("No speech was recognized")
        if len(recognized) > (20000 if operation.kind == "diary_transcription" else 400000):
            raise ValueError("Transcription exceeded the text limit")
        if operation.kind == "lesson_transcription":
            duration = result.get("duration_ms", 0)
            if not isinstance(duration, int) or not 0 < duration <= 3600000:
                raise ValueError("Decoded media duration is unavailable or invalid")
            last_end = 0
            for cue in result.get("cues", []):
                if not (last_end <= cue["start_ms"] < cue["end_ms"] <= duration):
                    raise ValueError("Recognized timestamps are invalid")
                last_end = cue["end_ms"]
            payload = {
                "text": recognized,
                "cues": result.get("cues", []),
                "media_id": operation.media_id,
                "language": result.get("language"),
                "provider": result.get("provider"),
                "model": result.get("model"),
                "duration_ms": duration,
                "acquisition": "local_transcription",
            }
            version = ContentVersion(
                household_id=operation.household_id,
                child_id=operation.child_id,
                canonical_id=resource.id,
                version=operation.id,
                kind="transcript",
                title=resource.title,
                payload=payload,
                payload_hash=payload_hash(payload),
                status="pending_review",
            )
            db.add(version)
            db.flush()
            resource.transcript_version_id = version.id
            resource.duration_ms = duration
            resource.status = "pending_review"
            operation.result = {"text": recognized, "transcript_version_id": version.id}
        else:
            # Never overwrite editable or saved journal text, even if it is currently empty.
            operation.result = {
                "text": recognized,
                "provider": result.get("provider"),
                "model": result.get("model"),
            }
        operation.status = "review_ready"
        operation.lease_until = None
        operation.error = None
        return True


def fail_operation(settings, operation_id, generation, *, retryable=True):
    with transaction(settings) as db:
        operation, resource = _locked_operation(db, operation_id)
        if not operation or operation.generation != generation or operation.status != "processing":
            return False
        invalid = _guard(db, settings, operation, resource)
        if invalid:
            _invalidate(operation, invalid)
            return False
        operation.generation = uid()
        operation.error = "Speech processing could not finish. Keep typing, or try a new recording."
        operation.result = {}
        if retryable and operation.attempts < MAX_ATTEMPTS:
            operation.status = "queued"
            operation.lease_until = now() + timedelta(seconds=5 * operation.attempts)
            db.add(Outbox(household_id=operation.household_id, kind="operation", resource_id=operation.id))
            return True
        operation.status = "failed"
        operation.lease_until = None
        return False


class SubprocessSpeechProvider:
    def __init__(self, settings, lock_fd=None):
        self.settings = settings
        self.lock_fd = lock_fd

    def transcribe(self, path, max_seconds=180):
        model = self.settings.whisper_model_path
        if not model or not (Path(model) / "model.bin").is_file():
            raise SpeechUnavailable("Local speech model is unavailable")
        work = Path(self.settings.media_root) / ".work"
        work.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="speech-", dir=work) as temporary:
            output = Path(temporary) / "result.json"
            command = [
                sys.executable,
                "-m",
                "curious_relay.speech_process",
                "--input",
                str(path),
                "--model",
                str(model),
                "--output",
                str(output),
                "--max-seconds",
                str(max_seconds),
            ]
            result = subprocess.run(
                command,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=PROCESS_TIMEOUT,
                check=False,
                pass_fds=() if self.lock_fd is None else (self.lock_fd,),
            )
            if result.returncode or not output.is_file() or output.stat().st_size > 2_000_000:
                raise RuntimeError("Local speech process did not produce a usable result")
            return json.loads(output.read_text())


@scoped_job("operations")
def run_operation(settings, operation_id, *, transcriber=None):
    store = media_store(settings)
    lock_store = LocalMediaStore(settings.media_root)
    # OS lock bounds actual local inference, including multiple worker processes.
    with (lock_store.root / ".speech-worker.lock").open("a") as lock:
        os.chmod(lock.name, 0o600)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return "busy"
        claimed = claim_operation(settings, operation_id)
        if not claimed:
            return "not_claimed"
        try:
            provider = (
                transcriber if transcriber is not None else SubprocessSpeechProvider(settings, lock.fileno())
            )
            with store.materialize(claimed["media_key"]) as path:
                result = provider.transcribe(path, max_seconds=claimed["max_seconds"])
            payload = result if isinstance(result, dict) else asdict(result)
            applied = complete_operation(settings, operation_id, claimed["generation"], payload)
            return "review_ready" if applied else "superseded"
        except (ValueError, SpeechUnavailable, FileNotFoundError):
            fail_operation(settings, operation_id, claimed["generation"], retryable=False)
            return "failed"
        except (
            RuntimeError,
            OSError,
            BotoCoreError,
            ClientError,
            subprocess.TimeoutExpired,
            json.JSONDecodeError,
        ):
            retry = fail_operation(settings, operation_id, claimed["generation"], retryable=True)
            return "retry" if retry else "failed"


def make_queue(settings, *, transcriber=None):
    app = procrastinate.App(
        connector=procrastinate.PsycopgConnector(conninfo=postgres_dsn(settings), min_size=1, max_size=4)
    )

    @app.task(
        name=TASK_NAME,
        queue="speech",
        retry=procrastinate.RetryStrategy(max_attempts=3, wait=5, retry_exceptions={RetryableOperationError}),
    )
    def process_operation(operation_id: str):
        outcome = run_operation(settings, operation_id, transcriber=transcriber)
        if outcome == "retry":
            raise RetryableOperationError("Temporary speech processing failure")

    @app.task(
        name=CATALOG_TASK_NAME,
        queue="catalog",
        retry=procrastinate.RetryStrategy(max_attempts=3, wait=5, retry_exceptions={RetryableOperationError}),
    )
    def process_catalog(operation_id: str):
        outcome = run_catalog_operation(settings, operation_id)
        if outcome == "retry":
            raise RetryableOperationError("Catalog indexing is incomplete")

    from .catalog_operations import WORK_TASK_NAME, run_catalog_work

    @app.task(
        name=WORK_TASK_NAME,
        queue="catalog",
        retry=procrastinate.RetryStrategy(max_attempts=3, wait=5, retry_exceptions={RetryableOperationError}),
    )
    def process_catalog_work(operation_id: str):
        if run_catalog_work(settings, operation_id) == "retry":
            raise RetryableOperationError("Instructional processing is incomplete")

    register_task(app, settings)
    from .agents.worker import register_agent_task

    register_agent_task(app, settings)
    from .agents.supervisor_worker import register_supervisor_task

    register_supervisor_task(app, settings)

    return app


def initialize_queue(settings):
    with psycopg.connect(postgres_dsn(settings)) as connection:
        connection.execute("SELECT pg_advisory_xact_lock(458512068)")
        if connection.execute("SELECT to_regclass('procrastinate_jobs')").fetchone()[0] is None:
            connection.execute(SchemaManager.get_schema())


def dispatch_outbox(settings, queue=None, limit=50):
    queue = queue or make_queue(settings)
    count = 0
    try:
        with transaction(settings) as db:
            events = list(
                db.scalars(
                    select(Outbox)
                    .where(
                        Outbox.kind.in_(
                            [
                                "operation",
                                "catalog_operation",
                                "catalog_index",
                                "content_changed",
                                "remove_index",
                                "reminder",
                                "catalog_work",
                                "learning_projection",
                                "agent_plan",
                                "supervisor_plan",
                            ]
                        ),
                        Outbox.dispatched_at.is_(None),
                    )
                    .order_by(Outbox.created_at)
                    .limit(limit)
                    .with_for_update(skip_locked=True)
                )
            )
            for event in events:
                if event.kind == "supervisor_plan":
                    from .agents.supervisor_worker import dispatch_supervisor

                    dispatch_supervisor(db, event, queue)
                    count += 1
                    continue
                if event.kind == "agent_plan":
                    from .agents.worker import dispatch_agent

                    dispatch_agent(db, event, queue)
                    count += 1
                    continue
                if event.kind in {"catalog_work", "learning_projection"}:
                    from .catalog_operations import dispatch_catalog_work

                    count += int(dispatch_catalog_work(db, event, queue))
                    continue
                if event.kind == "reminder":
                    count += int(dispatch_reminder_event(db, event, queue))
                    continue
                if event.kind != "operation":
                    count += int(dispatch_catalog_event(db, event, queue))
                    continue
                operation = db.get(Job, event.resource_id)
                if (
                    operation
                    and operation.household_id == event.household_id
                    and operation.status == "queued"
                ):
                    if operation.lease_until and operation.lease_until > now():
                        continue
                    try:
                        with db.begin_nested():
                            connection = db.connection().connection.driver_connection
                            queue.tasks[TASK_NAME].configure(
                                connection=connection, queueing_lock="operation:" + operation.id
                            ).defer(operation_id=operation.id)
                    except procrastinate.exceptions.AlreadyEnqueued:
                        pass
                event.dispatched_at = now()
                count += 1
    finally:
        queue.close()
    return count


def reconcile_operations(settings):
    repaired = 0
    with transaction(settings) as db:
        ids = list(
            db.scalars(
                select(Job.id)
                .where(
                    Job.kind.in_(["diary_transcription", "lesson_transcription"]),
                    Job.status.in_(["queued", "processing"]),
                )
                .order_by(Job.created_at)
                .limit(500)
            )
        )
    for operation_id in ids:
        with transaction(settings) as db:
            operation, resource = _locked_operation(db, operation_id)
            if not operation or operation.status not in {"queued", "processing"}:
                continue
            invalid = _guard(db, settings, operation, resource)
            if invalid:
                _invalidate(operation, invalid)
                repaired += 1
                continue
            if operation.lease_until and operation.lease_until > now():
                continue
            if operation.status == "processing":
                operation.generation = uid()
                operation.status = "queued" if operation.attempts < MAX_ATTEMPTS else "failed"
                operation.lease_until = None
                operation.error = "The previous worker stopped. Recovery was scheduled."
                repaired += 1
            if operation.status != "queued":
                continue
            if db.scalar(
                select(Outbox.id)
                .where(
                    Outbox.kind == "operation",
                    Outbox.resource_id == operation.id,
                    Outbox.dispatched_at.is_(None),
                )
                .limit(1)
            ):
                continue
            history = delivery_history(db, TASK_NAME, "operation_id", operation.id)
            if any(status in {"todo", "doing"} for status in history):
                continue
            if delivery_is_terminal_failure(history):
                operation.status, operation.generation, operation.lease_until = "failed", uid(), None
                operation.error = "Queue delivery ended without a review result. Request a new attempt."
                repaired += 1
                continue
            db.add(Outbox(household_id=operation.household_id, kind="operation", resource_id=operation.id))
            repaired += 1
    return repaired


async def _recover_queue(settings):
    app = make_queue(settings)
    recovered = 0
    async with app.open_async():
        stalled = await app.job_manager.get_stalled_jobs(seconds_since_heartbeat=90)
        for job in stalled:
            from .agents.supervisor_worker import TASK as SUPERVISOR_TASK
            from .agents.worker import TASK as AGENT_TASK
            from .catalog_operations import WORK_TASK_NAME

            if job.task_name not in {
                TASK_NAME,
                CATALOG_TASK_NAME,
                REMINDER_TASK_NAME,
                WORK_TASK_NAME,
                SUPERVISOR_TASK,
                AGENT_TASK,
            }:
                continue
            try:
                await app.job_manager.retry_job(job)
                recovered += 1
            except procrastinate.exceptions.AlreadyEnqueued:
                # The canonical reconciler independently maintains a pending delivery.
                continue
    return recovered


def recover_stalled_queue(settings):
    return asyncio.run(_recover_queue(settings))


def cleanup_expired_media(settings):
    cleaned = 0
    store = media_store(settings)
    with transaction(settings) as db:
        media = list(
            db.scalars(
                select(Media)
                .where(or_(Media.expires_at <= now(), Media.cleanup_status.in_(["pending", "failed"])))
                .where(Media.cleanup_status != "complete")
                .limit(100)
                .with_for_update(skip_locked=True)
            )
        )
        for item in media:
            item.deleted_at = item.deleted_at or now()
            item.cleanup_status = "pending"
            try:
                store.delete(item.key)
                item.cleanup_status = "complete"
                cleaned += 1
            except (OSError, ValueError, BotoCoreError, ClientError):
                item.cleanup_status = "failed"
    # Release Media locks before acquiring Job locks: workers acquire Job before Media.
    # This separate scan also catches results whose media was cleaned in an earlier scheduler tick.
    with transaction(settings) as db:
        expired_jobs = db.scalars(
            select(Job)
            .join(Media, Job.media_id == Media.id)
            .where(
                Job.kind.in_(["diary_transcription", "lesson_transcription"]),
                Job.status != "expired",
                or_(Media.deleted_at.is_not(None), Media.expires_at <= now()),
            )
            .limit(500)
            .with_for_update(of=Job, skip_locked=True)
        )
        for operation in expired_jobs:
            _invalidate(operation, "expired")
    return cleaned


def cleanup_orphaned_media(settings):
    from uuid import UUID

    store = media_store(settings)
    deleted, failed = 0, 0
    cutoff = now() - timedelta(hours=24)
    for index, key in enumerate(store.list_older_keys(cutoff)):
        if index >= 500:
            break
        try:
            UUID(key.rsplit(".", 1)[0])
            if settings.worker_database_url:
                if worker_scalar(settings, "SELECT public.relay_object_referenced(:key)", key=key):
                    continue
                store.delete(key)
                deleted += 1
                continue
            with transaction(settings) as db:
                from .models.lifecycle import LifecycleOperation

                export_ref = db.scalar(
                    select(LifecycleOperation.id).where(LifecycleOperation.package_key == key).limit(1)
                )
                if export_ref or db.scalar(select(Media.id).where(Media.key == key).limit(1)):
                    continue
                store.delete(key)
                deleted += 1
        except (ValueError, OSError, BotoCoreError, ClientError):
            failed += 1
    return {"deleted": deleted, "failed": failed}


def cleanup_abandoned_work(settings):
    """Remove crash leftovers after 24 hours through protected directory descriptors.

    The same inherited OS lock as inference prevents deletion while any speech process
    still owns the work area. Only known tempfile directory patterns are eligible.
    """
    result = {"deleted": 0, "failed": 0, "active": False}
    if not shutil.rmtree.avoids_symlink_attacks:
        result["failed"] = 1
        return result
    root = LocalMediaStore(settings.media_root).root
    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    cutoff = (now() - timedelta(hours=24)).timestamp()
    root_fd = os.open(root, directory_flags)
    try:
        lock_fd = os.open(
            ".speech-worker.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600, dir_fd=root_fd
        )
        try:
            try:
                fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                result["active"] = True
                return result
            for folder, prefix in [
                (".work", "speech-"),
                (".materialized", "relay-private-media-"),
                (".imports", "source-"),
            ]:
                try:
                    parent_fd = os.open(folder, directory_flags, dir_fd=root_fd)
                except FileNotFoundError:
                    continue
                except OSError:
                    result["failed"] += 1
                    continue
                try:
                    with os.scandir(parent_fd) as entries:
                        for index, entry in enumerate(entries):
                            if index >= 500:
                                break
                            if not re.fullmatch(re.escape(prefix) + "[a-z0-9_]{8}", entry.name):
                                continue
                            try:
                                info = entry.stat(follow_symlinks=False)
                                if not stat.S_ISDIR(info.st_mode) or info.st_mtime >= cutoff:
                                    continue
                                shutil.rmtree(entry.name, dir_fd=parent_fd)
                                result["deleted"] += 1
                            except OSError:
                                result["failed"] += 1
                finally:
                    os.close(parent_fd)
        finally:
            os.close(lock_fd)
    except OSError:
        result["failed"] += 1
    finally:
        os.close(root_fd)
    return result


def scheduler_tick(settings):
    if settings.smtp_host:
        from .mail import deliver_pending

        mail_engine = create_engine(
            settings.identity_database_url or settings.database_url, hide_parameters=True
        )
        try:
            with Session(mail_engine) as mail_db:
                deliver_pending(mail_db, settings)
        except OSError:
            pass
        finally:
            mail_engine.dispose()
    initialize_queue(settings)
    result = {
        "recovered": recover_stalled_queue(settings),
        "orphans": cleanup_orphaned_media(settings),
        "work_cleaned": cleanup_abandoned_work(settings),
    }
    if settings.worker_database_url:
        households = worker_scalar(
            settings, "SELECT public.relay_scheduled_households(:demo)", demo=settings.demo
        )
    else:
        # Single-user local installations use the existing privileged scheduler connection.
        households = [None]
    for household_id in households:
        with worker_household(household_id):
            for key, value in _schedule_household(settings).items():
                result[key] = result.get(key, 0) + value
    return result


def _schedule_household(settings):
    from .agents.supervisor_worker import reconcile_supervisors
    from .agents.worker import reconcile_agent_plans
    from .catalog_operations import reconcile_catalog_work
    from .integrations.workflows import cleanup_workflow_state
    from .lifecycle import reconcile_lifecycle
    from .routines import enqueue_due_reminders

    agents_reconciled = reconcile_agent_plans(settings)
    supervisors_reconciled = reconcile_supervisors(settings)
    lifecycle_reconciled = reconcile_lifecycle(settings)
    catalog_work_reconciled = reconcile_catalog_work(settings)
    reminders_enqueued = enqueue_due_reminders(settings)
    cleaned = cleanup_expired_media(settings)
    reconciled = reconcile_operations(settings)
    from .integrations.catalog_jobs import reconcile_instructional_dependencies

    dependency_reconciled = reconcile_instructional_dependencies(settings)
    catalog_reconciled = reconcile_catalog_operations(settings)
    reminders_reconciled = reconcile_reminders(settings)
    workflows_cleaned = cleanup_workflow_state(settings)
    dispatched = dispatch_outbox(settings)
    return {
        "lifecycle_reconciled": lifecycle_reconciled,
        "agents_reconciled": agents_reconciled,
        "supervisors_reconciled": supervisors_reconciled,
        "catalog_work_reconciled": catalog_work_reconciled,
        "cleaned": cleaned,
        "reconciled": reconciled,
        "catalog_reconciled": catalog_reconciled,
        "dependency_reconciled": dependency_reconciled,
        "workflows_cleaned": workflows_cleaned,
        "reminders_enqueued": reminders_enqueued,
        "reminders_reconciled": reminders_reconciled,
        "dispatched": dispatched,
    }
