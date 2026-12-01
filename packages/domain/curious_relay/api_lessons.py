from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .api_common import capability, child, owned, payload_hash, require_recent_caregiver
from .api_journal import persist_media, read_upload
from .auth import require_module
from .captions import Cue, parse_captions, validate_cues
from .db import get_db
from .media_sources import YOUTUBE_ID, PlaybackDescriptor, playback_descriptor
from .models.application import ContentVersion, Job, Lesson, Media, Outbox, now, uid
from .transcription import LocalWhisperProvider

router = APIRouter()
DB = Annotated[Session, Depends(get_db)]
Caregiver = Annotated[object, Depends(require_recent_caregiver)]


def lesson_view(db, lesson, p):
    version = db.get(ContentVersion, lesson.transcript_version_id) if lesson.transcript_version_id else None
    allowed = (
        version
        and version.household_id == lesson.household_id
        and version.canonical_id == lesson.id
        and version.kind == "transcript"
        and (p.role != "child" or version.child_id in {None, p.child_id})
        and (
            version.status == "approved"
            or (p.demo and version.status == "pending_review")
            or p.role == "caregiver"
        )
    )
    payload = version.payload if allowed else {}
    media = db.get(Media, lesson.media_id) if lesson.media_id else None
    provider = lesson.provider if lesson.provider in {"local", "youtube"} else None
    media_available = bool(
        media
        and media.household_id == lesson.household_id
        and media.purpose == "lesson"
        and (p.role != "child" or media.child_id in {None, p.child_id})
        and not media.deleted_at
        and (media.expires_at is None or media.expires_at > now())
    )
    available = (
        provider == "local"
        and media_available
        or provider == "youtube"
        and (p.role == "caregiver" or lesson.status == "approved")
    )
    playback = playback_descriptor(
        child(db, p) if p.role == "child" else None,
        resource_id=lesson.id,
        version_id=f"{lesson.revision}:{lesson.transcript_version_id or 'media'}",
        provider=provider,
        provider_id=lesson.provider_id if provider == "youtube" else None,
        available=available and (not lesson.transcript_version_id or bool(allowed)),
        transcript_version_id=version.id if allowed else None,
    )
    return {
        "id": lesson.id,
        "title": lesson.title,
        "instructions": lesson.instructions,
        "media_url": f"/api/media/{lesson.media_id}"
        if provider == "local" and playback.playback_allowed
        else None,
        "provider": playback.provider,
        "provider_id": playback.provider_id,
        "playback": playback.model_dump(),
        "transcript_status": ("synchronized" if payload.get("cues") else "unsynchronized")
        if allowed
        else "unavailable",
        "review_status": version.status if version else "unavailable",
        "transcript_version_id": version.id if allowed else None,
        "cues": payload.get("cues", []),
        "text": payload.get("text", ""),
        "demo": p.demo,
        "duration_ms": lesson.duration_ms,
    }


@router.get("/lessons")
def lessons(db: DB, p=Depends(require_module("soccer"))):
    query = select(Lesson).where(Lesson.household_id == p.household_id)
    if p.role == "child":
        query = query.where(or_(Lesson.child_id.is_(None), Lesson.child_id == p.child_id))
    if p.role == "child" and not p.demo:
        query = query.where(Lesson.status == "approved")
    return {"items": [lesson_view(db, r, p) for r in db.scalars(query) if lesson_is_visible(r, p)]}


def lesson_is_visible(lesson, p):
    if lesson.status in {"deleted", "retired"}:
        return False
    if p.role != "child":
        return True
    return (
        lesson.child_id in {None, p.child_id}
        and lesson.permissions.get("display") is True
        and (lesson.status == "approved" or (p.demo and lesson.status == "pending_review"))
    )


@router.get("/lessons/{id}/playback", response_model=PlaybackDescriptor)
def lesson_playback(id: str, version_id: str, db: DB, p=Depends(require_module("soccer"))):
    from .lifecycle import is_erased

    lesson = db.scalar(select(Lesson).where(Lesson.id == id, Lesson.household_id == p.household_id))
    if (
        not lesson
        or not lesson_is_visible(lesson, p)
        or is_erased(db, p.household_id, child_id=lesson.child_id)
    ):
        raise HTTPException(404, "This lesson is unavailable.")
    descriptor = lesson_view(db, lesson, p)["playback"]
    if descriptor["version_id"] != version_id:
        raise HTTPException(404, "This lesson version is no longer available.")
    return descriptor


@router.post("/caregiver/lessons/import")
async def import_lesson(
    db: DB,
    p: Caregiver,
    title: str = Form(),
    rights_basis: str = Form(),
    format: str = Form(),
    duration_ms: int = Form(),
    file: UploadFile = File(),
    media_id: str | None = Form(None),
    provider_id: str | None = Form(None),
):
    capability(p, "approve_content")
    if not title.strip() or len(title) > 200 or len(rights_basis.strip()) < 8 or duration_ms > 3_600_000:
        raise HTTPException(422, "Provide a title, permission basis and a duration up to one hour.")
    if provider_id and not YOUTUBE_ID.fullmatch(provider_id):
        raise HTTPException(422, "Use a valid YouTube video identifier.")
    attached_child_id = None
    if media_id:
        from .models.application import Media

        media = owned(db, Media, media_id, p)
        if media.purpose != "lesson" or media.deleted_at:
            raise HTTPException(422, "Only authorized instructional media can be attached.")
        attached_child_id = media.child_id
    data = await read_upload(file, 2_000_000)
    try:
        cues = parse_captions(data, format, duration_ms)
    except Exception as exc:
        raise HTTPException(
            422, "Caption format or timing is invalid. Check the file and media duration."
        ) from exc
    lesson = Lesson(
        household_id=p.household_id,
        child_id=attached_child_id,
        title=title,
        rights_basis=rights_basis,
        duration_ms=duration_ms,
        media_id=media_id,
        provider="local" if media_id else ("youtube" if provider_id else None),
        provider_id=provider_id,
        permissions={"processing": True, "display": True, "indexing": False},
    )
    db.add(lesson)
    db.flush()
    payload = {
        "cues": [c.model_dump() for c in cues],
        "text": data.decode("utf-8-sig") if format == "txt" else " ".join(c.text for c in cues),
        "media_id": media_id,
        "provider_id": provider_id,
        "acquisition": f"authorized_{format}_import",
        "rights_basis": rights_basis,
        "source_sha256": __import__("hashlib").sha256(data).hexdigest(),
        "timing_precision": "milliseconds" if cues else None,
    }
    version = ContentVersion(
        household_id=p.household_id,
        child_id=lesson.child_id,
        canonical_id=lesson.id,
        version=uid(),
        kind="transcript",
        title=title,
        payload=payload,
        payload_hash=payload_hash(payload),
    )
    db.add(version)
    db.flush()
    lesson.transcript_version_id = version.id
    db.commit()
    return {**lesson_view(db, lesson, p), "status": "pending_review"}


class TranscriptEdit(BaseModel):
    expected_version_id: str
    cues: list[Cue]


@router.patch("/caregiver/lessons/{id}/transcript")
def edit_transcript(id: str, data: TranscriptEdit, db: DB, p: Caregiver):
    capability(p, "approve_content")
    lesson = owned(db, Lesson, id, p, lock=True)
    if lesson.transcript_version_id != data.expected_version_id:
        raise HTTPException(409, "The transcript has changed. Reload before editing.")
    old = owned(db, ContentVersion, data.expected_version_id, p, lock=True)
    try:
        validate_cues(data.cues, lesson.duration_ms)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if not old.payload.get("cues") and data.cues:
        raise HTTPException(422, "Untimed text requires an explicitly reviewed alignment workflow.")
    payload = {
        **old.payload,
        "cues": [c.model_dump() for c in data.cues],
        "text": " ".join(c.text for c in data.cues),
        "corrected_from": old.id,
        "corrected_by": p.caregiver_id,
    }
    version = ContentVersion(
        household_id=p.household_id,
        child_id=lesson.child_id,
        canonical_id=lesson.id,
        version=uid(),
        kind="transcript",
        title=lesson.title,
        payload=payload,
        payload_hash=payload_hash(payload),
    )
    old.status, old.indexing_status = "retired", "deletion_pending"
    db.add(version)
    db.flush()
    lesson.transcript_version_id, lesson.status = version.id, "pending_review"
    lesson.revision += 1
    db.add(Outbox(household_id=old.household_id, kind="remove_index", resource_id=old.id, payload={}))
    db.commit()
    return lesson_view(db, lesson, p)


@router.post("/caregiver/lessons/media")
async def owned_media(
    db: DB,
    request: Request,
    p: Caregiver,
    title: str = Form(),
    rights_basis: str = Form(),
    file: UploadFile = File(),
):
    capability(p, "approve_content")
    if not title.strip() or len(title) > 200 or len(rights_basis.strip()) < 8:
        raise HTTPException(422, "Provide a title and the permission basis for processing this original.")
    settings = request.app.state.settings
    provider = LocalWhisperProvider(settings.whisper_model_path)
    if not settings.transcription_enabled or not provider.available:
        raise HTTPException(
            503, "Local speech recognition is not configured. Caption import remains available."
        )
    mime = (file.content_type or "").split(";")[0]
    if mime not in provider.capabilities.formats:
        raise HTTPException(415, "Unsupported recorded media format.")
    data = await read_upload(file, 100_000_000)
    media = persist_media(db, settings, p, data, mime, "lesson")
    lesson = Lesson(
        household_id=p.household_id,
        title=title,
        rights_basis=rights_basis,
        duration_ms=0,
        media_id=media.id,
        provider="local",
        permissions={"processing": True, "display": True, "indexing": False},
    )
    db.add(lesson)
    db.flush()
    job = Job(
        household_id=p.household_id,
        kind="lesson_transcription",
        resource_id=lesson.id,
        media_id=media.id,
        auth_session_id=request.state.auth_session_id,
    )
    db.add(job)
    db.flush()
    db.add(Outbox(household_id=job.household_id, kind="operation", resource_id=job.id, payload={}))
    db.commit()
    return {"id": lesson.id, "job_id": job.id, "status": job.status}


@router.get("/caregiver/review")
def review(db: DB, p: Caregiver):
    capability(p, "approve_content")
    rows = db.scalars(
        select(ContentVersion).where(
            ContentVersion.household_id == p.household_id,
            ContentVersion.status.in_(["pending_review", "approved", "rejected"]),
        )
    )
    return {
        "items": [
            {
                "id": r.id,
                "kind": r.kind,
                "title": r.title,
                "version": r.version,
                "child_id": r.child_id,
                "status": r.status,
                "payload_hash": r.payload_hash,
                "payload": r.payload,
                "canonical_id": r.canonical_id,
                "lesson_id": r.canonical_id if r.kind == "transcript" else None,
                "transcript_version_id": r.id if r.kind == "transcript" else None,
            }
            for r in rows
        ]
    }


class ReviewInput(BaseModel):
    payload_hash: str
    reason: str = Field(default="Caregiver reviewed the exact version.", max_length=1000)


def decide(id, data, db, p, status, request):
    from datetime import timedelta

    from langgraph.types import Command

    from .integrations.workflows import build_publication_workflow, open_postgres_checkpointer
    from .jobs import postgres_dsn
    from .models.application import Item
    from .models.identity import AccessToken, Household, Membership
    from .models.identity import Caregiver as CaregiverAccount

    capability(p, "approve_content")

    def authorize(state):
        db.expire_all()
        token = db.scalar(select(AccessToken).where(AccessToken.id == request.state.auth_session_id))
        actor = db.get(CaregiverAccount, p.caregiver_id)
        member = db.scalar(
            select(Membership).where(
                Membership.household_id == p.household_id,
                Membership.caregiver_id == p.caregiver_id,
                Membership.active.is_(True),
            )
        )
        if (
            not token
            or not actor
            or not actor.is_active
            or token.role != "caregiver"
            or token.user_id != p.caregiver_id
            or token.household_id != p.household_id
            or not member
            or not {"*", "content:approve", "approve_content"} & set(member.permissions)
        ):
            raise HTTPException(403, "Current caregiver content approval permission is required.")
        settings = request.app.state.settings
        if (
            token.reauthenticated_at + timedelta(seconds=settings.recent_auth_seconds) <= now()
            or token.created_at + timedelta(seconds=settings.session_lifetime_seconds) <= now()
        ):
            raise HTTPException(403, "Sign in again before reviewing this content.")

    def validate(state):
        db.scalar(select(Household).where(Household.id == p.household_id).with_for_update())
        snapshot = owned(db, ContentVersion, id, p)
        lesson = (
            owned(db, Lesson, snapshot.canonical_id, p, lock=True) if snapshot.kind == "transcript" else None
        )
        # Match transcript-edit lock order: Lesson first, then ContentVersion.
        current = owned(db, ContentVersion, id, p, lock=True)
        db.refresh(current)
        if (
            current.status in {"retired", "deleted"}
            or data.payload_hash != current.payload_hash
            or payload_hash(current.payload) != current.payload_hash
        ):
            raise HTTPException(409, "The reviewed version changed. Review the current version.")
        if not lesson:
            from .api_catalog import validate_for_publication

            withdrawing_video = (
                status == "rejected" and current.kind == "video" and current.status == "approved"
            )
            if status == "approved":
                validate_for_publication(current, db)
            latest = db.scalar(
                select(ContentVersion.id)
                .where(
                    ContentVersion.household_id == current.household_id,
                    ContentVersion.canonical_id == current.canonical_id,
                )
                .order_by(ContentVersion.created_at.desc())
                .limit(1)
            )
            if latest != current.id and not withdrawing_video:
                raise HTTPException(409, "This content is no longer the latest immutable version.")
        if lesson and lesson.transcript_version_id != current.id:
            raise HTTPException(409, "This transcript is no longer current.")
        return current, lesson

    authorize({})
    current, _ = validate({})
    version = current.version
    db.rollback()
    work = Item(
        household_id=p.household_id,
        kind="publication_workflow",
        title="Content review",
        status="awaiting_review",
        payload={
            "content_version_id": id,
            "payload_hash": data.payload_hash,
            "expires_at": (now() + timedelta(days=30)).isoformat(),
        },
    )
    db.add(work)
    db.commit()

    def persist(state, decision):
        authorize(state)
        current, lesson = validate(state)
        if current.status != decision:
            current.status, current.approved_by, current.approved_at = decision, p.caregiver_id, now()
            if lesson:
                lesson.status = decision
            if decision == "approved":
                for old in db.scalars(
                    select(ContentVersion)
                    .where(
                        ContentVersion.household_id == p.household_id,
                        ContentVersion.canonical_id == current.canonical_id,
                        ContentVersion.id != current.id,
                        ContentVersion.status.in_(["approved", "pending_review", "draft"]),
                    )
                    .with_for_update()
                ):
                    if old.kind == "social_story" and old.status == "approved":
                        old.retirement_reason = "superseded"
                    old.status, old.indexing_status = "retired", "deletion_pending"
                    db.add(
                        Outbox(
                            household_id=old.household_id,
                            kind="remove_index",
                            resource_id=old.id,
                            payload={"version": old.version},
                        )
                    )
            db.add(
                Item(
                    household_id=p.household_id,
                    kind="catalog_review",
                    title="Content publication review",
                    payload={
                        "content_version_id": current.id,
                        "payload_hash": data.payload_hash,
                        "decision": decision,
                        "reason": data.reason,
                        "reviewed_by": p.caregiver_id,
                    },
                )
            )
            db.add(
                Outbox(
                    household_id=current.household_id,
                    kind="content_changed",
                    resource_id=current.id,
                    payload={"version": current.version, "status": decision},
                )
            )
        db.commit()

    with open_postgres_checkpointer(
        postgres_dsn(request.app.state.settings), household_id=p.household_id
    ) as saver:
        graph = build_publication_workflow(
            authorize,
            validate,
            lambda state: persist(state, "approved"),
            checkpointer=saver,
            reject=lambda state: persist(state, "rejected"),
        )
        config = {"configurable": {"thread_id": work.id}, "recursion_limit": 12}
        graph.invoke(
            {"request_id": work.id, "content_version_id": version, "payload_hash": data.payload_hash}, config
        )
        db.commit()  # Release read locks while the durable interrupt waits for the explicit decision.
        final = graph.invoke(
            Command(resume={"approved": status == "approved", "payload_hash": data.payload_hash}), config
        )
    work.status = final["status"]
    db.commit()
    return {"status": status}


@router.post("/caregiver/review/{id}/approve")
def approve(id: str, data: ReviewInput, request: Request, db: DB, p: Caregiver):
    return decide(id, data, db, p, "approved", request)


@router.post("/caregiver/review/{id}/reject")
def reject(id: str, data: ReviewInput, request: Request, db: DB, p: Caregiver):
    return decide(id, data, db, p, "rejected", request)
