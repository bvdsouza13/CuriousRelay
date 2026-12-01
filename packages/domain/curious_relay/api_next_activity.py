from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .api_coach_profiles import preferences
from .api_common import child, visible_versions
from .auth import require_module
from .coaches.schemas import Drill, SoccerConstraints
from .coaches.soccer import select_drills
from .db import get_db

router = APIRouter()


@router.get("/soccer/drills/{id}")
def open_drill(
    id: str, version: str, db: Annotated[Session, Depends(get_db)], p=Depends(require_module("soccer"))
):
    profile = child(db, p)
    row = next(
        (
            row
            for row in visible_versions(db, p.model_copy(update={"demo": False}), "drill")
            if row.canonical_id == id and row.version == version
        ),
        None,
    )
    if not row:
        raise HTTPException(404, "This reviewed practice is no longer available.")
    drill = Drill.model_validate(row.payload | {"review_status": row.status})
    if not select_drills(SoccerConstraints.model_validate(preferences(profile)["soccer"]), [drill]).eligible:
        raise HTTPException(409, "Your practice settings changed. Find an activity that fits now.")
    return drill.model_dump(mode="json") | {"version": drill.version_id, "required_space_m2": drill.space_m2}
