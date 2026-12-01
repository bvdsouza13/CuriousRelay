from collections import Counter
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from .api_common import capability, child, ensure_module, owned, require_recent_caregiver, visible_versions
from .auth import require_module, require_principal
from .coaches.catalog import load_demo_catalog
from .coaches.reading import completion_eligibility, public_passage, public_question, score_response
from .coaches.schemas import Drill, GradeCode, Passage, Question, ReadingSkill, SoccerConstraints, VisualAsset
from .coaches.soccer import select_drills
from .db import get_db
from .integrations.learner_projection import enqueue_learning_projection
from .learning import learning_event, record_assistance
from .lifecycle import is_erased
from .models.application import ContentVersion, Ledger, Practice, ReadingSession, now
from .models.identity import ChildProfile, Household
from .reading_curriculum import (
    GRADE_CODES,
    READING_SKILLS,
    ExternalResourcePayload,
    ReadingStrategyPayload,
    matches_grade,
)
from .rewards import award, local_day, lock_wallet

router = APIRouter()
DB = Annotated[Session, Depends(get_db)]
ReadingPrincipal = Annotated[object, Depends(require_module("reading"))]
SoccerPrincipal = Annotated[object, Depends(require_module("soccer"))]
Caregiver = Annotated[object, Depends(require_recent_caregiver)]


def participation(db, p, child_id, coach, event_id):
    profile = db.get(ChildProfile, child_id)
    household = db.get(Household, p.household_id)
    rules = (profile.preferences or {}).get("participation", {})
    amount = rules.get("points", 5)
    daily_limit = rules.get("daily_limit", 1)
    if (
        not isinstance(amount, int)
        or not 0 <= amount <= 1000
        or not isinstance(daily_limit, int)
        or not 0 <= daily_limit <= 20
    ):
        raise HTTPException(409, "Participation rule needs caregiver correction.")
    day = local_day(household.timezone)
    lock_wallet(db, p.household_id, child_id)
    prefix = f"{coach}:{day}:"
    existing = list(
        db.scalars(select(Ledger).where(Ledger.child_id == child_id, Ledger.event_key.startswith(prefix)))
    )
    if len(existing) >= daily_limit:
        return 0
    return award(
        db,
        p.household_id,
        child_id,
        f"{prefix}{event_id}",
        amount,
        f"{coach.title()} participation",
        f"participation:{amount}:{daily_limit}",
    )


@router.get("/soccer/options")
def soccer_options(p: SoccerPrincipal):
    catalog = load_demo_catalog()
    return {
        "skills": sorted({skill for d in catalog.drills for skill in d.skills}),
        "equipment": catalog.equipment,
        "locations": ["indoor", "outdoor"],
    }


@router.post("/soccer/select")
def soccer_select(data: SoccerConstraints, db: DB, p: SoccerPrincipal):
    child(db, p)
    rows = visible_versions(db, p, "drill")
    drills = [Drill.model_validate({**r.payload, "review_status": r.status}) for r in rows]
    result = select_drills(data, drills, demo=p.demo)
    return {
        "eligible": [
            {**d.model_dump(mode="json"), "version": d.version_id, "required_space_m2": d.space_m2}
            for d in result.eligible
        ],
        "excluded": [{"id": x.drill_id, "reasons": x.reasons} for x in result.excluded],
        "explanations": result.explanations,
        "demo": p.demo,
    }


class PracticeInput(BaseModel):
    drill_id: str
    drill_version: str
    duration_minutes: int = Field(ge=1, le=240)
    request_key: str = Field(min_length=1, max_length=100)


@router.post("/soccer/practices")
def start_practice(data: PracticeInput, db: DB, p: SoccerPrincipal):
    profile = child(db, p)
    lock_wallet(db, p.household_id, profile.id)
    existing = db.scalar(
        select(Practice).where(Practice.child_id == profile.id, Practice.request_key == data.request_key)
    )
    if existing:
        return {"id": existing.id, "status": existing.status, "message": "Practice request already recorded."}
    row = next(
        (
            r
            for r in visible_versions(db, p, "drill")
            if r.canonical_id == data.drill_id and r.version == data.drill_version
        ),
        None,
    )
    if row is None:
        raise HTTPException(404, "This reviewed drill version is unavailable.")
    practice = Practice(
        household_id=p.household_id,
        child_id=profile.id,
        drill_id=data.drill_id,
        drill_version=row.version,
        snapshot=row.payload,
        duration_minutes=data.duration_minutes,
        request_key=data.request_key,
    )
    db.add(practice)
    db.commit()
    return {
        "id": practice.id,
        "status": practice.status,
        "message": "Ask your caregiver to confirm your practice.",
    }


@router.get("/caregiver/practices")
def practices(db: DB, p: Caregiver):
    capability(p, "confirm_practice")
    rows = db.scalars(
        select(Practice).where(Practice.household_id == p.household_id).order_by(Practice.created_at.desc())
    )
    return {
        "items": [
            {
                "id": r.id,
                "child_id": r.child_id,
                "child_name": db.get(ChildProfile, r.child_id).display_name,
                "drill_title": r.snapshot["title"],
                "duration_minutes": r.duration_minutes,
                "status": r.status,
                "created_at": r.created_at,
            }
            for r in rows
        ]
    }


@router.post("/caregiver/practices/{id}/confirm")
def confirm_practice(id: str, db: DB, p: Caregiver):
    capability(p, "confirm_practice")
    r = owned(db, Practice, id, p, lock=True)
    amount = 0
    if r.status == "pending":
        r.status, r.confirmed_by, r.confirmed_at = "confirmed", p.caregiver_id, now()
        amount = participation(db, p, r.child_id, "soccer", r.id)
        enqueue_learning_projection(db, p, "practice", r.id)
    db.commit()
    return {"status": r.status, "awarded_points": amount}


def passage_model(payload):
    return Passage.model_validate({k: v for k, v in payload.items() if k != "questions"})


def passage_view(payload):
    result = public_passage(passage_model(payload))
    result["topics"] = payload.get("interests", [])
    return result


@router.get("/reading/passages")
def passages(
    db: DB,
    p: ReadingPrincipal,
    skill: ReadingSkill | None = None,
    topic: Annotated[str | None, Query(max_length=100)] = None,
    challenge: Annotated[int | None, Query(ge=1, le=5)] = None,
    age: Annotated[int | None, Query(ge=3, le=18)] = None,
    grade: GradeCode | None = None,
):
    child(db, p)
    rows = visible_versions(db, p, "passage")
    available_topics = sorted({topic for row in rows for topic in row.payload.get("interests", [])})
    items = []
    for row in rows:
        payload = row.payload
        if skill and not any(q.get("skill") == skill for q in payload.get("questions", [])):
            continue
        if topic and topic not in payload.get("interests", []):
            continue
        if challenge is not None and payload["challenge"] > challenge:
            continue
        if age is not None and not payload["age_min"] <= age <= payload["age_max"]:
            continue
        if grade is not None and not matches_grade(grade, payload.get("grade_min"), payload.get("grade_max")):
            continue
        items.append(passage_view(payload | {"review_status": row.status}))
    return {
        "items": items,
        "demo": p.demo,
        "filters": {
            "topics": available_topics,
            "skills": READING_SKILLS,
            "grades": GRADE_CODES,
        },
    }


class CoverageCount(BaseModel):
    approved: int
    draft: int | None = None


class CoverageBucket(CoverageCount):
    skills: dict[ReadingSkill, CoverageCount]


class GradeCoverage(CoverageBucket):
    grade: GradeCode


class ReadingCoverage(BaseModel):
    grades: list[GradeCoverage]
    unclassified: CoverageBucket


def approved_reading_versions(db, principal, kind):
    return visible_versions(db, principal.model_copy(update={"demo": False}), kind)


@router.get("/coaches/reading/coverage", response_model=ReadingCoverage, response_model_exclude_none=True)
def reading_coverage(db: DB, p=Depends(require_principal)):
    is_caregiver = p.role == "caregiver"
    if not is_caregiver:
        ensure_module(db, p, "reading")
    approved = approved_reading_versions(db, p, "passage")
    drafts = []
    if is_caregiver:
        rows = db.scalars(
            select(ContentVersion)
            .where(ContentVersion.household_id == p.household_id, ContentVersion.kind == "passage")
            .order_by(ContentVersion.created_at.desc(), ContentVersion.id.desc())
        )
        latest = {}
        for row in rows:
            latest.setdefault(row.canonical_id, row)
        drafts = [
            row
            for row in latest.values()
            if row.status in {"draft", "pending_review"}
            and not is_erased(db, p.household_id, child_id=row.child_id, content_id=row.id)
        ]

    counts = Counter()
    for status, rows in (("approved", approved), ("draft", drafts)):
        for row in rows:
            minimum = row.payload.get("grade_min")
            maximum = row.payload.get("grade_max")
            grades = [grade for grade in GRADE_CODES if matches_grade(grade, minimum, maximum)] or [None]
            skills = {question["skill"] for question in row.payload.get("questions", [])}
            for grade in grades:
                counts[status, grade, None] += 1
                for skill in skills:
                    counts[status, grade, skill] += 1

    def count(grade, skill):
        return CoverageCount(
            approved=counts["approved", grade, skill],
            draft=counts["draft", grade, skill] if is_caregiver else None,
        )

    def bucket(grade):
        return count(grade, None).model_dump() | {
            "skills": {skill: count(grade, skill) for skill in READING_SKILLS}
        }

    return ReadingCoverage(
        grades=[GradeCoverage(grade=grade, **bucket(grade)) for grade in GRADE_CODES],
        unclassified=CoverageBucket(**bucket(None)),
    )


class ExternalResourceCard(BaseModel):
    id: str
    version_id: str
    title: str
    provider: Literal["ixl"]
    grade_min: GradeCode
    grade_max: GradeCode
    skills: list[ReadingSkill]
    access_note: str
    reviewed_date: date
    open_path: str


class ExternalResourceList(BaseModel):
    items: list[ExternalResourceCard]


@router.get("/coaches/reading/external-resources", response_model=ExternalResourceList)
def reading_external_resources(
    db: DB, p: ReadingPrincipal, grade: GradeCode | None = None, skill: ReadingSkill | None = None
):
    items = []
    for row in approved_reading_versions(db, p, "external_resource"):
        resource = ExternalResourcePayload.model_validate(row.payload)
        if resource.review_status != "reviewed" or resource.reviewed_date is None:
            continue
        if grade is not None and not matches_grade(grade, resource.grade_min, resource.grade_max):
            continue
        if skill is not None and skill not in resource.skills:
            continue
        items.append(
            ExternalResourceCard(
                id=row.canonical_id,
                version_id=row.version,
                title=resource.title,
                provider=resource.provider,
                grade_min=resource.grade_min,
                grade_max=resource.grade_max,
                skills=resource.skills,
                access_note=resource.access_note,
                reviewed_date=resource.reviewed_date,
                open_path=f"/api/coaches/reading/external-resources/{row.version}/open",
            )
        )
    return ExternalResourceList(items=items)


@router.get(
    "/coaches/reading/external-resources/{version_id}/open", response_class=RedirectResponse, status_code=303
)
def open_reading_external_resource(version_id: str, db: DB, p: ReadingPrincipal):
    for row in approved_reading_versions(db, p, "external_resource"):
        if row.version == version_id:
            resource = ExternalResourcePayload.model_validate(row.payload)
            if resource.review_status == "reviewed" and resource.reviewed_date is not None:
                return RedirectResponse(
                    resource.url,
                    status_code=303,
                    headers={"Referrer-Policy": "no-referrer", "Cache-Control": "no-store"},
                )
    raise HTTPException(404, "This external practice link is unavailable.")


class ReadingStart(BaseModel):
    passage_id: str
    passage_version_id: str | None = None
    mode: Literal["learning", "independent"] = "learning"
    read_with_adult: bool = False

    @model_validator(mode="after")
    def compatible_mode(self):
        if self.mode == "independent" and self.read_with_adult:
            raise ValueError("Choose learning mode to read with an adult.")
        return self


def session_strategies(db, p, session):
    versions = session.snapshot.get("strategy_version_ids", [])
    if session.mode != "learning" or not versions or session.status not in {"in_progress", "paused"}:
        return {}
    rows = {row.version: row for row in approved_reading_versions(db, p, "reading_strategy")}
    return {
        version: ReadingStrategyPayload.model_validate(rows[version].payload)
        for version in versions
        if version in rows
    }


def session_view(r, db, p):
    questions = [public_question(Question.model_validate(q)) for q in r.snapshot["questions"]]
    visuals = (
        [VisualAsset.model_validate(row.payload) for row in visible_versions(db, p, "visual")]
        if r.mode == "learning"
        else []
    )
    for question in questions:
        question["permitted_visual_ids"] = [
            v.id
            for v in visuals
            if v.domain == "reading"
            and v.activity_id == r.passage_id
            and v.activity_version_id == r.passage_version
            and question["id"] in v.question_ids
        ]
    return {
        "id": r.id,
        "passage": passage_view(r.snapshot),
        "questions": questions,
        "mode": r.mode,
        "status": r.status,
        "prior_exposure": r.prior_exposure,
        "responses": r.responses,
        "skipped": r.skipped,
        "assistance": r.assistance,
        "strategies": [
            {"version_id": version, "title": strategy.title, "stage": strategy.stage}
            for version, strategy in session_strategies(db, p, r).items()
        ],
    }


@router.post("/reading/sessions")
def reading_start(data: ReadingStart, db: DB, p: ReadingPrincipal):
    profile = child(db, p)
    db.execute(select(ChildProfile.id).where(ChildProfile.id == profile.id).with_for_update())
    row = next((r for r in visible_versions(db, p, "passage") if r.canonical_id == data.passage_id), None)
    if row is None:
        raise HTTPException(404, "This passage is unavailable.")
    if data.passage_version_id is not None and data.passage_version_id != row.version:
        raise HTTPException(409, "This passage was revised. Choose it again from the current reading shelf.")
    seen = (
        db.scalar(
            select(ReadingSession.id).where(
                ReadingSession.child_id == profile.id, ReadingSession.passage_id == data.passage_id
            )
        )
        is not None
    )
    r = ReadingSession(
        household_id=p.household_id,
        child_id=profile.id,
        passage_id=row.canonical_id,
        passage_version=row.version,
        snapshot=row.payload | {"review_status": row.status},
        mode=data.mode,
        prior_exposure=seen,
    )
    db.add(r)
    db.flush()
    learning_event(db, r, "passage_exposure")
    learning_event(db, r, "question_exposure", question_for(r, r.snapshot["questions"][0]["id"]))
    if data.read_with_adult:
        for question in r.snapshot["questions"]:
            record_assistance(db, r, Question.model_validate(question), "read_aloud")
    db.commit()
    return session_view(r, db, p)


@router.get("/reading/sessions")
def reading_sessions(db: DB, p: ReadingPrincipal):
    profile = child(db, p)
    return {
        "items": [
            session_view(r, db, p)
            for r in db.scalars(
                select(ReadingSession).where(
                    ReadingSession.child_id == profile.id,
                    ReadingSession.status.in_(["in_progress", "paused"]),
                )
            )
        ]
    }


@router.get("/visuals/{id}")
@router.post("/visuals/{id}/exposure")
def visual(id: str, request: Request, db: DB, session_id: str | None = None, p=Depends(require_principal)):
    profile = child(db, p)
    record = next((row for row in visible_versions(db, p, "visual") if row.canonical_id == id), None)
    asset = VisualAsset.model_validate(record.payload) if record else None
    if asset is None or not profile.modules.get(asset.domain, False):
        raise HTTPException(404, "Visual unavailable.")
    ensure_module(db, p, asset.domain)
    kind = "drill" if asset.domain == "soccer" else "passage"
    rows = visible_versions(db, p, kind)
    if not any(r.canonical_id == asset.activity_id and r.version == asset.activity_version_id for r in rows):
        raise HTTPException(404, "Matching reviewed activity version unavailable.")
    if asset.domain == "reading":
        if not session_id:
            raise HTTPException(403, "Reading visuals require a current session.")
        session = owned(db, ReadingSession, session_id, p, lock=True)
        if session.status != "in_progress":
            raise HTTPException(409, "This reading session has finished.")
        if session.passage_id != asset.activity_id or session.passage_version != asset.activity_version_id:
            raise HTTPException(404, "Visual does not belong to this passage.")
        if set(asset.question_ids) - {question["id"] for question in session.snapshot["questions"]}:
            raise HTTPException(404, "Visual question associations do not match the pinned passage.")
        if asset.answer_revealing:
            if request.method != "POST":
                raise HTTPException(409, "Open this learning aid deliberately to record its use.")
            if session.mode == "independent":
                raise HTTPException(403, "This visual is not available during an independent check.")
            for qid in asset.question_ids:
                record_assistance(
                    db,
                    session,
                    question_for(session, qid),
                    "answer_revealing_visual",
                    asset_id=asset.id,
                    asset_version=asset.version_id,
                )
            db.commit()
    return asset.model_dump(mode="json")


@router.get("/reading/sessions/{id}")
def reading_get(id: str, db: DB, p: ReadingPrincipal):
    return session_view(owned(db, ReadingSession, id, p), db, p)


class ReadingStrategyAid(BaseModel):
    title: str
    guidance: str
    organizer_prompts: list[str]


@router.post("/reading/sessions/{id}/strategies/{version_id}", response_model=ReadingStrategyAid)
def open_reading_strategy(id: str, version_id: str, db: DB, p: ReadingPrincipal):
    session = owned(db, ReadingSession, id, p, lock=True)
    if session.mode != "learning":
        raise HTTPException(403, "Reading strategies are available in learning mode.")
    if session.status != "in_progress":
        raise HTTPException(409, "Resume this reading session first.")
    strategy = session_strategies(db, p, session).get(version_id)
    if strategy is None:
        raise HTTPException(404, "This strategy is unavailable for this passage version.")
    for raw in session.snapshot["questions"]:
        question = Question.model_validate(raw)
        if question.skill in strategy.skills:
            record_assistance(db, session, question, "reading_strategy", asset_version=version_id)
    db.commit()
    return ReadingStrategyAid(
        title=strategy.title, guidance=strategy.guidance, organizer_prompts=strategy.organizer_prompts
    )


class AnswerInput(BaseModel):
    question_id: str
    response: str | list[str] = ""
    skip: bool = False


def question_for(r, id):
    q = next((q for q in r.snapshot["questions"] if q["id"] == id), None)
    if q is None or q["passage_version_id"] != r.passage_version:
        raise HTTPException(404, "Question version does not belong to this session.")
    return Question.model_validate(q)


@router.post("/reading/sessions/{id}/answer")
def answer(id: str, data: AnswerInput, db: DB, p: ReadingPrincipal):
    r = owned(db, ReadingSession, id, p, lock=True)
    if r.status != "in_progress":
        raise HTTPException(409, "This session has already been finished.")
    q = question_for(r, data.question_id)
    if data.skip:
        if q.id in r.responses:
            raise HTTPException(409, "This answer is already submitted. Continue to the next item.")
        r.skipped = sorted(set(r.skipped) | {q.id})
        learning_event(db, r, "skip", q)
        db.commit()
        return {
            "status": "skipped",
            "feedback": "You can return to this another time.",
            "score": None,
            "assistance_classification": "skipped",
        }
    if not data.response:
        raise HTTPException(422, "Enter an answer or choose Skip.")
    if len(str(data.response)) > 5000:
        raise HTTPException(422, "Answer is too long.")
    score = score_response(q, data.response)
    if score.status == "invalid":
        raise HTTPException(422, score.explanation)
    classification = (
        "repeat"
        if r.prior_exposure or q.id in r.responses
        else ("assisted" if r.assistance.get(q.id) else "independent")
    )
    history = list(r.responses.get(q.id, {}).get("history", []))
    event = learning_event(
        db,
        r,
        "answer",
        q,
        response=data.response,
        score=score.score,
        classification=classification,
        scoring_method="canonical_deterministic" if score.score is not None else "caregiver_review_required",
        assistance=r.assistance.get(q.id, {}),
    )
    history.append(event)
    r.responses = {
        **r.responses,
        q.id: {
            "response": data.response,
            "score": score.score,
            "feedback": score.explanation,
            "classification": classification,
            "history": history,
        },
    }
    r.skipped = [x for x in r.skipped if x != q.id]
    db.commit()
    return {
        "status": score.status,
        "feedback": score.explanation,
        "score": score.score,
        "assistance_classification": classification,
    }


class HintInput(BaseModel):
    question_id: str


@router.post("/reading/sessions/{id}/hint")
def hint(id: str, data: HintInput, db: DB, p: ReadingPrincipal):
    r = owned(db, ReadingSession, id, p, lock=True)
    if r.status != "in_progress":
        raise HTTPException(409, "Session is finished.")
    q = question_for(r, data.question_id)
    previous = r.assistance.get(q.id, {})
    stage = min(int(previous.get("stage", 0)) + 1, len(q.hints))
    record_assistance(db, r, q, "hint", stage=stage)
    db.commit()
    return {"hint": q.hints[stage - 1] if stage else "Read the passage once more.", "stage": stage}


@router.post("/reading/sessions/{id}/finish")
def finish_reading(id: str, db: DB, p: ReadingPrincipal):
    r = owned(db, ReadingSession, id, p, lock=True)
    if r.status != "in_progress":
        return {"status": r.status, "awarded_points": 0, "message": "This session is already recorded."}
    result = completion_eligibility(
        [q["id"] for q in r.snapshot["questions"]], list(r.responses), r.skipped, True
    )
    if result.status == "in_progress":
        raise HTTPException(409, result.reason)
    r.status = result.status
    learning_event(db, r, result.status)
    points = participation(db, p, r.child_id, "reading", r.id) if result.eligible else 0
    enqueue_learning_projection(db, p, "reading", r.id)
    db.commit()
    return {"status": r.status, "awarded_points": points, "message": result.reason}


@router.get("/progress")
def progress(db: DB, p=Depends(require_principal)):
    profile = child(db, p)
    practices = list(
        db.scalars(select(Practice).where(Practice.child_id == profile.id, Practice.status == "confirmed"))
    )
    sessions = list(db.scalars(select(ReadingSession).where(ReadingSession.child_id == profile.id)))
    answers = [a for s in sessions for a in s.responses.values()]
    skills = {}
    for practice in practices:
        for skill in practice.snapshot.get("skills", []):
            skills[skill] = skills.get(skill, 0) + 1
    result = {
        "soccer": {"confirmed_practices": len(practices), "by_skill": skills},
        "reading": {
            "completed_sessions": sum(s.status == "completed" for s in sessions),
            "answers": len(answers),
            "independent_answers": sum(a["classification"] == "independent" for a in answers),
            "assisted_answers": sum(a["classification"] == "assisted" for a in answers),
            "repeat_answers": sum(a["classification"] == "repeat" for a in answers),
        },
    }
    if p.role == "child":
        household = db.get(Household, p.household_id)
        for module in ("reading", "soccer"):
            if not household.modules.get(module, False) or not profile.modules.get(module, False):
                result[module] = None
    return result


@router.get("/caregiver/progress")
def caregiver_progress(child_id: str, db: DB, p: Caregiver):
    from .auth import authorize_child

    capability(p, "profiles:manage")
    authorize_child(db, p, child_id)
    return progress(db, p.model_copy(update={"child_id": child_id}))
