"""Database idempotency survives concurrent API/worker connections."""

import pytest
from curious_relay.models.application import Item
from sqlalchemy.exc import IntegrityError


def test_supervisor_request_and_step_identities_are_unique(db, owner):
    def row(kind, payload):
        return Item(household_id=owner["household_id"], kind=kind, title="Synthetic", payload=payload)

    run = row("supervisor_workflow", {"request_key": "same-key"})
    db.add(run)
    db.commit()
    with pytest.raises(IntegrityError), db.begin_nested():
        db.add(row("supervisor_workflow", {"request_key": "same-key"}))
        db.flush()
    step = {"run_id": run.id, "revision": 1, "task_id": "task-1"}
    db.add(row("supervisor_step", step))
    db.commit()
    with pytest.raises(IntegrityError), db.begin_nested():
        db.add(row("supervisor_step", step))
        db.flush()
    db.add(row("supervisor_step", step | {"revision": 2}))
    db.add(row("unrelated", {"request_key": "same-key"}))
    db.commit()
