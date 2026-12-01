"""Household-scoped proposals with explicit, transactional caregiver decisions."""

from datetime import timedelta

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import func, select

from .agents.provider import configured_provider
from .agents.runner import plan
from .agents.schemas import AgentProposal, AgentRequest, ProposalEdits
from .agents.tools import SPECIALISTS, candidates, scope
from .api_catalog import AuthorInput, create_version
from .api_common import capability, owned, payload_hash
from .api_family import DB, Caregiver, ItemInput, create_item
from .lifecycle import acquire_household_barrier
from .models.agents import ProposalRecord
from .models.application import ContentVersion, Outbox, now
from .models.identity import Household

router = APIRouter(prefix="/agents/proposals")


def check_read_grants(row, principal):
    permission = row.details.get("source_permission")
    if permission:
        capability(principal, permission)


def view(row):
    state = row.status
    if state in {"pending", "planning"} and row.expires_at <= now():
        state = "expired"
    return AgentProposal(
        id=row.id,
        kind=row.kind,
        child_id=row.child_id,
        review_status=state,
        expires_at=row.expires_at,
        **{k: row.details[k] for k in ("mode", "source_refs", "proposed_actions", "explanation")},
    )


@router.post("", response_model=AgentProposal)
def generate(data: AgentRequest, request: Request, db: DB, p: Caregiver):
    acquire_household_barrier(db, p.household_id)
    scope(db, p, data.kind, data.child_id)
    signature = payload_hash(data.model_dump())
    db.scalar(select(Household).where(Household.id == p.household_id).with_for_update())
    existing = db.scalar(
        select(ProposalRecord).where(
            ProposalRecord.household_id == p.household_id, ProposalRecord.request_key == data.request_key
        )
    )
    if existing:
        if existing.request_hash != signature:
            raise HTTPException(409, "Request key already used for another proposal.")
        check_read_grants(existing, p)
        return view(existing)
    usage = db.scalar(
        select(func.count())
        .select_from(ProposalRecord)
        .where(
            ProposalRecord.household_id == p.household_id,
            ProposalRecord.created_at >= now() - timedelta(hours=1),
        )
    )
    if usage >= 30:
        raise HTTPException(429, "Hourly family proposal limit reached.")
    row = ProposalRecord(
        household_id=p.household_id,
        child_id=data.child_id,
        kind=data.kind,
        request_key=data.request_key,
        request_hash=signature,
        status="planning",
        expires_at=now() + timedelta(hours=24),
        details={
            "source_refs": [],
            "proposed_actions": [],
            "mode": "deterministic",
            "explanation": "Preparing a proposal.",
        },
    )
    try:
        provider = configured_provider()
    except ValueError:
        raise HTTPException(503, "Local planning configuration is incomplete.") from None
    db.add(row)
    db.flush()
    if provider:
        row.details = {
            **row.details,
            "mode": "local",
            "work": {
                "goal": data.goal,
                "input_refs": data.input_refs,
                "session_id": request.state.auth_session_id,
            },
        }
        db.add(Outbox(household_id=p.household_id, kind="agent_plan", resource_id=row.id))
        db.commit()
        return view(row)
    proposal_id = row.id
    db.commit()

    return finish_plan(db, p, proposal_id, data, None)


def finish_plan(db, p, proposal_id, data, provider, authorized=lambda: True):
    def read(tool=None):
        return candidates(db, p, data.kind, data.child_id, data.input_refs, tool=tool)

    readers = read
    if data.kind == "planner" and not data.input_refs:
        readers = {
            "read_enabled_goals": lambda: read("read_enabled_goals"),
            "read_routines": lambda: read("read_routines"),
        }

    def cancelled():
        return not authorized() or (
            db.scalar(
                select(ProposalRecord.status).where(
                    ProposalRecord.household_id == p.household_id, ProposalRecord.id == proposal_id
                )
            )
            != "planning"
        )

    try:
        result = plan(
            data.kind,
            data.goal,
            readers,
            provider=provider,
            cancelled=cancelled,
            seconds=30 if provider else 3,
        )
    except (ValueError, HTTPException) as error:
        db.expire_all()
        row = owned(db, ProposalRecord, proposal_id, p, lock=True)
        if row.status == "planning":
            row.status = "failed"
            row.details = {**row.details, "explanation": "Planning was unavailable."}
            row.details.pop("work", None)
            db.commit()
        if row.status == "cancelled":
            return view(row)
        if isinstance(error, HTTPException):
            raise
        raise HTTPException(503, "Planning was unavailable.") from None
    db.expire_all()
    row = owned(db, ProposalRecord, proposal_id, p, lock=True)
    if view(row).review_status != "planning":
        return view(row)
    selected = next((s for s in result["rows"] if s.ref == result.get("selected")), None)
    specialist = SPECIALISTS[data.kind]
    actions = (
        [
            {
                "kind": specialist.ACTION,
                "source_ref": selected.ref,
                "weekdays": list(range(7)) if specialist.ACTION == "add_routine" else None,
                "title": f"{specialist.PREFIX}: {selected.title}",
            }
        ]
        if selected
        else []
    )
    row.status = "pending" if selected else "empty"
    row.details = {
        "source_refs": [selected.ref] if selected else [],
        "proposed_actions": actions,
        "mode": result["mode"],
        "audit": result["audit"],
        "fingerprint": selected.fingerprint if selected else None,
        "source_permission": selected.required_permission if selected else None,
        "explanation": (
            "Selected an eligible source for your goal. Review before applying."
            if selected
            else "No eligible sources are available for this activity."
        ),
    }
    db.commit()
    return view(row)


@router.get("/{id}", response_model=AgentProposal)
def proposal(id: str, db: DB, p: Caregiver):
    row = owned(db, ProposalRecord, id, p)
    scope(db, p, row.kind, row.child_id)
    check_read_grants(row, p)
    return view(row)


@router.post("/{id}/cancel", response_model=AgentProposal)
def cancel(id: str, db: DB, p: Caregiver):
    row = owned(db, ProposalRecord, id, p, lock=True)
    scope(db, p, row.kind, row.child_id)
    check_read_grants(row, p)
    if row.status == "cancelled":
        return view(row)
    if view(row).review_status not in {"planning", "pending"}:
        raise HTTPException(409, "Proposal is no longer awaiting a decision.")
    row.status = "cancelled"
    row.details = {key: value for key, value in row.details.items() if key != "work"}
    db.commit()
    return view(row)


@router.post("/{id}/apply", response_model=AgentProposal)
def apply(id: str, db: DB, p: Caregiver, edits: ProposalEdits | None = None):
    acquire_household_barrier(db, p.household_id)
    # Canonical authoring takes this lock too. Keep lock order identical.
    db.scalar(select(Household).where(Household.id == p.household_id).with_for_update())
    row = owned(db, ProposalRecord, id, p, lock=True)
    scope(db, p, row.kind, row.child_id)
    check_read_grants(row, p)
    if row.status == "applied":
        return view(row)
    if view(row).review_status != "pending":
        raise HTTPException(409, "Proposal is no longer awaiting a decision.")
    (source,) = candidates(db, p, row.kind, row.child_id, row.details["source_refs"], lock=True)
    if source.fingerprint != row.details["fingerprint"]:
        raise HTTPException(409, "The source changed. Prepare a new proposal.")
    (action,) = row.details["proposed_actions"]
    if edits and edits.title:
        action = {**action, "title": edits.title}
        row.details = {**row.details, "proposed_actions": [action]}
    days = edits.weekdays if edits and edits.weekdays else action.get("weekdays") or list(range(7))
    if row.kind != "curator":
        action = {**action, "weekdays": days}
        row.details = {**row.details, "proposed_actions": [action]}
    row.status = "applied"
    if row.kind == "curator":
        if edits and edits.weekdays:
            raise HTTPException(422, "Weekdays apply to routines only.")
        original = db.get(ContentVersion, source.ref)
        draft = create_version(
            db,
            p.household_id,
            AuthorInput(
                kind="discovery",
                title=action["title"],
                payload=original.payload | {"visibility": "household"},
            ),
        )
        draft.child_id = row.child_id
        row.details = {**row.details, "result_id": draft.id}
        db.commit()
    else:
        create_item(
            ItemInput(
                kind="routine",
                child_id=row.child_id,
                title=action["title"],
                payload={"weekdays": days, "points": 0, "source_version_id": source.ref},
            ),
            db,
            p,
        )
    return view(row)
