"""Explicit local-inference checks using original synthetic narration, never private speech."""

import os
from pathlib import Path

import pytest
from curious_relay.jobs import dispatch_outbox, initialize_queue, make_queue
from curious_relay.models.application import Media

pytestmark = pytest.mark.skipif(
    os.getenv("RELAY_RUN_LOCAL_SPEECH") != "1",
    reason="Explicit opt-in real local model check; ordinary tests use synthetic doubles.",
)


def drain(settings):
    initialize_queue(settings)
    dispatch_outbox(settings)
    app = make_queue(settings)
    app.run_worker(queues=["speech"], concurrency=1, wait=False)


def test_real_recording_job_review_explicit_save_and_cleanup(authenticated, settings, db):
    settings.transcription_enabled = True
    settings.whisper_model_path = str(Path(".local/models/faster-whisper-base.en").resolve())
    client, headers = authenticated
    profile = client.post(
        "/api/children",
        json={"display_name": "Synthetic speech learner", "preferences": {"voice_enabled": True}},
        headers=headers,
    ).json()
    client.post("/api/auth/child", json={"child_id": profile["id"]}, headers=headers)
    draft = client.post(
        "/api/journal/drafts", json={"prompt_id": "best", "text": "Keep this text."}, headers=headers
    ).json()
    audio = Path("content/demo/media/original-narration.wav").read_bytes()
    upload = client.post(
        f"/api/journal/drafts/{draft['id']}/recordings",
        data={"revision": 1},
        files={"file": ("original.wav", audio, "audio/wav")},
        headers=headers,
    )
    assert upload.status_code == 200, upload.text
    job = upload.json()
    drain(settings)
    status = client.get(f"/api/jobs/{job['job_id']}").json()
    assert status["status"] == "review_ready", status
    assert "two cones" in status["text"].lower()
    current = client.get(f"/api/journal/drafts/{draft['id']}").json()
    assert current["text"] == "Keep this text."
    assert current["latest_job"]["id"] == job["job_id"]
    assert client.get("/api/journal").json()["entries"] == []
    saved = client.post(
        f"/api/journal/drafts/{draft['id']}/save",
        json={"revision": job["revision"], "text": "My deliberately corrected answer."},
        headers=headers,
    )
    assert saved.status_code == 200, saved.text
    db.expire_all()
    media = db.get(Media, job["recording_id"])
    assert media.cleanup_status == "complete"
    assert not (settings.media_root / media.key).exists()


def test_real_owned_lesson_transcription_is_pending_until_review(authenticated, settings, db):
    settings.transcription_enabled = True
    settings.whisper_model_path = str(Path(".local/models/faster-whisper-base.en").resolve())
    client, headers = authenticated
    upload = client.post(
        "/api/caregiver/lessons/media",
        data={
            "title": "Original synthetic setup",
            "rights_basis": "Original synthetic narration and diagram authored for this app.",
        },
        files={
            "file": ("original.mp4", Path("content/demo/media/original-setup.mp4").read_bytes(), "video/mp4")
        },
        headers=headers,
    )
    assert upload.status_code == 200, upload.text
    drain(settings)
    status = client.get(f"/api/jobs/{upload.json()['job_id']}").json()
    assert status["status"] == "review_ready", status
    review = client.get("/api/caregiver/review").json()["items"][0]
    assert review["status"] == "pending_review"
    assert review["payload"]["cues"]
    approved = client.post(
        f"/api/caregiver/review/{review['id']}/approve",
        json={"payload_hash": review["payload_hash"]},
        headers=headers,
    )
    assert approved.status_code == 200
    lesson = client.get("/api/lessons").json()["items"][0]
    assert lesson["review_status"] == "approved"
    assert lesson["transcript_status"] == "synchronized"
