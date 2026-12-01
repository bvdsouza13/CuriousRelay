import hashlib
from datetime import timedelta
from typing import Annotated

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .api_common import capability, child, ensure_module, owned
from .auth import require_caregiver, require_module, require_principal
from .db import get_db
from .models.application import Draft, Job, JournalEntry, Media, Outbox, now, uid
from .models.identity import Caregiver as Adult
from .models.identity import Membership
from .storage import media_store
from .transcription import LocalWhisperProvider

router = APIRouter()
DB = Annotated[Session, Depends(get_db)]
JournalPrincipal = Annotated[object, Depends(require_module("journal"))]
PROMPTS = [
    {"id": "best", "text": "What is the best part of the day?"},
    {"id": "hard", "text": "What made you sad or unhappy?"},
    {"id": "tomorrow", "text": "What are you looking forward to tomorrow?"},
]


def draft_view(d, db=None):
    view = {"id": d.id, "revision": d.revision, "text": d.text, "status": d.status, "prompt_id": d.prompt_id}
    if db is not None:
        job = db.scalar(
            select(Job)
            .where(
                Job.resource_id == d.id,
                Job.revision == d.revision,
                Job.household_id == d.household_id,
                Job.status.in_(["queued", "processing", "review_ready", "failed"]),
            )
            .order_by(Job.created_at.desc())
            .limit(1)
        )
        if job:
            view["latest_job"] = {
                "id": job.id,
                "status": job.status,
                "text": job.result.get("text"),
                "error": job.error,
                "draft_revision": job.revision,
            }
    return view


def entry_view(e):
    return {"id": e.id, "text": e.text, "prompt_id": e.prompt_id, "created_at": e.created_at}


def check_revision(d, revision):
    if d.revision != revision or d.status != "editing":
        raise HTTPException(409, "This draft changed. Reload it before applying this update.")


def cleanup_media(db, settings, media):
    media.deleted_at = now()
    media.cleanup_status = "pending"
    db.flush()
    try:
        media_store(settings).delete(media.key)
        media.cleanup_status = "complete"
    except (OSError, BotoCoreError, ClientError):
        media.cleanup_status = "failed"


def cancel_draft_jobs(db, settings, draft):
    jobs = list(
        db.scalars(
            select(Job)
            .where(Job.resource_id == draft.id, Job.household_id == draft.household_id)
            .with_for_update()
        )
    )
    for job in jobs:
        job.status, job.generation, job.result = "canceled", uid(), {}
        if job.media_id:
            cleanup_media(db, settings, db.get(Media, job.media_id))


@router.get("/journal")
def journal(db: DB, request: Request, p: JournalPrincipal):
    profile = child(db, p)
    provider = LocalWhisperProvider(request.app.state.settings.whisper_model_path)
    enabled = request.app.state.settings.transcription_enabled and bool(
        profile.preferences.get("voice_enabled", False)
    )
    entries = list(
        db.scalars(
            select(JournalEntry)
            .where(JournalEntry.child_id == profile.id)
            .order_by(JournalEntry.created_at.desc())
            .limit(100)
        )
    )
    drafts = db.scalars(select(Draft).where(Draft.child_id == profile.id, Draft.status == "editing"))
    readers = [
        adult.display_name
        for adult, membership in db.execute(
            select(Adult, Membership)
            .join(Membership, Membership.caregiver_id == Adult.id)
            .where(
                Membership.household_id == p.household_id,
                Membership.active.is_(True),
                Adult.is_active.is_(True),
            )
        )
        if {"*", "journals:read", "view_journals"} & set(membership.permissions)
    ]
    from .api_journal_views import journal_week_view

    weekly = journal_week_view(db, p)
    return {
        "prompts": profile.preferences.get("journal_prompts", PROMPTS),
        "entries": [entry_view(e) for e in entries],
        "drafts": [draft_view(d, db) for d in drafts],
        "caregiver_visibility": (
            f"{', '.join(readers) if readers else 'No caregivers currently'} can read your saved entries."
        ),
        "weekly_participation": {key: weekly[key] for key in ("week_start", "days_with_entries", "count")},
        "transcription": {
            "enabled": enabled,
            "available": provider.available,
            "provider": "Local Whisper",
            "reason": "Your caregiver must enable voice."
            if not enabled
            else ("" if provider.available else "Local speech model is not installed. You can keep typing."),
        },
    }


class DraftInput(BaseModel):
    prompt_id: str = Field(min_length=1, max_length=100)
    text: str = Field(default="", max_length=20000)


class RevisionInput(BaseModel):
    revision: int = Field(ge=1)
    text: str = Field(max_length=20000)


@router.post("/journal/drafts")
def create_draft(data: DraftInput, db: DB, p: JournalPrincipal):
    profile = child(db, p)
    d = Draft(household_id=p.household_id, child_id=profile.id, prompt_id=data.prompt_id, text=data.text)
    db.add(d)
    db.commit()
    return draft_view(d)


@router.get("/journal/drafts/{id}")
def get_draft(id: str, db: DB, p: JournalPrincipal):
    child(db, p)
    return draft_view(owned(db, Draft, id, p), db)


@router.patch("/journal/drafts/{id}")
def edit_draft(id: str, data: RevisionInput, db: DB, request: Request, p: JournalPrincipal):
    child(db, p)
    d = owned(db, Draft, id, p, lock=True)
    check_revision(d, data.revision)
    cancel_draft_jobs(db, request.app.state.settings, d)
    d.text, d.revision = data.text, d.revision + 1
    db.commit()
    return draft_view(d)


@router.post("/journal/drafts/{id}/save")
def save_draft(id: str, data: RevisionInput, db: DB, request: Request, p: JournalPrincipal):
    child(db, p)
    d = owned(db, Draft, id, p, lock=True)
    existing = db.scalar(select(JournalEntry).where(JournalEntry.draft_id == d.id))
    if existing:
        return entry_view(existing)
    check_revision(d, data.revision)
    if not data.text.strip():
        raise HTTPException(422, "Write an answer, or skip this prompt.")
    e = JournalEntry(
        household_id=p.household_id, child_id=d.child_id, draft_id=d.id, prompt_id=d.prompt_id, text=data.text
    )
    db.add(e)
    d.text, d.status, d.revision = data.text, "saved", d.revision + 1
    cancel_draft_jobs(db, request.app.state.settings, d)
    db.commit()
    return entry_view(e)


@router.post("/journal/drafts/{id}/discard")
def discard_draft(id: str, db: DB, request: Request, p: JournalPrincipal):
    child(db, p)
    d = owned(db, Draft, id, p, lock=True)
    if d.status == "saved":
        raise HTTPException(409, "Saved entries use the separate deletion workflow.")
    cancel_draft_jobs(db, request.app.state.settings, d)
    d.text, d.status, d.revision = "", "discarded", d.revision + 1
    db.commit()
    return {"status": "discarded"}


async def read_upload(file: UploadFile, limit: int) -> bytes:
    data = await file.read(limit + 1)
    if not data or len(data) > limit:
        raise HTTPException(413, "File is empty or exceeds the upload limit.")
    return data


def persist_media(db, settings, p, data: bytes, mime: str, purpose: str, suffix: str = ".bin"):
    store = media_store(settings)
    key = store.put(data, suffix)
    media = Media(
        household_id=p.household_id,
        child_id=p.child_id,
        key=key,
        content_type=mime,
        purpose=purpose,
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        expires_at=now() + timedelta(hours=24) if purpose == "diary" else None,
    )
    try:
        db.add(media)
        db.flush()
    except Exception:
        store.delete(key)
        raise
    return media


@router.post("/journal/drafts/{id}/recordings")
async def recording(
    id: str, request: Request, db: DB, p: JournalPrincipal, file: UploadFile = File(), revision: int = Form()
):
    profile = child(db, p)
    settings = request.app.state.settings
    provider = LocalWhisperProvider(settings.whisper_model_path)
    if not settings.transcription_enabled or not profile.preferences.get("voice_enabled", False):
        raise HTTPException(403, "Your caregiver has not enabled local voice processing.")
    if not provider.available:
        raise HTTPException(503, "Local speech model is unavailable. Typing remains available.")
    mime = (file.content_type or "").split(";")[0]
    if mime not in provider.capabilities.formats:
        raise HTTPException(415, "This recording format is not supported.")
    data = await read_upload(file, 20_000_000)
    d = owned(db, Draft, id, p, lock=True)
    check_revision(d, revision)
    cancel_draft_jobs(db, settings, d)
    d.revision += 1
    media = persist_media(db, settings, p, data, mime, "diary")
    job = Job(
        household_id=p.household_id,
        child_id=profile.id,
        kind="diary_transcription",
        resource_id=d.id,
        media_id=media.id,
        revision=d.revision,
        auth_session_id=request.state.auth_session_id,
    )
    db.add(job)
    db.flush()
    db.add(Outbox(household_id=job.household_id, kind="operation", resource_id=job.id, payload={}))
    db.commit()
    return {
        "job_id": job.id,
        "recording_id": media.id,
        "draft_id": d.id,
        "revision": d.revision,
        "status": job.status,
    }


def job_permission(db, p, job):
    if job.kind == "catalog_evaluation" and not p.platform_operator:
        raise HTTPException(403, "Platform operator access is required")
    module = "journal" if job.kind == "diary_transcription" else "soccer"
    ensure_module(db, p, module)
    if p.role == "caregiver":
        capability(p, "view_journals" if job.kind == "diary_transcription" else "approve_content")
    if p.role == "child":
        profile = child(db, p)
        module = "journal" if job.kind == "diary_transcription" else "soccer"
        if not profile.modules.get(module, True):
            raise HTTPException(403, "This module is disabled.")


@router.get("/jobs/{id}")
def job_status(id: str, db: DB, p=Depends(require_principal)):
    job = owned(db, Job, id, p)
    job_permission(db, p, job)
    return {
        "id": job.id,
        "status": "canceled" if job.status in {"expired", "stale"} else job.status,
        "text": job.result.get("text"),
        "error": job.error,
        "draft_revision": job.revision,
    }


@router.post("/jobs/{id}/cancel")
def cancel_job(id: str, request: Request, db: DB, p=Depends(require_principal)):
    job = owned(db, Job, id, p, lock=True)
    job_permission(db, p, job)
    if p.role == "caregiver":
        capability(p, "delete_data")
    job.status, job.generation, job.result = "canceled", uid(), {}
    if job.media_id:
        cleanup_media(db, request.app.state.settings, db.get(Media, job.media_id))
    db.commit()
    return {"status": "canceled"}


@router.get("/media/{id}")
def media_download(id: str, request: Request, db: DB, p=Depends(require_principal)):
    # Resource visibility differs: child diary bytes are private; approved lesson bytes are household content.
    media = db.scalar(
        select(Media).where(Media.id == id, Media.household_id == p.household_id, Media.deleted_at.is_(None))
    )
    if (
        media is None
        or media.purpose in {"journal_photo", "practice_upload", "story_illustration", "wish_illustration"}
        or (media.expires_at and media.expires_at <= now())
    ):
        raise HTTPException(404, "Media not found.")
    if p.role == "child":
        profile = child(db, p)
        ensure_module(db, p, "journal" if media.purpose == "diary" else "soccer")
        if media.purpose == "diary":
            if media.child_id != p.child_id or not profile.modules.get("journal", True):
                raise HTTPException(404, "Media not found.")
        else:
            from .models.application import ContentVersion, Lesson

            lesson = db.scalar(
                select(Lesson).where(
                    Lesson.media_id == id,
                    Lesson.household_id == p.household_id,
                    or_(Lesson.child_id.is_(None), Lesson.child_id == p.child_id),
                )
            )
            version = (
                db.get(ContentVersion, lesson.transcript_version_id)
                if lesson and lesson.transcript_version_id
                else None
            )
            if (
                not profile.modules.get("soccer", True)
                or not lesson
                or (lesson.status != "approved" and not p.demo)
            ):
                raise HTTPException(404, "Media not found.")
            if version and version.status != "approved" and not p.demo:
                raise HTTPException(404, "Media not found.")
    elif media.purpose == "diary":
        capability(p, "view_journals")
    elif media.purpose == "financial":
        capability(p, "finance:manage")
    try:
        data = media_store(request.app.state.settings).read(media.key)
    except FileNotFoundError as exc:
        raise HTTPException(404, "Media is no longer available.") from exc
    headers = {
        "Cache-Control": "private, no-store",
        "Accept-Ranges": "bytes",
        "X-Content-Type-Options": "nosniff",
    }
    range_header = request.headers.get("range")
    if range_header:
        import re

        match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header)
        if not match or not any(match.groups()):
            raise HTTPException(416, "Invalid byte range.")
        a, b = match.groups()
        start = int(a) if a else max(0, len(data) - int(b))
        end = min(int(b), len(data) - 1) if a and b else len(data) - 1
        if start > end or start >= len(data):
            return Response(status_code=416, headers={**headers, "Content-Range": f"bytes */{len(data)}"})
        headers["Content-Range"] = f"bytes {start}-{end}/{len(data)}"
        return Response(
            data[start : end + 1], status_code=206, headers=headers, media_type=media.content_type
        )
    return Response(data, headers=headers, media_type=media.content_type)


@router.get("/caregiver/journals")
def caregiver_journals(db: DB, child_id: str | None = None, p=Depends(require_caregiver)):
    capability(p, "view_journals")
    q = select(JournalEntry).where(JournalEntry.household_id == p.household_id)
    if child_id:
        q = q.where(JournalEntry.child_id == child_id)
    return {
        "items": [entry_view(e) for e in db.scalars(q.order_by(JournalEntry.created_at.desc()).limit(200))]
    }
