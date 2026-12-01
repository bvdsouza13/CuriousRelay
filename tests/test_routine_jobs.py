"""Real PostgreSQL/Procrastinate reminder dispatch; no external notification channel exists."""

import pytest
from curious_relay.models.application import Item, Outbox, Reminder, now
from curious_relay.models.identity import ChildProfile, Household
from sqlalchemy import text


@pytest.fixture
def reminder_event(db, owner):
    household = db.get(Household, owner["household_id"])
    household.timezone = "UTC"
    child = ChildProfile(household_id=household.id, display_name="Synthetic routine learner")
    routine = Item(
        household_id=household.id,
        kind="routine",
        title="Synthetic morning reminder",
        status="approved",
        payload={"reminder_time": "00:00", "weekdays": list(range(7))},
    )
    db.add_all([child, routine])
    db.flush()
    at = now()
    reminder = Reminder(
        household_id=household.id,
        child_id=child.id,
        routine_id=routine.id,
        occurrence=at.date().isoformat(),
        due_at=at.replace(hour=0, minute=0, second=0, microsecond=0),
        status="queued",
    )
    db.add(reminder)
    db.flush()
    event = Outbox(household_id=reminder.household_id, kind="reminder", resource_id=reminder.id, payload={})
    db.add(event)
    db.commit()
    return reminder, event


def configured_queue(settings):
    import procrastinate
    from curious_relay.integrations.routine_jobs import register_task
    from curious_relay.jobs import initialize_queue, postgres_dsn

    initialize_queue(settings)
    queue = procrastinate.App(connector=procrastinate.PsycopgConnector(conninfo=postgres_dsn(settings)))
    register_task(queue, settings)
    return queue


def test_real_registered_task_publishes_reminder_and_duplicate_delivery_is_harmless(
    settings, db, reminder_event
):
    from curious_relay.integrations.routine_jobs import REMINDER_TASK_NAME, dispatch_reminder_event

    reminder, event = reminder_event
    queue = configured_queue(settings)
    try:
        assert dispatch_reminder_event(db, event, queue) is True
        db.commit()
        scheduled = (
            db.execute(text("SELECT task_name, queue_name, args FROM procrastinate_jobs")).mappings().one()
        )
        assert scheduled["task_name"] == REMINDER_TASK_NAME
        assert scheduled["queue_name"] == "routines"
        assert scheduled["args"] == {"reminder_id": reminder.id}
        queue.run_worker(queues=["routines"], concurrency=1, wait=False, install_signal_handlers=False)
        db.expire_all()
        assert db.get(Reminder, reminder.id).status == "ready"
        assert db.get(Outbox, event.id).dispatched_at is not None
        duplicate = Outbox(
            household_id=reminder.household_id, kind="reminder", resource_id=reminder.id, payload={}
        )
        db.add(duplicate)
        db.flush()
        assert dispatch_reminder_event(db, duplicate, queue) is True
        db.commit()
        assert db.scalar(text("SELECT count(*) FROM procrastinate_jobs")) == 1
    finally:
        queue.close()


def test_duplicate_queued_reminder_events_share_one_pending_delivery(settings, db, reminder_event):
    from curious_relay.integrations.routine_jobs import dispatch_reminder_event

    reminder, first = reminder_event
    second = Outbox(household_id=reminder.household_id, kind="reminder", resource_id=reminder.id, payload={})
    db.add(second)
    db.flush()
    queue = configured_queue(settings)
    try:
        assert dispatch_reminder_event(db, first, queue)
        assert dispatch_reminder_event(db, second, queue)
        db.commit()
        assert db.scalar(text("SELECT count(*) FROM procrastinate_jobs WHERE status='todo'")) == 1
        assert all(event.dispatched_at is not None for event in [first, second])
    finally:
        queue.close()


def test_queue_insert_and_outbox_acknowledgment_rollback_together(settings, db, reminder_event):
    from curious_relay.integrations.routine_jobs import dispatch_reminder_event

    _, event = reminder_event
    queue = configured_queue(settings)
    try:
        assert dispatch_reminder_event(db, event, queue)
        db.rollback()
        assert db.scalar(text("SELECT count(*) FROM procrastinate_jobs")) == 0
        assert db.get(Outbox, event.id).dispatched_at is None
    finally:
        queue.close()


def test_delivery_rechecks_disabled_routine_module(settings, db, reminder_event):
    from curious_relay.integrations.routine_jobs import dispatch_reminder_event

    reminder, event = reminder_event
    queue = configured_queue(settings)
    try:
        assert dispatch_reminder_event(db, event, queue)
        profile = db.get(ChildProfile, reminder.child_id)
        profile.modules = {**profile.modules, "routines": False}
        db.commit()
        queue.run_worker(queues=["routines"], concurrency=1, wait=False, install_signal_handlers=False)
        db.expire_all()
        assert db.get(Reminder, reminder.id).status == "canceled"
        assert db.scalar(text("SELECT count(*) FROM procrastinate_jobs WHERE status='succeeded'")) == 1
    finally:
        queue.close()


def test_dispatch_rejects_other_event_kinds_and_acknowledges_missing_reminder(settings, db, reminder_event):
    from curious_relay.integrations.routine_jobs import dispatch_reminder_event

    _, event = reminder_event
    queue = configured_queue(settings)
    try:
        wrong = Outbox(
            household_id=event.household_id, kind="operation", resource_id=event.resource_id, payload={}
        )
        with pytest.raises(ValueError, match="reminder"):
            dispatch_reminder_event(db, wrong, queue)
        missing = Outbox(household_id=event.household_id, kind="reminder", resource_id="missing", payload={})
        db.add(missing)
        db.flush()
        assert dispatch_reminder_event(db, missing, queue)
        db.commit()
        assert missing.dispatched_at is not None
        assert db.scalar(text("SELECT count(*) FROM procrastinate_jobs")) == 0
    finally:
        queue.close()


def test_reconciliation_restores_lost_delivery_but_leaves_active_task_alone(settings, db, reminder_event):
    from curious_relay.integrations.routine_jobs import dispatch_reminder_event, reconcile_reminders
    from sqlalchemy import select

    reminder, event = reminder_event
    queue = configured_queue(settings)
    try:
        event.dispatched_at = now()  # Simulate a previously acknowledged event with no delivery remaining.
        db.commit()
        assert reconcile_reminders(settings) == 1
        db.expire_all()
        replacement = db.scalar(select(Outbox).where(Outbox.dispatched_at.is_(None)))
        assert replacement.kind == "reminder" and replacement.resource_id == reminder.id
        assert dispatch_reminder_event(db, replacement, queue)
        db.commit()
        assert reconcile_reminders(settings) == 0
    finally:
        queue.close()


def test_reconciliation_marks_terminal_queue_failure_in_canonical_reminder(settings, db, reminder_event):
    from curious_relay.integrations.routine_jobs import dispatch_reminder_event, reconcile_reminders

    reminder, event = reminder_event
    queue = configured_queue(settings)
    try:
        dispatch_reminder_event(db, event, queue)
        db.execute(text("UPDATE procrastinate_jobs SET status='failed'"))
        db.commit()
        assert reconcile_reminders(settings) == 1
        db.expire_all()
        assert db.get(Reminder, reminder.id).status == "failed"
        assert reconcile_reminders(settings) == 0
    finally:
        queue.close()


def test_false_success_is_retried_but_bounded_without_publishing(settings, db, reminder_event):
    from curious_relay.integrations.routine_jobs import dispatch_reminder_event, reconcile_reminders
    from sqlalchemy import select

    reminder, event = reminder_event
    queue = configured_queue(settings)
    try:
        for attempt in range(3):
            dispatch_reminder_event(db, event, queue)
            # A queue status is deliberately insufficient evidence of canonical publication.
            db.execute(text("UPDATE procrastinate_jobs SET status='succeeded' WHERE status='todo'"))
            db.commit()
            assert reconcile_reminders(settings) == 1
            db.expire_all()
            assert db.get(Reminder, reminder.id).status == ("failed" if attempt == 2 else "queued")
            event = db.scalar(select(Outbox).where(Outbox.dispatched_at.is_(None)))
        assert event is None
        assert reconcile_reminders(settings) == 0
    finally:
        queue.close()
