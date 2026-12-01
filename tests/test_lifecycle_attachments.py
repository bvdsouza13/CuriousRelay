"""Content erasure must follow private practice attachments through to stored bytes."""

import io
import json
from zipfile import ZipFile

from curious_relay import lifecycle
from curious_relay.models.application import ContentVersion, Media, Practice
from curious_relay.models.identity import ChildProfile
from curious_relay.storage import LocalMediaStore
from PIL import Image


def test_content_erasure_removes_practice_uploads_without_erasing_unrelated_uploads(
    authenticated, db, owner, settings
):
    client, headers = authenticated
    household_id = owner["household_id"]
    profile = ChildProfile(
        household_id=household_id,
        display_name="Synthetic attachment owner",
        preferences={"practice_uploads_enabled": True},
    )
    db.add(profile)
    db.flush()
    versions, attachments = [], []
    photo = io.BytesIO()
    Image.new("RGB", (8, 8), color="blue").save(photo, format="PNG")
    for index in range(2):
        version = ContentVersion(
            household_id=household_id,
            canonical_id=f"attachment-drill-{index}",
            version="1",
            kind="drill",
            title="Synthetic practice",
            payload={},
            payload_hash="b" * 64,
        )
        practice = Practice(
            household_id=household_id,
            child_id=profile.id,
            drill_id=version.canonical_id,
            drill_version="1",
            snapshot={"title": "Synthetic practice"},
            duration_minutes=1,
            request_key=f"attachment-practice-{index}",
        )
        db.add_all([version, practice])
        db.commit()
        response = client.post(
            f"/api/practice/{practice.id}/media",
            headers=headers,
            files={"file": ("synthetic.png", photo.getvalue(), "image/png")},
            data={"consent": "true"},
        )
        assert response.status_code == 200, response.text
        versions.append(version)
        attachments.append(db.get(Media, response.json()["media_id"]))

    response = client.post(
        "/api/lifecycle/deletions/preview",
        headers=headers,
        json={"scope": {"type": "content", "id": versions[0].id}, "request_key": "erase-practice-content"},
    )
    assert response.status_code == 200, response.text
    proposal = response.json()
    assert proposal["counts"]["soccer_practices"] == 1
    assert proposal["counts"]["media"] == 1
    response = client.post(
        f"/api/lifecycle/deletions/{proposal['id']}/confirm",
        headers=headers,
        json={"preview_hash": proposal["preview_hash"], "confirmation": proposal["confirmation"]},
    )
    assert response.status_code == 200, response.text
    assert lifecycle.run_lifecycle_operation(settings, proposal["id"]) == "complete"
    db.refresh(attachments[0])
    db.refresh(attachments[1])
    store = LocalMediaStore(settings.media_root)
    assert attachments[0].deleted_at is not None and not store.exists(attachments[0].key)
    assert attachments[1].deleted_at is None and store.exists(attachments[1].key)

    response = client.post(
        "/api/lifecycle/exports",
        headers=headers,
        json={"scope": {"type": "profile", "id": profile.id}, "request_key": "export-surviving-practice"},
    )
    assert response.status_code == 200, response.text
    operation_id = response.json()["id"]
    assert lifecycle.run_lifecycle_operation(settings, operation_id) == "complete"
    download = client.get(f"/api/lifecycle/exports/{operation_id}/download")
    assert download.status_code == 200, download.text
    with ZipFile(io.BytesIO(download.content)) as archive:
        records = json.loads(archive.read("records.json"))
        assert [row["id"] for row in records["media"]] == [attachments[1].id]
        assert f"media/{attachments[0].id}.bin" not in archive.namelist()
