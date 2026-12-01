from datetime import date, datetime, time
from typing import Annotated, Literal
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from .api_common import capability, child, owned, payload_hash, require_recent_caregiver
from .api_journal import cleanup_media, persist_media, read_upload
from .auth import authorize_child, require_module, require_principal
from .db import get_db
from .finance import preview_csv, project_savings
from .models.application import (
    FinancialImport,
    Item,
    Job,
    JournalEntry,
    Ledger,
    Media,
    Practice,
    Reminder,
    RewardRequest,
    RoutineCompletion,
    now,
    uid,
)
from .models.identity import Household
from .rewards import award, local_day, lock_wallet, wallet_view
from .routines import TEMPLATES
from .transcription import LocalWhisperProvider

router = APIRouter()
DB = Annotated[Session, Depends(get_db)]
Caregiver = Annotated[object, Depends(require_recent_caregiver)]


def items_for(db, p, kind):
    q = select(Item).where(
        Item.household_id == p.household_id,
        Item.kind == kind,
        or_(Item.child_id == p.child_id, Item.child_id.is_(None)),
    )
    if p.role == "child" and not p.demo:
        q = q.where(Item.status == "approved")
    return list(db.scalars(q))


def item_view(item):
    return {
        **item.payload,
        "id": item.id,
        "kind": item.kind,
        "title": item.title,
        "status": item.status,
        "payload": item.payload,
        "payload_hash": payload_hash(item.payload),
        "child_id": item.child_id,
    }


def routines_for(db, p):
    household = db.get(Household, p.household_id)
    occurrence = local_day(household.timezone)
    completed = set(
        db.scalars(
            select(RoutineCompletion.routine_id).where(
                RoutineCompletion.child_id == p.child_id, RoutineCompletion.occurrence == occurrence
            )
        )
    )
    return [
        {**item_view(r), "points": r.payload.get("points", 0), "completed": r.id in completed}
        for r in items_for(db, p, "routine")
        if datetime.now(ZoneInfo(household.timezone)).weekday() in r.payload.get("weekdays", list(range(7)))
    ]


@router.get("/dashboard")
def dashboard(db: DB, request: Request, p=Depends(require_principal)):
    from .next_activity import next_activities

    profile = child(db, p)
    next_items = next_activities(db, p, now())
    household = db.get(Household, p.household_id)
    wallet = lock_wallet(db, p.household_id, profile.id)
    result = {
        "child": {"id": profile.id, "display_name": profile.display_name},
        "brand": household.display_name,
        "demo": p.demo,
        "next_activity": next_items[0] if next_items else None,
        "alternatives": next_items[1:],
        "points": wallet_view(wallet)
        if profile.modules.get("rewards", False) and household.modules.get("rewards", False)
        else None,
        "routines": routines_for(db, p)
        if profile.modules.get("routines", False) and household.modules.get("routines", False)
        else [],
        "pending_confirmations": len(
            list(
                db.scalars(
                    select(Practice.id).where(Practice.child_id == profile.id, Practice.status == "pending")
                )
            )
        )
        if profile.modules.get("soccer", False) and household.modules.get("soccer", False)
        else 0,
        "recent_activity": [],
        "provider_status": {
            "transcription": "available"
            if LocalWhisperProvider(request.app.state.settings.whisper_model_path).available
            else "unavailable",
            "generation": "disabled",
            "retrieval": "disabled",
        },
    }
    db.commit()
    return result


@router.get("/wallet")
def wallet(db: DB, p=Depends(require_module("rewards"))):
    profile = child(db, p)
    w = lock_wallet(db, p.household_id, profile.id)
    entries = db.scalars(
        select(Ledger).where(Ledger.child_id == profile.id).order_by(Ledger.created_at.desc()).limit(100)
    )
    result = {
        **wallet_view(w),
        "ledger": [
            {"id": r.id, "amount": r.amount, "reason": r.reason, "created_at": r.created_at} for r in entries
        ],
    }
    db.commit()
    return result


@router.get("/routines")
def routines(db: DB, p=Depends(require_module("routines"))):
    child(db, p)
    return {"items": routines_for(db, p)}


@router.post("/routines/{id}/complete")
def complete_routine(id: str, db: DB, p=Depends(require_module("routines"))):
    profile = child(db, p)
    r = next((r for r in items_for(db, p, "routine") if r.id == id), None)
    if r is None:
        raise HTTPException(404, "Routine not found.")
    household = db.get(Household, p.household_id)
    if datetime.now(ZoneInfo(household.timezone)).weekday() not in r.payload.get("weekdays", list(range(7))):
        raise HTTPException(409, "This routine is not scheduled for today.")
    day = local_day(household.timezone)
    w = lock_wallet(db, p.household_id, profile.id)
    done = db.scalar(
        select(RoutineCompletion.id).where(
            RoutineCompletion.child_id == profile.id,
            RoutineCompletion.routine_id == id,
            RoutineCompletion.occurrence == day,
        )
    )
    if not done:
        db.add(
            RoutineCompletion(household_id=p.household_id, child_id=profile.id, routine_id=id, occurrence=day)
        )
        award(
            db,
            p.household_id,
            profile.id,
            f"routine:{id}:{day}",
            int(r.payload.get("points", 0)),
            f"Routine: {r.title}",
            f"routine:{id}:{r.payload.get('points', 0)}",
        )
    db.commit()
    return wallet_view(w)


@router.get("/rewards")
def rewards(db: DB, p=Depends(require_module("rewards"))):
    q = select(RewardRequest).where(RewardRequest.household_id == p.household_id)
    if p.role == "child":
        q = q.where(RewardRequest.child_id == p.child_id)
    return {
        "items": [item_view(i) for i in items_for(db, p, "reward")],
        "requests": [
            {"id": r.id, "child_id": r.child_id, "title": r.title, "points": r.points, "status": r.status}
            for r in db.scalars(q)
        ],
    }


@router.get("/caregiver/rewards")
def caregiver_rewards(db: DB, p: Caregiver):
    capability(p, "approve_rewards")
    result = rewards(db, p)
    result["items"] = [
        item_view(item)
        for item in db.scalars(
            select(Item).where(
                Item.household_id == p.household_id, Item.kind == "reward", Item.status == "approved"
            )
        )
    ]
    return result


class RewardInput(BaseModel):
    request_key: str = Field(min_length=1, max_length=100)


@router.post("/rewards/{id}/request")
def request_reward(id: str, data: RewardInput, db: DB, p=Depends(require_module("rewards"))):
    profile = child(db, p)
    w = lock_wallet(db, p.household_id, profile.id)
    old = db.scalar(
        select(RewardRequest).where(
            RewardRequest.child_id == profile.id, RewardRequest.request_key == data.request_key
        )
    )
    if old:
        return {"id": old.id, "status": old.status}
    item = next((r for r in items_for(db, p, "reward") if r.id == id), None)
    if item is None:
        raise HTTPException(404, "Reward not found.")
    points = int(item.payload.get("points", 0))
    if points <= 0 or w.balance - w.reserved < points:
        raise HTTPException(409, "There are not enough available points for this reward.")
    r = RewardRequest(
        household_id=p.household_id,
        child_id=profile.id,
        reward_id=id,
        title=item.title,
        points=points,
        request_key=data.request_key,
    )
    db.add(r)
    w.reserved += points
    db.commit()
    return {"id": r.id, "status": r.status}


class Decision(BaseModel):
    action: Literal["approve", "reject", "cancel", "fulfill"]


@router.post("/caregiver/rewards/{id}/decision")
def reward_decision(id: str, data: Decision, db: DB, p: Caregiver):
    capability(p, "approve_rewards")
    r = owned(db, RewardRequest, id, p, lock=True)
    w = lock_wallet(db, p.household_id, r.child_id)
    target = {"approve": "approved", "reject": "rejected", "cancel": "canceled", "fulfill": "fulfilled"}[
        data.action
    ]
    if r.status == target:
        return {"id": r.id, "status": r.status}
    allowed = {"requested": {"approved", "rejected", "canceled"}, "approved": {"fulfilled", "canceled"}}
    if target not in allowed.get(r.status, set()):
        raise HTTPException(409, "This reward cannot make that transition.")
    if target in {"rejected", "canceled", "fulfilled"}:
        w.reserved -= r.points
    if target == "fulfilled":
        w.balance -= r.points
        db.add(
            Ledger(
                household_id=p.household_id,
                child_id=r.child_id,
                amount=-r.points,
                event_key=f"redemption:{r.id}",
                rule_version="redemption-v1",
                reason=f"Reward: {r.title}",
            )
        )
    r.status = target
    db.commit()
    return {"id": r.id, "status": r.status}


KIND_MODULE = {
    "project": "projects",
    "discovery": "discoveries",
    "game": "games",
    "sports": "soccer",
    "money_lesson": "money",
    "goal": "rewards",
    "phrase": "help",
    "routine": "routines",
    "reward": "rewards",
}


@router.get("/explore")
def explore(db: DB, kind: str | None = None, p=Depends(require_principal)):
    profile = child(db, p)
    household = db.get(Household, p.household_id)
    kinds = [kind] if kind else ["project", "discovery", "game", "sports", "money_lesson"]
    result = []
    for k in kinds:
        if (
            k not in KIND_MODULE
            or not profile.modules.get(KIND_MODULE[k], False)
            or not household.modules.get(KIND_MODULE[k], False)
        ):
            continue
        for r in items_for(db, p, k):
            if k == "game":
                from zoneinfo import ZoneInfo

                local = now().astimezone(ZoneInfo(household.timezone))
                days = r.payload.get("allowed_weekdays", list(range(7)))
                hours = r.payload.get("allowed_hours", [0, 24])
                if local.weekday() not in days or not hours[0] <= local.hour < hours[1]:
                    continue
            result.append(item_view(r))
    return {"items": result, "demo": p.demo}


@router.get("/help")
def help_talk(db: DB, p=Depends(require_module("help"))):
    profile = child(db, p)
    return {
        "phrases": [item_view(i) for i in items_for(db, p, "phrase")],
        "trusted_adults": profile.preferences.get("trusted_adults", ["Your caregiver"]),
    }


@router.get("/goals")
def goals(db: DB, p=Depends(require_module("rewards"))):
    return {"items": [item_view(i) for i in items_for(db, p, "goal")]}


class GoalInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    target: int = Field(ge=1)
    unit: str = Field(max_length=50)
    kind: str = "practice"
    child_id: str | None = None
    current: int = Field(default=0, ge=0, le=1000000)
    progress_note: str = Field(default="", max_length=1000)
    progress_date: date | None = None


@router.post("/goals")
def create_goal(data: GoalInput, db: DB, p: Caregiver):
    capability(p, "manage_settings")
    if data.child_id:
        authorize_child(db, p, data.child_id)
    r = Item(
        household_id=p.household_id,
        child_id=data.child_id,
        kind="goal",
        title=data.title,
        payload={
            "target": data.target,
            "current": data.current,
            "unit": data.unit,
            "goal_kind": data.kind,
            "progress_note": data.progress_note,
            "progress_date": data.progress_date.isoformat() if data.progress_date else None,
            "progress_source": "caregiver_recorded",
            "recorded_by": p.caregiver_id,
        },
    )
    db.add(r)
    db.commit()
    return item_view(r)


class ProjectInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    notes: str = Field(default="", max_length=5000)


@router.get("/projects")
def projects(db: DB, p=Depends(require_module("projects"))):
    return {"items": [item_view(i) for i in items_for(db, p, "saved_project")]}


@router.post("/projects")
def save_project(data: ProjectInput, db: DB, p=Depends(require_module("projects"))):
    profile = child(db, p)
    r = Item(
        household_id=p.household_id,
        child_id=profile.id,
        kind="saved_project",
        title=data.title,
        payload={"notes": data.notes},
    )
    db.add(r)
    db.commit()
    return item_view(r)


class ItemInput(BaseModel):
    kind: str
    title: str = Field(min_length=1, max_length=200)
    payload: dict = Field(default_factory=dict)
    child_id: str | None = None


class ItemEdit(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    payload: dict | None = None


def validate_item(kind, payload):
    if kind not in KIND_MODULE:
        raise HTTPException(422, "Unsupported item type.")
    if kind in {"discovery", "sports"} and (not payload.get("url") or not payload.get("source_date")):
        raise HTTPException(422, "Published discoveries and sports updates need a dated source link.")
    if payload.get("source_date"):
        try:
            date.fromisoformat(payload["source_date"])
        except (ValueError, TypeError):
            raise HTTPException(422, "Source date must use YYYY-MM-DD.") from None
    for field in ["steps", "materials"]:
        if field in payload and (
            not isinstance(payload[field], list)
            or len(payload[field]) > 40
            or any(not isinstance(value, str) or len(value) > 2000 for value in payload[field])
        ):
            raise HTTPException(422, "Materials and steps must be short lists of text.")
    if "provenance" in payload and (
        not isinstance(payload["provenance"], str) or len(payload["provenance"]) > 2000
    ):
        raise HTTPException(422, "Keep the source description under 2000 characters.")
    if kind == "goal":
        if type(payload.get("target")) is not int or payload["target"] < 1:
            raise HTTPException(422, "Goal target must be a positive whole number.")
        if type(payload.get("current", 0)) is not int or not 0 <= payload.get("current", 0) <= 1000000:
            raise HTTPException(422, "Recorded goal progress must be a nonnegative whole number.")
        if payload.get("progress_date"):
            try:
                date.fromisoformat(payload["progress_date"])
            except (TypeError, ValueError):
                raise HTTPException(422, "Use a valid date for the recorded goal progress.") from None
    if "url" in payload:
        parsed = urlparse(payload["url"])
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise HTTPException(422, "Approved links must be HTTPS URLs without credentials.")
    if "points" in payload and (
        not isinstance(payload["points"], int) or not 0 <= payload["points"] <= 100000
    ):
        raise HTTPException(422, "Points must be a nonnegative integer.")
    if kind == "game":
        days, hours = payload.get("allowed_weekdays", list(range(7))), payload.get("allowed_hours", [0, 24])
        if not isinstance(days, list) or not all(isinstance(d, int) and 0 <= d <= 6 for d in days):
            raise HTTPException(422, "Game weekdays must be 0 through 6.")
        if (
            not isinstance(hours, list)
            or len(hours) != 2
            or not all(isinstance(h, int) for h in hours)
            or not 0 <= hours[0] < hours[1] <= 24
        ):
            raise HTTPException(422, "Game hours must be an increasing start/end pair from 0 to 24.")
    if kind == "routine":
        days = payload.get("weekdays", list(range(7)))
        if not isinstance(days, list) or not days or not all(type(d) is int and 0 <= d <= 6 for d in days):
            raise HTTPException(422, "Routine weekdays must be a nonempty list from 0 to 6.")
        if payload.get("reminder_time"):
            try:
                clock = time.fromisoformat(payload["reminder_time"])
                if clock.tzinfo or clock.second or clock.microsecond:
                    raise ValueError()
            except (ValueError, TypeError):
                raise HTTPException(422, "Reminder time must be local HH:MM.") from None


@router.get("/caregiver/items")
def caregiver_items(db: DB, p: Caregiver, kind: str | None = None):
    capability(p, "manage_settings")
    q = select(Item).where(Item.household_id == p.household_id, Item.status != "deleted")
    allowed_kinds = list(KIND_MODULE)
    if {"*", "finance:manage"} & set(p.permissions):
        allowed_kinds += ["financial_record"]
    q = q.where(Item.kind.in_(allowed_kinds))
    if kind and kind.startswith("financial_"):
        capability(p, "finance:manage")
        from .lifecycle import ensure_finance_active

        ensure_finance_active(db, p.household_id)
    if not {"*", "finance:manage"} & set(p.permissions):
        q = q.where(~Item.kind.startswith("financial_"))
    if kind:
        q = q.where(Item.kind == kind)
    return {"items": [item_view(i) for i in db.scalars(q)]}


def create_routine_record(db, p, *, child_id, title, payload):
    capability(p, "manage_settings")
    validate_item("routine", payload)
    if child_id:
        authorize_child(db, p, child_id)
    return _create_item_record(db, p, "routine", child_id, title, payload)


def _create_item_record(db, p, kind, child_id, title, payload):
    row = Item(household_id=p.household_id, child_id=child_id, kind=kind, title=title, payload=payload)
    db.add(row)
    db.flush()
    return row


@router.post("/caregiver/items")
def create_item(data: ItemInput, db: DB, p: Caregiver):
    if data.kind == "routine":
        row = create_routine_record(db, p, child_id=data.child_id, title=data.title, payload=data.payload)
    else:
        capability(p, "manage_settings")
        validate_item(data.kind, data.payload)
        if data.kind in {"discovery", "sports", "game", "project", "money_lesson"}:
            capability(p, "approve_content")
        if data.child_id:
            authorize_child(db, p, data.child_id)
        row = _create_item_record(db, p, data.kind, data.child_id, data.title, data.payload)
    db.commit()
    return item_view(row)


@router.patch("/caregiver/items/{id}")
def edit_item(id: str, data: ItemEdit, db: DB, p: Caregiver):
    capability(p, "manage_settings")
    r = owned(db, Item, id, p, lock=True)
    if r.kind not in KIND_MODULE:
        raise HTTPException(403, "Use the dedicated controls for this record.")
    if r.kind.startswith("financial_"):
        capability(p, "finance:manage")
    if r.kind in {"discovery", "sports", "game", "project", "money_lesson"}:
        capability(p, "approve_content")
    if data.payload is not None:
        validate_item(r.kind, data.payload)
        r.payload = (
            {
                **r.payload,
                **data.payload,
                "progress_source": "caregiver_recorded",
                "recorded_by": p.caregiver_id,
            }
            if r.kind == "goal"
            else data.payload
        )
    if data.title is not None:
        r.title = data.title
    db.commit()
    return item_view(r)


class SupportingApproval(BaseModel):
    payload_hash: str = Field(min_length=1, max_length=64)


@router.post("/caregiver/items/{id}/approve")
def approve_supporting_item(id: str, data: SupportingApproval, db: DB, p: Caregiver):
    capability(p, "approve_content")
    item = owned(db, Item, id, p, lock=True)
    if item.kind not in {"project", "discovery", "game", "sports", "money_lesson"}:
        raise HTTPException(422, "Use this review for supporting learning content.")
    if payload_hash(item.payload) != data.payload_hash:
        raise HTTPException(409, "This content changed. Review the current version before approving.")
    validate_item(item.kind, item.payload)
    item.status = "approved"
    db.commit()
    return item_view(item)


@router.post("/caregiver/finance/preview")
async def finance_preview(db: DB, request: Request, p: Caregiver, file: UploadFile = File()):
    capability(p, "finance:manage")
    from .lifecycle import ensure_finance_active

    ensure_finance_active(db, p.household_id)
    data = await read_upload(file, 5_000_000)
    try:
        preview = preview_csv(data)
    except (ValueError, UnicodeError) as exc:
        raise HTTPException(422, str(exc)) from exc
    previous_fingerprints = {
        i.payload.get("source_fingerprint")
        for i in db.scalars(
            select(Item).where(Item.household_id == p.household_id, Item.kind == "financial_record")
        )
    }
    for row in preview["rows"]:
        if row["status"] == "valid" and row["fingerprint"] in previous_fingerprints:
            row["status"], row["reason"] = "duplicate", "This record already appears in an earlier import."
    old = db.scalar(
        select(FinancialImport).where(
            FinancialImport.household_id == p.household_id, FinancialImport.content_hash == preview["hash"]
        )
    )
    if old:
        return {
            **old.preview,
            "preview_id": old.id,
            "preview_hash": old.content_hash,
            "duplicate_import": True,
        }
    media = persist_media(db, request.app.state.settings, p, data, "text/csv", "financial", ".csv")
    r = FinancialImport(
        household_id=p.household_id, media_id=media.id, content_hash=preview["hash"], preview=preview
    )
    db.add(r)
    db.commit()
    return {**preview, "preview_id": r.id, "preview_hash": r.content_hash, "duplicate_import": False}


class ImportApply(BaseModel):
    preview_id: str
    preview_hash: str


@router.post("/caregiver/finance/import")
def finance_import(data: ImportApply, db: DB, p: Caregiver):
    capability(p, "finance:manage")
    from .lifecycle import ensure_finance_active

    ensure_finance_active(db, p.household_id)
    db.execute(select(Household.id).where(Household.id == p.household_id).with_for_update())
    r = owned(db, FinancialImport, data.preview_id, p, lock=True)
    if r.content_hash != data.preview_hash:
        raise HTTPException(409, "Preview changed.")
    if r.status == "imported":
        return {"status": "imported", "duplicate_import": True}
    fingerprints = {
        i.payload.get("source_fingerprint")
        for i in db.scalars(
            select(Item).where(Item.household_id == p.household_id, Item.kind == "financial_record")
        )
    }
    imported, new_duplicates = 0, 0
    for row in r.preview["rows"]:
        if row["status"] == "valid" and row["fingerprint"] in fingerprints:
            new_duplicates += 1
        elif row["status"] == "valid":
            db.add(
                Item(
                    household_id=p.household_id,
                    kind="financial_record",
                    title=f"Import row {row['line']}",
                    payload={
                        **row["data"],
                        "source_import_id": r.id,
                        "source_line": row["line"],
                        "source_fingerprint": row["fingerprint"],
                    },
                )
            )
            fingerprints.add(row["fingerprint"])
            imported += 1
    r.status = "imported"
    db.commit()
    return {
        "status": r.status,
        "imported_rows": imported,
        "duplicates_since_preview": new_duplicates,
        "message": "Valid rows imported; excluded rows remain in the preview report.",
    }


class Projection(BaseModel):
    starting_balance: str
    monthly_contribution: str
    years: int
    annual_growth: str
    annual_inflation: str
    currency: str


@router.post("/caregiver/finance/projection")
def projection(data: Projection, db: DB, p: Caregiver):
    capability(p, "finance:manage")
    from .lifecycle import ensure_finance_active

    ensure_finance_active(db, p.household_id)
    try:
        return project_savings(**data.model_dump())
    except Exception as exc:
        raise HTTPException(422, "Check the monetary values, currency and rate assumptions.") from exc


@router.get("/caregiver/export")
def export_data(db: DB, p: Caregiver):
    from .lifecycle import BACKUP_NOTE, _snapshot, authorize_scope, collect_scope

    scope = {"type": "household", "id": None, "include_journals": True, "include_finance": True}
    authorize_scope(db, p, scope, "export")
    records = _snapshot(collect_scope(db, p.household_id, scope, "export"))
    for media in records.get("media", []):
        media.pop("key", None)
    return {
        "exported_at": now(),
        "household_id": p.household_id,
        "household": _snapshot({}, db.get(Household, p.household_id))["household"],
        "records": records,
        "note": "Record-only compatibility export. Use Data controls for a private JSON and media ZIP. "
        + BACKUP_NOTE,
    }


@router.delete("/caregiver/journals/{id}")
def delete_journal(id: str, db: DB, request: Request, p: Caregiver):
    capability(p, "delete_data")
    capability(p, "view_journals")
    r = owned(db, JournalEntry, id, p)
    from .models.application import Draft

    # Match worker/save lock order: the resource first, then its job rows.
    draft = owned(db, Draft, r.draft_id, p, lock=True)
    r = owned(db, JournalEntry, id, p, lock=True)
    for job in db.scalars(select(Job).where(Job.resource_id == draft.id).with_for_update()):
        job.generation, job.status, job.result = uid(), "canceled", {}
        if job.media_id:
            cleanup_media(db, request.app.state.settings, db.get(Media, job.media_id))
    draft.text, draft.status, draft.revision = "", "deleted", draft.revision + 1
    for attachment in db.scalars(
        select(Item)
        .where(Item.household_id == p.household_id, Item.kind == "journal_photo")
        .with_for_update()
    ):
        if attachment.payload.get("entry_id") == r.id:
            media = db.get(Media, attachment.payload.get("media_id"))
            if media:
                cleanup_media(db, request.app.state.settings, media)
            attachment.payload, attachment.status = {}, "deleted"
    db.execute(
        delete(Item).where(
            Item.household_id == p.household_id,
            Item.child_id == r.child_id,
            Item.kind == "journal_highlight",
            Item.payload["entry_id"].as_string() == r.id,
        )
    )
    db.delete(r)
    db.commit()
    return {
        "status": "deleted",
        "backup_note": "Copies in retained backups expire under the backup retention policy.",
    }


class TemplateInput(BaseModel):
    child_id: str | None = None
    preview_hash: str | None = None


def template_preview(name, data, db, p):
    capability(p, "manage_settings")
    if name not in TEMPLATES:
        raise HTTPException(404, "Routine template not found.")
    if data.child_id:
        authorize_child(db, p, data.child_id)
    household = db.get(Household, p.household_id)
    preview = {
        "name": name,
        "child_id": data.child_id,
        "timezone": household.timezone,
        "items": [
            {
                "title": title,
                "payload": {
                    "reminder_time": at,
                    "weekdays": list(range(7)),
                    "points": 0,
                    "template": name,
                    "template_version": 1,
                    "template_index": i,
                },
            }
            for i, (title, at) in enumerate(TEMPLATES[name])
        ],
    }
    return {**preview, "preview_hash": payload_hash(preview)}


@router.get("/caregiver/routine-templates")
def routine_templates(p: Caregiver):
    capability(p, "manage_settings")
    return {
        "items": [
            {"name": name, "title": name.replace("_", " ").title(), "count": len(rows)}
            for name, rows in TEMPLATES.items()
        ]
    }


@router.post("/caregiver/routine-templates/{name}/preview")
def preview_routine_template(name: str, data: TemplateInput, db: DB, p: Caregiver):
    return template_preview(name, data, db, p)


@router.post("/caregiver/routine-templates/{name}/apply")
def apply_routine_template(name: str, data: TemplateInput, db: DB, p: Caregiver):
    db.scalar(select(Household).where(Household.id == p.household_id).with_for_update())
    preview = template_preview(name, data, db, p)
    if data.preview_hash != preview["preview_hash"]:
        raise HTTPException(409, "Preview changed. Review the current routine template before applying it.")
    existing = list(
        db.scalars(
            select(Item).where(
                Item.household_id == p.household_id, Item.kind == "routine", Item.child_id == data.child_id
            )
        )
    )
    applied = []
    for index, row in enumerate(preview["items"]):
        item = next(
            (
                item
                for item in existing
                if item.payload.get("template") == name and item.payload.get("template_index") == index
            ),
            None,
        )
        if item is None:
            item = Item(household_id=p.household_id, child_id=data.child_id, kind="routine", **row)
            db.add(item)
            db.flush()
        applied.append(item_view(item))
    db.commit()
    return {"items": applied, "message": "Template added. Existing customized tasks were preserved."}


@router.get("/reminders")
def reminders(db: DB, p=Depends(require_module("routines"))):
    child(db, p)
    household = db.get(Household, p.household_id)
    rows = db.scalars(
        select(Reminder)
        .where(
            Reminder.household_id == p.household_id,
            Reminder.child_id == p.child_id,
            Reminder.status == "ready",
            Reminder.occurrence == local_day(household.timezone),
        )
        .order_by(Reminder.due_at)
    )
    routines = {r["id"]: r for r in routines_for(db, p)}
    return {
        "items": [
            {
                "id": r.id,
                "routine_id": r.routine_id,
                "title": routines[r.routine_id]["title"],
                "due_at": r.due_at,
            }
            for r in rows
            if r.routine_id in routines and not routines[r.routine_id]["completed"]
        ]
    }


class LedgerCorrection(BaseModel):
    child_id: str
    amount: int = Field(ge=-100000, le=100000)
    reason: str = Field(min_length=5, max_length=178)
    request_key: str = Field(min_length=1, max_length=100)


@router.post("/caregiver/wallet/corrections")
def correct_points(data: LedgerCorrection, db: DB, p: Caregiver):
    capability(p, "approve_rewards")
    authorize_child(db, p, data.child_id)
    wallet = lock_wallet(db, p.household_id, data.child_id)
    key = f"caregiver-correction:{data.request_key}"
    old = db.scalar(select(Ledger).where(Ledger.child_id == data.child_id, Ledger.event_key == key))
    if old:
        if old.amount != data.amount:
            raise HTTPException(409, "This correction request already has a different amount.")
    else:
        if wallet.balance + data.amount < wallet.reserved:
            raise HTTPException(409, "This correction would spend points reserved for a reward.")
        db.add(
            Ledger(
                household_id=p.household_id,
                child_id=data.child_id,
                amount=data.amount,
                reason=f"Caregiver correction: {data.reason}",
                event_key=key,
                rule_version=f"caregiver:{p.caregiver_id}",
            )
        )
        wallet.balance += data.amount
    db.commit()
    return wallet_view(wallet)
