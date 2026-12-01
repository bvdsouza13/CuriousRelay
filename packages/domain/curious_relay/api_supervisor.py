"""Caregiver-facing supervisor requests and review."""

from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import Field
from sqlalchemy import select

from .agents.specialist_services import child_scope
from .agents.supervisor import close_parent_interrupt
from .agents.supervisor_schemas import Contract, Identifier, Minutes, ProposedEffect, SupervisorRequest
from .api_common import payload_hash
from .api_experience_workflows import DB, Editor, acquire_workflow_lock, current_editor
from .models.application import Item, now
from .models.identity import Household
from .supervisor_service import (
    OPEN,
    allowed_domains,
    apply_bundle,
    enforce_quota,
    enqueue,
    revision_fields,
    today,
    validate_bundle,
    view,
)

router = APIRouter(prefix="/agents/supervisor/runs")


class Message(Contract):
    text: str = Field(min_length=1, max_length=1000)
    expected_revision: int
    request_key: Identifier


class Edits(Contract):
    accept_partial: bool = False
    expected_revision: int
    effects: Annotated[list[ProposedEffect], Field(min_length=1, max_length=6)]
    allocations: dict[Identifier, Minutes] = Field(default_factory=dict)


class Decision(Contract):
    revision: int
    decision: Literal["apply", "reject"]
    preview_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    request_key: Identifier


def enabled(request):
    if not request.app.state.settings.supervisor_enabled:
        raise HTTPException(403, "Planning is disabled.")


def fetch(db, p, identifier):
    row = db.scalar(
        select(Item).where(
            Item.household_id == p.household_id,
            Item.id == identifier,
            Item.kind == "supervisor_workflow",
            Item.status != "deleted",
        )
    )
    if not row:
        raise HTTPException(404, "Plan unavailable.")
    child_scope(db, p, row.child_id)
    return row


def restricted_view(db, p, row, settings):
    result = view(row)
    allowed = set(allowed_domains(db, p, row, settings)) if row.payload.get("request") else set()
    if result["preview"] and any(c["domain"] not in allowed for c in result["preview"]["candidates"]):
        result["preview"] = None
    return result


@router.post("", status_code=202)
def start(body: SupervisorRequest, request: Request, db: DB, p: Editor):
    enabled(request)
    acquire_workflow_lock(db, p)
    current_editor(db, p, request)
    child_scope(db, p, body.child_id)
    signature = payload_hash(body.model_dump(mode="json"))
    existing = db.scalar(
        select(Item).where(
            Item.kind == "supervisor_workflow",
            Item.household_id == p.household_id,
            Item.payload["request_key"].as_string() == body.request_key,
        )
    )
    if existing:
        if existing.payload.get("request_hash") != signature:
            raise HTTPException(409, "Request key already used.")
        return restricted_view(db, p, existing, request.app.state.settings)
    if today(db.get(Household, p.household_id)) != body.local_date:
        raise HTTPException(422, "Choose today in the household timezone.")
    enforce_quota(db, p.household_id)
    row = Item(
        household_id=p.household_id,
        child_id=body.child_id,
        kind="supervisor_workflow",
        title="Family plan",
        status="queued",
        payload={
            **revision_fields(),
            "goal": body.goal,
            "request_key": body.request_key,
            "request_hash": signature,
            "request": body.model_dump(mode="json"),
            "session_id": request.state.auth_session_id,
            "revision": 1,
            "turns": [],
            "source_refs": [],
            "expires_at": (now() + timedelta(hours=24)).isoformat(),
            "local_date": body.local_date.isoformat(),
        },
    )
    db.add(row)
    db.flush()
    enqueue(db, row)
    db.commit()
    return view(row)


@router.get("")
def list_runs(request: Request, db: DB, p: Editor, child_id: str):
    child_scope(db, p, child_id)
    rows = db.scalars(
        select(Item)
        .where(
            Item.kind == "supervisor_workflow",
            Item.household_id == p.household_id,
            Item.child_id == child_id,
            Item.status != "deleted",
        )
        .order_by(Item.created_at.desc())
        .limit(100)
    )
    return {"runs": [restricted_view(db, p, row, request.app.state.settings) for row in rows]}


@router.get("/{identifier}")
def get_run(identifier: str, request: Request, db: DB, p: Editor):
    return restricted_view(db, p, fetch(db, p, identifier), request.app.state.settings)


def locked(db, p, request, identifier):
    acquire_workflow_lock(db, p)
    current_editor(db, p, request)
    return fetch(db, p, identifier)


@router.post("/{identifier}/messages", status_code=202)
def message(identifier: str, body: Message, request: Request, db: DB, p: Editor):
    enabled(request)
    row = locked(db, p, request, identifier)
    data = row.payload
    key = payload_hash(body.model_dump())
    for turn in data.get("turns", []):
        if turn["key"] == body.request_key:
            if turn["hash"] != key:
                raise HTTPException(409, "Request key already used.")
            return restricted_view(db, p, row, request.app.state.settings)
    if (
        view(row)["status"] not in {"awaiting_review", "awaiting_input"}
        or data["revision"] != body.expected_revision
        or len(data["turns"]) >= 5
    ):
        raise HTTPException(409, "Review the current plan before sending another message.")
    enforce_quota(db, p.household_id)
    rev = data["revision"] + 1
    db.add(
        Item(
            household_id=row.household_id,
            child_id=row.child_id,
            kind="supervisor_step",
            title="Parent turn",
            status="complete",
            payload={"run_id": row.id, "revision": rev, "task_id": "parent-turn"},
        )
    )
    row.payload = {
        **data,
        **revision_fields(),
        "revision": rev,
        "session_id": request.state.auth_session_id,
        "turns": [*data["turns"], {"text": body.text, "hash": key, "key": body.request_key}],
    }
    row.status = "queued"
    enqueue(db, row)
    db.commit()
    return view(row)


@router.post("/{identifier}/cancel")
def cancel(identifier: str, request: Request, db: DB, p: Editor):
    row = locked(db, p, request, identifier)
    if view(row)["status"] in OPEN:
        row.status = "cancelled"
        db.commit()
    return restricted_view(db, p, row, request.app.state.settings)


@router.post("/{identifier}/preview")
def edit(identifier: str, body: Edits, request: Request, db: DB, p: Editor):
    enabled(request)
    row = locked(db, p, request, identifier)
    if view(row)["status"] != "awaiting_review" or row.payload["revision"] != body.expected_revision:
        raise HTTPException(409, "Refresh the current preview.")
    rev = body.expected_revision + 1
    previously_incomplete = any(
        issue.startswith("No ") and issue.endswith(" activity selected.")
        for issue in row.payload["preview"]["unresolved"]
    )
    narrowed = body.accept_partial or not previously_incomplete
    preview = validate_bundle(
        db, p, row, dict(effects=body.effects, allocations=body.allocations, revision=rev, narrowed=narrowed)
    )
    allowed = allowed_domains(db, p, row, request.app.state.settings)
    if any(c["domain"] not in allowed for c in preview["candidates"]):
        raise HTTPException(409, "Available modules changed.")
    row.payload = {**row.payload, "revision": rev, "preview": preview}
    db.commit()
    return view(row)


@router.post("/{identifier}/decision")
def decide(identifier: str, body: Decision, request: Request, db: DB, p: Editor):
    row = locked(db, p, request, identifier)
    data = row.payload
    if row.status in {"applied", "rejected"} and data.get("receipt") == body.model_dump():
        response = restricted_view(db, p, row, request.app.state.settings)
        db.commit()
        close_parent_interrupt(request.app.state.settings, p.household_id, identifier)
        return response
    if body.decision == "apply":
        enabled(request)
        if data.get("preview") and any(
            c["domain"] not in allowed_domains(db, p, row, request.app.state.settings)
            for c in data["preview"]["candidates"]
        ):
            raise HTTPException(409, "Available modules changed.")
        result = apply_bundle(db, p, row.id, body.revision, body.preview_hash, body.request_key)
        db.commit()
        close_parent_interrupt(request.app.state.settings, p.household_id, row.id)
        return result
    if (
        view(row)["status"] != "awaiting_review"
        or data["revision"] != body.revision
        or data["preview"]["preview_hash"] != body.preview_hash
    ):
        raise HTTPException(409, "Refresh the current preview.")
    row.status = "rejected"
    row.payload = {**data, "receipt": body.model_dump()}
    db.commit()
    close_parent_interrupt(request.app.state.settings, p.household_id, row.id)
    return restricted_view(db, p, row, request.app.state.settings)


@router.get("/{identifier}/sources/{candidate_id}")
def inspect_source(
    identifier: str,
    candidate_id: str,
    request: Request,
    db: DB,
    p: Editor,
    revision: Annotated[int, Query(ge=1)],
    preview_hash: Annotated[str, Query(pattern=r"^[0-9a-f]{64}$")],
):
    from .supervisor_sources import source_details

    row = fetch(db, p, identifier)
    current = restricted_view(db, p, row, request.app.state.settings)
    preview = current["preview"]
    if current["revision"] != revision or (preview and preview["preview_hash"] != preview_hash):
        raise HTTPException(409, "Refresh the current preview before viewing its source.")
    candidate = next((c for c in (preview or {}).get("candidates", []) if c["id"] == candidate_id), None)
    if candidate is None:
        raise HTTPException(404, "Source unavailable.")
    return source_details(db, child_scope(db, p, row.child_id), candidate)
