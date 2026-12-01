"""Real-auth PostgreSQL coverage for optional private family workflows."""

import io
from datetime import timedelta

from curious_relay.models.application import Item, Media, now
from curious_relay.models.identity import ChildProfile
from sqlalchemy import select
from test_journeys import prepare


def save_entry(client, headers):
    draft = client.post(
        "/api/journal/drafts", json={"prompt_id": "best", "text": "My paper bridge"}, headers=headers
    ).json()
    return client.post(
        f"/api/journal/drafts/{draft['id']}/save",
        json={"revision": 1, "text": "My paper bridge"},
        headers=headers,
    ).json()["id"]


def photo():
    from PIL import Image
    from PIL.PngImagePlugin import PngInfo

    stream = io.BytesIO()
    info = PngInfo()
    info.add_text("private_location", "Synthetic location metadata")
    Image.new("RGB", (10, 12), "blue").save(stream, format="PNG", pnginfo=info)
    return stream.getvalue()


def test_journal_photos_need_enablement_consent_and_real_image(authenticated, db, owner):
    client, headers, profile = prepare(authenticated, db, owner)
    entry_id = save_entry(client, headers)
    url = f"/api/journal/entries/{entry_id}/photos"
    assert (
        client.post(
            url,
            files={"file": ("p.png", b"not-image", "image/png")},
            data={"consent": "true"},
            headers=headers,
        ).status_code
        == 403
    )
    child = db.get(ChildProfile, profile["id"])
    child.preferences = {"journal_photos_enabled": True, "journal_photo_retention_days": 7}
    db.commit()
    assert (
        client.post(
            url,
            files={"file": ("p.png", b"not-image", "image/png")},
            data={"consent": "false"},
            headers=headers,
        ).status_code
        == 422
    )
    assert (
        client.post(
            url,
            files={"file": ("p.png", b"not-image", "image/png")},
            data={"consent": "true"},
            headers=headers,
        ).status_code
        == 422
    )
    uploaded = client.post(
        url, files={"file": ("p.png", photo(), "image/png")}, data={"consent": "true"}, headers=headers
    )
    assert uploaded.status_code == 200, uploaded.text
    saved = uploaded.json()
    downloaded = client.get(saved["url"])
    assert downloaded.status_code == 200
    assert "no-store" in downloaded.headers["cache-control"]
    assert b"private_location" not in downloaded.content
    assert client.get(f"/api/media/{saved['media_id']}").status_code == 404
    assert len(client.get(url).json()["items"]) == 1
    media = db.get(Media, saved["media_id"])
    assert now() + timedelta(days=6) < media.expires_at < now() + timedelta(days=8)
    assert client.delete(f"/api/supporting/media/{saved['id']}", headers=headers).status_code == 200
    assert client.get(saved["url"]).status_code == 404


def test_photo_ownership_revocation_and_expiry(authenticated, db, owner, credentials):
    client, headers, profile = prepare(authenticated, db, owner)
    child = db.get(ChildProfile, profile["id"])
    child.preferences = {"journal_photos_enabled": True}
    db.commit()
    entry_id = save_entry(client, headers)
    saved = client.post(
        f"/api/journal/entries/{entry_id}/photos",
        files={"file": ("p.png", photo(), "image/png")},
        data={"consent": "true"},
        headers=headers,
    ).json()
    child.modules = {**child.modules, "journal": False}
    db.commit()
    assert client.get(saved["url"]).status_code == 403
    child.modules = {**child.modules, "journal": True}
    db.commit()
    assert client.post("/api/auth/reauth", json=credentials, headers=headers).status_code == 200
    sibling = client.post("/api/children", json={"display_name": "Sibling"}, headers=headers).json()
    client.post("/api/auth/child", json={"child_id": sibling["id"]}, headers=headers)
    assert client.get(saved["url"]).status_code == 404
    assert client.get(f"/api/journal/entries/{entry_id}/photos").status_code == 404
    client.post("/api/auth/reauth", json=credentials, headers=headers)
    client.post("/api/auth/child", json={"child_id": profile["id"]}, headers=headers)
    media = db.get(Media, saved["media_id"])
    media.expires_at = now() - timedelta(seconds=1)
    db.commit()
    assert client.get(saved["url"]).status_code == 404


def test_child_wishlist_uses_reviewed_reward_and_single_reservation(authenticated, db, owner, credentials):
    client, headers, profile = prepare(authenticated, db, owner)
    created = client.post(
        "/api/wishlist", json={"title": "A craft afternoon", "notes": "Paper and paint"}, headers=headers
    )
    assert created.status_code == 200, created.text
    wish = created.json()
    assert (
        client.post(
            f"/api/wishlist/{wish['id']}/request", json={"request_key": "wish-1"}, headers=headers
        ).status_code
        == 409
    )
    client.post("/api/auth/reauth", json=credentials, headers=headers)
    reward = client.post(
        "/api/caregiver/items",
        json={
            "kind": "reward",
            "title": "Craft afternoon",
            "child_id": profile["id"],
            "payload": {"points": 5},
        },
        headers=headers,
    ).json()
    assert reward["id"] in [item["id"] for item in client.get("/api/caregiver/rewards").json()["items"]]
    approved = client.post(
        f"/api/caregiver/wishlist/{wish['id']}/approve", json={"reward_id": reward["id"]}, headers=headers
    )
    assert approved.status_code == 200, approved.text
    client.post(
        "/api/caregiver/wallet/corrections",
        json={
            "child_id": profile["id"],
            "amount": 10,
            "reason": "Synthetic test award",
            "request_key": "seed",
        },
        headers=headers,
    )
    client.post("/api/auth/child", json={"child_id": profile["id"]}, headers=headers)
    for _ in range(2):
        result = client.post(
            f"/api/wishlist/{wish['id']}/request", json={"request_key": "wish-1"}, headers=headers
        )
        assert result.status_code == 200, result.text
    assert client.get("/api/wallet").json()["reserved"] == 5
    edited = client.patch(
        f"/api/wishlist/{wish['id']}", json={"title": "Something different", "notes": ""}, headers=headers
    )
    assert edited.json()["reward_id"] is None
    assert client.get("/api/wallet").json()["reserved"] == 5
    assert (
        client.post(
            f"/api/wishlist/{wish['id']}/request", json={"request_key": "wish-2"}, headers=headers
        ).status_code
        == 409
    )


def test_communication_is_optional_editable_and_not_an_assessment(authenticated, db, owner):
    client, headers, profile = prepare(authenticated, db, owner)
    response = client.post(
        "/api/communication/interpret",
        json={"text": "Nice job!", "context": "I dropped my pencils"},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert len(result["possibilities"]) >= 2 and result["saved"] is False
    assert all("might" in item.lower() or "could" in item.lower() for item in result["possibilities"])
    assert "score" not in result and "diagnosis" not in result
    saved = client.post(
        "/api/communication/phrases",
        json={"interest": "Paper crafts", "text": "Would you like to make something?"},
        headers=headers,
    )
    assert saved.status_code == 200, saved.text
    assert (
        client.get("/api/communication").json()["phrases"][0]["text"] == "Would you like to make something?"
    )
    assert (
        client.delete("/api/communication/phrases/" + saved.json()["id"], headers=headers).status_code == 200
    )
    assert client.get("/api/communication").json()["phrases"] == []
    assert not list(db.scalars(select(Item).where(Item.kind == "communication_interpretation")))
    child = db.get(ChildProfile, profile["id"])
    child.modules = {**child.modules, "help": False}
    db.commit()
    assert client.get("/api/communication").status_code == 403


def test_personalization_validates_boundaries_and_preserves_money_default(authenticated):
    client, headers = authenticated
    bad = client.post(
        "/api/children",
        json={"display_name": "Invalid", "preferences": {"journal_photos_enabled": "yes"}},
        headers=headers,
    )
    assert bad.status_code == 422
    for preferences in [
        {"avatar": "unrecognized"},
        {"module_order": ["today", "today"]},
        {"module_labels": {"arbitrary": "Name"}},
        {"practice_media_retention_days": 1000},
    ]:
        assert (
            client.post(
                "/api/children", json={"display_name": "Invalid", "preferences": preferences}, headers=headers
            ).status_code
            == 422
        )
    good = client.post(
        "/api/children",
        json={
            "display_name": "Valid",
            "preferences": {
                "avatar": "rocket",
                "module_order": ["goals", "today"],
                "module_labels": {"space": "Thoughts"},
                "journal_photos_enabled": True,
            },
        },
        headers=headers,
    )
    assert good.status_code == 201, good.text
    assert good.json()["preferences"]["module_labels"]["space"] == "Thoughts"
    assert good.json()["modules"].get("money", False) is False


def test_supporting_content_exact_review_and_dated_source(authenticated, db, owner):
    from curious_relay.api_common import payload_hash

    client, headers = authenticated
    assert (
        client.post(
            "/api/caregiver/items",
            json={
                "kind": "discovery",
                "title": "Unattributed",
                "payload": {"description": "A factual claim"},
            },
            headers=headers,
        ).status_code
        == 422
    )
    sample = Item(
        household_id=owner["household_id"],
        kind="money_lesson",
        title="Fictional savings",
        status="pending_review",
        payload={
            "description": "Pretend tokens.",
            "source_date": "2026-11-29",
            "provenance": "Original fictional example",
        },
    )
    db.add(sample)
    db.commit()
    assert (
        client.post(
            f"/api/caregiver/items/{sample.id}/approve", json={"payload_hash": "wrong"}, headers=headers
        ).status_code
        == 409
    )
    result = client.post(
        f"/api/caregiver/items/{sample.id}/approve",
        json={"payload_hash": payload_hash(sample.payload)},
        headers=headers,
    )
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "approved"


def test_practice_upload_is_optional_and_never_confirms_participation(authenticated, db, owner):
    from curious_relay.models.application import Practice

    client, headers, profile = prepare(authenticated, db, owner)
    practice = Practice(
        household_id=owner["household_id"],
        child_id=profile["id"],
        drill_id="synthetic",
        drill_version="1",
        duration_minutes=2,
        snapshot={"title": "Synthetic practice fixture"},
        request_key="attachment-test",
    )
    db.add(practice)
    db.commit()
    url = f"/api/practice/{practice.id}/media"
    assert (
        client.post(
            url,
            files={"file": ("picture.png", photo(), "image/png")},
            data={"consent": "true"},
            headers=headers,
        ).status_code
        == 403
    )
    profile_record = db.get(ChildProfile, profile["id"])
    profile_record.preferences = {"practice_uploads_enabled": True, "practice_media_retention_days": 1}
    db.commit()
    result = client.post(
        url, files={"file": ("picture.png", photo(), "image/png")}, data={"consent": "true"}, headers=headers
    )
    assert result.status_code == 200, result.text
    assert client.get(result.json()["url"]).status_code == 200
    db.refresh(practice)
    assert practice.status == "pending"
    assert client.get("/api/wallet").json()["balance"] == 0
    assert client.get("/api/media/" + result.json()["media_id"]).status_code == 404
    assert (
        client.post(
            url,
            files={"file": ("fake.mp4", b"<svg>invalid</svg>", "video/mp4")},
            data={"consent": "true"},
            headers=headers,
        ).status_code
        == 422
    )


def test_broken_png_checksum_is_a_controlled_validation_error():
    import base64

    import pytest
    from curious_relay.supporting import sanitize_photo
    from fastapi import HTTPException

    malformed = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jGZkAAAAASUVORK5CYII="
    )
    with pytest.raises(HTTPException) as error:
        sanitize_photo(malformed)
    assert error.value.status_code == 422


def test_real_local_practice_video_decode_strips_metadata_and_audio():
    from fractions import Fraction

    import av
    import numpy as np
    from curious_relay.supporting import sanitize_practice

    source = io.BytesIO()
    with av.open(source, "w", format="mp4") as container:
        container.metadata["comment"] = "Synthetic private GPS location"
        video = container.add_stream("libx264", rate=3)
        video.width, video.height, video.pix_fmt = 64, 64, "yuv420p"
        for number in range(3):
            frame = av.VideoFrame.from_ndarray(np.zeros((64, 64, 3), dtype=np.uint8), format="rgb24")
            frame.pts, frame.time_base = number, Fraction(1, 3)
            for packet in video.encode(frame):
                container.mux(packet)
        for packet in video.encode():
            container.mux(packet)
    sanitized, content_type, suffix = sanitize_practice(source.getvalue(), "video/mp4")
    assert content_type == "video/mp4" and suffix == ".mp4"
    assert b"Synthetic private GPS location" not in sanitized
    with av.open(io.BytesIO(sanitized)) as result:
        assert len(result.streams.video) == 1
        assert len(result.streams.audio) == 0
        assert len(list(result.decode(video=0))) > 0


def test_child_can_remove_chosen_interest_and_interpret_common_expression(authenticated, db, owner):
    client, headers, profile = prepare(authenticated, db, owner)
    child = db.get(ChildProfile, profile["id"])
    child.interests = ["space", "paper crafts"]
    db.commit()
    removed = client.post("/api/communication/interests/remove", json={"interest": "space"}, headers=headers)
    assert removed.status_code == 200, removed.text
    assert client.get("/api/communication").json()["interests"] == ["paper crafts"]
    result = client.post(
        "/api/communication/interpret",
        json={"text": "Break a leg!", "context": "Before the play"},
        headers=headers,
    ).json()
    assert any("good luck" in value for value in result["possibilities"])


def test_journal_reader_cannot_delete_private_photos_without_delete_permission(
    authenticated, db, owner, credentials
):
    from curious_relay.models.identity import Membership

    client, headers, profile = prepare(authenticated, db, owner)
    record = db.get(ChildProfile, profile["id"])
    record.preferences = {"journal_photos_enabled": True}
    db.commit()
    entry = save_entry(client, headers)
    attachment = client.post(
        f"/api/journal/entries/{entry}/photos",
        files={"file": ("p.png", photo(), "image/png")},
        data={"consent": "true"},
        headers=headers,
    ).json()
    client.post("/api/auth/reauth", json=credentials, headers=headers)
    membership = db.scalar(select(Membership).where(Membership.household_id == owner["household_id"]))
    membership.permissions = ["journals:read", "child_mode:enter"]
    db.commit()
    assert client.get(attachment["url"]).status_code == 200
    assert client.delete(attachment["url"], headers=headers).status_code == 403
    assert client.get(attachment["url"]).status_code == 200


def test_limited_caregiver_cannot_edit_or_delete_child_wishlist(authenticated, db, owner, credentials):
    from curious_relay.models.identity import Membership

    client, headers, profile = prepare(authenticated, db, owner)
    wish = client.post("/api/wishlist", headers=headers, json={"title": "Craft afternoon"}).json()
    client.post("/api/auth/reauth", headers=headers, json=credentials)
    membership = db.scalar(select(Membership).where(Membership.caregiver_id == owner["caregiver_id"]))
    membership.permissions = []
    db.commit()
    assert (
        client.patch(
            f"/api/wishlist/{wish['id']}", headers=headers, json={"title": "Unauthorized"}
        ).status_code
        == 403
    )
    assert client.delete(f"/api/wishlist/{wish['id']}", headers=headers).status_code == 403
    db.expire_all()
    assert db.get(Item, wish["id"]).title == "Craft afternoon"
    assert db.get(Item, wish["id"]).status != "deleted"
