"""Controlled model decisions; real queue worker, permissions, graph and database."""

from contextlib import contextmanager
from threading import Event, Thread

from curious_relay.agents.supervisor_provider import RulesSupervisorProvider
from curious_relay.agents.supervisor_schemas import FinishDecision
from curious_relay.agents.supervisor_worker import run_supervisor
from curious_relay.models.application import Item
from sqlalchemy import select
from sqlalchemy.orm import Session


class BrowserReasoning(RulesSupervisorProvider):
    def decide(self, context, *, timeout=30):
        if context.get("observations"):
            return FinishDecision()
        return super().decide(context, timeout=timeout)


@contextmanager
def supervisor_worker(settings, engine):
    stop = Event()
    provider = BrowserReasoning()

    def poll():
        while not stop.wait(0.15):
            with Session(engine) as db:
                ready = [
                    (row.household_id, row.id, row.payload["revision"])
                    for row in db.scalars(
                        select(Item)
                        .where(Item.kind == "supervisor_workflow", Item.status == "queued")
                        .limit(10)
                    )
                ]
            for household_id, run_id, revision in ready:
                run_supervisor(settings, household_id, run_id, revision, provider=provider)

    worker = Thread(target=poll, name="synthetic-supervisor-worker", daemon=True)
    worker.start()
    try:
        yield
    finally:
        stop.set()
        worker.join(timeout=5)
