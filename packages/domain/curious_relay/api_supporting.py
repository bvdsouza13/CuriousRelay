"""Optional family workflows reuse canonical Items, Media and the shared reward service."""

import re
from datetime import timedelta
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from .api_common import capability, child, ensure_module, owned, require_recent_caregiver, visible_versions
from .api_family import RewardInput, item_view, request_reward
from .api_journal import cleanup_media, persist_media, read_upload
from .auth import authorize_child, require_module, require_principal
from .building import BuildingCategory, BuildingProjectCard, BuildingProjectPayload, BuildingProjectShelf
from .db import get_db
from .models.application import Item, JournalEntry, Media, Outbox, Practice, RewardRequest, now
from .models.identity import ChildProfile, Household
from .rewards import lock_wallet
from .storage import media_store
from .supporting import MAX_PHOTO_BYTES, MAX_PRACTICE_BYTES, sanitize_photo, sanitize_practice

router = APIRouter()
DB = Annotated[Session, Depends(get_db)]
Caregiver = Annotated[object, Depends(require_recent_caregiver)]


def scoped_item(db, p, id, kind, lock=False):
    item = owned(db, Item, id, p, lock=lock)
    if item.kind != kind or item.status == "deleted":
        raise HTTPException(404, "Record not found.")
    return item


@router.get("/building/projects", response_model=BuildingProjectShelf)
def building_projects(
    db: DB, p=Depends(require_module("projects")), category: BuildingCategory | None = None
):
    projects = []
    for row in visible_versions(db, p, "building_project"):
        if row.status != "approved" or (category and row.payload.get("category") != category):
            continue
        try:
            approved = BuildingProjectPayload.model_validate(row.payload)
        except ValidationError:
            continue
        projects.append(
            BuildingProjectCard(
                id=row.canonical_id,
                version_id=row.version,
                title=row.title,
                **approved.model_dump(exclude={"usage_basis"}),
            )
        )
    return BuildingProjectShelf(projects=projects)


WISH_IMAGES = {"image/png", "image/jpeg", "image/webp"}


class WishInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    notes: str = Field(default="", max_length=2000)
    category: BuildingCategory | None = None
    product_url: str | None = Field(default=None, max_length=2048)
    illustration_asset_id: str | None = Field(default=None, min_length=1, max_length=36)

    @field_validator("product_url")
    @classmethod
    def valid_product_reference(cls, value):
        if value is None:
            return None
        value = value.strip(" ")
        parsed = urlsplit(value)
        if (
            re.search(r'[\s\x00-\x1f\x7f<>"\\]', value)
            or parsed.scheme != "https"
            or not parsed.hostname
            or "%" in parsed.netloc
            or parsed.username is not None
            or parsed.password is not None
        ):
            raise ValueError("Use a valid HTTPS product reference.")
        # Accessing port also rejects malformed and out-of-range ports.
        _ = parsed.port
        return value


class WishRewardTarget(BaseModel):
    title: str
    points: int


class WishView(BaseModel):
    id: str
    kind: str
    child_id: str
    title: str
    status: str
    payload: dict
    payload_hash: str
    notes: str
    category: BuildingCategory | None
    product_url: str | None
    illustration_asset_id: str | None
    illustration_url: str | None
    revision: int
    reward_id: str | None
    linked_reward_id: str | None
    reward_target: WishRewardTarget | None


class WishListView(BaseModel):
    items: list[WishView]


def wish_media(db, item, media_id):
    media = db.get(Media, media_id) if media_id else None
    if (
        not media
        or media.household_id != item.household_id
        or media.child_id != item.child_id
        or media.purpose != "wish_illustration"
        or media.content_type not in WISH_IMAGES
        or media.deleted_at
        or (media.expires_at and media.expires_at <= now())
    ):
        return None
    return media


def validate_wish_illustration(db, item, asset_id):
    if asset_id is None:
        return
    if not wish_media(db, item, asset_id) or db.scalar(
        select(Item.id).where(
            Item.household_id == item.household_id,
            Item.kind == "wishlist",
            Item.id != (item.id or ""),
            Item.status != "deleted",
            Item.payload["illustration_asset_id"].as_string() == asset_id,
        )
    ):
        raise HTTPException(422, "Choose a sanitized illustration assigned to this wish.")


def wish_view(db, item, p):
    payload = item.payload
    linked_id = payload.get("linked_reward_id") or payload.get("reward_id")
    reward = db.get(Item, linked_id) if linked_id else None
    target = None
    if (
        reward
        and reward.household_id == item.household_id
        and reward.kind == "reward"
        and reward.status == "approved"
        and reward.child_id in {None, item.child_id}
        and int(reward.payload.get("points", 0)) > 0
    ):
        target = WishRewardTarget(title=reward.title, points=reward.payload["points"])
    illustration_id = payload.get("illustration_asset_id")
    illustration = (
        f"/api/wishlist/{item.id}/illustration"
        if (item.status == "approved" or p.role == "caregiver") and wish_media(db, item, illustration_id)
        else None
    )
    return WishView(
        **(
            item_view(item)
            | {
                "notes": payload.get("notes", ""),
                "category": payload.get("category"),
                "product_url": payload.get("product_url"),
                "illustration_asset_id": illustration_id,
                "illustration_url": illustration,
                "revision": payload.get("revision", 1),
                "reward_id": linked_id if item.status == "approved" and target else None,
                "linked_reward_id": linked_id,
                "reward_target": target,
            }
        )
    )


def lock_wish_household(db, p, child_id=None):
    from .lifecycle import is_erased

    db.scalar(select(Household).where(Household.id == p.household_id).with_for_update())
    if is_erased(db, p.household_id, child_id=child_id or p.child_id):
        raise HTTPException(404, "Record not found.")


def await_wish_review(item, payload):
    item.status = "awaiting_review"
    return payload | {
        "reward_id": None,
        "linked_reward_id": payload.get("linked_reward_id") or payload.get("reward_id"),
        "revision": payload.get("revision", 1) + 1,
    }


def retire_wish_image(db, item, asset_id):
    media = wish_media(db, item, asset_id)
    if media:
        # The media cleanup worker retries storage deletion independently of this transaction.
        media.deleted_at, media.cleanup_status = now(), "pending"


@router.get("/wishlist", response_model=WishListView)
def wishlist(db: DB, p=Depends(require_module("rewards"))):
    profile = child(db, p)
    return {
        "items": [
            wish_view(db, item, p)
            for item in db.scalars(
                select(Item)
                .where(
                    Item.household_id == p.household_id,
                    Item.child_id == profile.id,
                    Item.kind == "wishlist",
                    Item.status != "deleted",
                )
                .order_by(Item.created_at)
            )
        ]
    }


@router.post("/wishlist", response_model=WishView)
def add_wish(data: WishInput, db: DB, p=Depends(require_module("rewards"))):
    lock_wish_household(db, p)
    profile = child(db, p)
    if not data.title.strip():
        raise HTTPException(422, "Give this wish a name.")
    item = Item(
        household_id=p.household_id,
        child_id=profile.id,
        kind="wishlist",
        title=data.title.strip(),
        payload=data.model_dump(exclude={"title"}) | {"reward_id": None, "revision": 1},
        status="awaiting_review",
    )
    validate_wish_illustration(db, item, data.illustration_asset_id)
    db.add(item)
    db.flush()
    result = wish_view(db, item, p)
    db.commit()
    return result


@router.patch("/wishlist/{id}", response_model=WishView)
def edit_wish(id: str, data: WishInput, request: Request, db: DB, p=Depends(require_module("rewards"))):
    if p.role == "caregiver":
        require_recent_caregiver(request, p)
        capability(p, "approve_rewards")
    lock_wish_household(db, p)
    item = scoped_item(db, p, id, "wishlist", lock=True)
    title = data.title.strip()
    if not title:
        raise HTTPException(422, "Give this wish a name.")
    fields = data.model_dump(exclude={"title"}, exclude_unset=True)
    replacing_image = "illustration_asset_id" in fields and fields[
        "illustration_asset_id"
    ] != item.payload.get("illustration_asset_id")
    if replacing_image:
        validate_wish_illustration(db, item, fields["illustration_asset_id"])
        retire_wish_image(db, item, item.payload.get("illustration_asset_id"))
    material = title != item.title or any(
        key != "notes" and value != item.payload.get(key) for key, value in fields.items()
    )
    item.title = title
    payload = item.payload | fields
    item.payload = await_wish_review(item, payload) if material else payload
    result = wish_view(db, item, p)
    db.commit()
    return result


@router.post("/wishlist/{id}/illustration", response_model=WishView)
async def upload_wish_illustration(
    id: str,
    db: DB,
    request: Request,
    file: UploadFile = File(),
    consent: bool = Form(False),
    p=Depends(require_module("rewards")),
):
    if p.role == "caregiver":
        require_recent_caregiver(request, p)
        capability(p, "approve_rewards")
    if not consent:
        raise HTTPException(422, "Confirm that you can use this illustration.")
    prior = scoped_item(db, p, id, "wishlist")
    revision = prior.payload.get("revision", 1)
    data, mime, suffix = await run_in_threadpool(sanitize_photo, await read_upload(file, MAX_PHOTO_BYTES))
    lock_wish_household(db, p)
    db.expire_all()
    item = scoped_item(db, p, id, "wishlist", lock=True)
    if revision != item.payload.get("revision", 1):
        raise HTTPException(409, "This wish changed. Open the current wish before adding the image.")
    authorize_child(db, p, item.child_id)
    settings = request.app.state.settings
    media = persist_media(db, settings, p, data, mime, "wish_illustration", suffix)
    try:
        media.child_id = item.child_id
        retire_wish_image(db, item, item.payload.get("illustration_asset_id"))
        item.payload = await_wish_review(item, item.payload | {"illustration_asset_id": media.id})
        result = wish_view(db, item, p)
        db.commit()
    except Exception:
        media_store(settings).delete(media.key)
        raise
    return result


@router.get("/wishlist/{id}/illustration")
def download_wish_illustration(id: str, db: DB, request: Request, p=Depends(require_module("rewards"))):
    if p.role == "caregiver":
        capability(p, "approve_rewards")
    item = scoped_item(db, p, id, "wishlist")
    media = wish_media(db, item, item.payload.get("illustration_asset_id"))
    if not media or (p.role == "child" and item.status != "approved"):
        raise HTTPException(404, "Illustration unavailable.")
    try:
        data = media_store(request.app.state.settings).read(media.key)
    except FileNotFoundError:
        raise HTTPException(404, "Illustration unavailable.") from None
    return Response(
        data,
        media_type=media.content_type,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
        },
    )


@router.delete("/wishlist/{id}")
def remove_wish(id: str, request: Request, db: DB, p=Depends(require_module("rewards"))):
    if p.role == "caregiver":
        require_recent_caregiver(request, p)
        capability(p, "approve_rewards")
    lock_wish_household(db, p)
    item = scoped_item(db, p, id, "wishlist", lock=True)
    retire_wish_image(db, item, item.payload.get("illustration_asset_id"))
    item.status = "deleted"
    item.title, item.payload = "Removed wish", {}
    db.commit()
    return {"deleted": True, "reward_requests_unchanged": True}


@router.get("/caregiver/wishlist", response_model=WishListView)
def review_wishes(db: DB, p: Caregiver):
    capability(p, "approve_rewards")
    return {
        "items": [
            wish_view(db, item, p)
            for item in db.scalars(
                select(Item).where(
                    Item.household_id == p.household_id, Item.kind == "wishlist", Item.status != "deleted"
                )
            )
        ]
    }


class WishApproval(BaseModel):
    reward_id: str
    revision: int | None = Field(default=None, ge=1)


@router.post("/caregiver/wishlist/{id}/approve", response_model=WishView)
def approve_wish(id: str, data: WishApproval, db: DB, p: Caregiver):
    capability(p, "approve_rewards")
    lock_wish_household(db, p)
    item = scoped_item(db, p, id, "wishlist", lock=True)
    if (data.revision or 1) != item.payload.get("revision", 1):
        raise HTTPException(409, "The wish changed. Review the current details before approving.")
    reward = scoped_item(db, p, data.reward_id, "reward", lock=True)
    if (
        reward.child_id not in {None, item.child_id}
        or reward.status != "approved"
        or int(reward.payload.get("points", 0)) <= 0
    ):
        raise HTTPException(
            422, "Choose an approved reward available to this child, with a positive point cost."
        )
    item.payload = item.payload | {"reward_id": reward.id, "linked_reward_id": reward.id}
    item.status = "approved"
    result = wish_view(db, item, p)
    db.commit()
    return result


@router.post("/wishlist/{id}/request")
def redeem_wish(id: str, data: RewardInput, db: DB, p=Depends(require_module("rewards"))):
    profile = child(db, p)
    lock_wish_household(db, p)
    item = scoped_item(db, p, id, "wishlist", lock=True)
    linked = item.payload.get("linked_reward_id") or item.payload.get("reward_id")
    lock_wallet(db, p.household_id, profile.id)
    requests = select(RewardRequest).where(
        RewardRequest.household_id == p.household_id,
        RewardRequest.child_id == profile.id,
    )
    existing = db.scalar(requests.where(RewardRequest.request_key == data.request_key))
    if existing:
        if existing.reward_id != linked:
            raise HTTPException(409, "This request key already belongs to another reward.")
        return {"id": existing.id, "status": existing.status}
    if item.status != "approved" or not linked:
        raise HTTPException(409, "Your caregiver needs to review this wish and confirm its reward.")
    reward = scoped_item(db, p, linked, "reward") if p.role == "caregiver" else db.get(Item, linked)
    if (
        not reward
        or reward.household_id != p.household_id
        or reward.kind != "reward"
        or reward.status != "approved"
        or reward.child_id not in {None, profile.id}
    ):
        raise HTTPException(404, "Reward not found.")
    if db.scalar(
        requests.where(
            RewardRequest.reward_id == linked,
            RewardRequest.status.in_(["requested", "approved"]),
        )
    ):
        raise HTTPException(409, "There is already a pending request for this reward.")
    return request_reward(linked, data, db, p)


def attachment_permission(db, p, item, *, write=False):
    if item.kind == "journal_photo":
        ensure_module(db, p, "journal")
        if p.role == "caregiver":
            capability(p, "view_journals")
        target = owned(db, JournalEntry, item.payload["entry_id"], p, lock=write)
    else:
        ensure_module(db, p, "soccer")
        if p.role == "caregiver":
            capability(p, "confirm_practice")
        target = owned(db, Practice, item.payload["practice_id"], p, lock=write)
    if target.child_id != item.child_id:
        raise HTTPException(404, "Media not found.")
    return target


def attachment_view(item, media):
    return {
        "id": item.id,
        "media_id": media.id,
        "url": "/api/supporting/media/" + item.id,
        "content_type": media.content_type,
        "expires_at": media.expires_at,
        "title": item.title,
    }


def list_attachments(db, p, kind, target_id):
    result = []
    for item in db.scalars(
        select(Item).where(Item.household_id == p.household_id, Item.kind == kind, Item.status != "deleted")
    ):
        key = "entry_id" if kind == "journal_photo" else "practice_id"
        if item.payload.get(key) != target_id:
            continue
        media = db.get(Media, item.payload["media_id"])
        if media and not media.deleted_at and (not media.expires_at or media.expires_at > now()):
            result.append(attachment_view(item, media))
    return result


def require_upload_enabled(db, p, target, kind):
    profile = db.get(ChildProfile, target.child_id)
    key = "journal_photos_enabled" if kind == "journal_photo" else "practice_uploads_enabled"
    if profile.preferences.get(key) is not True:
        raise HTTPException(403, "Your caregiver has not enabled this optional upload.")
    return profile


@router.get("/journal/entries/{id}/photos")
def journal_photos(id: str, db: DB, p=Depends(require_module("journal"))):
    entry = owned(db, JournalEntry, id, p)
    if p.role == "caregiver":
        capability(p, "view_journals")
    profile = db.get(ChildProfile, entry.child_id)
    return {
        "items": list_attachments(db, p, "journal_photo", entry.id),
        "enabled": profile.preferences.get("journal_photos_enabled") is True,
    }


async def upload_attachment(db, request, p, target, file, consent, kind):
    profile = require_upload_enabled(db, p, target, kind)
    if not consent:
        raise HTTPException(
            422, "Confirm permission before uploading. Ask anyone pictured or recorded for permission."
        )
    if len(list_attachments(db, p, kind, target.id)) >= 5:
        raise HTTPException(
            409, "This record already has five attachments. Remove one before adding another."
        )
    raw = await read_upload(file, MAX_PHOTO_BYTES if kind == "journal_photo" else MAX_PRACTICE_BYTES)
    data, mime, suffix = (
        await run_in_threadpool(sanitize_photo, raw)
        if kind == "journal_photo"
        else await run_in_threadpool(
            sanitize_practice,
            raw,
            file.content_type or "",
            request.app.state.settings.media_root / ".materialized",
        )
    )
    # p.child_id is absent in caregiver sessions; explicitly retain the target child's ownership.
    media = persist_media(
        db,
        request.app.state.settings,
        p,
        data,
        mime,
        kind if kind == "journal_photo" else "practice_upload",
        suffix,
    )
    media.child_id = target.child_id
    retention_key = (
        "journal_photo_retention_days" if kind == "journal_photo" else "practice_media_retention_days"
    )
    days = profile.preferences.get(retention_key, 30 if kind == "journal_photo" else 7)
    days = max(1, min(int(days) if type(days) is int else 7, 365 if kind == "journal_photo" else 30))
    media.expires_at = now() + timedelta(days=days)
    item = Item(
        household_id=p.household_id,
        child_id=target.child_id,
        kind=kind,
        title="Journal photo" if kind == "journal_photo" else "Optional practice media",
        payload={
            "media_id": media.id,
            "entry_id" if kind == "journal_photo" else "practice_id": target.id,
            "consent_at": now().isoformat(),
            "metadata_removed": True,
            "audio_removed": kind == "practice_media" and mime == "video/mp4",
        },
    )
    db.add(item)
    try:
        db.commit()
    except Exception:
        media_store(request.app.state.settings).delete(media.key)
        raise
    return attachment_view(item, media)


@router.post("/journal/entries/{id}/photos")
async def add_photo(
    id: str,
    db: DB,
    request: Request,
    file: UploadFile = File(...),
    consent: bool = Form(False),
    p=Depends(require_module("journal")),
):
    entry = owned(db, JournalEntry, id, p, lock=True)
    if p.role == "caregiver":
        capability(p, "view_journals")
    return await upload_attachment(db, request, p, entry, file, consent, "journal_photo")


@router.get("/practice/{id}/media")
def practice_media(id: str, db: DB, p=Depends(require_module("soccer"))):
    practice = owned(db, Practice, id, p)
    if p.role == "caregiver":
        capability(p, "confirm_practice")
    profile = db.get(ChildProfile, practice.child_id)
    return {
        "items": list_attachments(db, p, "practice_media", id),
        "enabled": profile.preferences.get("practice_uploads_enabled") is True,
    }


@router.post("/practice/{id}/media")
async def add_practice_media(
    id: str,
    db: DB,
    request: Request,
    file: UploadFile = File(...),
    consent: bool = Form(False),
    p=Depends(require_module("soccer")),
):
    practice = owned(db, Practice, id, p, lock=True)
    if p.role == "caregiver":
        capability(p, "confirm_practice")
    return await upload_attachment(db, request, p, practice, file, consent, "practice_media")


@router.get("/supporting/media/{id}")
def private_attachment(id: str, db: DB, request: Request, p=Depends(require_principal)):
    item = owned(db, Item, id, p)
    if item.kind not in {"journal_photo", "practice_media"} or item.status == "deleted":
        raise HTTPException(404, "Media not found.")
    attachment_permission(db, p, item)
    media = owned(db, Media, item.payload["media_id"], p)
    if media.deleted_at or (media.expires_at and media.expires_at <= now()):
        raise HTTPException(404, "Media expired or removed.")
    try:
        data = media_store(request.app.state.settings).read(media.key)
    except FileNotFoundError:
        raise HTTPException(404, "Media is no longer available.") from None
    return Response(
        data,
        media_type=media.content_type,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
        },
    )


@router.delete("/supporting/media/{id}")
def remove_attachment(id: str, db: DB, request: Request, p=Depends(require_principal)):
    if p.role == "caregiver":
        require_recent_caregiver(request, p)
        capability(p, "delete_data")
    item = owned(db, Item, id, p, lock=True)
    if item.kind not in {"journal_photo", "practice_media"}:
        raise HTTPException(404, "Media not found.")
    attachment_permission(db, p, item, write=True)
    cleanup_media(db, request.app.state.settings, owned(db, Media, item.payload["media_id"], p))
    item.status = "deleted"
    db.commit()
    return {"deleted": True}


class Interpretation(BaseModel):
    text: str = Field(min_length=1, max_length=1500)
    context: str = Field(default="", max_length=1500)


@router.post("/communication/interpret")
def interpretations(data: Interpretation, p=Depends(require_module("help"))):
    # Local templates deliberately do not assert another person's intention or retain sensitive text.
    possibilities = [
        "They might mean the words literally.",
        "They could be joking, using an expression, or trying to be playful.",
        "They might mean something different because of the situation; the words alone may not tell us.",
    ]
    expression = data.text.casefold()
    if "break a leg" in expression:
        possibilities = [
            "They might be using the expression 'break a leg' to wish you good luck before a performance.",
            "They could mean something else in this situation; you can ask rather than guess.",
        ]
    elif "nice job" in expression or "great job" in expression:
        possibilities = [
            "They might be sincerely encouraging you or appreciating your effort.",
            "They could be joking or using irony if something went differently than expected.",
            "Their intention might still be unclear. You can ask what they meant.",
        ]
    elif "piece of cake" in expression:
        possibilities = [
            "They might mean an actual piece of cake.",
            (
                "They could be using an expression to say a task feels easy to them; "
                "it may feel different to you."
            ),
        ]
    return {
        "possibilities": possibilities,
        "clarifying_phrase": "I am not sure what you mean. Could you explain it another way?",
        "notice": (
            "These are possibilities, not facts about the person. You can skip this or ask a trusted adult."
        ),
        "saved": False,
        "method": "local editable reflection prompts; no automated assessment",
    }


class PhraseInput(BaseModel):
    interest: str = Field(default="", max_length=100)
    text: str = Field(min_length=1, max_length=1000)
    relationship_id: str | None = Field(default=None, max_length=36)


@router.get("/communication")
def communication(db: DB, child_id: str | None = None, p=Depends(require_module("help"))):
    profile = authorize_child(db, p, child_id) if child_id else child(db, p)
    if p.role == "caregiver":
        capability(p, "profiles:manage")
    return {
        "interests": profile.interests,
        "phrases": [
            {"id": i.id, **i.payload}
            for i in db.scalars(
                select(Item).where(
                    Item.household_id == p.household_id,
                    Item.child_id == profile.id,
                    Item.kind == "communication_phrase",
                    Item.status != "deleted",
                )
            )
        ],
        "media_enabled": False,
        "notice": "Text only. Nothing is sent to another person. Pause or skip whenever you want.",
    }


@router.post("/communication/phrases")
def add_phrase(data: PhraseInput, db: DB, p=Depends(require_module("help"))):
    profile = child(db, p)
    if data.relationship_id:
        from .api_social import approved_relationship

        approved_relationship(db, p, data.relationship_id, profile.id)
    item = Item(
        household_id=p.household_id,
        child_id=profile.id,
        kind="communication_phrase",
        title="My conversation starter",
        payload=data.model_dump(exclude_none=True),
        status="approved",
    )
    db.add(item)
    db.commit()
    return {"id": item.id, **item.payload}


@router.patch("/communication/phrases/{id}")
def edit_phrase(id: str, data: PhraseInput, db: DB, p=Depends(require_module("help"))):
    profile_id = p.child_id
    if p.role == "caregiver":
        capability(p, "profiles:manage")
        profile_id = scoped_item(db, p, id, "communication_phrase").child_id
    if data.relationship_id:
        from .api_social import approved_relationship

        # Match relationship deletion's lock order: card first, then linked phrases.
        approved_relationship(db, p, data.relationship_id, profile_id)
    item = scoped_item(db, p, id, "communication_phrase", lock=True)
    db.refresh(item)
    payload = data.model_dump(exclude_none=True)
    if "relationship_id" not in data.model_fields_set and item.payload.get("relationship_id"):
        payload["relationship_id"] = item.payload["relationship_id"]
    item.payload = payload
    db.commit()
    return {"id": item.id, **item.payload}


@router.delete("/communication/phrases/{id}")
def remove_phrase(id: str, db: DB, p=Depends(require_module("help"))):
    item = scoped_item(db, p, id, "communication_phrase", lock=True)
    if p.role == "caregiver":
        capability(p, "profiles:manage")
    db.delete(item)
    db.commit()
    return {"deleted": True}


class RemoveInterest(BaseModel):
    interest: str = Field(min_length=1, max_length=100)
    child_id: str | None = None


@router.post("/communication/interests/remove")
def remove_interest(data: RemoveInterest, db: DB, request: Request, p=Depends(require_module("help"))):
    profile = authorize_child(db, p, data.child_id) if data.child_id else child(db, p)
    if p.role == "caregiver":
        require_recent_caregiver(request, p)
        capability(p, "profiles:manage")
    db.refresh(profile, with_for_update=True)
    profile.interests = [value for value in profile.interests if value != data.interest]
    db.add(
        Outbox(
            household_id=profile.household_id,
            kind="learning_projection",
            resource_id=profile.id,
            payload={"household_id": p.household_id, "resource_type": "profile", "resource_id": profile.id},
        )
    )
    db.commit()
    return {"interests": profile.interests}
