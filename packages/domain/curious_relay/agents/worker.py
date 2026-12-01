"""Only opaque proposal/household IDs enter the durable job queue."""

from datetime import timedelta

import procrastinate
from fastapi import HTTPException
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import OperationalError

from ..auth import Principal
from ..db import TenantSession
from ..models.agents import ProposalRecord
from ..models.application import Outbox, now
from ..models.identity import AccessToken, Caregiver, Household, Membership
from .provider import configured_provider
from .schemas import AgentRequest
from .tools import scope

TASK = "curious_relay.plan_proposal"


def register_agent_task(queue, settings):
    @queue.task(
        name=TASK,
        queue="agents",
        retry=procrastinate.RetryStrategy(max_attempts=3, wait=5, retry_exceptions={OperationalError}),
    )
    def run(household_id: str, proposal_id: str):
        run_proposal(settings, household_id, proposal_id)


def dispatch_agent(db, event, queue):
    row = db.scalar(
        select(ProposalRecord).where(
            ProposalRecord.household_id == event.household_id, ProposalRecord.id == event.resource_id
        )
    )
    if row and row.status == "planning" and row.details.get("work") and row.expires_at > now():
        try:
            with db.begin_nested():
                queue.tasks[TASK].configure(
                    connection=db.connection().connection.driver_connection, queueing_lock="agent:" + row.id
                ).defer(household_id=row.household_id, proposal_id=row.id)
        except procrastinate.exceptions.AlreadyEnqueued:
            pass
    event.dispatched_at = now()


def current_principal(db, settings, household_id, session_id):
    token = db.scalar(
        select(AccessToken).where(
            AccessToken.id == session_id,
            AccessToken.household_id == household_id,
            AccessToken.role == "caregiver",
            AccessToken.created_at > now() - timedelta(seconds=settings.session_lifetime_seconds),
            AccessToken.last_seen_at > now() - timedelta(seconds=settings.caregiver_idle_seconds),
            AccessToken.reauthenticated_at > now() - timedelta(seconds=settings.recent_auth_seconds),
        )
    )
    if token is None:
        return None
    member = db.scalar(
        select(Membership).where(
            Membership.household_id == household_id,
            Membership.caregiver_id == token.user_id,
            Membership.active.is_(True),
        )
    )
    home = db.get(Household, household_id)
    adult = db.get(Caregiver, token.user_id)
    if not member or not home or not adult or not adult.is_active or home.demo != settings.demo:
        return None
    return Principal(
        household_id=household_id,
        caregiver_id=adult.id,
        role="caregiver",
        permissions=member.permissions,
        demo=home.demo,
    )


def run_proposal(settings, household_id, proposal_id):
    from ..api_agents import finish_plan

    engine = create_engine(settings.database_url, hide_parameters=True)
    try:
        with (
            engine.connect() as lease,
            TenantSession(engine, info={"household_id": household_id}, expire_on_commit=False) as db,
        ):
            # The independent transaction releases its advisory lock on crash or return.
            claimed = lease.scalar(
                text("SELECT pg_try_advisory_xact_lock(hashtextextended(:key, 42))"),
                {"key": household_id + ":" + proposal_id},
            )
            if not claimed:
                return
            row = db.scalar(
                select(ProposalRecord)
                .where(ProposalRecord.id == proposal_id, ProposalRecord.household_id == household_id)
                .with_for_update()
            )
            if not row or row.status != "planning" or not row.details.get("work"):
                return
            work = row.details["work"]
            try:
                principal = current_principal(db, settings, household_id, work["session_id"])
                if not principal or row.expires_at <= now():
                    raise ValueError("Request unavailable")
                scope(db, principal, row.kind, row.child_id)
                provider = configured_provider()
                if provider is None:
                    raise ValueError("Local provider unavailable")
                data = AgentRequest(
                    kind=row.kind,
                    goal=work["goal"],
                    input_refs=work["input_refs"],
                    child_id=row.child_id,
                    request_key=row.request_key,
                )
                db.commit()

                def authorized():
                    db.expire_all()
                    refreshed = current_principal(db, settings, household_id, work["session_id"])
                    if not refreshed or refreshed.permissions != principal.permissions:
                        return False
                    scope(db, refreshed, row.kind, row.child_id)
                    return True

                finish_plan(db, principal, row.id, data, provider, authorized)
            except (ValueError, HTTPException):
                db.rollback()
                row = db.scalar(
                    select(ProposalRecord)
                    .where(ProposalRecord.id == proposal_id, ProposalRecord.household_id == household_id)
                    .with_for_update()
                )
                if row and row.status == "planning":
                    row.status = "failed"
                    row.details = {k: v for k, v in row.details.items() if k != "work"}
                    row.details["explanation"] = "The local planning request is unavailable."
                    db.commit()
    finally:
        engine.dispose()


def reconcile_agent_plans(settings):
    from ..integrations.queue_recovery import delivery_history, delivery_is_terminal_failure
    from ..jobs import transaction

    repaired = 0
    with transaction(settings) as db:
        rows = db.scalars(
            select(ProposalRecord)
            .where(ProposalRecord.status == "planning")
            .order_by(ProposalRecord.created_at)
            .limit(500)
            .with_for_update(skip_locked=True)
        )
        for row in rows:
            if row.expires_at <= now():
                row.status = "expired"
            elif not row.details.get("work"):
                if now() - row.created_at < timedelta(minutes=2):
                    continue
                row.status = "failed"
            else:
                pending = db.scalar(
                    select(Outbox.id).where(
                        Outbox.household_id == row.household_id,
                        Outbox.resource_id == row.id,
                        Outbox.kind == "agent_plan",
                        Outbox.dispatched_at.is_(None),
                    )
                )
                if pending:
                    continue
                history = delivery_history(db, TASK, "proposal_id", row.id)
                if any(status in {"todo", "doing"} for status in history):
                    continue
                if not delivery_is_terminal_failure(history):
                    db.add(Outbox(household_id=row.household_id, kind="agent_plan", resource_id=row.id))
                    repaired += 1
                    continue
                row.status = "failed"
            row.details = {k: v for k, v in row.details.items() if k != "work"}
            row.details["explanation"] = "Prepare a new proposal to continue."
            repaired += 1
    return repaired
