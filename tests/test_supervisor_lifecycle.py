"""Supervisor records obey the existing erasure, export and expiry contract."""

from datetime import timedelta

from curious_relay.api_common import payload_hash
from curious_relay.lifecycle import collect_scope
from curious_relay.models.application import ContentVersion, Item, now
from curious_relay.models.identity import ChildProfile


def supervisor_rows(db, owner):
    child = ChildProfile(household_id=owner["household_id"], display_name="Synthetic learner")
    db.add(child)
    db.flush()
    source = ContentVersion(
        household_id=child.household_id,
        child_id=child.id,
        canonical_id="supervisor-source",
        version="1",
        kind="passage",
        title="Source",
        payload={},
        payload_hash=payload_hash({}),
    )
    db.add(source)
    db.flush()
    run = Item(
        household_id=child.household_id,
        child_id=child.id,
        kind="supervisor_workflow",
        title="Plan with Relay",
        status="awaiting_review",
        payload={
            "request_key": "private-run",
            "request_hash": "hash",
            "revision": 1,
            "goal": "A quiet reading plan",
            "mode": "rules",
            "local_date": "2026-12-01",
            "auth_session_id": "SECRET-SESSION",
            "context": {"prompt": "INTERNAL-PROMPT"},
            "source_refs": [source.id, source.canonical_id],
            "preview": {"effects": []},
            "expires_at": (now() - timedelta(seconds=1)).isoformat(),
        },
    )
    db.add(run)
    db.flush()
    step = Item(
        household_id=child.household_id,
        child_id=child.id,
        kind="supervisor_step",
        title="Internal step",
        status="complete",
        payload={"run_id": run.id, "revision": 1, "task_id": "tool-1", "private": "TRACE"},
    )
    unrelated = Item(
        household_id=child.household_id,
        child_id=child.id,
        kind="supervisor_workflow",
        title="Unrelated",
        status="applied",
        payload={"source_refs": ["another"], "expires_at": (now() + timedelta(days=1)).isoformat()},
    )
    db.add_all([step, unrelated])
    db.commit()
    return child, source, run, step, unrelated


def test_content_erasure_selects_supervisor_and_all_steps(db, owner):
    child, source, run, step, unrelated = supervisor_rows(db, owner)
    rows = collect_scope(db, child.household_id, {"type": "content", "id": source.id}, "delete")
    assert {item.id for item in rows["items"]} == {run.id, step.id}
    assert unrelated.id not in {item.id for item in rows["items"]}


def test_export_keeps_parent_plan_but_removes_internal_context(authenticated, db, owner, settings):
    import json
    from io import BytesIO
    from zipfile import ZipFile

    from curious_relay.lifecycle import run_lifecycle_operation
    from test_lifecycle import scope

    client, headers = authenticated
    child, _, run, step, _ = supervisor_rows(db, owner)
    response = client.post(
        "/api/lifecycle/exports",
        headers=headers,
        json={"scope": scope("profile", child.id), "request_key": "supervisor-export"},
    )
    assert response.status_code == 200, response.text
    identifier = response.json()["id"]
    assert run_lifecycle_operation(settings, identifier) == "complete"
    archive = client.get(f"/api/lifecycle/exports/{identifier}/download")
    with ZipFile(BytesIO(archive.content)) as zipped:
        records = json.loads(zipped.read("records.json"))
    exported = next(item for item in records["items"] if item["id"] == run.id)
    assert exported["payload"]["goal"] == "A quiet reading plan"
    serialized = json.dumps(records)
    assert all(secret not in serialized for secret in ["SECRET-SESSION", "INTERNAL-PROMPT", "TRACE", step.id])
    assert "auth_session_id" not in exported["payload"]


def test_expiry_scrubs_supervisor_steps_and_leaves_other_run(db, owner, settings, monkeypatch):
    from contextlib import contextmanager

    from curious_relay.integrations import workflows

    child, _, run, step, unrelated = supervisor_rows(db, owner)
    deleted = []

    class Saver:
        def delete_thread(self, identifier):
            deleted.append(identifier)

    @contextmanager
    def saver(*args, **kwargs):
        yield Saver()

    monkeypatch.setattr(workflows, "open_postgres_checkpointer", saver)
    assert workflows.cleanup_workflow_state(settings) == 1
    db.expire_all()
    assert deleted == [run.id]
    assert db.get(Item, run.id).status == "expired"
    assert "goal" not in db.get(Item, run.id).payload
    assert db.get(Item, step.id).payload == {"run_id": run.id}
    assert db.get(Item, step.id).status == "expired"
    assert db.get(Item, unrelated.id).status == "applied"


def test_content_erasure_follows_private_discovery_lineage(db, owner):
    child, source, run, step, unrelated = supervisor_rows(db, owner)
    draft = ContentVersion(
        household_id=child.household_id,
        child_id=child.id,
        canonical_id="private-copy",
        version="copy-1",
        kind="discovery",
        title="Private source copy",
        payload={"source_version_id": source.id},
        payload_hash=payload_hash({"source_version_id": source.id}),
    )
    db.add(draft)
    db.commit()
    rows = collect_scope(db, child.household_id, {"type": "content", "id": source.id}, "delete")
    assert {item.id for item in rows["content_versions"]} == {source.id, draft.id}
