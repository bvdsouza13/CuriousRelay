"""Append-only caregiver observations and reading corrections, separate from awards."""

import copy
import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import authorize_child, require_permission
from .coaches.schemas import SoccerSkill
from .db import get_db
from .models.application import Item, Practice, ReadingSession
from .models.identity import ChildProfile

router = APIRouter()
DB = Annotated[Session, Depends(get_db)]
ReadEvidence = Annotated[object, Depends(require_permission("profiles:manage"))]
WriteEvidence = Annotated[object, Depends(require_permission("profiles:manage", recent=True))]


def scoped_record(db, principal, model, id):
    record = db.scalar(select(model).where(model.id == id, model.household_id == principal.household_id))
    if record is None:
        raise HTTPException(404, "Practice evidence was not found.")
    authorize_child(db, principal, record.child_id)
    return record


def evidence_rows(db, principal, child_id, kind):
    return list(
        db.scalars(
            select(Item)
            .where(Item.household_id == principal.household_id, Item.child_id == child_id, Item.kind == kind)
            .order_by(Item.created_at)
        )
    )


def append_evidence(db, principal, child_id, kind, title, payload, request):
    db.scalar(
        select(ChildProfile)
        .where(ChildProfile.id == child_id, ChildProfile.household_id == principal.household_id)
        .with_for_update()
    )
    digest = hashlib.sha256(json.dumps(request, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    previous = next(
        (
            item
            for item in evidence_rows(db, principal, child_id, kind)
            if item.payload.get("request_key") == request["request_key"]
        ),
        None,
    )
    if previous:
        if previous.payload.get("request_digest") != digest:
            raise HTTPException(409, "This submission key already belongs to a different observation.")
        return {"id": previous.id, **previous.payload}
    payload = {
        **payload,
        "recorded_by": principal.caregiver_id,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "source": "caregiver_review",
        "request_key": request["request_key"],
        "request_digest": digest,
    }
    item = Item(
        household_id=principal.household_id, child_id=child_id, kind=kind, title=title, payload=payload
    )
    db.add(item)
    db.flush()
    if kind == "practice_observation":
        from .integrations.learner_projection import enqueue_learning_projection

        enqueue_learning_projection(db, principal, "observation", item.id)
    db.commit()
    return {"id": item.id, **payload}


class PracticeObservationInput(BaseModel):
    practice_id: str
    skill: SoccerSkill | None = None
    context: str = Field(min_length=5, max_length=2000)
    observed_at: datetime | None = None
    metric_name: str | None = Field(default=None, min_length=1, max_length=80)
    metric_value: str | None = Field(default=None, min_length=1, max_length=100)
    metric_unit: str | None = Field(default=None, min_length=1, max_length=40)
    request_key: str = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def valid_metric(self):
        present = [self.metric_name is not None, self.metric_value is not None, self.metric_unit is not None]
        if any(present) and not all(present):
            raise ValueError(
                "Supply the metric name, exact value, and unit together, or leave all three blank."
            )
        if self.metric_value is not None:
            try:
                value = Decimal(self.metric_value)
            except InvalidOperation as exc:
                raise ValueError("Metric values must be exact decimals.") from exc
            if not value.is_finite() or value.copy_abs() > Decimal("1000000"):
                raise ValueError("Metric values must be finite and between -1000000 and 1000000.")
            if value != value.quantize(Decimal("0.000001")):
                raise ValueError("Metric values support at most six fractional digits.")
        if self.observed_at and (
            self.observed_at.tzinfo is None or self.observed_at > datetime.now(timezone.utc)
        ):
            raise ValueError("Observation time must include a time zone and cannot be in the future.")
        return self


@router.post("/caregiver/evidence/observations", status_code=201)
def add_observation(data: PracticeObservationInput, db: DB, principal: WriteEvidence):
    practice = scoped_record(db, principal, Practice, data.practice_id)
    if data.skill and data.skill not in practice.snapshot.get("skills", []):
        raise HTTPException(422, "Choose a skill from this pinned practice.")
    metric = (
        None
        if data.metric_value is None
        else {"name": data.metric_name, "value": str(Decimal(data.metric_value)), "unit": data.metric_unit}
    )
    return append_evidence(
        db,
        principal,
        practice.child_id,
        "practice_observation",
        practice.snapshot["title"],
        {
            "practice_id": practice.id,
            "drill_id": practice.drill_id,
            "drill_version": practice.drill_version,
            "skill": data.skill,
            "context": data.context,
            "metric": metric,
            "observed_at": data.observed_at.isoformat() if data.observed_at else None,
            "practice_status_at_observation": practice.status,
            "evidence_note": (
                "Contextual caregiver observation; it does not confirm practice, "
                "award points, or establish mastery."
            ),
        },
        data.model_dump(mode="json"),
    )


class ReadingCorrectionInput(BaseModel):
    session_id: str
    question_id: str
    expected_passage_version: str
    expected_question_version: str
    score: Literal[0, 1] | None
    reason: str = Field(min_length=5, max_length=2000)
    request_key: str = Field(min_length=1, max_length=100)


@router.post("/caregiver/evidence/reading-corrections", status_code=201)
def correct_reading(data: ReadingCorrectionInput, db: DB, principal: WriteEvidence):
    session = scoped_record(db, principal, ReadingSession, data.session_id)
    question = next(
        (question for question in session.snapshot["questions"] if question["id"] == data.question_id), None
    )
    if question is None:
        raise HTTPException(404, "This question does not belong to the reading session.")
    if (
        session.passage_version != data.expected_passage_version
        or question["version_id"] != data.expected_question_version
    ):
        raise HTTPException(409, "The passage or question version does not match this review.")
    original = session.responses.get(data.question_id)
    if original is None:
        raise HTTPException(422, "Only an existing response can receive a caregiver correction.")
    return append_evidence(
        db,
        principal,
        session.child_id,
        "reading_correction",
        session.snapshot["title"],
        {
            "session_id": session.id,
            "question_id": question["id"],
            "passage_id": session.passage_id,
            "passage_version": session.passage_version,
            "question_version": question["version_id"],
            "original_response": copy.deepcopy(original),
            "original_assistance": copy.deepcopy(session.assistance.get(question["id"])),
            "score": data.score,
            "reason": data.reason,
            "evidence_note": (
                "Caregiver review appended; original response, assistance, "
                "automatic score, and award are unchanged."
            ),
        },
        data.model_dump(mode="json"),
    )


@router.get("/caregiver/evidence")
def child_evidence(child_id: str, db: DB, principal: ReadEvidence):
    profile = authorize_child(db, principal, child_id)
    observations = evidence_rows(db, principal, child_id, "practice_observation")
    corrections = evidence_rows(db, principal, child_id, "reading_correction")
    practice_corrections = evidence_rows(db, principal, child_id, "practice_correction")
    practices = db.scalars(
        select(Practice)
        .where(Practice.household_id == principal.household_id, Practice.child_id == child_id)
        .order_by(Practice.created_at.desc())
        .limit(100)
    )
    sessions = db.scalars(
        select(ReadingSession)
        .where(ReadingSession.household_id == principal.household_id, ReadingSession.child_id == child_id)
        .order_by(ReadingSession.created_at.desc())
        .limit(100)
    )
    return {
        "child": {"id": profile.id, "display_name": profile.display_name},
        "practices": [
            {
                "id": practice.id,
                "title": practice.snapshot["title"],
                "drill_version": practice.drill_version,
                "skills": practice.snapshot.get("skills", []),
                "status": practice.status,
                "duration_minutes": practice.duration_minutes,
                "corrections": [
                    {"id": row.id, **row.payload}
                    for row in practice_corrections
                    if row.payload.get("practice_id") == practice.id
                ],
                "created_at": practice.created_at,
                "observations": [
                    {"id": row.id, **row.payload}
                    for row in observations
                    if row.payload["practice_id"] == practice.id
                ],
            }
            for practice in practices
        ],
        "reading_sessions": [
            {
                "id": session.id,
                "title": session.snapshot["title"],
                "passage_version": session.passage_version,
                "passage_text": session.snapshot["text"],
                "status": session.status,
                "mode": session.mode,
                "questions": [
                    {
                        "id": question["id"],
                        "version": question["version_id"],
                        "prompt": question["prompt"],
                        "response": session.responses.get(question["id"]),
                        "skipped": question["id"] in session.skipped,
                        "assistance": session.assistance.get(question["id"]),
                        "corrections": [
                            {"id": row.id, **row.payload}
                            for row in corrections
                            if row.payload["session_id"] == session.id
                            and row.payload["question_id"] == question["id"]
                        ],
                    }
                    for question in session.snapshot["questions"]
                ],
            }
            for session in sessions
        ],
        "note": (
            "Original evidence and caregiver reviews remain separate; "
            "these records do not establish validated learning outcomes."
        ),
    }
