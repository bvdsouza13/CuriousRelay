"""Read-only aggregation of the decisions a caregiver can actually take."""

from collections import Counter
from typing import Annotated, Literal
from urllib.parse import urlencode

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session, aliased

from .auth import authorize_child, require_caregiver
from .db import get_db
from .models.application import ContentVersion, Item, Lesson, Practice, RewardRequest
from .models.identity import ChildProfile
from .models.lifecycle import ErasureTombstone

router = APIRouter()


class ReviewTask(BaseModel):
    id: str
    kind: Literal["practice", "content", "reward", "wishlist", "supporting"]
    child_id: str | None
    resource_id: str
    title: str
    status: str
    href: str
    required_action: str


class Overview(BaseModel):
    tasks: list[ReviewTask]
    counts: dict[str, int]
    total: int


@router.get("/parent/overview", response_model=Overview)
def overview(
    db: Annotated[Session, Depends(get_db)], p=Depends(require_caregiver), child_id: str | None = None
):
    if child_id:
        authorize_child(db, p, child_id)
    children = select(ChildProfile.id).where(
        ChildProfile.household_id == p.household_id, ChildProfile.active.is_(True)
    )
    if child_id:
        children = children.where(ChildProfile.id == child_id)
    tasks = []

    def collect(kind, model, status, grants, label, *conditions):
        if not (set(p.permissions) & {"*", *grants}):
            return
        erased = [
            ErasureTombstone.scope_type == "household",
            and_(ErasureTombstone.scope_type == "profile", ErasureTombstone.resource_id == model.child_id),
        ]
        if kind in {"content", "supporting"}:
            erased.append(
                and_(ErasureTombstone.scope_type == "content", ErasureTombstone.resource_id == model.id)
            )
        query = select(model).where(
            ~select(ErasureTombstone.id)
            .where(ErasureTombstone.household_id == p.household_id, or_(*erased))
            .exists(),
            model.household_id == p.household_id,
            or_(model.child_id.is_(None), model.child_id.in_(children)),
            model.status == status,
            *conditions,
        )
        for row in db.scalars(query):
            path = "/parent/library/review" if kind == "content" else "/parent/plan/approvals"
            query_params = {"resource": row.id}
            if kind == "supporting":
                path = "/parent/library/activities"
                query_params["kind"] = row.kind
            if row.child_id or child_id:
                query_params["child"] = row.child_id or child_id
            title = row.snapshot.get("title", "Soccer practice") if kind == "practice" else row.title
            task = ReviewTask(
                id=f"{kind}:{row.id}",
                kind=kind,
                child_id=row.child_id,
                resource_id=row.id,
                title=title,
                status=row.status,
                href=path + "?" + urlencode(query_params),
                required_action=("Review a story" if kind == "content" and row.kind == "passage" else label),
            )
            tasks.append((row.created_at, task))

    collect("practice", Practice, "pending", ["confirm_practice"], "Confirm practice")
    other = aliased(ContentVersion)
    latest = (
        select(other.id)
        .where(other.household_id == p.household_id, other.canonical_id == ContentVersion.canonical_id)
        .order_by(other.created_at.desc(), other.id.desc())
        .limit(1)
        .scalar_subquery()
    )
    current_transcript = (
        select(Lesson.id)
        .where(
            Lesson.household_id == p.household_id,
            Lesson.id == ContentVersion.canonical_id,
            Lesson.transcript_version_id == ContentVersion.id,
        )
        .exists()
    )
    collect(
        "content",
        ContentVersion,
        "pending_review",
        ["approve_content", "content:approve"],
        "Review content",
        or_(
            and_(ContentVersion.kind != "transcript", ContentVersion.id == latest),
            and_(ContentVersion.kind == "transcript", current_transcript),
        ),
    )
    if {"manage_settings", "settings:manage", "*"} & set(p.permissions):
        collect(
            "supporting",
            Item,
            "pending_review",
            ["content:approve", "approve_content"],
            "Review activity",
            Item.kind.in_(["project", "discovery", "game", "sports", "money_lesson"]),
        )
    collect(
        "wishlist",
        Item,
        "awaiting_review",
        ["approve_rewards", "rewards:approve"],
        "Review wish",
        Item.kind == "wishlist",
    )
    collect(
        "reward", RewardRequest, "requested", ["approve_rewards", "rewards:approve"], "Review reward request"
    )
    collect("reward", RewardRequest, "approved", ["approve_rewards", "rewards:approve"], "Review fulfillment")
    ordered = [task for _, task in sorted(tasks, key=lambda pair: (pair[0], pair[1].id), reverse=True)]
    return Overview(tasks=ordered, counts=dict(Counter(t.kind for t in ordered)), total=len(ordered))
