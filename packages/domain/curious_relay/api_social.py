"""Household-private social stories, local help composition, and conversation cards."""

from hashlib import sha256
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from .api_common import child, owned, payload_hash, visible_versions
from .api_journal import persist_media, read_upload
from .auth import Principal, authorize_child, require_module, require_permission
from .db import get_db
from .lifecycle import is_erased
from .models.application import ContentVersion, Item, Media, Outbox, now
from .models.identity import Household
from .models.social import StorySession
from .social.schemas import (
    CardApproval,
    ComposeHelpInput,
    IllustrationRights,
    RelationshipCardInput,
    SocialStoryPayload,
    StoryAction,
    SupportCardInput,
    validate_story_lineage,
)
from .storage import media_store
from .supporting import MAX_PHOTO_BYTES, sanitize_photo

router = APIRouter()
DB = Annotated[Session, Depends(get_db)]
StoryEditor = Annotated[Principal, Depends(require_permission("content:approve", recent=True))]
CardEditor = Annotated[Principal, Depends(require_permission("profiles:manage", recent=True))]


def require_social_child(p=Depends(require_module("help"))):
    if p.role != "child":
        raise HTTPException(403, "Choose a child space to use this activity.")
    return p


SocialChild = Annotated[Principal, Depends(require_social_child)]


def story_available(db, p, row, *, allow_superseded=False):
    scoped = (
        row is not None
        and row.kind == "social_story"
        and row.household_id == p.household_id
        and row.child_id in {None, p.child_id}
        and (
            row.status == "approved"
            or (allow_superseded and row.status == "retired" and row.retirement_reason == "superseded")
        )
        and not is_erased(db, p.household_id, child_id=row.child_id, content_id=row.id)
    )
    if not scoped:
        return False
    try:
        validate_story_lineage(row.payload, db, p.household_id, row.child_id)
    except ValueError:
        return False
    return True


def scoped_story(db, p, *, version=None, row_id=None, allow_superseded=False, lock=False):
    query = select(ContentVersion).where(
        ContentVersion.household_id == p.household_id,
        ContentVersion.kind == "social_story",
        or_(ContentVersion.child_id.is_(None), ContentVersion.child_id == p.child_id),
    )
    query = query.where(ContentVersion.id == row_id if row_id else ContentVersion.version == version)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    row = db.scalar(query)
    if not story_available(db, p, row, allow_superseded=allow_superseded):
        raise HTTPException(404, "This social story is unavailable.")
    return row


def session_story(db, p, session, *, lock=False):
    return scoped_story(db, p, row_id=session.story_version_id, allow_superseded=True, lock=lock)


def story_summary(row):
    return {"id": row.canonical_id, "version_id": row.version, "title": row.title}


def session_summary(session, row):
    return {
        "id": session.id,
        "story_version_id": row.version,
        "status": session.status,
        "revision": session.revision,
        "title": row.title,
    }


def story_session_view(session, row):
    payload = SocialStoryPayload.model_validate(row.payload)
    chosen = next((choice for choice in payload.choices if choice.id == session.selected_choice_id), None)
    illustration_url = None
    if payload.starter_illustration:
        illustration_url = f"/social/{payload.starter_illustration}.png"
    if payload.illustration_asset_id:
        illustration_url = f"/api/social/stories/{row.version}/illustration?session_id={session.id}"
    return {
        **session_summary(session, row),
        "selected_choice_id": session.selected_choice_id,
        "reflection": chosen.response if chosen else None,
        "story": {
            **story_summary(row),
            "situation": payload.situation,
            "example": payload.example,
            "illustration_url": illustration_url,
            "illustration_alt": payload.illustration_alt or payload.starter_illustration_alt,
            "choices": [{"id": choice.id, "label": choice.label} for choice in payload.choices],
        },
    }


@router.get("/social/stories")
def list_stories(db: DB, p: SocialChild):
    rows = visible_versions(db, p.model_copy(update={"demo": False}), "social_story")
    sessions = db.execute(
        select(StorySession, ContentVersion)
        .join(ContentVersion, ContentVersion.id == StorySession.story_version_id)
        .where(
            StorySession.household_id == p.household_id,
            StorySession.child_id == p.child_id,
            StorySession.status.in_(("in_progress", "paused")),
        )
        .order_by(StorySession.created_at.desc())
    )
    return {
        "items": [story_summary(row) for row in rows if story_available(db, p, row)],
        "resumable": [
            session_summary(session, row)
            for session, row in sessions
            if story_available(db, p, row, allow_superseded=True)
        ],
    }


@router.post("/social/stories/{version_id}/sessions")
def start_story(version_id: str, db: DB, p: SocialChild):
    row = scoped_story(db, p, version=version_id, lock=True)
    session = db.scalar(
        select(StorySession)
        .where(
            StorySession.household_id == p.household_id,
            StorySession.child_id == p.child_id,
            StorySession.story_version_id == row.id,
        )
        .with_for_update()
    )
    if session is None:
        session = StorySession(household_id=p.household_id, child_id=p.child_id, story_version_id=row.id)
        db.add(session)
        db.flush()
    elif session.status == "paused":
        session.status = "in_progress"
        session.revision += 1
    response = story_session_view(session, row)
    db.commit()
    return response


@router.get("/social/sessions/{id}")
def get_story_session(id: str, db: DB, p: SocialChild):
    session = owned(db, StorySession, id, p)
    return story_session_view(session, session_story(db, p, session))


@router.patch("/social/sessions/{id}")
def change_story_session(id: str, data: StoryAction, db: DB, p: SocialChild):
    session = owned(db, StorySession, id, p)
    # Use the same story-then-session lock order as start and withdrawal.
    row = session_story(db, p, session, lock=True)
    db.refresh(session, with_for_update=True)
    if data.revision != session.revision:
        raise HTTPException(409, "This story changed. Open the latest session to continue.")
    action = data.action
    allowed = {
        "in_progress": {"choose", "pause", "finish", "skip", "restart"},
        "paused": {"resume", "skip", "restart"},
        "completed": {"restart"},
        "skipped": {"restart"},
    }
    if action not in allowed[session.status]:
        raise HTTPException(409, "This action is unavailable at this point in the story.")
    if action == "choose":
        if session.selected_choice_id is not None:
            raise HTTPException(409, "Restart the story to try a different choice.")
        story = SocialStoryPayload.model_validate(row.payload)
        if data.choice_id not in {choice.id for choice in story.choices}:
            raise HTTPException(422, "Choose a response from this story.")
        session.selected_choice_id = data.choice_id
    if action == "finish" and session.selected_choice_id is None:
        raise HTTPException(409, "Choose a response or skip this story.")
    if action == "restart":
        session.selected_choice_id = None
    session.status = {
        "pause": "paused",
        "resume": "in_progress",
        "finish": "completed",
        "skip": "skipped",
        "restart": "in_progress",
    }.get(action, session.status)
    session.revision += 1
    response = story_session_view(session, row)
    db.commit()
    return response


@router.post("/caregiver/social/stories/{version_id}/withdraw")
def withdraw_story(version_id: str, db: DB, p: StoryEditor):
    db.scalar(select(Household.id).where(Household.id == p.household_id).with_for_update())
    row = db.scalar(
        select(ContentVersion)
        .where(
            ContentVersion.household_id == p.household_id,
            ContentVersion.kind == "social_story",
            ContentVersion.version == version_id,
        )
        .with_for_update()
    )
    if row is None or is_erased(db, p.household_id, child_id=row.child_id, content_id=row.id):
        raise HTTPException(404, "This social story is unavailable.")
    if row.retirement_reason == "withdrawn":
        return {"status": "retired", "retirement_reason": "withdrawn"}
    if row.status != "approved" and not (row.status == "retired" and row.retirement_reason == "superseded"):
        raise HTTPException(409, "Only previously approved versions can be withdrawn.")
    row.status, row.retirement_reason, row.indexing_status = "retired", "withdrawn", "deletion_pending"
    db.add(
        Outbox(
            household_id=row.household_id,
            kind="remove_index",
            resource_id=row.id,
            payload={"version": row.version},
        )
    )
    db.commit()
    return {"status": row.status, "retirement_reason": row.retirement_reason}


@router.post("/caregiver/social/illustrations", status_code=201)
async def upload_story_illustration(
    db: DB,
    p: StoryEditor,
    request: Request,
    rights_basis: IllustrationRights = Form(),
    file: UploadFile = File(),
):
    data = await read_upload(file, MAX_PHOTO_BYTES)
    image, mime, suffix = await run_in_threadpool(sanitize_photo, data)
    settings = request.app.state.settings
    media = persist_media(db, settings, p, image, mime, "story_illustration", suffix)
    db.add(
        Item(
            household_id=p.household_id,
            kind="story_illustration",
            title="Story illustration",
            status="approved",
            payload={"media_id": media.id, "rights_basis": rights_basis},
        )
    )
    try:
        db.commit()
    except Exception:
        media_store(settings).delete(media.key)
        raise
    return {"id": media.id, "preview_url": f"/api/caregiver/social/illustrations/{media.id}"}


def story_illustration_response(request, db, p, media_id):
    media = db.scalar(
        select(Media).where(
            Media.id == media_id,
            Media.household_id == p.household_id,
            Media.purpose == "story_illustration",
            Media.deleted_at.is_(None),
        )
    )
    if (
        media is None
        or (p.role == "child" and media.child_id not in {None, p.child_id})
        or (media.expires_at and media.expires_at <= now())
        or is_erased(db, p.household_id, child_id=media.child_id, content_id=media.id)
    ):
        raise HTTPException(404, "This illustration is unavailable.")
    try:
        data = media_store(request.app.state.settings).read(media.key)
    except FileNotFoundError:
        raise HTTPException(404, "This illustration is unavailable.") from None
    return Response(data, media_type=media.content_type, headers={"Cache-Control": "private, no-store"})


@router.get("/caregiver/social/illustrations/{id}")
def preview_story_illustration(id: str, db: DB, p: StoryEditor, request: Request):
    return story_illustration_response(request, db, p, id)


@router.get("/social/stories/{version_id}/illustration")
def get_story_illustration(version_id: str, session_id: str, db: DB, p: SocialChild, request: Request):
    session = owned(db, StorySession, session_id, p)
    row = session_story(db, p, session)
    media_id = row.payload.get("illustration_asset_id")
    if row.version != version_id or not media_id:
        raise HTTPException(404, "This illustration is unavailable.")
    return story_illustration_response(request, db, p, media_id)


def card_view(item, *, review=False):
    result = {**item.payload, "id": item.id, "child_id": item.child_id, "status": item.status}
    if review:
        result["payload_hash"] = payload_hash(item.payload)
    return result


def card_rows(db, household_id, child_id, kind, *, child_view=False):
    query = select(Item).where(
        Item.household_id == household_id,
        Item.child_id == child_id,
        Item.kind == kind,
        Item.status.in_(("approved",) if child_view else ("draft", "approved")),
    )
    rows = db.scalars(query.order_by(Item.created_at, Item.id))
    return sorted(rows, key=lambda row: row.payload.get("order", 0))


def caregiver_cards(db, p, child_id, kind):
    authorize_child(db, p, child_id)
    return {"items": [card_view(row, review=True) for row in card_rows(db, p.household_id, child_id, kind)]}


def find_card(db, p, id, kind, *, lock=False):
    item = owned(db, Item, id, p, lock=lock)
    if (
        item.kind != kind
        or not item.child_id
        or item.status not in {"draft", "approved"}
        or (p.role == "child" and item.status != "approved")
    ):
        raise HTTPException(404, "This card is unavailable.")
    return item


def create_card(db, p, data, kind):
    authorize_child(db, p, data.child_id)
    item = Item(
        household_id=p.household_id,
        child_id=data.child_id,
        kind=kind,
        title=data.label,
        payload=data.model_dump(exclude={"child_id"}),
        status="draft",
    )
    db.add(item)
    db.commit()
    return card_view(item, review=True)


def update_card(db, p, id, data, kind):
    row = find_card(db, p, id, kind, lock=True)
    if row.child_id != data.child_id:
        raise HTTPException(404, "This card is unavailable for this child.")
    row.title = data.label
    row.payload = data.model_dump(exclude={"child_id"})
    row.status = "draft"
    db.commit()
    return card_view(row, review=True)


def approve_card(db, p, id, kind, review):
    row = find_card(db, p, id, kind, lock=True)
    if payload_hash(row.payload) != review.payload_hash:
        raise HTTPException(409, "This card changed. Review the current draft before approving it.")
    row.status = "approved"
    db.commit()
    return card_view(row, review=True)


def remove_card(db, p, id, kind):
    row = find_card(db, p, id, kind, lock=True)
    if kind == "relationship_card":
        linked_phrases = db.scalars(
            select(Item)
            .where(
                Item.household_id == p.household_id,
                Item.child_id == row.child_id,
                Item.kind == "communication_phrase",
                Item.payload["relationship_id"].as_string() == row.id,
            )
            .with_for_update()
        )
        for phrase in linked_phrases:
            phrase.payload = {key: value for key, value in phrase.payload.items() if key != "relationship_id"}
    db.delete(row)
    db.commit()
    return {"deleted": True}


def approved_relationship(db, p, relationship_id, child_id):
    row = find_card(db, p, relationship_id, "relationship_card", lock=True)
    if row.child_id != child_id or row.status != "approved":
        raise HTTPException(404, "This relationship card is unavailable.")
    return row


@router.get("/caregiver/social/support-cards")
def caregiver_support_cards(child_id: str, db: DB, p: CardEditor):
    return caregiver_cards(db, p, child_id, "support_card")


@router.post("/caregiver/social/support-cards", status_code=201)
def create_support_card(data: SupportCardInput, db: DB, p: CardEditor):
    return create_card(db, p, data, "support_card")


@router.patch("/caregiver/social/support-cards/{id}")
def update_support_card(id: str, data: SupportCardInput, db: DB, p: CardEditor):
    return update_card(db, p, id, data, "support_card")


@router.post("/caregiver/social/support-cards/{id}/approve")
def approve_support_card(id: str, data: CardApproval, db: DB, p: CardEditor):
    return approve_card(db, p, id, "support_card", data)


@router.delete("/caregiver/social/support-cards/{id}")
def remove_support_card(id: str, db: DB, p: CardEditor):
    return remove_card(db, p, id, "support_card")


@router.get("/caregiver/social/relationships")
def caregiver_relationship_cards(child_id: str, db: DB, p: CardEditor):
    return caregiver_cards(db, p, child_id, "relationship_card")


@router.post("/caregiver/social/relationships", status_code=201)
def create_relationship_card(data: RelationshipCardInput, db: DB, p: CardEditor):
    return create_card(db, p, data, "relationship_card")


@router.patch("/caregiver/social/relationships/{id}")
def update_relationship_card(id: str, data: RelationshipCardInput, db: DB, p: CardEditor):
    return update_card(db, p, id, data, "relationship_card")


@router.post("/caregiver/social/relationships/{id}/approve")
def approve_relationship_card(id: str, data: CardApproval, db: DB, p: CardEditor):
    return approve_card(db, p, id, "relationship_card", data)


@router.delete("/caregiver/social/relationships/{id}")
def remove_relationship_card(id: str, db: DB, p: CardEditor):
    return remove_card(db, p, id, "relationship_card")


def trusted_adults(profile):
    labels = profile.preferences.get("trusted_adults", ["Your caregiver"])
    if not isinstance(labels, list):
        return []
    return list(
        {
            label: {"id": sha256(f"{profile.id}:{label}".encode()).hexdigest(), "label": label}
            for label in labels
            if isinstance(label, str) and 0 < len(label.strip()) <= 120
        }.values()
    )


@router.get("/social/support-cards")
def support_cards(db: DB, p: SocialChild):
    profile = child(db, p)
    return {
        "items": [
            card_view(row)
            for row in card_rows(db, p.household_id, profile.id, "support_card", child_view=True)
        ],
        "trusted_adults": trusted_adults(profile),
    }


@router.get("/social/relationships")
def relationship_cards(db: DB, p: SocialChild):
    return {
        "items": [
            card_view(row)
            for row in card_rows(db, p.household_id, p.child_id, "relationship_card", child_view=True)
        ]
    }


@router.post("/social/compose-help")
def compose_help(data: ComposeHelpInput, db: DB, p: SocialChild):
    card = find_card(db, p, data.support_card_id, "support_card")
    if data.context and data.context not in card.payload["contexts"]:
        raise HTTPException(422, "Choose a context from this support card.")
    adult = None
    if data.trusted_adult_id:
        profile = child(db, p)
        adult = next(
            (entry["label"] for entry in trusted_adults(profile) if entry["id"] == data.trusted_adult_id),
            None,
        )
        if adult is None:
            raise HTTPException(404, "This trusted adult is unavailable.")
    wording = card.payload[f"{data.audience}_wording"]
    text = wording.replace("{context}", data.context or "what is happening").replace(
        "{adult}", adult or "a trusted adult"
    )
    if adult and "{adult}" not in wording:
        text = f"{adult}, {text}"
    if data.context and "{context}" not in wording:
        text = f"{text} This is about {data.context}."
    return {"text": text, "saved": False}
