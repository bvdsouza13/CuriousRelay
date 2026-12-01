"""Durable in-app reminder dispatch; no external notification delivery is configured."""

import procrastinate
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from curious_relay.models.application import Outbox, Reminder, now
from curious_relay.routines import publish_reminder

from .queue_recovery import delivery_history, delivery_is_terminal_failure

REMINDER_TASK_NAME = "curious_relay.publish_reminder"
REMINDER_QUEUE = "routines"


def register_task(queue, settings):
    """Register with the application's Procrastinate instance before starting a worker."""

    @queue.task(
        name=REMINDER_TASK_NAME,
        queue=REMINDER_QUEUE,
        retry=procrastinate.RetryStrategy(max_attempts=3, wait=5, retry_exceptions={OperationalError}),
    )
    def process_reminder(reminder_id: str):
        # Publication reloads canonical ownership, current schedule and module permissions.
        # Its row lock and queued-status check make repeated successful delivery harmless.
        publish_reminder(settings, reminder_id)

    return process_reminder


def dispatch_reminder_event(db, event, queue) -> bool:
    """Enqueue and acknowledge in the caller's PostgreSQL transaction, never a separate connection."""
    if event.kind != "reminder":
        raise ValueError("Only reminder outbox events belong to the routine dispatcher.")
    if event.dispatched_at is not None:
        return True
    reminder = db.scalar(
        select(Reminder)
        .where(Reminder.id == event.resource_id, Reminder.household_id == event.household_id)
        .with_for_update()
    )
    if reminder is not None and reminder.status == "queued":
        try:
            with db.begin_nested():
                connection = db.connection().connection.driver_connection
                queue.tasks[REMINDER_TASK_NAME].configure(
                    connection=connection, queueing_lock="reminder:" + reminder.id
                ).defer(reminder_id=reminder.id)
        except procrastinate.exceptions.AlreadyEnqueued:
            # A pending delivery already owns this reminder key. Keep the outer transaction usable.
            pass
    event.dispatched_at = now()
    return True


def reconcile_reminders(settings) -> int:
    """Repair lost dispatches; expose terminal failures instead of retaining queued forever."""
    from curious_relay.jobs import transaction

    repaired = 0
    with transaction(settings) as db:
        reminders = db.scalars(
            select(Reminder)
            .where(Reminder.status == "queued")
            .order_by(Reminder.created_at)
            .limit(500)
            .with_for_update(skip_locked=True)
        )
        for reminder in reminders:
            if db.scalar(
                select(Outbox.id)
                .where(
                    Outbox.kind == "reminder",
                    Outbox.resource_id == reminder.id,
                    Outbox.dispatched_at.is_(None),
                )
                .limit(1)
            ):
                continue
            history = delivery_history(db, REMINDER_TASK_NAME, "reminder_id", reminder.id)
            if any(status in {"todo", "doing"} for status in history):
                continue
            if delivery_is_terminal_failure(history):
                reminder.status = "failed"
            else:
                db.add(Outbox(household_id=reminder.household_id, kind="reminder", resource_id=reminder.id))
            repaired += 1
    return repaired
