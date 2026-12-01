# ruff: noqa: F811 -- imported pytest fixtures are injected by parameter name.

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from curious_relay.agents.supervisor_provider import RulesSupervisorProvider
from curious_relay.agents.supervisor_worker import run_supervisor
from curious_relay.integrations.workflows import open_postgres_checkpointer
from curious_relay.jobs import postgres_dsn
from curious_relay.models.application import Item
from curious_relay.models.identity import Household
from sqlalchemy import select
from test_supervisor_review import studio  # noqa: F401


def test_run_restart_review_and_message(authenticated, settings, db, owner):
    client, headers = authenticated
    settings.supervisor_enabled = True
    child = client.post("/api/children", headers=headers, json={"display_name": "Learner"}).json()["id"]
    household = owner["household_id"]
    local_date = datetime.now(ZoneInfo(db.get(Household, household).timezone)).date().isoformat()
    row = Item(
        household_id=household,
        child_id=child,
        kind="routine",
        title="Pack art supplies",
        status="approved",
        payload={"weekdays": list(range(7)), "reminder_time": "00:00", "points": 0},
    )
    db.add(row)
    db.commit()
    root = "/api/agents/supervisor/runs"
    body = dict(
        child_id=child,
        goal="A private routine request",
        domains=["routines"],
        local_date=local_date,
        request_key="key",
    )
    queued = client.post(root, headers=headers, json=body)
    assert queued.status_code == 202, queued.text
    identifier = queued.json()["id"]
    assert client.post(root, headers=headers, json=body | {"goal": "changed"}).status_code == 409

    def run(revision):
        run_supervisor(settings, household, identifier, revision, provider=RulesSupervisorProvider())

    run(1)
    result = client.get(f"{root}/{identifier}", headers=headers).json()
    assert result["status"] == "awaiting_review", result
    run(1)
    with open_postgres_checkpointer(postgres_dsn(settings), household_id=household) as saver:
        state = saver.get_tuple({"configurable": {"thread_id": identifier}})
        assert "parent_review" in str(state)
        assert body["goal"] not in str(state) and row.title not in str(state)
    assert (
        client.post(
            f"{root}/{identifier}/messages",
            headers=headers,
            json={"text": "Keep the routine", "expected_revision": 1, "request_key": "turn"},
        ).status_code
        == 202
    )
    run(2)
    next_run = client.get(f"{root}/{identifier}", headers=headers).json()
    assert next_run["status"] == "awaiting_review", next_run
    assert next_run["preview"]["revision"] == 2
    assert len(list(db.scalars(select(Item).where(Item.kind == "supervisor_step")))) == 3


def test_crash_after_tool_receipt_resumes_without_rereading(studio, db, owner, monkeypatch):
    from curious_relay.agents import supervisor_worker as worker
    from test_experience_workflows import learner, routine
    from test_supervisor_review import Planner, plan, queued

    client, headers, settings = studio
    child = learner(client, headers)
    routine(db, owner["household_id"], child)
    row = queued(studio, child)
    original = worker.Services.transition

    class WorkerStopped(BaseException):
        pass

    def stop_after_receipt(self, phase, provider):
        route = original(self, phase, provider)
        if phase == "delegate":
            raise WorkerStopped()
        return route

    import pytest

    monkeypatch.setattr(worker.Services, "transition", stop_after_receipt)
    with pytest.raises(WorkerStopped):
        run_supervisor(settings, owner["household_id"], row["id"], 1, provider=Planner())
    monkeypatch.setattr(worker.Services, "transition", original)

    def unexpected(*args, **kwargs):
        raise AssertionError("The committed tool receipt must be reused.")

    monkeypatch.setattr(worker, "propose_specialist", unexpected)
    result = plan(studio, owner, row)
    assert result["status"] == "awaiting_review"
    record = db.get(Item, row["id"])
    assert (record.payload["decisions"], record.payload["calls"]) == (2, 1)
    assert len(result["trace"]) == 1


def test_submitted_decision_closes_review_checkpoint(studio, db, owner):
    from curious_relay.agents.supervisor import build_supervisor_graph
    from test_experience_workflows import learner, routine
    from test_supervisor_review import plan, post_decision, queued

    client, headers, settings = studio
    child = learner(client, headers)
    routine(db, owner["household_id"], child)
    row = plan(studio, owner, queued(studio, child))
    assert post_decision(studio, row).status_code == 200
    with open_postgres_checkpointer(postgres_dsn(settings), household_id=owner["household_id"]) as saver:
        graph = build_supervisor_graph(None, None, saver)
        assert not graph.get_state({"configurable": {"thread_id": row["id"]}}).next


@pytest.mark.parametrize("action,status", [("apply", "applied"), ("reject", "rejected")])
def test_retry_after_decision_commit_closes_saved_interrupt(studio, db, owner, monkeypatch, action, status):
    from curious_relay import api_supervisor
    from curious_relay.agents.supervisor import build_supervisor_graph
    from test_experience_workflows import learner, routine
    from test_supervisor_review import plan, post_decision, queued

    client, headers, settings = studio
    child = learner(client, headers)
    routine(db, owner["household_id"], child)
    row = plan(studio, owner, queued(studio, child))
    config = {"configurable": {"thread_id": row["id"]}}

    def crash(*args):
        raise RuntimeError("Interrupted after decision commit")

    with monkeypatch.context() as patch:
        patch.setattr(api_supervisor, "close_parent_interrupt", crash)
        with pytest.raises(RuntimeError, match="Interrupted after decision commit"):
            post_decision(studio, row, action)

    with open_postgres_checkpointer(postgres_dsn(settings), household_id=owner["household_id"]) as saver:
        graph = build_supervisor_graph(None, None, saver)
        assert graph.get_state(config).interrupts
        saved = db.get(Item, row["id"])
        assert saved.status == status
        result_ids = saved.payload.get("result_ids", [])
        response = post_decision(studio, row, action)
        assert response.status_code == 200
        assert response.json()["result_ids"] == result_ids
        assert not graph.get_state(config).next
        plans = db.scalars(select(Item.id).where(Item.kind == "daily_plan")).all()
        assert plans == result_ids
