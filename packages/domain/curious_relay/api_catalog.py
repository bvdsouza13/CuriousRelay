"""Caregiver authoring of immutable, reviewable instructional catalog versions."""

import json
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .api_common import payload_hash
from .api_lessons import ReviewInput, decide
from .auth import require_permission, require_principal
from .coaches.schemas import Drill, Passage, Question, VisualAsset
from .db import get_db
from .models.application import ContentVersion, Item, Media, Outbox, now, uid
from .models.identity import Household
from .storage import media_store

router = APIRouter()
DB = Annotated[Session, Depends(get_db)]
Editor = Annotated[object, Depends(require_permission("content:approve", recent=True))]
KINDS = {
    "drill",
    "passage",
    "source",
    "discovery",
    "video",
    "visual",
    "reading_strategy",
    "external_resource",
    "social_story",
    "building_project",
}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SourceCue(Strict):
    id: str = Field(min_length=1, max_length=100)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    text: str = Field(min_length=1, max_length=10000)
    uncertain: bool = False

    @model_validator(mode="after")
    def ordered_span(self):
        if self.start_ms >= self.end_ms:
            raise ValueError("Cue end must follow its start.")
        return self


class SourcePayload(Strict):
    domain: Literal["soccer", "reading"]
    text: str = Field(min_length=1, max_length=500000)
    publisher: str = Field(min_length=1, max_length=200)
    usage_status: Literal["owned", "licensed", "public_domain", "permission_granted"]
    visibility: Literal["household", "shared"] = "household"
    contains_child_data: bool = True
    skills: list[str] = Field(default_factory=list, max_length=30)
    activity_ids: list[str] = Field(default_factory=list, max_length=100)
    activity_version_ids: list[str] = Field(default_factory=list, max_length=100)
    source_url: str | None = None
    media_id: str | None = None
    origin: str = "caregiver_authored"
    transcript_version_id: str | None = None
    source_version_id: str | None = Field(default=None, max_length=36)
    source_payload_hash: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    cues: list[SourceCue] = Field(default_factory=list, max_length=10000)


class Segment(Strict):
    id: str = Field(default_factory=uid)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    description: str = Field(min_length=1, max_length=4000)
    match_type: Literal["exact", "related", "general"]
    evidence_basis: Literal["visually_reviewed", "transcript", "curator_notes"]
    reviewed: bool = False
    activity_ids: list[str] = Field(default_factory=list)
    activity_version_ids: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    source_version_ids: list[str] = Field(default_factory=list)
    transcript_status: str = "unavailable"
    cue_ids: list[str] = Field(default_factory=list)


class VideoPayload(Strict):
    domain: Literal["soccer", "reading"]
    creator: str = Field(min_length=1, max_length=200)
    language: str = Field(min_length=2, max_length=16)
    provider: Literal["owned", "youtube", "vimeo"]
    provider_id: str | None = None
    url: str | None = None
    duration_ms: int | None = Field(default=None, gt=0, le=3600000)
    availability: Literal["available", "unavailable", "unchecked"]
    embed_permission: bool
    age_review: str = Field(min_length=1, max_length=1000)
    contains_child_data: bool = True
    segments: list[Segment] = Field(default_factory=list, max_length=100)
    activity_ids: list[str] = Field(default_factory=list)
    activity_version_ids: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    availability_history: list[dict] = Field(default_factory=list)
    origin: str = "caregiver_authored"
    visibility: Literal["household", "shared"] = "household"
    metadata_status: Literal["checked", "unavailable"] = "unavailable"
    instructions: list[str] = Field(default_factory=list, max_length=30)


class AuthorInput(Strict):
    kind: Literal[
        "drill",
        "passage",
        "source",
        "discovery",
        "video",
        "visual",
        "reading_strategy",
        "external_resource",
        "social_story",
        "building_project",
    ]
    title: str = Field(min_length=1, max_length=200)
    payload: dict
    canonical_id: str | None = Field(default=None, max_length=100)
    base_version_id: str | None = None


def serialized(row):
    return {
        name: getattr(row, name)
        for name in (
            "id",
            "canonical_id",
            "version",
            "kind",
            "title",
            "payload",
            "payload_hash",
            "status",
            "indexing_status",
            "retirement_reason",
        )
    }


def validate_payload(kind, value, canonical_id, version, title):
    value = dict(value)
    if kind == "social_story":
        from .social.schemas import SocialStoryPayload

        return SocialStoryPayload.model_validate(value | {"title": title}).model_dump(mode="json")
    if kind == "building_project":
        from .building import BuildingProjectPayload

        return BuildingProjectPayload.model_validate(value).model_dump(mode="json")
    if kind in {"reading_strategy", "external_resource"}:
        from .reading_curriculum import ExternalResourcePayload, ReadingStrategyPayload

        schema = ReadingStrategyPayload if kind == "reading_strategy" else ExternalResourcePayload
        return schema.model_validate(value | {"title": title}).model_dump(mode="json")
    if kind in {"drill", "passage", "visual"}:
        value.update(
            id=canonical_id,
            version_id=version,
            origin="caregiver_authored",
            review_status="pending_review",
            synthetic=False,
        )
        value["version"] = max(1, int(value.get("version", 0)) + 1)
        if kind != "visual":
            value["title"] = title
        if kind == "drill":
            return Drill.model_validate(value).model_dump()
        if kind == "visual":
            return VisualAsset.model_validate(value).model_dump()
        raw_questions = value.pop("questions", [])
        if not raw_questions or len(raw_questions) > 30:
            raise ValueError("A passage needs one to thirty reviewed questions.")
        if len({raw.get("id") for raw in raw_questions}) != len(raw_questions):
            raise ValueError("Question IDs must be unique within the exact passage version.")
        questions = []
        for raw in raw_questions:
            raw = dict(raw)
            raw.update(
                passage_id=canonical_id,
                passage_version_id=version,
                version_id=uid(),
                origin="caregiver_authored",
                review_status="pending_review",
                synthetic=False,
            )
            question = Question.model_validate(raw)
            if any(
                start < 0 or end <= start or end > len(value["text"])
                for start, end in question.evidence_locations
            ):
                raise ValueError("Question evidence must lie inside the exact passage.")
            questions.append(question.model_dump())
        value["question_ids"] = [q["id"] for q in questions]
        return Passage.model_validate(value).model_dump() | {"questions": questions}
    if kind in {"source", "discovery"}:
        source = SourcePayload.model_validate(value)
        linked = {"source_version_id", "source_payload_hash"}
        if bool(source.source_version_id) != bool(source.source_payload_hash):
            raise ValueError("A discovery's exact source ID and hash must be supplied together.")
        if source.source_version_id and kind != "discovery":
            raise ValueError("Only a discovery can derive from an approved source.")
        return source.model_dump(exclude=None if source.source_version_id else linked)
    video = VideoPayload.model_validate(value)
    if video.provider == "youtube":
        from .media_sources import normalize_youtube_url

        reference = normalize_youtube_url(video.url or "")
        if video.provider_id and video.provider_id != reference.provider_id:
            raise ValueError("Video ID does not match the supplied URL.")
        video.provider_id, video.url = reference.provider_id, reference.canonical_url
    for segment in video.segments:
        if (
            video.duration_ms is None
            or segment.end_ms > video.duration_ms
            or segment.start_ms >= segment.end_ms
        ):
            raise ValueError("Reviewed segment bounds must lie within the video.")
        if segment.match_type == "exact" and segment.evidence_basis != "visually_reviewed":
            raise ValueError("An exact demonstration requires visual segment review.")
    if video.availability == "available" and video.provider != "owned":
        from urllib.parse import urlparse

        parsed = urlparse(video.url or "")
        allowed = {
            "youtube": {"www.youtube.com", "youtube.com", "youtu.be"},
            "vimeo": {"vimeo.com", "player.vimeo.com"},
        }
        if (
            parsed.scheme != "https"
            or parsed.hostname not in allowed[video.provider]
            or not video.embed_permission
        ):
            raise ValueError("Use a supported HTTPS provider URL with explicit embedding permission.")
    return video.model_dump()


def create_version(db, household_id, data, *, child_id=None):
    # Household lock serializes authoring against quotas, lifecycle, and competing versions.
    db.scalar(select(Household).where(Household.id == household_id).with_for_update())
    canonical_id = data.canonical_id or uid()
    latest = db.scalar(
        select(ContentVersion)
        .where(ContentVersion.household_id == household_id, ContentVersion.canonical_id == canonical_id)
        .order_by(ContentVersion.created_at.desc())
        .limit(1)
    )
    if latest and (data.base_version_id != latest.id or latest.kind != data.kind):
        raise HTTPException(409, "Review the latest version before creating a revision.")
    if data.base_version_id and (latest is None or latest.id != data.base_version_id):
        raise HTTPException(409, "The base version does not match this content.")
    if latest:
        # A parent revision must not promote a child-private starter into a family-wide version.
        if child_id is not None and child_id != latest.child_id:
            raise HTTPException(409, "The content scope cannot change during a revision.")
        child_id = latest.child_id
    version = uid()
    try:
        payload = validate_payload(data.kind, data.payload, canonical_id, version, data.title)
    except (ValidationError, ValueError, TypeError, KeyError) as error:
        raise HTTPException(422, "Invalid instructional content: " + str(error)[:300]) from None
    if data.kind == "visual":
        validate_visual_associations(payload, db, household_id)
    if data.kind == "social_story":
        from .social.schemas import validate_story_illustration, validate_story_lineage

        preserve_lineage = latest and latest.payload.get("source_story_version_id")
        try:
            if preserve_lineage:
                for field in ("source_story_version_id", "source_story_payload_hash"):
                    if payload[field] is not None and payload[field] != latest.payload[field]:
                        raise HTTPException(409, "A revision must preserve this story's exact source.")
                    payload[field] = latest.payload[field]
            validate_story_illustration(payload, db, household_id, child_id=child_id)
            validate_story_lineage(payload, db, household_id, child_id, require_current=not preserve_lineage)
        except ValueError as error:
            raise HTTPException(422, str(error)) from None
    if data.kind == "passage":
        from .reading_curriculum import validate_strategy_associations

        try:
            validate_strategy_associations(payload, db, household_id, child_id=child_id)
        except ValueError as error:
            raise HTTPException(422, str(error)) from None
    if data.kind == "discovery":
        if latest and latest.payload.get("source_version_id"):
            for field in ("source_version_id", "source_payload_hash"):
                if payload.get(field, latest.payload[field]) != latest.payload[field]:
                    raise HTTPException(409, "A revision must preserve the exact discovery source.")
                payload[field] = latest.payload[field]
        validate_discovery_lineage(db, household_id, child_id, payload)
    if data.kind in {"source", "discovery"}:
        references = []
        for activity_id in payload["activity_ids"]:
            activity_query = select(ContentVersion).where(
                ContentVersion.household_id == household_id,
                ContentVersion.canonical_id == activity_id,
                ContentVersion.status == "approved",
                ContentVersion.kind == ("drill" if payload["domain"] == "soccer" else "passage"),
            )
            if child_id is not None:
                activity_query = activity_query.where(
                    or_(ContentVersion.child_id.is_(None), ContentVersion.child_id == child_id)
                )
            activity = db.scalar(activity_query.order_by(ContentVersion.created_at.desc()).limit(1))
            if not activity:
                raise HTTPException(
                    422, "Source relationships require approved activities in this household and coach."
                )
            references.append(activity.version)
        payload["activity_version_ids"] = references
    if data.kind == "video":
        validate_owned_video(payload, db, household_id)
        if payload["provider"] == "youtube":
            for other in db.scalars(
                select(ContentVersion).where(
                    ContentVersion.household_id == household_id,
                    ContentVersion.kind == "video",
                    ContentVersion.canonical_id != canonical_id,
                    ContentVersion.status.notin_(["deleted", "rejected"]),
                )
            ):
                from .media_sources import youtube_id_from_payload

                if (
                    other.payload.get("provider") == "youtube"
                    and youtube_id_from_payload(other.payload) == payload["provider_id"]
                ):
                    raise HTTPException(
                        409, "This video is already in your family library. Edit its existing version."
                    )
        references = {}
        skills = set(payload.get("skills", []))
        for segment in payload["segments"]:
            segment_versions = []
            for activity_id in segment["activity_ids"]:
                activity = db.scalar(
                    select(ContentVersion)
                    .where(
                        ContentVersion.household_id == household_id,
                        ContentVersion.canonical_id == activity_id,
                        ContentVersion.status == "approved",
                        ContentVersion.kind == ("drill" if payload["domain"] == "soccer" else "passage"),
                    )
                    .order_by(ContentVersion.created_at.desc())
                    .limit(1)
                )
                if not activity:
                    raise HTTPException(
                        422, "Reviewed media associations require approved exact activity versions."
                    )
                references[activity_id] = activity.version
                segment_versions.append(activity.version)
            if segment.get("activity_version_ids") and segment["activity_version_ids"] != segment_versions:
                raise HTTPException(
                    409, "A linked activity changed. Review its current version before saving this segment."
                )
            segment["activity_version_ids"] = segment_versions
            skills.update(segment["skills"])
        payload["activity_ids"] = list(references)
        payload["activity_version_ids"] = list(references.values())
        payload["skills"] = sorted(skills)
        history = latest.payload.get("availability_history", []) if latest else []
        payload["availability_history"] = history + [
            {"availability": payload["availability"], "checked_at": now().isoformat()}
        ]
    row = ContentVersion(
        household_id=household_id,
        child_id=child_id,
        canonical_id=canonical_id,
        version=version,
        kind=data.kind,
        title=data.title,
        payload=payload,
        payload_hash=payload_hash(payload),
        status="pending_review",
    )
    db.add(row)
    db.flush()
    return row


def validate_discovery_lineage(db, household_id, child_id, payload):
    if not payload.get("source_version_id"):
        return
    from types import SimpleNamespace

    from .agents.tools import eligible_discovery_source

    source = db.get(ContentVersion, payload["source_version_id"])
    scope = SimpleNamespace(household_id=household_id, child_id=child_id, role="child", demo=False)
    if (
        child_id is None
        or not source
        or source.payload_hash != payload.get("source_payload_hash")
        or not eligible_discovery_source(db, scope, source)
    ):
        raise HTTPException(422, "The discovery's exact approved instructional source is unavailable.")


def create_private_draft_record(db, household_id, *, child_id, kind, title, payload):
    if not child_id or kind not in {"social_story", "discovery"}:
        raise ValueError("A private draft requires a child and a supported draft kind.")
    return create_version(
        db, household_id, AuthorInput(kind=kind, title=title, payload=payload), child_id=child_id
    )


@router.get("/caregiver/catalog")
def catalog(db: DB, p: Editor, kind: str | None = None):
    query = select(ContentVersion).where(ContentVersion.household_id == p.household_id)
    if kind:
        query = query.where(ContentVersion.kind == kind)
    return {"versions": [serialized(r) for r in db.scalars(query.order_by(ContentVersion.created_at.desc()))]}


@router.post("/caregiver/catalog", status_code=201)
def author(data: AuthorInput, db: DB, p: Editor):
    row = create_version(db, p.household_id, data)
    db.commit()
    return serialized(row)


class PublishInput(Strict):
    payload_hash: str
    decision: Literal["approved", "rejected"]
    reason: str = Field(min_length=1, max_length=1000)


@router.post("/caregiver/catalog/{id}/publish")
def publish(id: str, data: PublishInput, request: Request, db: DB, p: Editor):
    row = db.scalar(
        select(ContentVersion).where(ContentVersion.id == id, ContentVersion.household_id == p.household_id)
    )
    if row is None or row.kind not in KINDS:
        raise HTTPException(404, "Catalog content unavailable.")
    latest = db.scalar(
        select(ContentVersion.id)
        .where(ContentVersion.household_id == p.household_id, ContentVersion.canonical_id == row.canonical_id)
        .order_by(ContentVersion.created_at.desc())
        .limit(1)
    )
    withdrawing_video = data.decision == "rejected" and row.kind == "video" and row.status == "approved"
    if latest != id and not withdrawing_video:
        raise HTTPException(409, "Only the latest immutable content version can be published.")
    return decide(
        id, ReviewInput(payload_hash=data.payload_hash, reason=data.reason), db, p, data.decision, request
    )


@router.post("/caregiver/catalog/import", status_code=202)
async def import_source(
    request: Request,
    db: DB,
    p: Editor,
    file: UploadFile = File(...),
    manifest: str = Form(...),
    request_key: str = Form(...),
):
    from .catalog_operations import enqueue_work

    try:
        metadata = json.loads(manifest)
        title = metadata.pop("title", None) or Path(file.filename or "Source").stem
        metadata = SourcePayload.model_validate(metadata | {"text": "pending local extraction"}).model_dump()
    except (ValueError, TypeError):
        raise HTTPException(422, "A valid instructional source manifest is required.") from None
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".txt", ".md", ".pdf", ".json"}:
        raise HTTPException(422, "Import Markdown, text, a text PDF, or a JSON manifest with inline text.")
    data = await file.read(10_000_001)
    if not data or len(data) > 10_000_000:
        raise HTTPException(422, "Source file must be between one byte and ten MB.")
    key = media_store(request.app.state.settings).put(data, suffix)
    media = Media(
        household_id=p.household_id,
        key=key,
        content_type=file.content_type or "application/octet-stream",
        purpose="instructional_source",
        size=len(data),
        sha256=sha256(data).hexdigest(),
    )
    db.add(media)
    db.flush()
    job = enqueue_work(
        db,
        p,
        "source_import",
        {"manifest": metadata, "title": title, "suffix": suffix, "media_sha256": media.sha256},
        request_key,
        media_id=media.id,
        auth_session_id=request.state.auth_session_id,
    )
    if job.media_id != media.id:
        db.delete(media)
        media_store(request.app.state.settings).delete(key)
    db.commit()
    return {"job_id": job.id, "status": job.status}


class TranscriptSourceInput(Strict):
    domain: Literal["soccer", "reading"]
    payload_hash: str
    skills: list[str] = Field(min_length=1, max_length=10)
    activity_ids: list[str] = Field(min_length=1, max_length=30)
    contains_child_data: bool
    uncertain_cue_ids: list[str] = Field(default_factory=list)
    acknowledge_instructional_only: bool


@router.post("/caregiver/catalog/transcripts/{id}/source", status_code=201)
def transcript_source(id: str, data: TranscriptSourceInput, db: DB, p: Editor):
    from .models.application import Lesson

    row = db.scalar(
        select(ContentVersion).where(ContentVersion.id == id, ContentVersion.household_id == p.household_id)
    )
    lesson = db.get(Lesson, row.canonical_id) if row else None
    if not row or row.kind != "transcript" or not lesson or lesson.transcript_version_id != row.id:
        raise HTTPException(404, "Current instructional transcript unavailable.")
    if row.status != "approved" or row.payload_hash != data.payload_hash:
        raise HTTPException(409, "Review the exact approved transcript first.")
    if row.child_id or data.contains_child_data or not data.acknowledge_instructional_only:
        raise HTTPException(422, "Only nonpersonal instructional transcripts are eligible.")
    cues = row.payload.get("cues", [])
    if set(data.uncertain_cue_ids) - {cue["id"] for cue in cues}:
        raise HTTPException(422, "Uncertain spans must reference actual transcript cue IDs.")
    payload = {
        "domain": data.domain,
        "text": row.payload["text"],
        "publisher": "Authorized lesson creator",
        "usage_status": "permission_granted",
        "visibility": "household",
        "contains_child_data": False,
        "skills": data.skills,
        "activity_ids": data.activity_ids,
        "transcript_version_id": row.id,
        "cues": [cue | {"uncertain": cue["id"] in data.uncertain_cue_ids} for cue in cues],
        "media_id": lesson.media_id,
    }
    created = create_version(db, p.household_id, AuthorInput(kind="source", title=row.title, payload=payload))
    db.commit()
    return serialized(created)


class RelationshipInput(Strict):
    payload_hash: str
    target_version_id: str
    relation: Literal["ADAPTED_FROM", "DERIVED_FROM", "BASED_ON"]
    reason: str = Field(min_length=1, max_length=1000)


@router.post("/caregiver/catalog/{id}/relationships", status_code=201)
def review_relationship(id: str, data: RelationshipInput, db: DB, p: Editor):
    row = db.get(ContentVersion, id)
    target = db.get(ContentVersion, data.target_version_id)
    if not row or not target or row.household_id != p.household_id or target.household_id != p.household_id:
        raise HTTPException(404, "Provenance requires two household catalog versions.")
    allowed = {
        "ADAPTED_FROM": ("drill", "drill"),
        "DERIVED_FROM": ("passage", "source"),
        "BASED_ON": ("visual", "source"),
    }
    if (
        (row.kind, target.kind) != allowed[data.relation]
        or row.payload_hash != data.payload_hash
        or target.status != "approved"
    ):
        raise HTTPException(409, "Review the exact matching content and approved source versions.")
    link = Item(
        household_id=p.household_id,
        kind="catalog_relationship",
        title="Reviewed instructional provenance",
        payload={
            "content_version_id": row.id,
            "payload_hash": row.payload_hash,
            "target_version_id": target.id,
            "target_hash": target.payload_hash,
            "relation": data.relation,
            "reason": data.reason,
            "reviewed_by": p.caregiver_id,
        },
    )
    db.add(link)
    db.add(
        Outbox(
            household_id=row.household_id,
            kind="content_changed",
            resource_id=row.id,
            payload={"version": row.version},
        )
    )
    db.commit()
    return {"id": link.id, "status": "approved"}


@router.get("/coaches/{domain}/media")
def coach_media(
    domain: Literal["soccer", "reading"],
    activity_id: str,
    activity_version_id: str,
    db: DB,
    p=Depends(require_principal),
):
    from .api_common import child, visible_versions
    from .api_video_resources import approved_videos, catalog_video_card, owned_video_available
    from .auth import require_module

    profile = child(db, p)
    require_module(domain)(p, db)
    if not any(
        row.canonical_id == activity_id and row.version == activity_version_id
        for row in visible_versions(db, p, "drill" if domain == "soccer" else "passage")
    ):
        raise HTTPException(404, "Reviewed activity version unavailable.")
    videos = []
    for row in approved_videos(db, p, domain):
        if row.status != "approved" or row.payload["domain"] != domain:
            continue
        segments = [
            segment
            for segment in row.payload.get("segments", [])
            if segment.get("reviewed")
            and (activity_id, activity_version_id)
            in set(
                zip(segment.get("activity_ids", []), segment.get("activity_version_ids", []), strict=False)
            )
        ]
        if segments:
            videos.append(
                catalog_video_card(
                    profile, row, segments, owned_available=owned_video_available(db, p, row)
                ).model_dump()
            )
    external_allowed = profile.preferences.get("external_video_enabled") is True
    for video in videos:
        video["playback_allowed"] = video["provider"] == "owned" or external_allowed
        if not video["playback_allowed"]:
            video["url"] = None
    return {"videos": videos, "external_video_enabled": external_allowed}


def validate_for_publication(row, db=None):
    """Revalidate stored immutable content on every approval resume, including the generic review route."""
    try:
        if row.kind == "social_story":
            from .social.schemas import (
                SocialStoryPayload,
                validate_story_illustration,
                validate_story_lineage,
            )

            SocialStoryPayload.model_validate(row.payload)
            if db is not None:
                validate_story_illustration(row.payload, db, row.household_id, child_id=row.child_id)
                validate_story_lineage(row.payload, db, row.household_id, row.child_id, require_current=True)
        elif row.kind == "building_project":
            from .building import BuildingProjectPayload

            BuildingProjectPayload.model_validate(row.payload)
        elif row.kind == "drill":
            Drill.model_validate(row.payload)
        elif row.kind == "passage":
            Passage.model_validate({key: value for key, value in row.payload.items() if key != "questions"})
            questions = [Question.model_validate(raw) for raw in row.payload["questions"]]
            if not questions or len({q.id for q in questions}) != len(questions):
                raise ValueError("A passage needs distinct question IDs.")
            if any(
                q.passage_id != row.canonical_id or q.passage_version_id != row.version for q in questions
            ):
                raise ValueError("Question versions must match this exact passage.")
            if set(row.payload["question_ids"]) != {q.id for q in questions}:
                raise ValueError("Question list does not match this passage pack.")
            if db is not None:
                from .reading_curriculum import validate_strategy_associations

                validate_strategy_associations(
                    row.payload, db, row.household_id, require_approved=True, child_id=row.child_id
                )
        elif row.kind in {"reading_strategy", "external_resource"}:
            from .reading_curriculum import ExternalResourcePayload, ReadingStrategyPayload

            schema = ReadingStrategyPayload if row.kind == "reading_strategy" else ExternalResourcePayload
            value = schema.model_validate(row.payload)
            if row.kind == "external_resource" and (
                value.review_status != "reviewed" or not value.reviewed_date
            ):
                raise ValueError("Check the external resource and record its review date first.")
        elif row.kind == "visual":
            VisualAsset.model_validate(row.payload)
            if db is not None:
                validate_visual_associations(row.payload, db, row.household_id)
        elif row.kind in {"source", "discovery"}:
            SourcePayload.model_validate(row.payload)
            if row.kind == "discovery" and db is not None:
                validate_discovery_lineage(db, row.household_id, row.child_id, row.payload)
        elif row.kind == "video":
            video = VideoPayload.model_validate(row.payload)
            if db is not None:
                validate_owned_video(row.payload, db, row.household_id)
            if any(
                video.duration_ms is None
                or s.end_ms > video.duration_ms
                or s.start_ms >= s.end_ms
                or (s.match_type == "exact" and s.evidence_basis != "visually_reviewed")
                for s in video.segments
            ):
                raise ValueError("Segment bounds or exact demonstration basis is invalid.")
    except (ValueError, TypeError, KeyError) as error:
        raise HTTPException(
            422, "Stored instructional content needs correction before publication: " + str(error)[:250]
        ) from None


def validate_owned_video(payload, db, household_id):
    """An owned label cannot turn an arbitrary remote URL into a permitted private player."""
    if payload["provider"] != "owned":
        return
    url = payload.get("url")
    if not url:
        if payload["availability"] == "available":
            raise HTTPException(
                422, "Available owned video needs a protected authorized lesson media reference."
            )
        return
    prefix = "/api/media/"
    if not url.startswith(prefix) or "/" in url[len(prefix) :] or "?" in url:
        raise HTTPException(422, "Owned video playback must use protected household lesson media.")
    media = db.get(Media, url[len(prefix) :])
    if not media or media.household_id != household_id or media.purpose != "lesson" or media.deleted_at:
        raise HTTPException(422, "Owned video requires an existing authorized lesson original.")


def validate_visual_associations(payload, db, household_id):
    target = db.scalar(
        select(ContentVersion).where(
            ContentVersion.household_id == household_id,
            ContentVersion.canonical_id == payload["activity_id"],
            ContentVersion.version == payload["activity_version_id"],
            ContentVersion.kind == ("drill" if payload["domain"] == "soccer" else "passage"),
            ContentVersion.status.in_(["approved", "pending_review"]),
        )
    )
    if target is None:
        raise HTTPException(422, "Visuals require an exact current reviewable activity version.")
    if payload["domain"] == "soccer":
        skills = set(target.payload["skills"])
        if payload.get("question_ids"):
            raise HTTPException(422, "Soccer visuals cannot reference reading questions.")
    else:
        questions = target.payload.get("questions", [])
        selected = set(payload.get("question_ids", []))
        if selected - {question["id"] for question in questions}:
            raise HTTPException(422, "Visual question references must belong to the exact passage version.")
        skills = {question["skill"] for question in questions if not selected or question["id"] in selected}
    if set(payload.get("explained_skills", [])) - skills:
        raise HTTPException(
            422, "Explicit visual explanation skills must match the pinned activity or questions."
        )
