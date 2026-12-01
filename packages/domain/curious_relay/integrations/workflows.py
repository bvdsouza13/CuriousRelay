"""Bounded reference-only graphs; authoritative authorization/writes are supplied by application services."""

from contextlib import contextmanager
from datetime import datetime
from typing import TypedDict

import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt


class CoachState(TypedDict, total=False):
    request_id: str
    evidence_ids: list[str]
    status: str
    response_id: str | None


def build_coach_workflow(service, authorize, load_request, present, *, checkpointer=None):
    """load_request revalidates current permission/constraints; present persists a validated response.

    The callback may generate from approved evidence through a configured adapter. It must validate citations,
    constraints and support before returning its canonical response ID. Raw text stays outside checkpoints.
    """

    def auth(state):
        authorize(state)
        return {"status": "authorized"}

    def retrieve(state):
        request = load_request(state)
        bundle = service.retrieve(request)
        # Application callback performs bounded explanation/feedback and validates before presentation.
        authorize(state)
        response_id = present(bundle)
        return {
            "evidence_ids": [item.chunk_id for item in bundle.evidence],
            "response_id": response_id,
            "status": bundle.status,
        }

    graph = StateGraph(CoachState)
    graph.add_node("authorize", auth)
    graph.add_node("retrieve_validate_present", retrieve)
    graph.add_edge(START, "authorize")
    graph.add_edge("authorize", "retrieve_validate_present")
    graph.add_edge("retrieve_validate_present", END)
    return graph.compile(checkpointer=checkpointer)


class PublicationState(TypedDict, total=False):
    request_id: str
    content_version_id: str
    payload_hash: str
    status: str


def build_publication_workflow(authorize, validate, approve_and_publish, *, checkpointer, reject=None):
    def prepare(state):
        authorize(state)
        validate(state)
        return {"status": "awaiting_review"}

    def review(state):
        decision = interrupt(
            {"content_version_id": state["content_version_id"], "payload_hash": state["payload_hash"]}
        )
        authorize(state)  # Resume permission is never inferred from the original run.
        validate(state)
        if not isinstance(decision, dict) or decision.get("payload_hash") != state["payload_hash"]:
            raise ValueError("approval payload does not match the reviewed version")
        if decision.get("approved") is not True:
            if reject is not None:
                reject(state)
            return {"status": "rejected"}
        # Must atomically recheck current hash/permission and publish with a stable idempotency key.
        approve_and_publish(state)
        return {"status": "published"}

    graph = StateGraph(PublicationState)
    graph.add_node("prepare", prepare)
    graph.add_node("review", review)
    graph.add_edge(START, "prepare")
    graph.add_edge("prepare", "review")
    graph.add_edge("review", END)
    return graph.compile(checkpointer=checkpointer)


@contextmanager
def open_postgres_checkpointer(dsn: str, *, household_id: str | None = None, migrate: bool = False):
    """Use dedicated workflow schema, separate from canonical application tables. No sensitive traces."""
    with psycopg.connect(dsn, autocommit=True, prepare_threshold=0) as connection:
        connection.execute("SET lock_timeout TO '5s'")
        connection.execute("SET statement_timeout TO '15s'")
        initialized = connection.execute(
            "SELECT to_regclass('relay_workflows.checkpoint_writes')"
        ).fetchone()[0]
        if migrate or not initialized:
            connection.execute("CREATE SCHEMA IF NOT EXISTS relay_workflows")
        connection.execute("SET search_path TO relay_workflows, public")
        saver = PostgresSaver(connection)
        if migrate or not initialized:
            saver.setup()
        from ..worker_scope import current_household

        household_id = household_id or current_household.get()
        if household_id:
            # Dedicated non-pooled connection, closed at exit. The saver uses
            # autocommit and can open many transactions over one workflow.
            connection.execute("SELECT set_config('relay.household_id', %s, false)", (household_id,))
        yield saver


def cleanup_expired_threads(saver, deadlines: list[tuple[str, datetime]], now: datetime) -> list[str]:
    """Scheduler obtains authorized coach/publication expirations from canonical thread records.

    Suggested policies: inactive coach 7 days; pending publication 30 days. Audit lives separately.
    Mark each thread inaccessible before deletion; keep failed deletes retryable in canonical job records.
    """
    if now.tzinfo is None:
        raise ValueError("timezone-aware current time required")
    deleted = []
    for thread_id, deadline in deadlines:
        if deadline.tzinfo is None:
            raise ValueError("timezone-aware expiry required")
        if deadline <= now:
            saver.delete_thread(thread_id)
            deleted.append(thread_id)
    return deleted


def cleanup_workflow_state(settings):
    from datetime import timedelta

    from sqlalchemy import select

    from curious_relay.jobs import postgres_dsn, transaction
    from curious_relay.models.application import Item, now
    from curious_relay.worker_scope import current_household

    deadlines = []
    with transaction(settings) as db:
        rows = db.scalars(
            select(Item)
            .where(
                Item.kind.in_(
                    ["coach_workflow", "publication_workflow", "experience_workflow", "supervisor_workflow"]
                ),
                Item.status.not_in(["expired", "deleted"]),
            )
            .limit(500)
            .with_for_update(skip_locked=True)
        )
        for row in rows:
            days = {
                "coach_workflow": 7,
                "publication_workflow": 30,
                "experience_workflow": 1,
                "supervisor_workflow": 1,
            }[row.kind]
            fallback = row.created_at + timedelta(days=days)
            try:
                deadline = datetime.fromisoformat(row.payload.get("expires_at", fallback.isoformat()))
            except (TypeError, ValueError):
                deadline = fallback
            if deadline.tzinfo is None:
                deadline = fallback
            if deadline <= now():
                row.status = "expiry_pending"
                deadlines.append((row.id, deadline))
    if not deadlines:
        return 0
    with open_postgres_checkpointer(postgres_dsn(settings), household_id=current_household.get()) as saver:
        deleted = cleanup_expired_threads(saver, deadlines, now())
    with transaction(settings) as db:
        for identifier in deleted:
            row = db.get(Item, identifier)
            if row and row.status == "expiry_pending":
                row.status = "expired"
                if row.kind in {"experience_workflow", "supervisor_workflow"}:
                    row.payload = {
                        key: row.payload[key]
                        for key in ("workflow_kind", "request_key", "request_hash", "expires_at")
                        if key in row.payload
                    }
                if row.kind == "supervisor_workflow":
                    steps = db.scalars(
                        select(Item)
                        .where(
                            Item.household_id == row.household_id,
                            Item.kind == "supervisor_step",
                            Item.payload["run_id"].as_string() == row.id,
                        )
                        .with_for_update()
                    )
                    for step in steps:
                        step.status, step.payload = "expired", {"run_id": row.id}
    return len(deleted)
