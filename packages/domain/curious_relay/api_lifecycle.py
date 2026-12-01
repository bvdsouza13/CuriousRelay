"""Caregiver-authorized concrete deletion previews and private archive jobs."""

import hashlib
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from .api_common import capability, require_recent_caregiver
from .auth import Principal, require_caregiver
from .db import get_db
from .lifecycle import (
    authorize_scope,
    confirm_erasure,
    operation_view,
    preview_operation,
    verify_export_snapshot,
)
from .models.application import now
from .models.lifecycle import LifecycleOperation
from .storage import media_store

router = APIRouter(prefix="/lifecycle", tags=["Data lifecycle"])
DB = Annotated[Session, Depends(get_db)]
Caregiver = Annotated[Principal, Depends(require_caregiver)]
Recent = Annotated[Principal, Depends(require_recent_caregiver)]


class LifecycleScope(BaseModel):
    type: Literal["household", "profile", "content", "finance"] = "household"
    id: str | None = Field(default=None, min_length=1, max_length=100)
    include_journals: bool = False
    include_finance: bool = False

    @model_validator(mode="after")
    def require_target(self):
        if self.type in {"profile", "content"} and not self.id:
            raise ValueError("Select the profile or content identifier.")
        if self.type in {"household", "finance"} and self.id is not None:
            raise ValueError("This scope does not take a resource identifier.")
        return self


class LifecycleRequest(BaseModel):
    scope: LifecycleScope
    request_key: str = Field(min_length=8, max_length=100)


class ErasureConfirmation(BaseModel):
    preview_hash: str = Field(min_length=64, max_length=64)
    confirmation: str = Field(min_length=1, max_length=100)


def _operation(db, p, identifier, *, lock=False):
    query = select(LifecycleOperation).where(
        LifecycleOperation.id == identifier,
        LifecycleOperation.household_id == p.household_id,
        LifecycleOperation.actor_id == p.caregiver_id,
    )
    if lock:
        query = query.with_for_update()
    op = db.scalar(query)
    if not op:
        raise HTTPException(404, "Operation not found.")
    capability(p, "delete_data" if op.action == "delete" else "export_data")
    return op


@router.post("/deletions/preview")
def deletion_preview(data: LifecycleRequest, db: DB, p: Recent):
    op = preview_operation(db, p, data.scope.model_dump(), "delete", data.request_key)
    db.commit()
    return operation_view(op)


@router.post("/deletions/{id}/confirm")
def delete_confirmed(id: str, data: ErasureConfirmation, db: DB, p: Recent):
    op = _operation(db, p, id, lock=True)
    confirm_erasure(db, p, op, data.preview_hash, data.confirmation)
    db.commit()
    return operation_view(op)


@router.post("/exports")
def export_package(data: LifecycleRequest, db: DB, p: Recent):
    op = preview_operation(db, p, data.scope.model_dump(), "export", data.request_key)
    db.commit()
    return operation_view(op)


@router.get("/operations")
def operations(db: DB, p: Caregiver):
    permitted = []
    if {"*", "delete_data", "data:delete"} & set(p.permissions):
        permitted.append("delete")
    if {"*", "export_data", "data:export"} & set(p.permissions):
        permitted.append("export")
    if not permitted:
        raise HTTPException(403, "Data lifecycle permission is required.")
    return {
        "operations": [
            operation_view(op)
            for op in db.scalars(
                select(LifecycleOperation)
                .where(
                    LifecycleOperation.household_id == p.household_id,
                    LifecycleOperation.actor_id == p.caregiver_id,
                    LifecycleOperation.action.in_(permitted),
                )
                .order_by(LifecycleOperation.created_at.desc())
                .limit(100)
            )
        ]
    }


@router.get("/operations/{id}")
def operation_status(id: str, db: DB, p: Caregiver):
    return operation_view(_operation(db, p, id))


@router.post("/operations/{id}/retry")
def retry_operation(id: str, db: DB, p: Recent):
    op = _operation(db, p, id, lock=True)
    authorize_scope(db, p, op.scope, op.action)
    if op.status not in {"retry", "queued"}:
        raise HTTPException(409, "Only incomplete operations can be retried.")
    op.status, op.error, op.attempts, op.lease_until = "queued", None, 0, None
    db.commit()
    return operation_view(op)


@router.get("/exports/{id}/download")
def download_export(id: str, db: DB, request: Request, p: Caregiver):
    op = _operation(db, p, id, lock=True)
    if op.action != "export":
        raise HTTPException(404, "Export not found.")
    authorize_scope(db, p, op.scope, "export")
    if op.status != "complete" or not op.package_key or not op.expires_at or op.expires_at <= now():
        raise HTTPException(409, "This private export is not ready or has expired.")
    try:
        data = media_store(request.app.state.settings).read(op.package_key)
    except (FileNotFoundError, OSError):
        raise HTTPException(503, "Private export storage is unavailable. Retry later.") from None
    if hashlib.sha256(data).hexdigest() != op.package_sha256:
        raise HTTPException(503, "Private export integrity check failed. Create a fresh export.")
    verify_export_snapshot(db, op, data)
    return Response(
        data,
        media_type="application/zip",
        headers={
            "Cache-Control": "private, no-store",
            "Pragma": "no-cache",
            "Content-Disposition": 'attachment; filename="curious-relay-private-export.zip"',
            "X-Content-Type-Options": "nosniff",
        },
    )
