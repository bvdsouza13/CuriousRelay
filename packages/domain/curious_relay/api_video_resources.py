"""Caregiver YouTube previews and exact-version playback authorization."""

import asyncio
from typing import Annotated, Literal
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .api_common import child, visible_versions
from .auth import require_module, require_permission, require_principal
from .db import get_db
from .media_sources import (
    YOUTUBE_HOSTS,
    YOUTUBE_ID,
    PlaybackDescriptor,
    YouTubeReference,
    normalize_youtube_url,
    playback_descriptor,
    youtube_id_from_payload,
)
from .models.application import ContentVersion, Media, now

router = APIRouter()
DB = Annotated[Session, Depends(get_db)]
Editor = Annotated[object, Depends(require_permission("content:approve", recent=True))]


class VideoPreviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(min_length=1, max_length=2048)


class VideoMetadata(BaseModel):
    title: str
    creator: str
    creator_url: str | None = None


class VideoPreview(YouTubeReference):
    metadata_status: Literal["checked", "unavailable"]
    metadata: VideoMetadata | None


async def lookup_youtube_metadata(reference: YouTubeReference) -> VideoMetadata | None:
    try:
        async with asyncio.timeout(2.5), httpx.AsyncClient(follow_redirects=False) as client:
            response = await client.get(
                "https://www.youtube.com/oembed",
                params={"url": reference.canonical_url, "format": "json"},
                timeout=2.0,
            )
            response.raise_for_status()
            value = response.json()
            title, creator = value["title"].strip(), value["author_name"].strip()
            if not title or not creator:
                return None
            creator_url = value.get("author_url")
            parsed = urlsplit(creator_url) if isinstance(creator_url, str) else None
            if (
                parsed is None
                or parsed.scheme != "https"
                or parsed.netloc.lower() not in YOUTUBE_HOSTS
                or not parsed.path.startswith(("/@", "/channel/", "/c/", "/user/"))
            ):
                creator_url = None
            return VideoMetadata(title=title[:200], creator=creator[:200], creator_url=creator_url)
    except (httpx.HTTPError, TimeoutError, ValueError, KeyError, TypeError, AttributeError):
        return None


@router.post("/caregiver/videos/preview", response_model=VideoPreview)
async def preview_video(data: VideoPreviewInput, p: Editor):
    try:
        reference = normalize_youtube_url(data.url)
    except ValueError:
        raise HTTPException(422, "Paste a YouTube HTTPS link to an individual video.") from None
    metadata = await lookup_youtube_metadata(reference)
    return VideoPreview(
        **reference.model_dump(), metadata_status="checked" if metadata else "unavailable", metadata=metadata
    )


@router.get("/caregiver/videos/preview/{provider_id}", response_model=PlaybackDescriptor)
def preview_video_playback(provider_id: str, p: Editor):
    if not YOUTUBE_ID.fullmatch(provider_id):
        raise HTTPException(404, "Video preview unavailable.")
    return playback_descriptor(
        None,
        resource_id=provider_id,
        version_id=provider_id,
        provider="youtube",
        provider_id=provider_id,
    )


class VideoSegmentView(BaseModel):
    id: str
    start_ms: int
    end_ms: int
    description: str
    match_type: str
    evidence_basis: str


class VideoCard(BaseModel):
    id: str
    title: str
    creator: str = ""
    language: str = ""
    provider: str | None = None
    url: str | None = None
    availability: str = "unavailable"
    embed_permission: bool = False
    duration_ms: int | None = None
    instructions: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    segments: list[VideoSegmentView] = Field(default_factory=list)
    playback_allowed: bool
    playback: PlaybackDescriptor


class VideoShelf(BaseModel):
    videos: list[VideoCard]


def catalog_playback(profile, row, segment=None, *, owned_available=True) -> PlaybackDescriptor:
    payload = row.payload
    provider = payload.get("provider")
    return playback_descriptor(
        profile,
        resource_id=row.canonical_id,
        version_id=row.version,
        provider=provider if provider in {"owned", "youtube", "vimeo"} else None,
        provider_id=youtube_id_from_payload(payload) if provider == "youtube" else None,
        available=(
            payload.get("availability") == "available"
            and (owned_available if provider == "owned" else payload.get("embed_permission") is True)
        ),
        start_ms=segment["start_ms"] if segment else None,
        end_ms=segment["end_ms"] if segment else None,
    )


def catalog_video_card(profile, row, segments=None, *, owned_available=True) -> VideoCard:
    payload = row.payload
    segments = segments or []
    descriptor = catalog_playback(
        profile, row, segments[0] if segments else None, owned_available=owned_available
    )
    return VideoCard(
        id=row.id,
        title=row.title,
        creator=payload.get("creator", ""),
        language=payload.get("language", ""),
        provider=payload.get("provider"),
        url=payload.get("url") if descriptor.playback_allowed else None,
        availability=payload.get("availability", "unavailable"),
        embed_permission=payload.get("embed_permission", False),
        duration_ms=payload.get("duration_ms"),
        instructions=payload.get("instructions", []),
        skills=payload.get("skills", []),
        segments=[VideoSegmentView.model_validate(segment) for segment in segments],
        playback_allowed=descriptor.playback_allowed,
        playback=descriptor,
    )


def owned_video_available(db, p, row):
    if row.payload.get("provider") != "owned":
        return True
    url = row.payload.get("url") or ""
    if not url.startswith("/api/media/"):
        return False
    media = db.get(Media, url.removeprefix("/api/media/"))
    return bool(
        media
        and media.household_id == p.household_id
        and media.child_id in (None, p.child_id)
        and media.purpose == "lesson"
        and not media.deleted_at
        and (media.expires_at is None or media.expires_at > now())
    )


def current_segments(row, activities):
    segments = row.payload.get("segments", [])
    valid = []
    for segment in segments:
        if not segment.get("reviewed"):
            continue
        ids = segment.get("activity_ids", [])
        versions = segment.get("activity_version_ids", [])
        pairs = set(zip(ids, versions, strict=False))
        if (not ids and not versions) or pairs & activities:
            valid.append(segment)
    return valid


def current_activities(db, p, domain):
    return {
        (row.canonical_id, row.version)
        for row in visible_versions(db, p, "drill" if domain == "soccer" else "passage")
        if row.status == "approved"
    }


def approved_videos(db, p, domain, *, resource_id=None):
    # Unlike demo activity listings, video playback always requires exact approval.
    query = select(ContentVersion).where(
        ContentVersion.household_id == p.household_id,
        ContentVersion.kind == "video",
        ContentVersion.status == "approved",
        ContentVersion.payload["domain"].as_string() == domain,
    )
    if p.role == "child":
        query = query.where(ContentVersion.child_id.is_(None) | (ContentVersion.child_id == p.child_id))
    if resource_id is not None:
        query = query.where(ContentVersion.canonical_id == resource_id)
    from .lifecycle import is_erased

    seen = set()
    for row in db.scalars(query.order_by(ContentVersion.created_at.desc())):
        if row.canonical_id in seen:
            continue
        seen.add(row.canonical_id)
        if not is_erased(db, p.household_id, child_id=row.child_id, content_id=row.id):
            yield row


@router.get("/coaches/soccer/videos", response_model=VideoShelf)
def soccer_videos(db: DB, p=Depends(require_module("soccer")), skill: str | None = None):
    profile = child(db, p) if p.role == "child" else None
    activities = current_activities(db, p, "soccer")
    videos = []
    for row in approved_videos(db, p, "soccer"):
        if skill and skill not in row.payload.get("skills", []):
            continue
        segments = current_segments(row, activities)
        if row.payload.get("segments") and not segments:
            continue
        videos.append(
            catalog_video_card(profile, row, segments, owned_available=owned_video_available(db, p, row))
        )
    return VideoShelf(videos=videos)


@router.get("/coaches/{domain}/videos/{resource_id}/playback", response_model=PlaybackDescriptor)
def video_playback(
    domain: Literal["reading", "soccer"],
    resource_id: str,
    version_id: str,
    db: DB,
    p=Depends(require_principal),
    segment_id: str | None = None,
):
    require_module(domain)(p, db)
    profile = child(db, p) if p.role == "child" else None
    row = next(approved_videos(db, p, domain, resource_id=resource_id), None)
    if row is None or row.version != version_id:
        raise HTTPException(404, "This reviewed video version is no longer available.")
    segments = current_segments(row, current_activities(db, p, domain)) if row.payload.get("segments") else []
    segment = (
        next((item for item in segments if item["id"] == segment_id), None)
        if segment_id
        else next(iter(segments), None)
    )
    if (segment_id or row.payload.get("segments")) and segment is None:
        raise HTTPException(404, "This reviewed video segment is no longer available.")
    return catalog_playback(profile, row, segment, owned_available=owned_video_available(db, p, row))
