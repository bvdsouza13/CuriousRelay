import json
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import authorize_child, require_permission
from .db import get_db
from .models.application import ContentVersion, Item
from .models.identity import Household
from .starter_packs import ROOT, ApplySelection, Selection, apply, load_pack, preview

router = APIRouter(prefix="/caregiver/starter-packs")
DB = Annotated[Session, Depends(get_db)]
Editor = Annotated[object, Depends(require_permission("content:approve", recent=True))]


@router.get("")
def packs(db: DB, p: Editor):
    manifest = json.loads((ROOT / "manifest.json").read_text())
    return {"packs": [load_pack(s["id"], s["version"]) for s in manifest["sections"]]}


@router.post("/preview")
def preview_pack(data: Selection, db: DB, p: Editor):
    return preview(db, p, data)


@router.post("/apply")
def apply_pack(data: ApplySelection, db: DB, p: Editor):
    return apply(db, p, data)


@router.get("/checklist")
def checklist(child_id: str, db: DB, p: Editor):
    child = authorize_child(db, p, child_id)
    family = db.get(Household, p.household_id)
    versions = list(
        db.scalars(
            select(ContentVersion).where(
                ContentVersion.household_id == p.household_id,
                ContentVersion.status == "approved",
                (ContentVersion.child_id == child_id) | ContentVersion.child_id.is_(None),
            )
        )
    )
    routines = list(
        db.scalars(
            select(Item).where(
                Item.household_id == p.household_id,
                Item.kind == "routine",
                Item.status == "approved",
                (Item.child_id == child_id) | Item.child_id.is_(None),
            )
        )
    )
    items = []
    for module, kind, title in [
        ("reading", "passage", "A reading activity"),
        ("soccer", "drill", "A soccer activity"),
        ("routines", "routine", "A helpful routine"),
    ]:
        if child.modules.get(module, False) and family.modules.get(module, False):
            items.append(
                {
                    "id": module,
                    "title": title,
                    "ready": bool(routines) if kind == "routine" else any(r.kind == kind for r in versions),
                }
            )
    return {"child_id": child_id, "items": items}
