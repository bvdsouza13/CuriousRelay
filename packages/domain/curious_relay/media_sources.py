"""Provider references and the shared, server-owned playback decision."""

import re
from typing import Literal
from urllib.parse import parse_qs, urlsplit

from pydantic import BaseModel

YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com"}
YOUTUBE_EMBED_HOSTS = {"youtube-nocookie.com", "www.youtube-nocookie.com"}
YOUTUBE_ID = re.compile(r"[A-Za-z0-9_-]{11}")
Provider = Literal["youtube", "local", "owned", "vimeo"]


class YouTubeReference(BaseModel):
    provider_id: str
    canonical_url: str


def normalize_youtube_url(url: str) -> YouTubeReference:
    """Accept only provider-controlled, single-video HTTPS URL forms."""
    cleaned = url.strip(" ")
    invalid = "Paste a YouTube HTTPS link to an individual video."
    if len(cleaned) > 2048 or re.search(r'[\s\x00-\x1f\x7f<>"\\]', cleaned):
        raise ValueError(invalid)
    parsed = urlsplit(cleaned)
    host = parsed.netloc.lower()
    if parsed.scheme != "https":
        raise ValueError(invalid)
    identifiers = parse_qs(parsed.query, keep_blank_values=True).get("v", [])
    path = parsed.path.split("/")
    identifier = ""
    if host in YOUTUBE_HOSTS and parsed.path == "/watch" and len(identifiers) == 1:
        identifier = identifiers[0]
    elif not identifiers:
        if host == "youtu.be" and len(path) == 2:
            identifier = path[1]
        elif len(path) == 3 and (
            (host in YOUTUBE_HOSTS and path[1] in {"shorts", "embed"})
            or (host in YOUTUBE_EMBED_HOSTS and path[1] == "embed")
        ):
            identifier = path[2]
    if not YOUTUBE_ID.fullmatch(identifier):
        raise ValueError(invalid)
    return YouTubeReference(
        provider_id=identifier, canonical_url=f"https://www.youtube.com/watch?v={identifier}"
    )


def youtube_id_from_payload(payload: dict) -> str | None:
    """Read legacy YouTube catalog references without rewriting immutable rows."""
    try:
        reference = normalize_youtube_url(payload.get("url") or "")
    except (ValueError, TypeError, AttributeError):
        return None
    stored_id = payload.get("provider_id")
    return reference.provider_id if stored_id is None or stored_id == reference.provider_id else None


class PlaybackDescriptor(BaseModel):
    resource_id: str
    version_id: str
    provider: Provider | None
    provider_id: str | None = None
    playback_allowed: bool
    disabled_reason: Literal["external_video_disabled", "video_unavailable"] | None = None
    start_ms: int | None = None
    end_ms: int | None = None
    transcript_version_id: str | None = None


def playback_descriptor(
    profile,
    *,
    resource_id: str,
    version_id: str,
    provider: Provider | None,
    provider_id: str | None = None,
    available: bool = True,
    start_ms: int | None = None,
    end_ms: int | None = None,
    transcript_version_id: str | None = None,
) -> PlaybackDescriptor:
    reason = None
    if (
        provider in {"youtube", "vimeo"}
        and profile is not None
        and (profile.preferences.get("external_video_enabled") is not True)
    ):
        reason = "external_video_disabled"
    elif (
        not available
        or provider not in {"youtube", "local", "owned"}
        or (provider == "youtube" and not YOUTUBE_ID.fullmatch(provider_id or ""))
    ):
        reason = "video_unavailable"
    return PlaybackDescriptor(
        resource_id=resource_id,
        version_id=version_id,
        provider=provider,
        provider_id=provider_id if reason is None else None,
        playback_allowed=reason is None,
        disabled_reason=reason,
        start_ms=start_ms,
        end_ms=end_ms,
        transcript_version_id=transcript_version_id,
    )
