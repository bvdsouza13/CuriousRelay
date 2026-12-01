from fastapi import HTTPException
from sqlalchemy import or_, select

from ..api_coach_profiles import preferences
from ..api_common import capability, payload_hash
from ..auth import authorize_child
from ..coaches.schemas import Drill, SoccerConstraints
from ..coaches.soccer import select_drills
from ..lifecycle import is_erased
from ..models.application import ContentVersion, Item
from ..models.identity import Household
from . import curator, planner, reading, soccer
from .schemas import Candidate

SPECIALISTS = {"planner": planner, "curator": curator, "reading": reading, "soccer": soccer}


def scope(db, principal, kind, child_id):
    specialist = SPECIALISTS[kind]
    capability(principal, "approve_content" if kind == "curator" else "manage_settings")
    profile = authorize_child(db, principal, child_id)
    household = db.get(Household, principal.household_id)
    required = {specialist.MODULE}
    if specialist.ACTION == "add_routine":
        required.add("routines")
    if any(not household.modules.get(m) or not profile.modules.get(m) for m in required):
        raise HTTPException(403, "This activity is disabled.")
    if is_erased(db, household.id, child_id=child_id):
        raise HTTPException(404, "Profile unavailable.")


def candidates(db, principal, kind, child_id, refs, *, lock=False, tool=None):
    profile = authorize_child(db, principal, child_id)
    prefs = preferences(profile)
    if kind == "planner":
        model = Item
        eligible = [Item.kind == "routine"]
        if {"profiles:manage", "*"} & set(principal.permissions):
            goals = [v for v in (prefs["reading_goal_id"], prefs["soccer_goal_id"]) if v]
            eligible.append((Item.kind == "goal") & Item.id.in_(goals))
            eligible.append(
                (Item.kind == "memory")
                & (Item.payload["kind"].as_string() == "chosen_goal")
                & (Item.payload["visibility"].as_string() == "child_and_caregivers")
            )
        if tool == "read_routines":
            eligible = eligible[:1]
        elif tool == "read_enabled_goals":
            eligible = eligible[1:] or [Item.id.is_(None)]
        condition = or_(*eligible)
    else:
        model = ContentVersion
        condition = model.kind == {"reading": "passage", "soccer": "drill", "curator": "source"}[kind]
    query = select(model).where(
        model.household_id == principal.household_id,
        or_(model.child_id == child_id, model.child_id.is_(None)),
        model.status == "approved",
        condition,
    )
    if refs:
        query = query.where(model.id.in_(refs))
    if lock:
        query = query.with_for_update()
    rows = []
    for row in db.scalars(query.order_by(model.created_at.desc(), model.id).limit(16)):
        if is_erased(db, principal.household_id, child_id=child_id, content_id=row.id):
            continue
        if kind == "soccer":
            drill = Drill.model_validate({**row.payload, "review_status": row.status})
            if not select_drills(SoccerConstraints.model_validate(prefs["soccer"]), [drill]).eligible:
                continue
        if kind == "reading":
            defaults = prefs["reading"]
            content = row.payload
            if not (
                content.get("challenge", 6) <= defaults["challenge"]
                and content.get("age_min", 100) <= defaults["audience_age"] <= content.get("age_max", 0)
                and (not defaults["topic"] or defaults["topic"] in content.get("interests", []))
                and any(q.get("skill") == defaults["skill"] for q in content.get("questions", []))
            ):
                continue
        if kind == "curator" and (
            row.payload.get("contains_child_data") is not False
            or row.payload.get("usage_status")
            not in {"owned", "licensed", "public_domain", "permission_granted"}
        ):
            continue
        title = row.payload.get("value", "") if row.kind == "memory" else row.title
        rows.append(
            Candidate(
                ref=row.id,
                title=title[:160],
                required_permission="profiles:manage" if row.kind in {"goal", "memory"} else None,
                fingerprint=payload_hash({"payload": row.payload, "title": title, "status": row.status}),
            )
        )
    if refs and set(refs) != {r.ref for r in rows}:
        raise HTTPException(409, "A selected source is unavailable. Refresh the proposal.")
    return rows


def eligible_discovery_source(db, principal, row):
    """Require a current approved instructional source and exact accessible dependencies."""
    from ..api_common import visible_versions
    from ..models.application import Lesson, Media

    value = row.payload
    if (
        row.kind != "source"
        or row.status != "approved"
        or row.household_id != principal.household_id
        or row.child_id not in {None, principal.child_id}
        or is_erased(db, principal.household_id, child_id=row.child_id, content_id=row.id)
        or row.payload_hash != payload_hash(value)
        or value.get("contains_child_data") is not False
        or value.get("usage_status") not in {"owned", "licensed", "public_domain", "permission_granted"}
        or value.get("domain") not in {"reading", "soccer"}
    ):
        return False

    kind = "drill" if value["domain"] == "soccer" else "passage"
    activities = value.get("activity_ids", [])
    if activities:
        visible = {
            activity.canonical_id: activity.version for activity in visible_versions(db, principal, kind)
        }
        if any(identifier not in visible for identifier in activities):
            return False
        if value.get("activity_version_ids", []) != [visible[identifier] for identifier in activities]:
            return False

    if value.get("media_id"):
        media = db.get(Media, value["media_id"])
        if (
            not media
            or media.household_id != principal.household_id
            or media.child_id is not None
            or media.purpose not in {"lesson", "instructional_source"}
            or media.deleted_at
        ):
            return False
    if value.get("transcript_version_id"):
        transcript = db.get(ContentVersion, value["transcript_version_id"])
        if (
            not transcript
            or transcript.kind != "transcript"
            or transcript.status != "approved"
            or transcript.household_id != principal.household_id
            or transcript.child_id is not None
            or is_erased(db, principal.household_id, content_id=transcript.id)
        ):
            return False
        lesson = db.get(Lesson, transcript.canonical_id)
        if (
            not lesson
            or lesson.household_id != principal.household_id
            or lesson.child_id is not None
            or lesson.transcript_version_id != transcript.id
            or lesson.media_id != value.get("media_id")
        ):
            return False
    return True
