"""Durable instructional imports and bounded generation with serialized household quotas."""

import json
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import procrastinate
from fastapi import HTTPException
from sqlalchemy import select

from .integrations.config import IntegrationSettings
from .integrations.processing_lock import processing_barrier
from .integrations.queue_recovery import delivery_history, delivery_is_terminal_failure
from .integrations.types import IntegrationError, ProviderUnavailable
from .models.application import ContentVersion, Item, Job, Media, Outbox, now, uid
from .models.identity import AccessToken, Caregiver, Household, Membership
from .worker_scope import scoped_job

WORK_TASK_NAME = "curious_relay.catalog_work"
DEFAULT_LIMITS = {
    "generation_requests_per_day": 20,
    "import_requests_per_day": 20,
    "characters_per_day": 200000,
    "concurrent_jobs": 2,
}
WORK_KINDS = {"source_import", "catalog_generation", "learner_projection", "catalog_evaluation"}


def quota_record(db, household_id):
    row = db.scalar(select(Item).where(Item.household_id == household_id, Item.kind == "ai_usage_limits"))
    return row


def usage_state(db, household_id):
    row = quota_record(db, household_id)
    limits = DEFAULT_LIMITS | (row.payload if row else {})
    day = now().date().isoformat()
    reservations = list(
        db.scalars(select(Item).where(Item.household_id == household_id, Item.kind == "ai_usage_reservation"))
    )
    today = [r for r in reservations if r.payload.get("day") == day]
    return {
        "limits": limits,
        "day": day,
        "used": {
            "generation_requests_per_day": sum(
                r.payload.get("request_units", 1)
                for r in today
                if r.payload["kind"] in {"catalog_generation", "catalog_evaluation", "coach_evidence"}
            ),
            "import_requests_per_day": sum(r.payload["kind"] == "source_import" for r in today),
            "characters_per_day": sum(r.payload.get("characters", 0) for r in today),
            "concurrent_jobs": sum(
                r.payload.get("kind") == "coach_evidence"
                and r.status == "processing"
                and datetime.fromisoformat(r.payload["lease_until"]) > now()
                for r in reservations
            )
            + len(
                list(
                    db.scalars(
                        select(Job.id).where(
                            Job.household_id == household_id,
                            Job.kind.in_(WORK_KINDS),
                            Job.status.in_(["queued", "processing"]),
                        )
                    )
                )
            ),
        },
    }


def reserve_evidence_usage(db, principal, operation_id):
    """Reserve both possible generation legs before starting any live coach work."""
    db.scalar(select(Household).where(Household.id == principal.household_id).with_for_update())
    state = usage_state(db, principal.household_id)
    if (
        state["used"]["generation_requests_per_day"] + 2 > state["limits"]["generation_requests_per_day"]
        or state["used"]["concurrent_jobs"] >= state["limits"]["concurrent_jobs"]
    ):
        raise HTTPException(429, "Household instructional processing limit reached. Review usage limits.")
    reservation = Item(
        household_id=principal.household_id,
        kind="ai_usage_reservation",
        title="Coach evidence usage reservation",
        status="processing",
        payload={
            "kind": "coach_evidence",
            "operation_id": operation_id,
            "day": state["day"],
            "request_units": 2,
            "characters": 0,
            "lease_until": (now() + timedelta(minutes=10)).isoformat(),
        },
    )
    db.add(reservation)
    db.flush()
    return reservation.id


def charge_evidence_characters(db, household_id, reservation_id, characters):
    """Count the exact text about to leave the app, without retaining that text."""
    db.scalar(select(Household).where(Household.id == household_id).with_for_update())
    reservation = db.get(Item, reservation_id)
    if (
        not reservation
        or reservation.household_id != household_id
        or reservation.kind != "ai_usage_reservation"
        or reservation.status != "processing"
        or datetime.fromisoformat(reservation.payload["lease_until"]) <= now()
    ):
        raise HTTPException(409, "This evidence request expired. Start a new request.")
    state = usage_state(db, household_id)
    if state["used"]["characters_per_day"] + characters > state["limits"]["characters_per_day"]:
        raise HTTPException(429, "Household instructional character limit reached. Review usage limits.")
    reservation.payload = reservation.payload | {
        "characters": reservation.payload["characters"] + characters,
        "lease_until": (now() + timedelta(minutes=10)).isoformat(),
    }


def finish_evidence_usage(db, household_id, reservation_id, succeeded):
    db.scalar(select(Household).where(Household.id == household_id).with_for_update())
    reservation = db.get(Item, reservation_id)
    if reservation and reservation.household_id == household_id and reservation.status == "processing":
        reservation.status = "complete" if succeeded else "failed"
        work = db.get(Item, reservation.payload.get("operation_id"))
        if work and work.status == "processing":
            work.status = "complete" if succeeded else "failed"


def enqueue_work(
    db, p, kind, payload, request_key, *, media_id=None, auth_session_id=None, characters=0, request_units=1
):
    if kind == "catalog_evaluation" and not p.platform_operator:
        raise HTTPException(403, "Platform operator access is required")
    if kind not in WORK_KINDS or not request_key or len(request_key) > 100:
        raise HTTPException(422, "A supported operation and bounded request key are required.")
    db.scalar(select(Household).where(Household.id == p.household_id).with_for_update())
    existing = db.scalars(
        select(Item).where(Item.household_id == p.household_id, Item.kind == kind + "_request")
    )
    for resource in existing:
        if resource.payload.get("request_key") == request_key:
            job = db.scalar(select(Job).where(Job.resource_id == resource.id, Job.kind == kind))
            if resource.payload.get("input_hash") != __import__(
                "curious_relay.api_common", fromlist=["payload_hash"]
            ).payload_hash(payload):
                raise HTTPException(409, "This request key belongs to different instructional input.")
            return job
    state = usage_state(db, p.household_id)
    limit_key = (
        "generation_requests_per_day"
        if kind in {"catalog_generation", "catalog_evaluation"}
        else "import_requests_per_day"
    )
    if (
        state["used"][limit_key] + request_units > state["limits"][limit_key]
        or state["used"]["concurrent_jobs"] >= state["limits"]["concurrent_jobs"]
        or state["used"]["characters_per_day"] + characters > state["limits"]["characters_per_day"]
    ):
        raise HTTPException(429, "Household instructional processing limit reached. Review usage limits.")
    from .api_common import payload_hash

    resource = Item(
        household_id=p.household_id,
        kind=kind + "_request",
        title="Instructional processing request",
        status="queued",
        payload=payload
        | {"request_key": request_key, "authorized_by": p.caregiver_id, "input_hash": payload_hash(payload)},
    )
    db.add(resource)
    db.flush()
    job = Job(
        household_id=p.household_id,
        kind=kind,
        resource_id=resource.id,
        media_id=media_id,
        auth_session_id=auth_session_id,
        result={"input_hash": resource.payload["input_hash"]},
    )
    db.add(job)
    db.flush()
    db.add(
        Item(
            household_id=p.household_id,
            kind="ai_usage_reservation",
            title="Instructional usage reservation",
            payload={
                "day": state["day"],
                "kind": kind,
                "characters": characters,
                "request_units": request_units,
                "operation_id": job.id,
            },
        )
    )
    db.add(Outbox(household_id=job.household_id, kind="catalog_work", resource_id=job.id))
    return job


def _guard(db, settings, job, resource):
    from .lifecycle import is_erased

    if is_erased(db, job.household_id, child_id=job.child_id):
        return False
    if (
        not resource
        or resource.status in {"deleted", "canceled"}
        or resource.household_id != job.household_id
    ):
        return False
    if job.kind == "learner_projection":
        from .models.identity import ChildProfile

        child = db.get(ChildProfile, job.child_id)
        return bool(child and child.active and child.household_id == job.household_id)
    actor_id = resource.payload.get("authorized_by")
    actor = db.get(Caregiver, actor_id)
    token = db.scalar(select(AccessToken).where(AccessToken.id == job.auth_session_id))
    member = db.scalar(
        select(Membership).where(
            Membership.household_id == job.household_id,
            Membership.caregiver_id == actor_id,
            Membership.active.is_(True),
        )
    )
    required = "evaluation:run" if job.kind == "catalog_evaluation" else "content:approve"
    if not actor or not actor.is_active or not member:
        return False
    if not (
        actor.is_superuser if required == "evaluation:run" else {"*", required} & set(member.permissions)
    ):
        return False
    if (
        not token
        or token.role != "caregiver"
        or token.user_id != actor_id
        or token.household_id != job.household_id
    ):
        return False
    if token.created_at + timedelta(seconds=settings.session_lifetime_seconds) <= now():
        return False
    if job.media_id:
        media = db.get(Media, job.media_id)
        if (
            not media
            or media.deleted_at
            or media.household_id != job.household_id
            or media.purpose != "instructional_source"
        ):
            return False
    return True


def _locked(db, identifier):
    snapshot = db.get(Job, identifier)
    if not snapshot or snapshot.kind not in WORK_KINDS:
        return None, None
    from .lifecycle import acquire_household_barrier

    acquire_household_barrier(db, snapshot.household_id)
    # Household -> request -> job, shared by enqueue/cancel/reconcile.
    db.scalar(select(Household).where(Household.id == snapshot.household_id).with_for_update())
    resource = db.scalar(select(Item).where(Item.id == snapshot.resource_id).with_for_update())
    job = db.scalar(
        select(Job).where(Job.id == identifier).with_for_update().execution_options(populate_existing=True)
    )
    return job, resource


def _generation_evidence(db, job, resource):
    from .integrations.canonical import has_indexing_grant, projection
    from .integrations.types import EvidenceBundle

    evidence = []
    for identifier in resource.payload["content_version_ids"]:
        row = db.get(ContentVersion, identifier)
        if not row or row.household_id != job.household_id or not has_indexing_grant(db, row):
            raise ValueError("Source is no longer approved for instructional processing.")
        item = projection(row)[0]
        if item.domain != resource.payload["domain"]:
            raise ValueError("Source belongs to another coach.")
        evidence.append(item)
    return EvidenceBundle(evidence=evidence, mode="live", baseline="canonical", status="ready")


@scoped_job("operations")
@processing_barrier("job")
def run_catalog_work(settings, operation_id, *, generator=None, integration_settings=None):
    from .jobs import transaction
    from .storage import media_store

    config = integration_settings or IntegrationSettings()
    with transaction(settings) as db:
        job, resource = _locked(db, operation_id)
        if not job or job.status != "queued" or (job.lease_until and job.lease_until > now()):
            return "not_claimed"
        if not _guard(db, settings, job, resource):
            job.status, job.generation = "canceled", uid()
            return "canceled"
        if job.kind == "learner_projection":
            from .integrations.learner_projection import require_local_graph

            try:
                require_local_graph(config)
            except ProviderUnavailable:
                job.status = "disabled"
                job.error = "Local learner graph projection is disabled. No external request ran."
                return "disabled"
            db.add(
                Item(
                    household_id=job.household_id,
                    child_id=job.child_id,
                    kind="learner_projection_receipt",
                    title="Local projection attempt",
                    status="pending",
                    payload={"operation_id": job.id},
                )
            )
        if (
            job.kind in {"catalog_generation", "catalog_evaluation"}
            and not generator
            and not (config.catalog_external_enabled and config.openai_api_key and config.generation_model)
        ):
            job.status = "disabled"
            job.error = "External generation is disabled or unconfigured; no provider call ran."
            return "disabled"
        job.status, job.generation, job.lease_until = "processing", uid(), now() + timedelta(seconds=330)
        job.attempts += 1
        generation, kind, payload = job.generation, job.kind, dict(resource.payload)
        media_key = db.get(Media, job.media_id).key if job.media_id else None
        bundle = _generation_evidence(db, job, resource) if kind == "catalog_generation" else None
    try:
        if kind == "catalog_evaluation":
            from evals.run import run_live_suite

            from .integrations.canonical import allowed_rows, canonical_loader, has_indexing_grant
            from .integrations.runtime import live_components

            with transaction(settings) as db:
                current, resource = _locked(db, operation_id)
                principal = SimpleNamespace(
                    household_id=current.household_id, role="caregiver", child_id=None, demo=False
                )
                eligible = {
                    row.canonical_id
                    for domain in ["soccer", "reading"]
                    for row in allowed_rows(db, principal, domain)
                    if has_indexing_grant(db, row) and row.indexing_status == "ready"
                }

                def guard():
                    db.expire_all()
                    current = db.get(Job, operation_id)
                    if (
                        current.generation != generation
                        or current.status != "processing"
                        or not _guard(db, settings, current, db.get(Item, current.resource_id))
                    ):
                        raise ValueError("Evaluation authorization changed.")
                    current.lease_until = now() + timedelta(seconds=330)
                    db.commit()

                with live_components(config, canonical_loader(db, principal)) as (service, provider):
                    report = run_live_suite(
                        service,
                        provider,
                        authorized=True,
                        eligible_ids=eligible,
                        output_dir=settings.media_root / ".evaluations",
                        guard=guard,
                    )
                output = {
                    "run_id": report["run_id"],
                    "execution_mode": report["execution_mode"],
                    "cases": len(report["results"]),
                    "live_quality_verified": False,
                }
        elif kind == "learner_projection":
            from neo4j import GraphDatabase

            from .integrations.learner_projection import learner_projection
            from .integrations.stores import Neo4jGraph
            from .integrations.types import Scope

            with transaction(settings) as db:
                current, resource = _locked(db, operation_id)
                if not _guard(db, settings, current, resource) or current.generation != generation:
                    return "superseded"
                nodes, edges = learner_projection(db, current.household_id, current.child_id)
                household_id = current.household_id
                child_id = current.child_id
            with GraphDatabase.driver(
                config.neo4j_uri, auth=(config.neo4j_user, config.neo4j_password)
            ) as driver:
                graph = Neo4jGraph(driver, database=config.neo4j_database)
                graph.replace_learner_projection(
                    Scope(
                        domain="soccer",
                        visibility="household",
                        household_id=household_id,
                        embedding_space="local-reference-only",
                    ),
                    child_id,
                    nodes,
                    edges,
                )
            output = {
                "node_count": len(nodes),
                "relationship_count": len(edges),
                "private_text_projected": False,
            }
        elif kind == "source_import":
            root = Path(settings.media_root) / ".imports"
            root.mkdir(mode=0o700, parents=True, exist_ok=True)
            with (
                media_store(settings).materialize(media_key) as path,
                tempfile.TemporaryDirectory(prefix="source-", dir=root) as temporary,
            ):
                output_path = Path(temporary) / "result.json"
                process = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "curious_relay.integrations.import_process",
                        "--input",
                        str(path),
                        "--output",
                        str(output_path),
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=120,
                    check=False,
                )
                if process.returncode or not output_path.is_file() or output_path.stat().st_size > 4_000_000:
                    raise ValueError(
                        "Bounded local extraction failed or exceeded the supported source limit."
                    )
                output = json.loads(output_path.read_text())

        else:
            from .integrations.explanations import generate_grounded_response
            from .integrations.providers import OpenAIGenerationProvider
            from .integrations.types import PayloadPolicy

            provider = generator or OpenAIGenerationProvider(
                api_key=config.openai_api_key, model=config.generation_model
            )
            output = generate_grounded_response(
                provider,
                bundle,
                PayloadPolicy(
                    data_classes={"public_catalog"}, external_enabled=True, purpose="catalog_explanation"
                ),
            )
        with transaction(settings) as db:
            job, resource = _locked(db, operation_id)
            if (
                not job
                or job.status != "processing"
                or job.generation != generation
                or not job.lease_until
                or job.lease_until <= now()
            ):
                return "superseded"
            if not _guard(db, settings, job, resource):
                job.status, job.generation, job.result = "canceled", uid(), {}
                return "canceled"
            if kind in {"learner_projection", "catalog_evaluation"}:
                job.result = job.result | output
            elif kind == "source_import":
                from .api_catalog import AuthorInput, create_version

                state = usage_state(db, job.household_id)
                if (
                    state["used"]["characters_per_day"] + len(output["text"])
                    > state["limits"]["characters_per_day"]
                ):
                    raise ValueError("Extracted source exceeds household daily character quota.")
                row = create_version(
                    db,
                    job.household_id,
                    AuthorInput(
                        kind="source",
                        title=payload["title"],
                        payload=payload["manifest"] | {"text": output["text"], "media_id": job.media_id},
                    ),
                )
                job.result = job.result | {
                    "content_version_id": row.id,
                    "extraction_limits": output.get("extraction_limits", {}),
                }
                for reservation in db.scalars(
                    select(Item).where(
                        Item.household_id == job.household_id, Item.kind == "ai_usage_reservation"
                    )
                ):
                    if reservation.payload.get("operation_id") == job.id:
                        reservation.payload = reservation.payload | {"characters": len(output["text"])}
            else:
                fresh = _generation_evidence(db, job, resource)
                from .integrations.explanations import validate_grounded_response

                validate_grounded_response({"statements": output["statements"]}, fresh)
                job.result = job.result | output
            job.status, job.lease_until, resource.status = "review_ready", None, "review_ready"
            return "review_ready"
    except (ValueError, KeyError, TypeError, IntegrationError, OSError, subprocess.TimeoutExpired) as error:
        with transaction(settings) as db:
            job, resource = _locked(db, operation_id)
            if not job or job.generation != generation or job.status != "processing":
                return "superseded"
            retryable = isinstance(
                error, (IntegrationError, OSError, subprocess.TimeoutExpired)
            ) and not isinstance(error, ProviderUnavailable)
            job.status = "queued" if retryable and job.attempts < 3 else "failed"
            job.generation, job.lease_until = uid(), None
            job.error = (
                "Instructional processing did not finish. "
                "Review source permissions, limits, and configuration."
            )
            if job.status == "queued":
                job.lease_until = now() + timedelta(seconds=5 * job.attempts)
                db.add(Outbox(household_id=job.household_id, kind="catalog_work", resource_id=job.id))
                return "retry"
            return "failed"


def dispatch_catalog_work(db, event, queue):
    if event.kind == "learning_projection":
        from .models.identity import ChildProfile

        profile = db.get(ChildProfile, event.resource_id)
        if (
            not profile
            or profile.household_id != event.household_id
            or event.payload.get("household_id") != event.household_id
        ):
            event.dispatched_at = now()
            return True
        resource = Item(
            household_id=event.household_id,
            child_id=event.resource_id,
            kind="learner_projection_request",
            title="Local learning reference update",
            status="queued",
            payload={},
        )
        db.add(resource)
        db.flush()
        job = Job(
            household_id=event.household_id,
            child_id=event.resource_id,
            kind="learner_projection",
            resource_id=resource.id,
            result={},
        )
        from .integrations.learner_projection import require_local_graph

        try:
            require_local_graph(IntegrationSettings())
        except ProviderUnavailable:
            job.status = "disabled"
            job.error = "Local learner projection is disabled. No derived-store request ran."
        db.add(job)
        db.flush()
    else:
        job = db.get(Job, event.resource_id)
    if job and job.household_id == event.household_id and job.status == "queued":
        if job.lease_until and job.lease_until > now():
            return False
        try:
            with db.begin_nested():
                queue.tasks[WORK_TASK_NAME].configure(
                    connection=db.connection().connection.driver_connection,
                    queueing_lock="catalog-work:" + job.id,
                ).defer(operation_id=job.id)
        except procrastinate.exceptions.AlreadyEnqueued:
            pass
    event.dispatched_at = now()
    return True


def reconcile_catalog_work(settings):
    from .jobs import transaction

    count = 0
    with transaction(settings) as db:
        ids = list(
            db.scalars(
                select(Job.id)
                .where(Job.kind.in_(WORK_KINDS), Job.status.in_(["queued", "processing"]))
                .limit(500)
            )
        )
    for identifier in ids:
        with transaction(settings) as db:
            job, resource = _locked(db, identifier)
            if not job or job.status not in {"queued", "processing"}:
                continue
            if not _guard(db, settings, job, resource):
                job.status, job.generation, job.lease_until = "canceled", uid(), None
                count += 1
                continue
            if job.lease_until and job.lease_until > now():
                continue
            if job.status == "processing":
                job.status = "queued" if job.attempts < 3 else "failed"
                job.generation, job.lease_until = uid(), None
                count += 1
            if job.status != "queued" or db.scalar(
                select(Outbox.id).where(
                    Outbox.kind == "catalog_work",
                    Outbox.resource_id == job.id,
                    Outbox.dispatched_at.is_(None),
                )
            ):
                continue
            history = delivery_history(db, WORK_TASK_NAME, "operation_id", job.id)
            if any(status in {"todo", "doing"} for status in history):
                continue
            if delivery_is_terminal_failure(history):
                job.status, job.generation = "failed", uid()
            else:
                db.add(Outbox(household_id=job.household_id, kind="catalog_work", resource_id=job.id))
            count += 1
    return count
