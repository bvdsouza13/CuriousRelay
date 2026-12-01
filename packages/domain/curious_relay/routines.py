"""Timezone-aware in-app reminders. No external delivery channel is configured."""

from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import create_engine, or_, select
from sqlalchemy.dialects.postgresql import insert

from .db import TenantSession
from .models.application import Item, Outbox, Reminder, now, uid
from .models.identity import ChildProfile, Household
from .worker_scope import current_household, scoped_job

TEMPLATES = {
    "morning": [("Get ready", "08:00"), ("Pack my bag", "08:15")],
    "school": [("Check my school things", "08:30")],
    "after_school": [("Take a pause", "16:00"), ("Choose a practice", "16:30")],
    "evening": [("Put things away", "19:00"), ("Get ready for tomorrow", "19:30")],
    "chores": [("Choose one helpful job", "17:00")],
}


def due_occurrence(payload: dict, zone: str, at: datetime) -> dict | None:
    if not payload.get("reminder_time"):
        return None
    local = at.astimezone(ZoneInfo(zone))
    if local.weekday() not in payload.get("weekdays", list(range(7))):
        return None
    clock = time.fromisoformat(payload["reminder_time"])
    candidate = datetime.combine(local.date(), clock, tzinfo=ZoneInfo(zone)).replace(fold=0)
    utc = candidate.astimezone(timezone.utc)
    # Nonexistent wall times fail a round trip; repeated times choose fold=0 once.
    if utc.astimezone(ZoneInfo(zone)).replace(tzinfo=None) != candidate.replace(tzinfo=None) or utc > at:
        return None
    return {"occurrence": local.date().isoformat(), "due_at": utc}


def enqueue_due_reminders(settings, at: datetime | None = None) -> int:
    at = at or now()
    engine = create_engine(settings.database_url, hide_parameters=True)
    created = 0
    try:
        with TenantSession(engine, info={"household_id": current_household.get()}) as db, db.begin():
            for household in db.scalars(select(Household).where(Household.demo == settings.demo)):
                if not household.modules.get("routines", False):
                    continue
                profiles = db.scalars(
                    select(ChildProfile).where(
                        ChildProfile.household_id == household.id, ChildProfile.active.is_(True)
                    )
                )
                for profile in profiles:
                    if not profile.modules.get("routines", False):
                        continue
                    routines = db.scalars(
                        select(Item).where(
                            Item.household_id == household.id,
                            Item.kind == "routine",
                            Item.status == "approved",
                            or_(Item.child_id.is_(None), Item.child_id == profile.id),
                        )
                    )
                    for routine in routines:
                        occurrence = due_occurrence(routine.payload, household.timezone, at)
                        if not occurrence:
                            continue
                        id = db.scalar(
                            insert(Reminder)
                            .values(
                                id=uid(),
                                household_id=household.id,
                                child_id=profile.id,
                                routine_id=routine.id,
                                **occurrence,
                                status="queued",
                            )
                            .on_conflict_do_nothing(index_elements=["child_id", "routine_id", "occurrence"])
                            .returning(Reminder.id)
                        )
                        if id:
                            db.add(
                                Outbox(household_id=household.id, kind="reminder", resource_id=id, payload={})
                            )
                            created += 1
    finally:
        engine.dispose()
    return created


@scoped_job("reminders")
def publish_reminder(settings, reminder_id: str):
    engine = create_engine(settings.database_url, hide_parameters=True)
    try:
        with TenantSession(engine, info={"household_id": current_household.get()}) as db, db.begin():
            reminder = db.scalar(select(Reminder).where(Reminder.id == reminder_id).with_for_update())
            if not reminder or reminder.status != "queued":
                return
            profile, routine = db.get(ChildProfile, reminder.child_id), db.get(Item, reminder.routine_id)
            household = db.get(Household, reminder.household_id)
            valid = (
                profile
                and profile.active
                and profile.household_id == reminder.household_id
                and routine
                and routine.household_id == reminder.household_id
                and routine.status == "approved"
                and routine.child_id in {None, reminder.child_id}
                and household.demo == settings.demo
                and household.modules.get("routines", False)
                and profile.modules.get("routines", False)
            )
            occurrence = due_occurrence(routine.payload, household.timezone, now()) if valid else None
            reminder.status = (
                "ready" if occurrence and occurrence["occurrence"] == reminder.occurrence else "canceled"
            )
    finally:
        engine.dispose()
