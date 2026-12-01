"""Resume a supervisor run after real Procrastinate worker loss."""

import os
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from curious_relay.agents.supervisor_worker import TASK
from curious_relay.jobs import dispatch_outbox, initialize_queue, make_queue, recover_stalled_queue
from curious_relay.models.application import Item, Outbox, now
from sqlalchemy import select, text
from test_experience_workflows import learner, routine
from test_supervisor_review import ROOT, post_decision, queued, start
from test_supervisor_review import studio as _studio_fixture

studio = _studio_fixture


@pytest.fixture
def rules_settings(studio, monkeypatch):
    model_settings = {
        "supervisor_gguf": None,
        "supervisor_evaluated_sha256": None,
        "supervisor_python": None,
    }
    for key in model_settings:
        monkeypatch.delenv("RELAY_" + key.upper(), raising=False)
    return studio[2].model_copy(update=model_settings)


CRASHING_WORKER = """
import os
import sys

from curious_relay.agents import supervisor_worker
from curious_relay.agents.supervisor_schemas import DelegateDecision, Delegation
from curious_relay.config import Settings
from curious_relay.jobs import make_queue


class CrashAfterObservation:
    mode = "local_model"
    last_usage = {"input_tokens": 23, "output_tokens": 7}

    def decide(self, context, *, timeout):
        if context["observations"]:
            os._exit(17)
        return DelegateDecision(delegations=[Delegation(specialist="routines")])


supervisor_worker.get_supervisor_provider = lambda settings: CrashAfterObservation()
settings = Settings.model_validate_json(sys.stdin.read())
make_queue(settings).run_worker(
    queues=["agents"], concurrency=1, wait=False, install_signal_handlers=False
)
"""


def queue_jobs(db, row):
    return db.execute(
        text("""
            SELECT id, status FROM procrastinate_jobs
            WHERE task_name = :task AND args->>'run_id' = :run ORDER BY id
        """),
        {"task": TASK, "run": row["id"]},
    ).all()


def receipts(db, row):
    return db.scalars(
        select(Item).where(Item.kind == "supervisor_step", Item.payload["run_id"].as_string() == row["id"])
    ).all()


def run_queue(settings):
    make_queue(settings).run_worker(
        queues=["agents"], concurrency=1, wait=False, install_signal_handlers=False
    )


def test_real_queue_recovers_process_loss_after_committed_specialist_receipt(
    studio, db, owner, rules_settings
):
    client, headers, _ = studio
    settings = rules_settings
    child = learner(client, headers)
    approved = routine(db, owner["household_id"], child)
    row = queued(studio, child)
    initialize_queue(settings)
    assert dispatch_outbox(settings) >= 1
    [(delivery, status)] = queue_jobs(db, row)
    assert status == "todo"
    db.rollback()

    root = Path(__file__).resolve().parents[1]
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("RELAY_", "LANGCHAIN_", "LANGSMITH_"))
    }
    environment["PYTHONPATH"] = str(root / "packages" / "domain")
    stopped = subprocess.run(
        [sys.executable, "-c", CRASHING_WORKER],
        cwd=root,
        env=environment,
        input=settings.model_dump_json(),
        text=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=30,
        check=False,
    )
    assert stopped.returncode == 17, (queue_jobs(db, row), db.get(Item, row["id"]).status)
    assert queue_jobs(db, row) == [(delivery, "doing")]

    [receipt] = receipts(db, row)
    run = db.get(Item, row["id"])
    assert run.status == "running"
    assert receipt.payload["result"]["candidates"][0]["source_id"] == approved.id
    before_crash = run.payload
    assert (before_crash["decisions"], before_crash["calls"]) == (2, 1)
    assert (before_crash["input_tokens"], before_crash["output_tokens"]) == (23, 7)

    # The scheduler sees the same liveness evidence without a 90-second test delay.
    db.execute(text("UPDATE procrastinate_workers SET last_heartbeat=NOW()-INTERVAL '120 seconds'"))
    db.commit()
    recovered = recover_stalled_queue(settings)
    assert recovered == 1
    assert queue_jobs(db, row) == [(delivery, "todo")]
    run_queue(settings)

    assert queue_jobs(db, row) == [(delivery, "succeeded")]
    assert [step.id for step in receipts(db, row)] == [receipt.id]
    db.refresh(run)
    assert run.status == "awaiting_review"
    assert (run.payload["decisions"], run.payload["calls"]) == (3, 1)
    assert run.payload["observations"] == before_crash["observations"]
    assert (run.payload["input_tokens"], run.payload["output_tokens"]) == (23, 7)
    latest = client.get(f"{ROOT}/{row['id']}").json()
    assert post_decision(studio, latest).status_code == 200


def test_duplicate_outbox_delivery_is_idempotent_and_expired_work_is_fenced(
    studio, db, owner, rules_settings
):
    client, headers, _ = studio
    settings = rules_settings
    child = learner(client, headers)
    routine(db, owner["household_id"], child)
    row = queued(studio, child)
    replay = start(studio, child)
    assert replay.status_code == 202 and replay.json()["id"] == row["id"]
    expired = queued(studio, child, key="expires-before-worker")
    db.add(
        Outbox(
            kind="supervisor_plan",
            household_id=owner["household_id"],
            resource_id=row["id"],
            payload={"revision": row["revision"]},
        )
    )
    db.commit()
    initialize_queue(settings)
    assert dispatch_outbox(settings) >= 3
    assert dispatch_outbox(settings) == 0
    [(delivery, status)] = queue_jobs(db, row)
    assert status == "todo"

    stale = db.get(Item, expired["id"])
    stale.payload = stale.payload | {"expires_at": (now() - timedelta(seconds=1)).isoformat()}
    db.commit()
    run_queue(settings)
    run_queue(settings)

    assert queue_jobs(db, row) == [(delivery, "succeeded")]
    [receipt] = receipts(db, row)
    assert receipt.payload["result"]["status"] == "ready"
    learned = client.get(f"{ROOT}/{row['id']}").json()
    assert (learned["mode"], learned["status"]) == ("rules", "awaiting_review")
    assert client.get(f"{ROOT}/{expired['id']}").json()["status"] == "expired"
    assert receipts(db, expired) == []
    assert db.scalars(select(Item).where(Item.kind == "daily_plan")).all() == []
