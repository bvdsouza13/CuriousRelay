"""Reviewable video authoring and canonical playback permission."""

import asyncio
from uuid import uuid4

import httpx
import pytest
from curious_relay.api_common import payload_hash
from curious_relay.models.application import ContentVersion, Lesson
from curious_relay.models.identity import ChildProfile
from curious_relay.onboarding import FamilyInput, atomic_identity, provision_family
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine

VIDEO_ID = "M7lc1UVf-VE"
WATCH_URL = f"https://www.youtube.com/watch?v={VIDEO_ID}"


@pytest.mark.parametrize(
    "url",
    [
        WATCH_URL + "&list=PLexample&t=20",
        f"https://youtu.be/{VIDEO_ID}?si=example",
        f"https://m.youtube.com/shorts/{VIDEO_ID}",
        f"https://www.youtube.com/embed/{VIDEO_ID}",
        f"https://www.youtube-nocookie.com/embed/{VIDEO_ID}",
    ],
)
def test_normalization_accepts_single_video_links(authenticated, monkeypatch, url):
    async def checked_metadata(*args, **kwargs):
        assert kwargs["params"]["url"] == WATCH_URL
        return httpx.Response(
            200,
            json={
                "title": "Passing basics",
                "author_name": "Example coach",
                "author_url": "https://www.youtube.com/@ExampleCoach",
                "html": "<iframe src='https://example.org'></iframe>",
                "thumbnail_url": "https://i.ytimg.com/fixture.jpg",
            },
            request=httpx.Request("GET", "https://www.youtube.com/oembed"),
        )

    monkeypatch.setattr(httpx.AsyncClient, "get", checked_metadata)
    client, headers = authenticated
    result = client.post("/api/caregiver/videos/preview", headers=headers, json={"url": url})
    assert result.status_code == 200, result.text
    data = result.json()
    assert data["provider_id"] == VIDEO_ID
    assert data["canonical_url"] == WATCH_URL
    assert data["metadata_status"] == "checked"
    assert data["metadata"]["creator"] == "Example coach"
    assert "iframe" not in result.text and "thumbnail" not in result.text


@pytest.mark.parametrize(
    "url",
    [
        "http://www.youtube.com/watch?v=" + VIDEO_ID,
        "javascript:alert(1)",
        "https://youtube.com.example.org/watch?v=" + VIDEO_ID,
        "https://youtube.com@outside.example/watch?v=" + VIDEO_ID,
        "https://www.youtube.com:8443/watch?v=" + VIDEO_ID,
        "https://www.youtube.com\\@outside.example/watch?v=" + VIDEO_ID,
        "https://www.youtube.com/watch?v=" + VIDEO_ID + "&v=dQw4w9WgXcQ",
        "https://www.youtube.com/@ZTHTraining",
        "https://www.youtube.com/playlist?list=PLexample",
        "https://youtu.be/not-an-id",
        "<iframe src='" + WATCH_URL + "'></iframe>",
    ],
)
def test_invalid_urls_never_request_metadata(authenticated, monkeypatch, url):
    async def unexpected(*args, **kwargs):
        pytest.fail("Invalid video URL reached metadata transport.")

    monkeypatch.setattr(httpx.AsyncClient, "get", unexpected)
    client, headers = authenticated
    preview = client.post("/api/caregiver/videos/preview", headers=headers, json={"url": url})
    assert preview.status_code == 422, preview.text
    author = client.post("/api/caregiver/catalog", headers=headers, json=video_draft(url=url))
    assert author.status_code == 422, author.text


def video_draft(**overrides):
    return {
        "kind": "video",
        "title": "Passing basics",
        "payload": {
            "domain": "soccer",
            "provider": "youtube",
            "provider_id": VIDEO_ID,
            "url": WATCH_URL,
            "creator": "Original instructor",
            "language": "en",
            "duration_ms": 30000,
            "age_review": "Checked by the caregiver for this family.",
            "metadata_status": "unavailable",
            "embed_permission": True,
            "availability": "available",
            "instructions": ["Plant your standing foot beside the ball."],
            "skills": ["passing"],
            **overrides,
        },
    }


def create_video(client, headers, **overrides):
    result = client.post("/api/caregiver/catalog", headers=headers, json=video_draft(**overrides))
    assert result.status_code == 201, result.text
    return result.json()


def publish(client, headers, row):
    result = client.post(
        f"/api/caregiver/catalog/{row['id']}/publish",
        headers=headers,
        json={
            "decision": "approved",
            "reason": "I visually reviewed and checked this exact video.",
            "payload_hash": row["payload_hash"],
        },
    )
    assert result.status_code == 200, result.text


def open_child(client, headers, *, enabled=True):
    result = client.post(
        "/api/children",
        headers=headers,
        json={"display_name": "Soccer learner", "preferences": {"external_video_enabled": enabled}},
    )
    assert result.status_code == 201, result.text
    identifier = result.json()["id"]
    switched = client.post("/api/auth/child", headers=headers, json={"child_id": identifier})
    assert switched.status_code == 200, switched.text
    return identifier


def playback_path(row):
    return f"/api/coaches/soccer/videos/{row['canonical_id']}/playback?version_id={row['version']}"


def test_metadata_outage_allows_manual_video_without_transcript(authenticated, monkeypatch):
    async def unavailable(*args, **kwargs):
        raise httpx.ReadTimeout("Provider timeout")

    monkeypatch.setattr(httpx.AsyncClient, "get", unavailable)
    client, headers = authenticated
    response = client.post("/api/caregiver/videos/preview", headers=headers, json={"url": WATCH_URL})
    assert response.status_code == 200, response.text
    assert response.json()["metadata_status"] == "unavailable"
    row = create_video(client, headers, duration_ms=None)
    assert row["status"] == "pending_review"
    assert row["payload"]["duration_ms"] is None
    publish(client, headers, row)
    open_child(client, headers)
    listed = client.get("/api/coaches/soccer/videos?skill=passing")
    assert listed.status_code == 200, listed.text
    [card] = listed.json()["videos"]
    assert card["instructions"] == ["Plant your standing foot beside the ball."]
    assert card["playback"]["transcript_version_id"] is None
    assert card["playback"]["provider_id"] == VIDEO_ID
    assert client.get("/api/coaches/soccer/videos?skill=turning").json()["videos"] == []
    playback = client.get(playback_path(row))
    assert playback.status_code == 200, playback.text
    assert playback.json()["playback_allowed"] is True


def test_same_video_is_unique_per_household_and_exact_revisions_are_allowed(authenticated, app, settings):
    client, headers = authenticated
    first = create_video(client, headers)
    duplicate = client.post(
        "/api/caregiver/catalog", headers=headers, json=video_draft(url=f"https://youtu.be/{VIDEO_ID}")
    )
    assert duplicate.status_code == 409, duplicate.text
    revision = client.post(
        "/api/caregiver/catalog",
        headers=headers,
        json=video_draft() | {"canonical_id": first["canonical_id"], "base_version_id": first["id"]},
    )
    assert revision.status_code == 201, revision.text

    credentials = {"email": "another-video-family@example.com", "password": uuid4().hex}

    async def create_second_family():
        engine = create_async_engine(settings.database_url)
        try:
            async with atomic_identity(engine) as session:
                await provision_family(
                    session, settings, FamilyInput(household_name="Second video family", **credentials)
                )
        finally:
            await engine.dispose()

    asyncio.run(create_second_family())
    with TestClient(app) as second:
        token = second.get("/api/auth/csrf").json()["csrf_token"]
        second_headers = {"x-csrftoken": token, "Origin": "http://testserver"}
        assert second.post("/api/auth/login", headers=second_headers, json=credentials).status_code == 200
        own = create_video(second, second_headers)
        publish(second, second_headers, own)
        open_child(second, second_headers)
        assert second.get(playback_path(first)).status_code == 404
        videos = second.get("/api/coaches/soccer/videos").json()["videos"]
        assert [video["id"] for video in videos] == [own["id"]]


def test_external_permission_blocks_lesson_and_catalog(authenticated, db, owner):
    client, headers = authenticated
    household = owner["household_id"]
    lesson = Lesson(
        household_id=household,
        title="Captioned lesson",
        provider="youtube",
        provider_id=VIDEO_ID,
        duration_ms=30000,
        rights_basis="Authorized video embed.",
        status="approved",
        permissions={"display": True},
        instructions=["Keep your head up."],
    )
    drill = ContentVersion(
        household_id=household,
        canonical_id="reviewed-drill",
        version="exact-drill-version",
        kind="drill",
        title="Pass between cones",
        payload={},
        payload_hash=payload_hash({}),
        status="approved",
    )
    db.add_all([lesson, drill])
    db.commit()
    row = create_video(
        client,
        headers,
        segments=[
            {
                "start_ms": 2000,
                "end_ms": 9000,
                "description": "Pass between the cones.",
                "match_type": "exact",
                "evidence_basis": "visually_reviewed",
                "reviewed": True,
                "activity_ids": [drill.canonical_id],
            }
        ],
    )
    publish(client, headers, row)
    child_id = open_child(client, headers, enabled=False)
    media_path = (
        f"/api/coaches/soccer/media?activity_id={drill.canonical_id}&activity_version_id={drill.version}"
    )
    [legacy] = client.get("/api/lessons").json()["items"]
    [linked] = client.get(media_path).json()["videos"]
    assert legacy["instructions"] == ["Keep your head up."]
    for descriptor in [legacy["playback"], linked["playback"], client.get(playback_path(row)).json()]:
        assert descriptor["playback_allowed"] is False
        assert descriptor["provider_id"] is None
        assert descriptor["disabled_reason"] == "external_video_disabled"
    assert legacy["provider_id"] is None
    assert not linked["url"]

    profile = db.get(ChildProfile, child_id)
    profile.preferences = profile.preferences | {"external_video_enabled": True}
    db.commit()
    legacy_path = f"/api/lessons/{lesson.id}/playback?version_id={legacy['playback']['version_id']}"
    for path in [legacy_path, playback_path(row)]:
        response = client.get(path)
        assert response.status_code == 200, response.text
        assert response.json()["playback_allowed"] is True
    drill.status = "retired"
    db.commit()
    assert client.get(playback_path(row)).status_code == 404


def test_playback_preflight_rejects_pending_and_retired_versions(authenticated, db):
    client, headers = authenticated
    row = create_video(client, headers)
    open_child(client, headers)
    assert client.get(playback_path(row)).status_code == 404
    stored = db.scalar(select(ContentVersion).where(ContentVersion.id == row["id"]))
    stored.status = "approved"
    db.commit()
    assert client.get(playback_path(row)).status_code == 200
    stored.status = "retired"
    db.commit()
    assert client.get(playback_path(row)).status_code == 404


def test_caregiver_can_withdraw_still_approved_video_when_new_draft_exists(authenticated, credentials):
    client, headers = authenticated
    first = create_video(client, headers)
    publish(client, headers, first)
    result = client.post(
        "/api/caregiver/catalog",
        headers=headers,
        json=video_draft(instructions=["A revised step to review."])
        | {"canonical_id": first["canonical_id"], "base_version_id": first["id"]},
    )
    assert result.status_code == 201, result.text
    draft = result.json()
    child_id = open_child(client, headers)
    assert client.get(playback_path(first)).status_code == 200
    assert client.post("/api/auth/reauth", headers=headers, json=credentials).status_code == 200
    revoked = client.post(
        f"/api/caregiver/catalog/{first['id']}/publish",
        headers=headers,
        json={"decision": "rejected", "reason": "Withdraw playback", "payload_hash": first["payload_hash"]},
    )
    assert revoked.status_code == 200, revoked.text
    assert client.post("/api/auth/child", headers=headers, json={"child_id": child_id}).status_code == 200
    assert client.get(playback_path(first)).status_code == 404
    assert client.get(playback_path(draft)).status_code == 404
