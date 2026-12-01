"""Local next actions from current permissions, exact versions and due work."""

from datetime import datetime
from urllib.parse import quote
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select

from .api_coach_profiles import preferences
from .api_common import child, visible_versions
from .coaches.schemas import Drill, SoccerConstraints
from .coaches.soccer import select_drills
from .models.application import Item, Practice, ReadingSession, RoutineCompletion
from .models.identity import Household
from .routines import due_occurrence


def activity_cards(db, principal, at: datetime, *, respect_plan=False):
    profile = child(db, principal)
    household = db.get(Household, principal.household_id)
    scoped = principal.model_copy(update={"demo": False})

    def enabled(module):
        return profile.modules.get(module, False) and household.modules.get(module, False)

    local = at.astimezone(ZoneInfo(household.timezone))
    prefs = preferences(profile)
    result = []
    passages = visible_versions(db, scoped, "passage") if enabled("reading") else []
    if passages:
        exact = {(row.canonical_id, row.version) for row in passages}
        sessions = list(
            db.scalars(
                select(ReadingSession)
                .where(
                    ReadingSession.household_id == household.id,
                    ReadingSession.child_id == profile.id,
                    ReadingSession.status.in_(["paused", "in_progress"]),
                )
                .order_by(ReadingSession.created_at.desc())
            )
        )
        for session in sorted(sessions, key=lambda row: row.status != "paused"):
            if (session.passage_id, session.passage_version) in exact:
                result.append(
                    {
                        "kind": "reading_session",
                        "resource_id": session.id,
                        "version_id": session.passage_version,
                        "title": session.snapshot["title"],
                        "reason": "Continue where you left off.",
                        "estimated_minutes": None,
                        "route": "/coaches/reading?session=" + quote(session.id, safe=""),
                    }
                )
    if enabled("routines"):
        completed = set(
            db.scalars(
                select(RoutineCompletion.routine_id).where(
                    RoutineCompletion.household_id == household.id,
                    RoutineCompletion.child_id == profile.id,
                    RoutineCompletion.occurrence == local.date().isoformat(),
                )
            )
        )
        due = []
        for routine in db.scalars(
            select(Item).where(
                Item.household_id == household.id,
                Item.kind == "routine",
                Item.status == "approved",
                or_(Item.child_id == profile.id, Item.child_id.is_(None)),
            )
        ):
            occurrence = due_occurrence(routine.payload, household.timezone, at)
            if routine.id not in completed and occurrence:
                due.append((occurrence["due_at"], routine))
        for _, routine in sorted(due, key=lambda pair: (pair[0], pair[1].id)):
            result.append(
                {
                    "kind": "routine",
                    "resource_id": routine.id,
                    "version_id": None,
                    "title": routine.title,
                    "reason": "A helpful routine is due today.",
                    "estimated_minutes": None,
                    "route": "/today#today-routines",
                }
            )
    completed_reading = {
        event.payload.get("passage_id")
        for event in db.scalars(
            select(Item).where(
                Item.household_id == household.id,
                Item.child_id == profile.id,
                Item.kind == "learning_event",
                Item.created_at >= local.replace(hour=0, minute=0, second=0, microsecond=0),
            )
        )
        if event.payload.get("event") == "completed"
    }
    defaults = prefs["reading"]
    for row in sorted(passages, key=lambda row: (row.canonical_id in completed_reading, row.title)):
        value = row.payload
        if row.canonical_id in completed_reading or any(item["version_id"] == row.version for item in result):
            continue
        if (
            value["challenge"] <= defaults["challenge"]
            and value["age_min"] <= defaults["audience_age"] <= value["age_max"]
            and (not defaults["topic"] or defaults["topic"] in value.get("interests", []))
            and any(q["skill"] == defaults["skill"] for q in value["questions"])
        ):
            result.append(
                {
                    "kind": "reading",
                    "resource_id": row.canonical_id,
                    "version_id": row.version,
                    "title": row.title,
                    "reason": "Fits your parent’s reading choices.",
                    "mode": "learning" if value.get("grade_min") in {"PK", "K"} else defaults["mode"],
                    "read_with_adult": value.get("grade_min") in {"PK", "K"},
                    "estimated_minutes": max(3, round(value["word_count"] / 60) + 4),
                    "route": "/coaches/reading",
                }
            )
    if enabled("soccer"):
        completed = set(
            db.scalars(
                select(Practice.drill_id).where(
                    Practice.household_id == household.id,
                    Practice.child_id == profile.id,
                    Practice.status.in_(["pending", "confirmed"]),
                    Practice.created_at >= local.replace(hour=0, minute=0, second=0, microsecond=0),
                )
            )
        )
        rows = visible_versions(db, scoped, "drill")
        eligible = select_drills(
            SoccerConstraints.model_validate(prefs["soccer"]),
            [Drill.model_validate(row.payload | {"review_status": row.status}) for row in rows],
        ).eligible
        for drill in sorted(eligible, key=lambda drill: drill.title):
            if drill.id not in completed:
                result.append(
                    {
                        "kind": "soccer",
                        "resource_id": drill.id,
                        "version_id": drill.version_id,
                        "title": drill.title,
                        "reason": "Fits your parent’s skill, equipment, space and time choices.",
                        "estimated_minutes": prefs["soccer"]["minutes"],
                        "route": "/coaches/soccer?drill="
                        + quote(drill.id, safe="")
                        + "&version="
                        + quote(drill.version_id, safe=""),
                    }
                )
    if respect_plan:
        plan = next(
            (
                plan
                for plan in db.scalars(
                    select(Item)
                    .where(
                        Item.household_id == household.id,
                        Item.child_id == profile.id,
                        Item.kind == "daily_plan",
                        Item.status == "approved",
                    )
                    .order_by(Item.created_at.desc())
                )
                if plan.payload.get("day") == local.date().isoformat()
            ),
            None,
        )
        if plan:

            def identity(item):
                return item["kind"], item["resource_id"], item.get("version_id")

            current = {identity(item): item for item in result}
            planned = []
            seen = set()
            for saved in plan.payload.get("items", []):
                key = identity(saved)
                if key in current and key not in seen:
                    card = current[key] | {
                        "reason": "In your parent-reviewed plan. " + current[key]["reason"]
                    }
                    if "duration_kind" in saved:
                        card.update(
                            estimated_minutes=saved["estimated_minutes"],
                            duration_kind=saved["duration_kind"],
                        )
                    planned.append(card)
                    seen.add(key)
            result = planned + [item for item in result if identity(item) not in seen]
    return result


def next_activities(db, principal, at: datetime, *, respect_plan=True):
    return activity_cards(db, principal, at, respect_plan=respect_plan)[:3]


def eligible_activity_pool(db, principal, at: datetime, limit=16):
    from .agents.specialist_services import activity_candidates, child_scope

    if not 1 <= limit <= 16:
        raise ValueError("Candidate pool accepts a limit of 1 to 16.")
    scoped = child_scope(db, principal, principal.child_id)
    return [candidate for candidate, _ in activity_candidates(db, scoped, at, limit=limit)]


def choose_next_activity(db, principal, at: datetime):
    items = next_activities(db, principal, at)
    return items[0] if items else None
