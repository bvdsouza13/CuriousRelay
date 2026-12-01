"""Fenced planning. No caregiver write tools are available to a decision provider."""

import re
import time
from contextlib import contextmanager
from datetime import datetime, timedelta

import procrastinate
from fastapi import HTTPException
from langgraph.types import Command
from langsmith import tracing_context
from pydantic import TypeAdapter
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import OperationalError

from ..api_common import capability
from ..db import TenantSession
from ..integrations.workflows import open_postgres_checkpointer
from ..jobs import postgres_dsn, transaction
from ..lifecycle import acquire_household_barrier
from ..models.application import ContentVersion, Item, Outbox, ReadingSession, now
from ..models.identity import Household
from ..supervisor_service import (
    allowed_domains,
    enqueue,
    observed,
    request_constraints,
    validate_bundle,
    view,
)
from .specialist_services import propose_specialist
from .supervisor import build_supervisor_graph
from .supervisor_provider import RulesSupervisorProvider, SupervisorProviderError, get_supervisor_provider
from .supervisor_schemas import Delegation, SpecialistResult, SupervisorDecision, SupervisorRequest
from .worker import current_principal

TASK = "curious_relay.plan_supervisor"


class Fenced(Exception):
    pass


class Services:
    def __init__(self, settings, engine, household_id, run_id, revision):
        self.settings = settings
        self.engine = engine
        self.household_id = household_id
        self.run_id = run_id
        self.revision = revision

    @contextmanager
    def session(self):
        with (
            TenantSession(
                self.engine, info={"household_id": self.household_id}, expire_on_commit=False
            ) as db,
            db.begin(),
        ):
            yield db

    def load(self, db):
        acquire_household_barrier(db, self.household_id)
        db.scalar(select(Household).where(Household.id == self.household_id).with_for_update())
        row = db.scalar(
            select(Item).where(
                Item.household_id == self.household_id,
                Item.id == self.run_id,
                Item.kind == "supervisor_workflow",
            )
        )
        if not row or row.status not in {"running", "queued"} or row.payload.get("revision") != self.revision:
            raise Fenced()
        p = current_principal(db, self.settings, self.household_id, row.payload["session_id"])
        if not p:
            raise ValueError("Session expired")
        db.refresh(row, with_for_update=True)
        if row.status not in {"running", "queued"} or row.payload.get("revision") != self.revision:
            raise Fenced()
        if not self.settings.supervisor_enabled or view(row)["status"] == "expired":
            raise ValueError("Plan unavailable")
        capability(p, "manage_settings")
        capability(p, "approve_content")
        if row.payload["deadline"] and datetime.fromisoformat(row.payload["deadline"]) <= now():
            raise ValueError("Revision deadline")
        return row, p, allowed_domains(db, p, row, self.settings)

    def transition(self, phase, provider):
        with self.session() as db:
            row, p, allowed = self.load(db)
            data = dict(row.payload)
            if data["phase"] != phase:
                return data["phase"]
            if phase == "authorize":
                request, excluded, _ = request_constraints(
                    SupervisorRequest.model_validate(data["request"]), data["turns"]
                )
                data["constraints"] = request.model_dump(mode="json")
                data["excluded_equipment"] = sorted(excluded)
                row.status = "running"
                data.update(deadline=(now() + timedelta(seconds=120)).isoformat(), phase="decide")
            elif phase == "decide":
                if data["decisions"] >= 4:
                    data["phase"] = "validate"
                else:
                    data["decisions"] += 1
                    ctx = {
                        **{k: data["constraints"].get(k) for k in ("minutes", "space", "equipment")},
                        "goal": data["goal"],
                        "turns": [t["text"] for t in data["turns"]],
                        "requested_domains": [
                            d for d in (data["request"].get("domains") or []) if d in allowed
                        ],
                        "allowed_specialists": allowed,
                        "remaining_calls": 6 - data["calls"],
                        "observations": [
                            dict(
                                specialist=o["specialist"],
                                status=o["status"],
                                candidate_ids=[c["id"] for c in o["candidates"]],
                                candidates=[
                                    {k: c[k] for k in ("id", "estimated_minutes", "duration_kind")}
                                    for c in o["candidates"]
                                ],
                            )
                            for o in data["observations"]
                            if o["specialist"] in allowed
                        ],
                    }
            elif phase == "delegate":
                task = data["queue"][0]
                if task["specialist"] not in allowed:
                    raise ValueError("Unavailable specialist")
                receipt = db.scalar(
                    select(Item).where(
                        Item.kind == "supervisor_step",
                        Item.household_id == self.household_id,
                        Item.payload["run_id"].as_string() == self.run_id,
                        Item.payload["revision"].as_integer() == self.revision,
                        Item.payload["task_id"].as_string() == task["task_id"],
                    )
                )
                if not receipt:
                    try:
                        with db.begin_nested():
                            result = propose_specialist(db, p, row.child_id, Delegation.model_validate(task))
                    except (ValueError, HTTPException):
                        result = SpecialistResult(
                            task_id=task["task_id"], status="failed", reason_codes=["unavailable"]
                        )
                    if data["excluded_equipment"]:
                        result.candidates = [
                            c
                            for c in result.candidates
                            if not set(c.equipment or []).intersection(data["excluded_equipment"])
                        ]
                        if result.status == "ready" and not result.candidates:
                            result.status = "empty"
                            result.reason_codes = ["no_eligible_sources"]
                    refs = set(data["source_refs"])
                    for candidate in result.candidates:
                        refs.add(candidate.source_id)
                        if candidate.source_kind == "reading_session":
                            session = db.get(ReadingSession, candidate.source_id)
                            refs.add(session.passage_id)
                            passage = db.scalar(
                                select(ContentVersion.id).where(
                                    ContentVersion.household_id == self.household_id,
                                    ContentVersion.canonical_id == session.passage_id,
                                    ContentVersion.version == session.passage_version,
                                )
                            )
                            if passage:
                                refs.add(passage)
                        elif candidate.source_kind != "routine":
                            content = db.get(ContentVersion, candidate.source_id)
                            if content:
                                refs.add(content.canonical_id)
                    data["source_refs"] = sorted(refs)
                    payload = dict(
                        run_id=row.id,
                        revision=self.revision,
                        task_id=task["task_id"],
                        result=result.model_dump(mode="json"),
                    )
                    db.add(
                        Item(
                            household_id=self.household_id,
                            child_id=row.child_id,
                            kind="supervisor_step",
                            title="Specialist result",
                            status="complete",
                            payload=payload,
                        )
                    )
                data["phase"] = "observe"
            elif phase == "observe":
                task, *rest = data["queue"]
                receipt = db.scalar(
                    select(Item).where(
                        Item.kind == "supervisor_step",
                        Item.household_id == self.household_id,
                        Item.payload["run_id"].as_string() == row.id,
                        Item.payload["revision"].as_integer() == self.revision,
                        Item.payload["task_id"].as_string() == task["task_id"],
                    )
                )
                result = receipt.payload["result"] | {"specialist": task["specialist"]}
                data.update(
                    observations=[*data["observations"], result],
                    trace=[
                        *data["trace"],
                        dict(kind="delegate", specialist=task["specialist"], status=result["status"]),
                    ],
                    queue=rest,
                    phase="delegate" if rest else "decide",
                )
            elif phase == "validate":
                candidates = observed(data)
                chosen = data["selected"]
                words = set(
                    re.findall(
                        r"\w+", " ".join([data["goal"], *(t["text"] for t in data["turns"])]).casefold()
                    )
                )
                picked = (
                    [next(c for c in candidates if c.id == i) for i in chosen]
                    if chosen is not None
                    else [
                        max(
                            (c for c in candidates if c.domain == domain),
                            key=lambda c: len(words.intersection(re.findall(r"\w+", c.title.casefold()))),
                        )
                        for domain in dict.fromkeys(c.domain for c in candidates)
                    ]
                )
                daily = [c.id for c in picked if c.domain in {"reading", "soccer", "routines"}]
                effects = [dict(kind="save_daily_plan", candidate_ids=daily)] if daily else []
                for c in picked:
                    if c.domain in {"social", "discoveries"}:
                        effects.append(
                            dict(
                                kind="create_story_draft"
                                if c.domain == "social"
                                else "create_discovery_draft",
                                candidate_id=c.id,
                            )
                        )
                if len(effects) > 6:
                    raise ValueError("Effect limit")
                preview = validate_bundle(db, p, row, dict(effects=effects, revision=self.revision))
                data.update(preview=preview, phase="parent_review")
            row.payload = data
        if phase != "decide" or data["phase"] != "decide":
            return data["phase"]
        timeout = min(30, (datetime.fromisoformat(data["deadline"]) - now()).total_seconds())
        started = time.monotonic()
        chosen_provider = provider
        if data.get("fallback"):
            chosen_provider = RulesSupervisorProvider()
        failed_usage = {}
        try:
            decision = chosen_provider.decide(ctx, timeout=timeout)
        except SupervisorProviderError:
            if chosen_provider.mode == "rules":
                raise
            failed_usage = getattr(chosen_provider, "last_usage", {})
            chosen_provider = RulesSupervisorProvider()
            decision = chosen_provider.decide(ctx, timeout=timeout - (time.monotonic() - started))
        if time.monotonic() - started > timeout:
            raise ValueError("Provider deadline")
        decision = TypeAdapter(SupervisorDecision).validate_python(decision)
        with self.session() as db:
            row, p, allowed = self.load(db)
            data = dict(row.payload)
            usage = getattr(chosen_provider, "last_usage", {})
            for key, limit in (("input_tokens", 6000), ("output_tokens", 1000)):
                tokens = usage.get(key, 0) + failed_usage.get(key, 0)
                if type(tokens) is not int or not 0 <= tokens <= limit:
                    raise ValueError("Per-call token budget")
                data[key] += tokens
            data.update(
                mode=chosen_provider.mode,
                fallback=chosen_provider is not provider,
            )
            if data["input_tokens"] > 24000 or data["output_tokens"] > 4000:
                raise ValueError("Token budget")
            if decision.kind == "delegate":
                start = data["calls"]
                if start + len(decision.delegations) > 6:
                    raise ValueError("Tool limit")
                batch = []
                for index, task in enumerate(decision.delegations, start + 1):
                    if task.specialist not in allowed:
                        raise ValueError("Unavailable specialist")
                    args = task.model_dump(mode="json")
                    for key in ("equipment", "space", "grade", "minutes"):
                        if data["constraints"].get(key) is not None:
                            args[key] = data["constraints"][key]
                    batch.append(args | {"task_id": f"tool-{index}"})
                data.update(queue=batch, calls=start + len(batch), phase="delegate")
            elif decision.kind == "clarify":
                data.update(question=decision.question, phase="clarify")
            else:
                ids = decision.candidate_ids
                if ids is not None and (
                    len(ids) != len(set(ids)) or set(ids) - {c.id for c in observed(data)}
                ):
                    raise ValueError("Unknown candidate")
                data.update(selected=ids, phase="validate")
            row.payload = data
            return data["phase"]


def run_supervisor(settings, household_id, run_id, revision, *, provider=None):
    engine = create_engine(settings.database_url, hide_parameters=True)
    svc = Services(settings, engine, household_id, run_id, revision)
    try:
        with svc.session() as db:
            row = db.get(Item, run_id)
            if (
                not row
                or row.household_id != household_id
                or row.kind != "supervisor_workflow"
                or row.payload.get("revision") != revision
                or row.status not in {"queued", "running"}
            ):
                return
        with (
            open_postgres_checkpointer(postgres_dsn(settings), household_id=household_id) as saver,
            engine.connect().execution_options(isolation_level="AUTOCOMMIT") as lease,
            tracing_context(enabled=False),
        ):
            if not lease.scalar(
                text("SELECT pg_try_advisory_lock(hashtextextended(:key,43))"),
                {"key": household_id + ":" + run_id},
            ):
                return
            graph = build_supervisor_graph(svc, provider or get_supervisor_provider(settings), saver)
            config = {"configurable": {"thread_id": run_id}, "recursion_limit": 32}
            state = graph.get_state(config)
            if state.interrupts and state.values.get("revision") != revision:
                graph.invoke(Command(resume=True), config)
            if not state.interrupts or state.values.get("revision") != revision:
                graph.invoke({"run_id": run_id, "revision": revision, "route": "authorize"}, config)
            with svc.session() as db:
                row, _, _ = svc.load(db)
                pause = row.payload["phase"]
                if pause not in {"parent_review", "clarify"} or not graph.get_state(config).interrupts:
                    raise ValueError("Missing parent checkpoint")
                row.status = "awaiting_review" if pause == "parent_review" else "awaiting_input"
    except Fenced:
        pass
    except (ValueError, HTTPException, StopIteration):
        with svc.session() as db:
            row = db.scalar(
                select(Item).where(Item.id == run_id, Item.household_id == household_id).with_for_update()
            )
            if row and row.status in {"queued", "running"} and row.payload.get("revision") == revision:
                row.status = "expiry_pending" if view(row)["status"] == "expired" else "failed"
                row.payload = {**row.payload, "error": "Planning is unavailable. Start a new request."}
    finally:
        engine.dispose()


def register_supervisor_task(queue, settings):
    @queue.task(
        name=TASK,
        queue="agents",
        retry=procrastinate.RetryStrategy(max_attempts=3, wait=5, retry_exceptions={OperationalError}),
    )
    def run(household_id: str, run_id: str, revision: int):
        run_supervisor(settings, household_id, run_id, revision)


def dispatch_supervisor(db, event, queue):
    row = db.get(Item, event.resource_id)
    if (
        row
        and row.household_id == event.household_id
        and row.status in {"queued", "running"}
        and row.payload["revision"] == event.payload["revision"]
    ):
        try:
            with db.begin_nested():
                queue.tasks[TASK].configure(
                    connection=db.connection().connection.driver_connection,
                    queueing_lock=f"supervisor:{row.id}:{row.payload['revision']}",
                ).defer(household_id=row.household_id, run_id=row.id, revision=row.payload["revision"])
        except procrastinate.exceptions.AlreadyEnqueued:
            pass
    event.dispatched_at = now()
    return True


def reconcile_supervisors(settings):
    repaired = 0
    with transaction(settings) as db:
        rows = db.scalars(
            select(Item)
            .where(Item.kind == "supervisor_workflow", Item.status.in_(["queued", "running"]))
            .order_by(Item.created_at)
            .limit(500)
            .with_for_update(skip_locked=True)
        )
        for row in rows:
            if view(row)["status"] == "expired" or not settings.supervisor_enabled:
                row.status = "expiry_pending" if view(row)["status"] == "expired" else "failed"
                repaired += 1
                continue
            pending = db.scalar(
                select(Outbox.id).where(
                    Outbox.kind == "supervisor_plan",
                    Outbox.resource_id == row.id,
                    Outbox.household_id == row.household_id,
                    Outbox.dispatched_at.is_(None),
                )
            )
            if pending:
                continue
            if db.scalar(text("SELECT to_regclass('procrastinate_jobs')")) and db.scalar(
                text("""
                SELECT EXISTS (SELECT FROM procrastinate_jobs WHERE task_name=:task AND args->>'run_id'=:id
                AND args->>'revision'=:revision AND status IN ('todo','doing'))"""),
                dict(task=TASK, id=row.id, revision=str(row.payload["revision"])),
            ):
                continue
            enqueue(db, row)
            repaired += 1
    return repaired
