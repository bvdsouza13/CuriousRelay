"""Independent durable catalog jobs; speech consent never controls indexing."""

from datetime import timedelta

import procrastinate
from sqlalchemy import select

from curious_relay.models.application import ContentVersion, Job, Outbox, now, uid

from ..worker_scope import scoped_job
from .canonical import has_indexing_grant
from .config import IntegrationSettings
from .queue_recovery import delivery_history, delivery_is_terminal_failure
from .types import IntegrationError, ProviderUnavailable

CATALOG_TASK_NAME = "curious_relay.process_catalog"
MAX_ATTEMPTS = 3
LEASE_SECONDS = 330


def _locked(db, identifier):
    snapshot = db.get(Job, identifier)
    if snapshot is None or snapshot.kind not in {"catalog_index", "catalog_remove"}:
        return None, None
    from curious_relay.lifecycle import acquire_household_barrier

    acquire_household_barrier(db, snapshot.household_id)
    row = db.scalar(select(ContentVersion).where(ContentVersion.id == snapshot.resource_id).with_for_update())
    job = db.scalar(
        select(Job).where(Job.id == identifier).with_for_update().execution_options(populate_existing=True)
    )
    return job, row


def _current(db, job, row):
    if (
        row is None
        or row.household_id != job.household_id
        or row.kind not in {"drill", "passage", "source", "discovery", "video"}
    ):
        return False
    if row.version != job.result.get("expected_version") or row.payload_hash != job.result.get(
        "expected_hash"
    ):
        return False
    if job.kind == "catalog_remove":
        return row.status in {"retired", "deleted", "rejected"} or not has_indexing_grant(db, row)
    latest = db.scalar(
        select(ContentVersion.id)
        .where(
            ContentVersion.household_id == row.household_id,
            ContentVersion.canonical_id == row.canonical_id,
            ContentVersion.status == "approved",
        )
        .order_by(ContentVersion.created_at.desc())
        .limit(1)
    )
    return row.id == latest and has_indexing_grant(db, row)


def _set_index_state(db, job, row, status):
    from .destinations import active_destination

    if job.kind == "catalog_remove" or job.result.get("destination", "primary") == active_destination(
        db, row.household_id
    ):
        row.indexing_status = status


@scoped_job("operations")
def run_catalog_operation(settings, operation_id, *, indexer=None, remover=None, integration_settings=None):
    from curious_relay.jobs import transaction

    from .runtime import index_content_version, remove_content_version

    config = integration_settings or IntegrationSettings()
    with transaction(settings) as db:
        job, row = _locked(db, operation_id)
        if job is None or job.status != "queued" or (job.lease_until and job.lease_until > now()):
            return "not_claimed"
        if not _current(db, job, row):
            job.status, job.generation = "canceled", uid()
            return "canceled"
        if not config.availability()["configured"]:
            job.status = "disabled" if job.kind == "catalog_index" else "blocked"
            job.error = "Catalog services are disabled or not configured. No external request was made."
            _set_index_state(db, job, row, "disabled" if job.kind == "catalog_index" else "deletion_pending")
            return job.status
        if job.attempts >= MAX_ATTEMPTS:
            job.status = "failed"
            _set_index_state(db, job, row, "failed")
            return "failed"
        job.status, job.generation = "processing", uid()
        job.attempts += 1
        job.lease_until = now() + timedelta(seconds=LEASE_SECONDS)
        _set_index_state(db, job, row, "processing" if job.kind == "catalog_index" else "deletion_pending")
        generation, kind, resource_id = job.generation, job.kind, job.resource_id
        destination = job.result.get("destination", "primary")
    outcome, retryable = "failed", True
    try:
        action = (
            (indexer or index_content_version)
            if kind == "catalog_index"
            else (remover or remove_content_version)
        )
        outcome = action(
            settings,
            resource_id,
            integration_settings=config,
            operation_id=operation_id,
            generation=generation,
            **({"destination": destination} if destination != "primary" else {}),
        )
    except ProviderUnavailable:
        outcome, retryable = "disabled", False
    except ValueError:
        outcome, retryable = "canceled", False
    except (IntegrationError, OSError, RuntimeError):
        outcome = "failed"
    with transaction(settings) as db:
        job, row = _locked(db, operation_id)
        if (
            job is None
            or row is None
            or job.generation != generation
            or job.status != "processing"
            or not job.lease_until
            or job.lease_until <= now()
        ):
            return "superseded"
        if not _current(db, job, row):
            job.status, job.generation, job.lease_until = "canceled", uid(), None
            return "canceled"
        if outcome in {"ready", "removed"}:
            job.status, job.lease_until = "complete", None
            from .destinations import active_destination

            if outcome == "removed":
                siblings = {}
                for sibling in db.scalars(
                    select(Job)
                    .where(Job.resource_id == row.id, Job.kind == "catalog_remove")
                    .order_by(Job.created_at.desc())
                ):
                    siblings.setdefault(sibling.result.get("destination", "primary"), sibling)
                pending_events = db.scalar(
                    select(Outbox.id)
                    .where(
                        Outbox.kind == "remove_index",
                        Outbox.resource_id == row.id,
                        Outbox.dispatched_at.is_(None),
                    )
                    .limit(1)
                )
                row.indexing_status = (
                    "deletion_pending"
                    if pending_events or any(sibling.status != "complete" for sibling in siblings.values())
                    else "removed"
                )
            elif job.result.get("destination", "primary") == active_destination(db, row.household_id):
                row.indexing_status = outcome
            job.result = job.result | {"indexing_status": outcome}
            return outcome
        if retryable and job.attempts < MAX_ATTEMPTS:
            job.status, job.generation = "queued", uid()
            job.lease_until = now() + timedelta(seconds=5 * job.attempts)
            job.error = "Catalog indexing is incomplete; bounded retry is scheduled."
            _set_index_state(
                db, job, row, "pending_verification" if outcome == "pending_verification" else "pending"
            )
            db.add(Outbox(household_id=job.household_id, kind="catalog_operation", resource_id=job.id))
            return "retry"
        job.status = outcome if outcome in {"canceled", "disabled"} else "failed"
        job.lease_until = None
        job.error = "Catalog work did not finish. Review its configuration and request a new attempt."
        _set_index_state(db, job, row, "deletion_pending" if kind == "catalog_remove" else job.status)
        return job.status


def dispatch_catalog_event(db, event, queue):
    if event.kind == "catalog_operation":
        job = db.scalar(
            select(Job).where(Job.id == event.resource_id, Job.household_id == event.household_id)
        )
    else:
        row = db.scalar(
            select(ContentVersion)
            .where(ContentVersion.id == event.resource_id, ContentVersion.household_id == event.household_id)
            .with_for_update()
        )
        if row is None:
            event.payload = event.payload | {
                "result": "canonical_record_missing_cleanup_requires_reconciliation"
            }
            event.dispatched_at = now()
            return True
        if row.kind not in {"drill", "passage", "source", "discovery", "video"}:
            event.payload = event.payload | {"result": "external_indexing_disabled_for_content_kind"}
            row.indexing_status, event.dispatched_at = "disabled", now()
            return True
        removal = event.kind == "remove_index" or row.status in {"retired", "deleted", "rejected"}
        if not removal and not has_indexing_grant(db, row):
            row.indexing_status = "disabled"
            event.payload = event.payload | {"result": "no_external_publication_grant"}
            event.dispatched_at = now()
            return True
        from .destinations import active_destination

        destination = event.payload.get("destination", active_destination(db, row.household_id))
        if removal and "destination" not in event.payload:
            from curious_relay.models.application import Item

            destinations = {
                r.payload.get("destination", "primary")
                for r in db.scalars(
                    select(Item).where(
                        Item.household_id == row.household_id, Item.kind == "embedding_receipt"
                    )
                )
                if r.payload.get("content_version_id") == row.id and r.status != "removed"
            }
            destinations.update(
                job.result.get("destination", "primary")
                for job in db.scalars(
                    select(Job).where(
                        Job.resource_id == row.id, Job.kind == "catalog_index", Job.attempts > 0
                    )
                )
            )
            for other in destinations - {destination}:
                db.add(
                    Outbox(
                        household_id=row.household_id,
                        kind="remove_index",
                        resource_id=row.id,
                        payload={"version": row.version, "destination": other},
                    )
                )
            event.payload = event.payload | {"destination": destination}
        kind = "catalog_remove" if removal else "catalog_index"
        job = db.scalar(
            select(Job)
            .where(
                Job.resource_id == row.id,
                Job.kind == kind,
                Job.status.in_(["queued", "processing"]),
                Job.result["destination"].as_string() == destination,
            )
            .limit(1)
        )
        if job is None:
            job = Job(
                household_id=row.household_id,
                kind=kind,
                resource_id=row.id,
                result={
                    "expected_hash": row.payload_hash,
                    "expected_version": row.version,
                    "destination": destination,
                },
            )
            db.add(job)
            db.flush()
    if job and job.status == "queued":
        if job.lease_until and job.lease_until > now():
            return False
        try:
            with db.begin_nested():
                connection = db.connection().connection.driver_connection
                queue.tasks[CATALOG_TASK_NAME].configure(
                    connection=connection, queueing_lock="catalog:" + job.id
                ).defer(operation_id=job.id)
        except procrastinate.exceptions.AlreadyEnqueued:
            pass
    event.dispatched_at = now()
    return True


def reconcile_catalog_operations(settings):
    from curious_relay.jobs import transaction

    repaired = 0
    with transaction(settings) as db:
        ids = list(
            db.scalars(
                select(Job.id)
                .where(
                    Job.kind.in_(["catalog_index", "catalog_remove"]),
                    Job.status.in_(["queued", "processing"]),
                )
                .limit(500)
            )
        )
    for identifier in ids:
        with transaction(settings) as db:
            job, row = _locked(db, identifier)
            if job is None or job.status not in {"queued", "processing"}:
                continue
            if not _current(db, job, row):
                job.status, job.generation = "canceled", uid()
                repaired += 1
                continue
            if job.lease_until and job.lease_until > now():
                continue
            if job.status == "processing":
                job.generation, job.lease_until = uid(), None
                job.status = "queued" if job.attempts < MAX_ATTEMPTS else "failed"
                _set_index_state(db, job, row, "pending" if job.status == "queued" else "failed")
                repaired += 1
            if job.status != "queued":
                continue
            if db.scalar(
                select(Outbox.id)
                .where(
                    Outbox.kind == "catalog_operation",
                    Outbox.resource_id == job.id,
                    Outbox.dispatched_at.is_(None),
                )
                .limit(1)
            ):
                continue
            history = delivery_history(db, CATALOG_TASK_NAME, "operation_id", job.id)
            if any(status in {"todo", "doing"} for status in history):
                continue
            if delivery_is_terminal_failure(history):
                job.status, job.generation, job.lease_until = "failed", uid(), None
                job.error = "Queue delivery ended without completing catalog work. Request a new attempt."
                _set_index_state(
                    db, job, row, "deletion_pending" if job.kind == "catalog_remove" else "failed"
                )
                repaired += 1
                continue
            db.add(Outbox(household_id=job.household_id, kind="catalog_operation", resource_id=job.id))
            repaired += 1
    return repaired


def reconcile_instructional_dependencies(settings):
    """Retire transcript-derived sources when their exact lesson transcript is superseded."""
    from curious_relay.jobs import transaction
    from curious_relay.models.application import Item, Lesson

    count = 0
    with transaction(settings) as db:
        rows = list(
            db.scalars(
                select(ContentVersion)
                .where(ContentVersion.kind == "source", ContentVersion.status == "approved")
                .with_for_update(skip_locked=True)
            )
        )
        for row in rows:
            identifier = row.payload.get("transcript_version_id")
            if not identifier:
                continue
            transcript = db.get(ContentVersion, identifier)
            lesson = db.get(Lesson, transcript.canonical_id) if transcript else None
            if (
                transcript
                and transcript.status == "approved"
                and lesson
                and lesson.transcript_version_id == identifier
            ):
                continue
            row.status, row.indexing_status = "retired", "deletion_pending"
            for grant in db.scalars(
                select(Item).where(
                    Item.household_id == row.household_id,
                    Item.kind == "catalog_indexing_grant",
                    Item.status == "approved",
                )
            ):
                if grant.payload.get("content_version_id") == row.id:
                    grant.status = "revoked"
            db.add(
                Outbox(
                    household_id=row.household_id,
                    kind="remove_index",
                    resource_id=row.id,
                    payload={"version": row.version},
                )
            )
            count += 1
    return count
