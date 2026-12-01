from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .api_common import capability, child, owned, payload_hash, require_recent_caregiver, visible_versions
from .auth import authorize_child, require_module, require_principal
from .coaches.schemas import Drill, ReadingSkill, SoccerConstraints
from .coaches.soccer import select_drills
from .db import get_db
from .learning import learning_event, record_assistance
from .models.application import Item, Practice, ReadingSession, now
from .models.identity import ChildProfile

router = APIRouter()
DB = Annotated[Session, Depends(get_db)]
Caregiver = Annotated[object, Depends(require_recent_caregiver)]
ReadingPrincipal = Annotated[object, Depends(require_module("reading"))]


class ReadingDefaults(BaseModel):
    model_config = ConfigDict(extra="forbid")
    skill: ReadingSkill = "recall"
    challenge: int = Field(default=2, ge=1, le=5)
    topic: str = Field(default="", max_length=100)
    mode: Literal["learning", "independent"] = "learning"
    audience_age: int = Field(default=8, ge=4, le=18)


class CoachPreferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reading: ReadingDefaults = Field(default_factory=ReadingDefaults)
    soccer: SoccerConstraints = Field(
        default_factory=lambda: SoccerConstraints(
            target_skill="close_control",
            minutes=10,
            participants=1,
            equipment={"ball"},
            location="outdoor",
            space_m2=20,
            age=8,
            difficulty=1,
        )
    )
    use_history: bool = False
    use_interests: bool = True
    reading_goal_id: str | None = None
    soccer_goal_id: str | None = None


def preferences(profile):
    return CoachPreferences.model_validate((profile.preferences or {}).get("coaches", {})).model_dump(
        mode="json"
    )


@router.get("/caregiver/coach-options")
def coach_options(p: Caregiver):
    from .coaches.catalog import load_demo_catalog

    capability(p, "profiles:manage")
    catalog = load_demo_catalog()
    return {"skills": sorted({s for d in catalog.drills for s in d.skills}), "equipment": catalog.equipment}


@router.get("/caregiver/coach-goals/{child_id}")
def coach_goals(child_id: str, db: DB, p: Caregiver):
    capability(p, "profiles:manage")
    authorize_child(db, p, child_id)
    return {
        "items": [
            {"id": r.id, "title": r.title}
            for r in db.scalars(
                select(Item).where(
                    Item.household_id == p.household_id, Item.kind == "goal", Item.status == "approved"
                )
            )
            if r.child_id in {None, child_id}
        ]
    }


@router.get("/coaches/preferences")
def get_preferences(db: DB, p=Depends(require_principal)):
    return preferences(child(db, p))


@router.get("/caregiver/coach-preferences/{child_id}")
def caregiver_preferences(child_id: str, db: DB, p: Caregiver):
    capability(p, "profiles:manage")
    return preferences(authorize_child(db, p, child_id))


@router.put("/caregiver/coach-preferences/{child_id}")
def save_preferences(child_id: str, data: CoachPreferences, db: DB, p: Caregiver):
    capability(p, "profiles:manage")
    authorize_child(db, p, child_id)
    profile = db.scalar(select(ChildProfile).where(ChildProfile.id == child_id).with_for_update())
    for goal_id in (data.reading_goal_id, data.soccer_goal_id):
        if goal_id:
            goal = db.get(Item, goal_id)
            if (
                not goal
                or goal.kind != "goal"
                or goal.status != "approved"
                or goal.household_id != p.household_id
                or goal.child_id not in {None, child_id}
            ):
                raise HTTPException(404, "Choose a visible goal for this child.")
    profile.preferences = {**profile.preferences, "coaches": data.model_dump(mode="json")}
    from .integrations.learner_projection import enqueue_learning_projection

    enqueue_learning_projection(db, p, "profile", profile.id)
    db.commit()
    return preferences(profile)


@router.get("/coaches/{domain}/next")
def next_activity(domain: Literal["reading", "soccer"], db: DB, p=Depends(require_principal)):
    require_module(domain)(principal=p, db=db)
    profile = child(db, p)
    prefs = preferences(profile)
    basis = ["caregiver_defaults"]
    if prefs["use_history"]:
        basis.append("confirmed_activity_history")
    counts = {}
    if prefs["use_history"]:
        model = ReadingSession if domain == "reading" else Practice
        completed = db.scalars(
            select(model).where(
                model.child_id == profile.id,
                model.status == ("completed" if domain == "reading" else "confirmed"),
            )
        )
        for record in completed:
            key = record.passage_id if domain == "reading" else record.drill_id
            counts[key] = counts.get(key, 0) + 1
    if domain == "soccer":
        rows = visible_versions(db, p, "drill")
        selection = select_drills(
            SoccerConstraints.model_validate(prefs["soccer"]),
            [Drill.model_validate({**r.payload, "review_status": r.status}) for r in rows],
            demo=p.demo,
        )
        eligible = {d.id for d in selection.eligible}
        rows = [r for r in rows if r.canonical_id in eligible]
        reason = "Fits your caregiver's skill, equipment, space, time and difficulty choices."
    else:
        defaults = prefs["reading"]
        rows = [
            r
            for r in visible_versions(db, p, "passage")
            if r.payload["challenge"] <= defaults["challenge"]
            and r.payload["age_min"] <= defaults["audience_age"] <= r.payload["age_max"]
            and (not defaults["topic"] or defaults["topic"] in r.payload.get("interests", []))
            and any(q["skill"] == defaults["skill"] for q in r.payload["questions"])
        ]
        reason = "Fits your caregiver's reading skill, topic and challenge choices."
    interests = {i.casefold() for i in profile.interests} if prefs["use_interests"] else set()
    matches = {r.id: sorted(interests & {i.casefold() for i in r.payload.get("interests", [])}) for r in rows}
    if any(matches.values()):
        basis.append("chosen_interests")
    goal = db.get(Item, prefs.get(domain + "_goal_id")) if prefs.get(domain + "_goal_id") else None
    if (
        goal
        and goal.household_id == p.household_id
        and goal.child_id in {None, profile.id}
        and goal.kind == "goal"
        and goal.status == "approved"
    ):
        basis.append("caregiver_selected_goal")
        reason += f" Your caregiver linked this coach to the goal: {goal.title}."
    rows.sort(key=lambda r: (counts.get(r.canonical_id, 0), -len(matches[r.id]), r.title))
    return {
        "basis": basis,
        "items": [
            {
                "id": r.canonical_id,
                "version": r.version,
                "title": r.title,
                "reason": reason
                + (
                    " Matches your chosen interests: " + ", ".join(matches[r.id]) + "."
                    if matches[r.id]
                    else ""
                )
                + (
                    f" Completed {counts.get(r.canonical_id, 0)} times; less-practiced choices appear first."
                    if prefs["use_history"]
                    else ""
                ),
                "status": r.status,
            }
            for r in rows[:3]
        ],
    }


class StateChange(BaseModel):
    action: Literal["pause", "resume", "abandon"]
    expected_current_version: str | None = Field(default=None, max_length=100)


@router.post("/reading/sessions/{id}/state")
def change_state(id: str, data: StateChange, db: DB, p: ReadingPrincipal):
    from .api_coaches import session_view

    session = owned(db, ReadingSession, id, p, lock=True)
    if data.action == "resume" and data.expected_current_version is not None:
        current = visible_versions(db, p.model_copy(update={"demo": False}), "passage")
        if session.passage_version != data.expected_current_version or not any(
            row.canonical_id == session.passage_id and row.version == data.expected_current_version
            for row in current
        ):
            raise HTTPException(409, "This Today suggestion changed. Return to Today for a current activity.")
    target = {"pause": "paused", "resume": "in_progress", "abandon": "abandoned"}[data.action]
    if session.status != target:
        if session.status not in {"in_progress", "paused"}:
            raise HTTPException(409, "This session is already finished.")
        session.status = target
        learning_event(db, session, data.action)
    db.commit()
    return session_view(session, db, p)


class AssistanceInput(BaseModel):
    question_id: str
    kind: Literal["read_aloud", "caregiver_support"]


class QuestionExposure(BaseModel):
    question_id: str


@router.post("/reading/sessions/{id}/exposure")
def question_exposure(id: str, data: QuestionExposure, db: DB, p: ReadingPrincipal):
    from .api_coaches import question_for

    session = owned(db, ReadingSession, id, p, lock=True)
    if session.status != "in_progress":
        raise HTTPException(409, "Resume the session first.")
    event = learning_event(db, session, "question_exposure", question_for(session, data.question_id))
    db.commit()
    return event


@router.post("/reading/sessions/{id}/assistance")
def assistance(id: str, data: AssistanceInput, db: DB, p: ReadingPrincipal):
    from .api_coaches import question_for

    session = owned(db, ReadingSession, id, p, lock=True)
    if session.status != "in_progress":
        raise HTTPException(409, "Resume the reading session first.")
    question = question_for(session, data.question_id)
    event = record_assistance(db, session, question, data.kind)
    db.commit()
    return event


@router.get("/reading/sessions/{id}/events")
def events(id: str, db: DB, p: ReadingPrincipal):
    session = owned(db, ReadingSession, id, p)
    rows = db.scalars(
        select(Item)
        .where(
            Item.household_id == p.household_id,
            Item.child_id == session.child_id,
            Item.kind == "learning_event",
        )
        .order_by(Item.created_at)
    )
    return {"items": [r.payload for r in rows if r.payload.get("session_id") == id]}


class PracticeCorrection(BaseModel):
    expected_status: Literal["pending", "confirmed", "voided"]
    status: Literal["confirmed", "voided"]
    duration_minutes: int = Field(ge=1, le=240)
    reason: str = Field(min_length=5, max_length=1000)
    request_key: str = Field(min_length=1, max_length=100)


@router.post("/caregiver/practices/{id}/correct")
def correct_practice(id: str, data: PracticeCorrection, db: DB, p: Caregiver):
    capability(p, "confirm_practice")
    record = owned(db, Practice, id, p, lock=True)
    digest = payload_hash(data.model_dump())
    previous = db.scalars(
        select(Item).where(
            Item.household_id == p.household_id,
            Item.child_id == record.child_id,
            Item.kind == "practice_correction",
        )
    )
    for row in previous:
        if row.payload.get("request_key") == data.request_key:
            if row.payload.get("digest") != digest or row.payload.get("practice_id") != id:
                raise HTTPException(409, "This correction key was already used.")
            return {"id": row.id, **row.payload}
    if record.status != data.expected_status:
        raise HTTPException(409, "The practice changed. Reload before correcting it.")
    original = {
        "status": record.status,
        "duration_minutes": record.duration_minutes,
        "confirmed_by": record.confirmed_by,
        "confirmed_at": record.confirmed_at.isoformat() if record.confirmed_at else None,
    }
    row = Item(
        household_id=p.household_id,
        child_id=record.child_id,
        kind="practice_correction",
        title="Practice correction",
        payload={
            **data.model_dump(),
            "digest": digest,
            "practice_id": id,
            "drill_version": record.drill_version,
            "original": original,
            "actor_id": p.caregiver_id,
            "at": now().isoformat(),
            "points_changed": False,
        },
    )
    db.add(row)
    record.status, record.duration_minutes = data.status, data.duration_minutes
    if data.status == "confirmed":
        record.confirmed_by, record.confirmed_at = p.caregiver_id, now()
    from .integrations.learner_projection import enqueue_learning_projection

    enqueue_learning_projection(db, p, "practice", record.id)
    db.commit()
    return {"id": row.id, **row.payload}
