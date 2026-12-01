"""Prepare, review and apply bounded daily plans or attributed story drafts."""

from datetime import datetime, timedelta
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request
from langgraph.types import Command
from langsmith import tracing_context
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .agents.experience_workflows import build_experience_workflow, choose_candidate
from .agents.schemas import Candidate
from .api_catalog import create_private_draft_record
from .api_common import capability, owned, payload_hash, visible_versions
from .api_social import story_available
from .auth import Principal, authorize_child, require_permission
from .db import get_db
from .integrations.workflows import open_postgres_checkpointer
from .jobs import postgres_dsn
from .lifecycle import acquire_household_barrier, is_erased
from .models.application import ContentVersion, Item, ReadingSession, now
from .models.identity import AccessToken, Caregiver, Household, Membership
from .next_activity import next_activities
from .social.schemas import SocialStoryPayload, validate_story_illustration, validate_story_lineage

router = APIRouter(prefix="/agents/workflows")
DB = Annotated[Session, Depends(get_db)]
Kind = Literal["daily_plan", "story_draft"]
WorkflowStatus = Literal["planning", "awaiting_review", "applied", "rejected", "expired", "empty"]
REVIEW_STEPS = [
    "Authorized caregiver",
    "Read approved sources",
    "Prepared proposal",
    "Awaiting caregiver review",
]


def require_workflow_editor(p=Depends(require_permission("settings:manage", recent=True))):
    capability(p, "approve_content")
    return p


Editor = Annotated[Principal, Depends(require_workflow_editor)]


class WorkflowInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    kind: Kind
    child_id: str = Field(min_length=1, max_length=36)
    goal: str = Field(min_length=1, max_length=300)
    request_key: str = Field(min_length=1, max_length=100)


class WorkflowDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["apply", "reject"]
    preview_hash: str = Field(pattern=r"^[a-f0-9]{64}$")


class WorkflowActivity(BaseModel):
    kind: str
    resource_id: str
    version_id: str | None = None
    title: str
    reason: str
    estimated_minutes: int | None = None
    route: str
    mode: str | None = None
    read_with_adult: bool | None = None


class WorkflowStory(BaseModel):
    source_title: str
    draft_title: str
    source_id: str
    situation: str
    example: str
    choices: list[str]


class WorkflowView(BaseModel):
    id: str
    kind: Kind
    child_id: str
    status: WorkflowStatus
    mode: Literal["deterministic", "local"]
    preview_hash: str | None = None
    activities: list[WorkflowActivity] = Field(default_factory=list)
    story: WorkflowStory | None = None
    trace: list[str] = Field(default_factory=list)
    result_id: str | None = None
    expires_at: datetime


class WorkflowList(BaseModel):
    items: list[WorkflowView]


def workflow_view(row):
    payload = row.payload
    deadline = datetime.fromisoformat(payload["expires_at"])
    status = row.status
    if status == "expiry_pending" or (status in {"planning", "awaiting_review"} and deadline <= now()):
        status = "expired"
    snapshot = payload.get("snapshot", {}) if status != "expired" else {}
    return WorkflowView(
        id=row.id,
        kind=payload["workflow_kind"],
        child_id=row.child_id,
        status=status,
        mode=payload.get("mode", "deterministic"),
        preview_hash=payload.get("preview_hash") if status != "expired" else None,
        activities=snapshot.get("activities", []),
        story=snapshot.get("story"),
        trace=payload.get("trace", []),
        result_id=payload.get("result_id"),
        expires_at=deadline,
    )


def authorized_profile(db, p, request, child_id, kind):
    if kind == "story_draft" and not request.app.state.settings.social_practice_enabled:
        raise HTTPException(404, "Workflow unavailable.")
    profile = authorize_child(db, p, child_id)
    household = db.get(Household, p.household_id)
    if is_erased(db, p.household_id, child_id=child_id):
        raise HTTPException(404, "Profile unavailable.")
    if kind == "story_draft" and not (household.modules.get("help") and profile.modules.get("help")):
        raise HTTPException(403, "Social stories are disabled for this child.")
    return profile, household


def acquire_workflow_lock(db, p):
    acquire_household_barrier(db, p.household_id)
    db.scalar(select(Household).where(Household.id == p.household_id).with_for_update())


def current_editor(db, p, request):
    """Refresh this request's session and permission at each graph transition."""
    token = db.scalar(
        select(AccessToken)
        .where(AccessToken.id == request.state.auth_session_id)
        .execution_options(populate_existing=True)
    )
    actor = db.get(Caregiver, p.caregiver_id, populate_existing=True)
    membership = db.scalar(
        select(Membership)
        .where(
            Membership.household_id == p.household_id,
            Membership.caregiver_id == p.caregiver_id,
            Membership.active.is_(True),
        )
        .execution_options(populate_existing=True)
    )
    settings = request.app.state.settings
    if (
        not token
        or not actor
        or not actor.is_active
        or not membership
        or token.role != "caregiver"
        or token.user_id != p.caregiver_id
        or token.household_id != p.household_id
        or token.reauthenticated_at + timedelta(seconds=settings.recent_auth_seconds) <= now()
        or token.created_at + timedelta(seconds=settings.session_lifetime_seconds) <= now()
    ):
        raise HTTPException(403, "Sign in again with current caregiver permissions.")
    current = p.model_copy(update={"permissions": membership.permissions})
    capability(current, "manage_settings")
    capability(current, "approve_content")


def active_workflow(db, p, request, identifier, *, lock=False):
    row = owned(db, Item, identifier, p, lock=lock)
    if row.kind != "experience_workflow" or row.status == "deleted":
        raise HTTPException(404, "Workflow unavailable.")
    authorized_profile(db, p, request, row.child_id, row.payload["workflow_kind"])
    return row


def activity_source(db, query, *, lock):
    query = query.execution_options(populate_existing=True)
    source = db.scalar(query.with_for_update() if lock else query)
    if source is None:
        raise HTTPException(409, "An activity is no longer eligible. Prepare a new plan.")
    return source


def content_fingerprint(db, p, kind, identifier, version, *, lock):
    source = activity_source(
        db,
        select(ContentVersion).where(
            ContentVersion.household_id == p.household_id,
            or_(ContentVersion.child_id.is_(None), ContentVersion.child_id == p.child_id),
            ContentVersion.kind == kind,
            ContentVersion.canonical_id == identifier,
            ContentVersion.version == version,
            ContentVersion.status == "approved",
        ),
        lock=lock,
    )
    return content_source_fingerprint(source)


def content_source_fingerprint(source):
    return payload_hash(
        {
            "id": source.id,
            "canonical_id": source.canonical_id,
            "version": source.version,
            "kind": source.kind,
            "status": source.status,
            "title": source.title,
            "child_id": source.child_id,
            "payload": source.payload,
            "payload_hash": source.payload_hash,
        }
    )


def activity_fingerprint(db, p, card, *, lock=False):
    kind, identifier, version = card["kind"], card["resource_id"], card["version_id"]
    if kind == "routine":
        source = activity_source(
            db,
            select(Item).where(
                Item.household_id == p.household_id,
                or_(Item.child_id.is_(None), Item.child_id == p.child_id),
                Item.kind == kind,
                Item.id == identifier,
                Item.status == "approved",
            ),
            lock=lock,
        )
        return payload_hash(
            {
                "id": source.id,
                "kind": source.kind,
                "status": source.status,
                "title": source.title,
                "child_id": source.child_id,
                "payload": source.payload,
            }
        )
    if kind == "reading_session":
        source = activity_source(
            db,
            select(ReadingSession).where(
                ReadingSession.household_id == p.household_id,
                ReadingSession.child_id == p.child_id,
                ReadingSession.id == identifier,
                ReadingSession.passage_version == version,
                ReadingSession.status.in_(["paused", "in_progress"]),
            ),
            lock=lock,
        )
        return payload_hash(
            {
                "id": source.id,
                "child_id": source.child_id,
                "status": source.status,
                "passage_id": source.passage_id,
                "passage_version": source.passage_version,
                "passage_fingerprint": content_fingerprint(
                    db, p, "passage", source.passage_id, source.passage_version, lock=lock
                ),
                "snapshot": source.snapshot,
                "mode": source.mode,
                "responses": source.responses,
                "skipped": source.skipped,
                "assistance": source.assistance,
                "prior_exposure": source.prior_exposure,
            }
        )
    return content_fingerprint(
        db, p, {"reading": "passage", "soccer": "drill"}[kind], identifier, version, lock=lock
    )


def copied_story_payload(source):
    return source.payload | {
        "title": f"Adapted from {source.title}"[:200],
        "source_story_version_id": source.id,
        "source_story_payload_hash": source.payload_hash,
    }


def eligible_story_source(db, p, source):
    if not story_available(db, p, source) or payload_hash(source.payload) != source.payload_hash:
        return False
    try:
        payload = SocialStoryPayload.model_validate(copied_story_payload(source)).model_dump(mode="json")
        validate_story_illustration(payload, db, p.household_id, p.child_id)
        validate_story_lineage(payload, db, p.household_id, p.child_id, require_current=True)
    except ValueError:
        return False
    return True


def graph_for(db, p, request, row, saver, decision):
    kind = row.payload["workflow_kind"]
    scope = p.model_copy(update={"role": "child", "child_id": row.child_id, "demo": False, "permissions": []})

    def authorization():
        current_editor(db, p, request)
        db.expire_all()
        profile, household = authorized_profile(db, p, request, row.child_id, kind)
        db.refresh(profile, with_for_update=True)
        if not profile.active:
            raise HTTPException(404, "Profile unavailable.")
        return profile, household

    def read_sources():
        profile, household = authorization()
        at = now()
        day = at.astimezone(ZoneInfo(household.timezone)).date().isoformat()
        settings_hash = payload_hash(
            {
                "preferences": profile.preferences,
                "modules": profile.modules,
                "age_range": profile.age_range,
                "interests": profile.interests,
                "household_modules": household.modules,
                "timezone": household.timezone,
            }
        )
        if kind == "daily_plan":
            cards = next_activities(db, scope, at, respect_plan=False)
            choices = {
                card["resource_id"]: (Candidate(ref=card["resource_id"], title=card["title"]), card)
                for card in cards
            }
        else:
            rows = [
                source
                for source in visible_versions(db, scope, "social_story")
                if eligible_story_source(db, scope, source)
            ][:16]
            choices = {source.id: (Candidate(ref=source.id, title=source.title), source) for source in rows}
        return choices, day, settings_hash

    def collect():
        choices, _, _ = read_sources()
        return list(choices)

    def propose(source_ids):
        choices, day, settings_hash = read_sources()
        if set(choices) != set(source_ids):
            raise HTTPException(409, "Approved sources changed while preparing the proposal.")
        if not choices:
            row.status = "empty"
            row.payload = row.payload | {"trace": REVIEW_STEPS[:2] + ["No eligible approved sources"]}
            db.flush()
            return {"status": "empty"}
        selected, mode = choose_candidate(row.payload["goal"], [entry[0] for entry in choices.values()])
        if kind == "daily_plan":
            ordered = [selected, *(identifier for identifier in source_ids if identifier != selected)]
            cards = [choices[identifier][1] for identifier in ordered]
            snapshot = {
                "activities": cards,
                "day": day,
                "source_fingerprints": [activity_fingerprint(db, scope, card) for card in cards],
            }
        else:
            source = choices[selected][1]
            content = SocialStoryPayload.model_validate(source.payload)
            snapshot = {
                "story": {
                    "source_title": source.title,
                    "draft_title": f"Adapted from {source.title}"[:200],
                    "source_id": source.id,
                    "situation": content.situation,
                    "example": content.example,
                    "choices": [choice.label for choice in content.choices],
                },
                "source_hash": source.payload_hash,
                "source_version": source.version,
            }
        snapshot["settings_hash"] = settings_hash
        signature = payload_hash(snapshot)
        row.status = "awaiting_review"
        row.payload = row.payload | {
            "preview_hash": signature,
            "snapshot": snapshot,
            "mode": mode,
            "trace": REVIEW_STEPS,
            "version_ids": source_ids if kind == "daily_plan" else [selected],
        }
        db.flush()
        return {"status": "prepared", "preview_hash": signature}

    def validate(state):
        choices, day, settings_hash = read_sources()
        snapshot = row.payload.get("snapshot", {})
        if (
            row.status != "awaiting_review"
            or workflow_view(row).status == "expired"
            or payload_hash(snapshot) != state["preview_hash"]
            or settings_hash != snapshot.get("settings_hash")
        ):
            raise HTTPException(409, "The proposal or profile choices changed. Prepare a new proposal.")
        if kind == "daily_plan":
            if day != snapshot.get("day") or any(
                choices.get(card["resource_id"], (None, None))[1] != card for card in snapshot["activities"]
            ):
                raise HTTPException(409, "An activity changed or is no longer eligible. Prepare a new plan.")
            current = [activity_fingerprint(db, scope, card, lock=True) for card in snapshot["activities"]]
            if current != snapshot.get("source_fingerprints"):
                raise HTTPException(409, "An activity source changed. Prepare a new plan.")
        else:
            source = choices.get(snapshot["story"]["source_id"], (None, None))[1]
            if (
                not source
                or source.version != snapshot["source_version"]
                or payload_hash(source.payload) != snapshot["source_hash"]
            ):
                raise HTTPException(409, "The approved story template changed. Prepare a new draft.")

    def persist(decision):
        result_id = None
        status = "rejected"
        if decision == "apply":
            snapshot = row.payload["snapshot"]
            if kind == "daily_plan":
                result = Item(
                    household_id=p.household_id,
                    child_id=row.child_id,
                    kind="daily_plan",
                    title="Daily activity plan",
                    status="approved",
                    payload={
                        "day": snapshot["day"],
                        "items": snapshot["activities"],
                        "workflow_id": row.id,
                        "version_ids": row.payload["version_ids"],
                    },
                )
                db.add(result)
            else:
                source = db.get(ContentVersion, snapshot["story"]["source_id"])
                payload = copied_story_payload(source)
                result = create_private_draft_record(
                    db,
                    p.household_id,
                    child_id=row.child_id,
                    kind="social_story",
                    title=payload["title"],
                    payload=payload,
                )
            db.flush()
            result_id = result.id
            status = "applied"
        row.status = status
        row.payload = row.payload | {
            "result_id": result_id,
            "trace": row.payload["trace"]
            + [
                "Caregiver rejected the proposal"
                if status == "rejected"
                else "Validated current permission and approved sources",
                *(
                    []
                    if status == "rejected"
                    else ["Saved daily plan" if kind == "daily_plan" else "Saved private story draft"]
                ),
            ],
        }
        # Commit the result and idempotency marker together before the graph saves terminal state.
        db.commit()
        return {"status": status, "result_id": result_id}

    graph = build_experience_workflow(
        authorize=authorization,
        collect=collect,
        propose=propose,
        validate=validate,
        persist=persist,
        checkpointer=saver,
        submitted_decision=decision.decision if decision else None,
    )
    return graph, validate


def run_workflow(db, p, request, row, saver, decision=None):
    config = {"configurable": {"thread_id": row.id}, "recursion_limit": 12}
    with tracing_context(enabled=False):
        graph, validate = graph_for(db, p, request, row, saver, decision)
        if decision is not None and decision.decision == "apply":
            # An obviously stale approval must leave the review interrupt
            # pending so the caregiver can still reject the proposal.
            validate({"preview_hash": decision.preview_hash})
        initial = (
            Command(resume={"preview_hash": decision.preview_hash}) if decision else {"workflow_id": row.id}
        )
        graph.invoke(initial, config)


@router.post("", response_model=WorkflowView)
def start(data: WorkflowInput, request: Request, db: DB, p: Editor):
    acquire_workflow_lock(db, p)
    authorized_profile(db, p, request, data.child_id, data.kind)
    signature = payload_hash(data.model_dump())
    row = db.scalar(
        select(Item).where(
            Item.household_id == p.household_id,
            Item.kind == "experience_workflow",
            Item.payload["request_key"].as_string() == data.request_key,
        )
    )
    if row and row.payload["request_hash"] != signature:
        raise HTTPException(409, "The request key already belongs to another workflow.")
    if not row:
        recent = db.scalar(
            select(func.count())
            .select_from(Item)
            .where(
                Item.household_id == p.household_id,
                Item.kind == "experience_workflow",
                Item.created_at >= now() - timedelta(hours=1),
            )
        )
        if recent >= 30:
            raise HTTPException(429, "Hourly family workflow limit reached.")
        row = Item(
            household_id=p.household_id,
            child_id=data.child_id,
            kind="experience_workflow",
            title="Caregiver workflow",
            status="planning",
            payload={
                "workflow_kind": data.kind,
                "goal": data.goal,
                "request_key": data.request_key,
                "request_hash": signature,
                "expires_at": (now() + timedelta(hours=24)).isoformat(),
            },
        )
        db.add(row)
        db.flush()
    if workflow_view(row).status != "planning":
        return workflow_view(row)
    identifier = row.id
    # Preserve the identity across a retry and let the saver migrate before
    # the next application transaction takes locks.
    db.commit()
    with open_postgres_checkpointer(
        postgres_dsn(request.app.state.settings), household_id=p.household_id
    ) as saver:
        acquire_workflow_lock(db, p)
        db.expire_all()
        row = active_workflow(db, p, request, identifier, lock=True)
        if workflow_view(row).status == "planning":
            run_workflow(db, p, request, row, saver)
            db.commit()
    return workflow_view(row)


@router.get("", response_model=WorkflowList)
def list_workflows(db: DB, request: Request, p: Editor, child_id: str):
    authorize_child(db, p, child_id)
    if is_erased(db, p.household_id, child_id=child_id):
        raise HTTPException(404, "Profile unavailable.")
    return WorkflowList(
        items=[
            workflow_view(row)
            for row in db.scalars(
                select(Item)
                .where(
                    Item.household_id == p.household_id,
                    Item.child_id == child_id,
                    Item.kind == "experience_workflow",
                    Item.status != "deleted",
                )
                .order_by(Item.created_at.desc())
                .limit(20)
            )
            if request.app.state.settings.social_practice_enabled
            or row.payload["workflow_kind"] != "story_draft"
        ]
    )


@router.get("/{identifier}", response_model=WorkflowView)
def get_workflow(identifier: str, request: Request, db: DB, p: Editor):
    return workflow_view(active_workflow(db, p, request, identifier))


@router.post("/{identifier}/decision", response_model=WorkflowView)
def decide(identifier: str, data: WorkflowDecision, request: Request, db: DB, p: Editor):
    acquire_workflow_lock(db, p)
    row = active_workflow(db, p, request, identifier, lock=True)
    state = workflow_view(row)
    target = "applied" if data.decision == "apply" else "rejected"
    if data.preview_hash != state.preview_hash:
        raise HTTPException(409, "The decision does not match the current proposal.")
    if state.status == target:
        return state
    if state.status != "awaiting_review":
        raise HTTPException(409, "This proposal is no longer awaiting review.")
    with open_postgres_checkpointer(
        postgres_dsn(request.app.state.settings), household_id=p.household_id
    ) as saver:
        run_workflow(db, p, request, row, saver, data)
    return workflow_view(row)
