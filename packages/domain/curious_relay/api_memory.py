"""Deliberately entered facts, with provenance. Never extracted from journals."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .api_common import child, owned
from .auth import authorize_child, require_permission, require_principal
from .db import get_db
from .models.application import Item, now

router = APIRouter()
DB = Annotated[Session, Depends(get_db)]
Caregiver = Annotated[object, Depends(require_permission("profiles:manage", recent=True))]


class MemoryInput(BaseModel):
    child_id: str
    kind: Literal["interest", "preference", "chosen_goal", "confirmed_fact"]
    value: str = Field(min_length=1, max_length=1000)
    visibility: Literal["caregivers", "child_and_caregivers"] = "child_and_caregivers"


class MemoryEdit(BaseModel):
    expected_revision: int = Field(ge=1)
    value: str = Field(min_length=1, max_length=1000)


def memory_view(item):
    return {"id": item.id, "child_id": item.child_id, **item.payload}


@router.get("/caregiver/memories")
def list_memories(child_id: str, db: DB, p: Caregiver):
    authorize_child(db, p, child_id)
    rows = db.scalars(
        select(Item).where(
            Item.household_id == p.household_id,
            Item.child_id == child_id,
            Item.kind == "memory",
            Item.status == "approved",
        )
    )
    return {"items": [memory_view(r) for r in rows]}


@router.post("/caregiver/memories")
def create_memory(data: MemoryInput, db: DB, p: Caregiver):
    authorize_child(db, p, data.child_id)
    row = Item(
        household_id=p.household_id,
        child_id=data.child_id,
        kind="memory",
        title="Explicit memory",
        payload={
            **data.model_dump(exclude={"child_id"}),
            "revision": 1,
            "provenance": {
                "source": "caregiver_entered",
                "actor_id": p.caregiver_id,
                "at": now().isoformat(),
            },
            "corrections": [],
        },
    )
    db.add(row)
    db.commit()
    return memory_view(row)


@router.patch("/caregiver/memories/{id}")
def correct_memory(id: str, data: MemoryEdit, db: DB, p: Caregiver):
    row = owned(db, Item, id, p, lock=True)
    if row.kind != "memory" or row.status != "approved":
        raise HTTPException(404, "Memory not found.")
    if row.payload["revision"] != data.expected_revision:
        raise HTTPException(409, "Memory changed. Reload before correcting it.")
    previous = {
        "value": row.payload["value"],
        "provenance": row.payload["provenance"],
        "revision": row.payload["revision"],
    }
    row.payload = {
        **row.payload,
        "value": data.value,
        "revision": data.expected_revision + 1,
        "provenance": {"source": "caregiver_correction", "actor_id": p.caregiver_id, "at": now().isoformat()},
        "corrections": [*row.payload.get("corrections", []), previous],
    }
    db.commit()
    return memory_view(row)


@router.delete("/caregiver/memories/{id}")
def delete_memory(id: str, db: DB, p: Caregiver):
    row = owned(db, Item, id, p, lock=True)
    if row.kind != "memory":
        raise HTTPException(404, "Memory not found.")
    row.payload, row.title, row.status = {}, "Deleted memory", "deleted"
    db.commit()
    return {
        "status": "deleted",
        "backup_note": "Existing backups expire under the configured retention policy.",
    }


@router.get("/memories")
def visible_memories(db: DB, p=Depends(require_principal)):
    child(db, p)
    rows = db.scalars(
        select(Item).where(
            Item.household_id == p.household_id,
            Item.child_id == p.child_id,
            Item.kind == "memory",
            Item.status == "approved",
        )
    )
    return {
        "items": [
            {
                "id": r.id,
                "kind": r.payload["kind"],
                "value": r.payload["value"],
                "provenance": r.payload["provenance"],
            }
            for r in rows
            if r.payload.get("visibility") == "child_and_caregivers"
        ]
    }
