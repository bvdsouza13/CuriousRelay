import hashlib
import json
from datetime import timedelta
from typing import TypeVar

from fastapi import Depends, HTTPException, Request
from sqlalchemy import or_, select

from .auth import require_caregiver, require_module
from .models.application import ContentVersion, now
from .models.identity import ChildProfile

T = TypeVar("T")


def payload_hash(payload: dict) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def owned(db, model: type[T], id: str, principal, *, lock: bool = False) -> T:
    query = select(model).where(model.id == id, model.household_id == principal.household_id)
    if principal.role == "child":
        query = query.where(model.child_id == principal.child_id)
    if lock:
        query = query.with_for_update()
    value = db.scalar(query)
    if value is None:
        raise HTTPException(404, "Record not found.")
    from .lifecycle import is_erased

    if is_erased(
        db,
        principal.household_id,
        child_id=getattr(value, "child_id", None),
        content_id=id if model is ContentVersion else None,
    ):
        raise HTTPException(404, "Record not found.")
    return value


def child(db, principal) -> ChildProfile:
    if not principal.child_id:
        raise HTTPException(409, "Choose a child profile first.")
    return (
        owned(db, ChildProfile, principal.child_id, principal)
        if principal.role != "child"
        else _child(db, principal)
    )


def _child(db, principal):
    record = db.scalar(
        select(ChildProfile).where(
            ChildProfile.id == principal.child_id,
            ChildProfile.household_id == principal.household_id,
            ChildProfile.active.is_(True),
        )
    )
    if record is None:
        raise HTTPException(403, "This child profile is unavailable.")
    return record


def capability(principal, name: str):
    aliases = {
        "manage_settings": "settings:manage",
        "view_journals": "journals:read",
        "approve_content": "content:approve",
        "approve_rewards": "rewards:approve",
        "export_data": "data:export",
        "delete_data": "data:delete",
    }
    if principal.role != "caregiver" or not (
        {name, aliases.get(name, name), "*"} & set(principal.permissions)
    ):
        raise HTTPException(403, "This caregiver permission is required.")


def require_recent_caregiver(request: Request, p=Depends(require_caregiver)):
    if now() - request.state.reauthenticated_at > timedelta(
        seconds=request.app.state.settings.recent_auth_seconds
    ):
        raise HTTPException(403, "Sign in again before this caregiver action.")
    return p


def visible_versions(db, principal, kind: str):
    q = select(ContentVersion).where(
        ContentVersion.household_id == principal.household_id, ContentVersion.kind == kind
    )
    if principal.role == "child":
        q = q.where(or_(ContentVersion.child_id.is_(None), ContentVersion.child_id == principal.child_id))
    if not principal.demo:
        q = q.where(ContentVersion.status == "approved")
    else:
        q = q.where(ContentVersion.status.in_(["approved", "pending_review"]))
    from .lifecycle import is_erased

    seen, result = set(), []
    for row in db.scalars(q.order_by(ContentVersion.created_at.desc())):
        if row.canonical_id in seen or (
            row.status == "pending_review" and row.payload.get("origin") != "original_demo"
        ):
            continue
        if is_erased(db, principal.household_id, child_id=row.child_id, content_id=row.id):
            continue
        seen.add(row.canonical_id)
        result.append(row)
    return result


def ensure_module(db, p, module):
    return require_module(module)(principal=p, db=db)
