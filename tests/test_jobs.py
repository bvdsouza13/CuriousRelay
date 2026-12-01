"""Real PostgreSQL/Procrastinate recovery; transcription doubles are explicitly synthetic."""

import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from curious_relay.models.application import Draft, Job, JournalEntry, Media, Outbox, now, uid
from curious_relay.models.identity import AccessToken, ChildProfile
from curious_relay.storage import LocalMediaStore
from curious_relay.transcription import TranscriptionResult
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session


class SyntheticTranscriber:
    def __init__(self, during=None):
        self.during = during

    def transcribe(self, path, max_seconds=180):
        if self.during:
            self.during()
        return TranscriptionResult(
            text="Synthetic transcription for a test.",
            cues=[{"id": "test-cue", "start_ms": 0, "end_ms": 1000, "text": "Synthetic test."}],
            provider="synthetic-test-double",
            model="fixture",
            language="en",
            duration_ms=1200,
        )


@pytest.fixture
def operation(authenticated, db, owner, settings):
    client, headers = authenticated
    child = client.post(
        "/api/children",
        json={"display_name": "Synthetic child", "preferences": {"voice_enabled": True}},
        headers=headers,
    ).json()
    client.post("/api/auth/child", json={"child_id": child["id"]}, headers=headers)
    session = db.get(AccessToken, client.cookies.get("relay_session"))
    settings.transcription_enabled = True
    draft = Draft(
        household_id=owner["household_id"], child_id=child["id"], prompt_id="best", text="My own typed words."
    )
    key = LocalMediaStore(settings.media_root).put(b"synthetic test bytes")
    media = Media(
        household_id=owner["household_id"],
        child_id=child["id"],
        key=key,
        content_type="audio/wav",
        purpose="diary",
        size=20,
        sha256=hashlib.sha256(b"synthetic test bytes").hexdigest(),
        expires_at=now() + timedelta(hours=24),
    )
    db.add_all([draft, media])
    db.flush()
    job = Job(
        household_id=owner["household_id"],
        child_id=child["id"],
        kind="diary_transcription",
        resource_id=draft.id,
        media_id=media.id,
        revision=draft.revision,
        auth_session_id=session.id,
    )
    db.add(job)
    db.flush()
    db.add(Outbox(household_id=job.household_id, kind="operation", resource_id=job.id))
    db.commit()
    return job


def job_module():
    from curious_relay import jobs

    return jobs


def test_processing_creates_only_review_result_and_duplicate_delivery_is_harmless(operation, settings, db):
    jobs = job_module()
    jobs.run_operation(settings, operation.id, transcriber=SyntheticTranscriber())
    jobs.run_operation(settings, operation.id, transcriber=SyntheticTranscriber())
    db.expire_all()
    assert db.get(Job, operation.id).status == "review_ready"
    assert db.get(Job, operation.id).attempts == 1
    assert db.get(Draft, operation.resource_id).text == "My own typed words."
    assert db.scalar(select(func.count()).select_from(JournalEntry)) == 0


def test_late_result_does_not_overwrite_revised_draft(operation, settings, db):
    def edit():
        with Session(db.get_bind()) as other:
            draft = other.get(Draft, operation.resource_id)
            draft.text = "A newer answer."
            draft.revision += 1
            other.commit()

    job_module().run_operation(settings, operation.id, transcriber=SyntheticTranscriber(edit))
    db.expire_all()
    assert db.get(Job, operation.id).status == "stale"
    assert db.get(Job, operation.id).result == {}
    assert db.get(Draft, operation.resource_id).text == "A newer answer."


@pytest.mark.parametrize("action", ["cancel", "revoke", "disable_voice", "disable_module"])
def test_canceled_or_unauthorized_work_cannot_publish(operation, settings, db, action):
    def change():
        with Session(db.get_bind()) as other:
            job = other.get(Job, operation.id)
            if action == "cancel":
                job.status, job.generation = "canceled", uid()
            elif action == "revoke":
                token = other.scalar(select(AccessToken).where(AccessToken.id == job.auth_session_id))
                other.delete(token)
            else:
                child = other.get(ChildProfile, job.child_id)
                if action == "disable_voice":
                    child.preferences = {"voice_enabled": False}
                else:
                    child.modules = {"journal": False}
            other.commit()

    job_module().run_operation(settings, operation.id, transcriber=SyntheticTranscriber(change))
    db.expire_all()
    assert db.get(Job, operation.id).status == "canceled"
    assert db.get(Job, operation.id).result == {}


def test_postgres_claim_is_exclusive(operation, settings):
    jobs = job_module()
    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = list(executor.map(lambda _: jobs.claim_operation(settings, operation.id), range(2)))
    assert sum(outcome is not None for outcome in outcomes) == 1


def test_expired_lease_recovery_rejects_previous_attempt(operation, settings, db):
    jobs = job_module()
    old = jobs.claim_operation(settings, operation.id)
    db.expire_all()
    record = db.get(Job, operation.id)
    record.lease_until = now() - timedelta(seconds=1)
    db.commit()
    jobs.reconcile_operations(settings)
    assert (
        jobs.complete_operation(
            settings, operation.id, old["generation"], {"text": "Stale result", "cues": []}
        )
        is False
    )
    jobs.run_operation(settings, operation.id, transcriber=SyntheticTranscriber())
    db.expire_all()
    assert db.get(Job, operation.id).status == "review_ready"
    assert db.get(Job, operation.id).attempts == 2
    assert db.get(Job, operation.id).result["text"] == "Synthetic transcription for a test."


def test_reconciliation_bounds_queue_success_without_canonical_completion(operation, settings, db):
    jobs = job_module()
    jobs.initialize_queue(settings)
    for attempt in range(3):
        assert jobs.dispatch_outbox(settings) >= 1
        db.execute(text("UPDATE procrastinate_jobs SET status='succeeded' WHERE status='todo'"))
        db.commit()
        assert jobs.reconcile_operations(settings) >= 1
        db.expire_all()
        assert operation.status == ("failed" if attempt == 2 else "queued")
    assert operation.attempts == 0
    assert jobs.reconcile_operations(settings) == 0


def test_real_procrastinate_dispatch_and_worker(operation, settings, db):
    jobs = job_module()
    queue = jobs.make_queue(settings, transcriber=SyntheticTranscriber())
    jobs.initialize_queue(settings)
    assert jobs.dispatch_outbox(settings, queue) >= 1
    queue.run_worker(queues=["speech"], concurrency=1, wait=False, install_signal_handlers=False)
    db.expire_all()
    assert db.get(Job, operation.id).status == "review_ready"
    assert db.scalar(text("SELECT count(*) FROM procrastinate_jobs WHERE status='succeeded'")) == 1
    assert db.scalar(select(Outbox.dispatched_at)) is not None


def test_retry_limit_and_cleanup_are_durable(operation, settings, db):
    class Unavailable:
        def transcribe(self, path, max_seconds=180):
            raise RuntimeError("Synthetic temporary error")

    jobs = job_module()
    for _ in range(3):
        jobs.run_operation(settings, operation.id, transcriber=Unavailable())
        db.expire_all()
        record = db.get(Job, operation.id)
        record.lease_until = now() - timedelta(seconds=1)
        db.commit()
    db.expire_all()
    assert db.get(Job, operation.id).status == "failed"
    media = db.get(Media, operation.media_id)
    media.expires_at = now() - timedelta(seconds=1)
    db.commit()
    jobs.cleanup_expired_media(settings)
    db.expire_all()
    assert db.get(Media, media.id).cleanup_status == "complete"
    assert not LocalMediaStore(settings.media_root).exists(media.key)


def test_scheduler_recovers_false_queue_success(operation, settings, db):
    jobs = job_module()
    jobs.initialize_queue(settings)
    jobs.dispatch_outbox(settings)
    db.execute(text("UPDATE procrastinate_jobs SET status='succeeded'"))
    db.commit()
    jobs.reconcile_operations(settings)
    queue = jobs.make_queue(settings, transcriber=SyntheticTranscriber())
    assert jobs.dispatch_outbox(settings, queue) >= 1
    queue.run_worker(queues=["speech"], concurrency=1, wait=False, install_signal_handlers=False)
    db.expire_all()
    assert db.get(Job, operation.id).status == "review_ready"


def test_queue_reclaims_job_after_worker_registration_is_lost(operation, settings, db):
    import asyncio

    jobs = job_module()
    jobs.initialize_queue(settings)
    jobs.dispatch_outbox(settings)

    async def abandon_claim():
        queue = jobs.make_queue(settings)
        async with queue.open_async():
            worker_id = await queue.job_manager.register_worker()
            fetched = await queue.job_manager.fetch_job(queues=["speech"], worker_id=worker_id)
            assert fetched is not None
            return worker_id

    worker_id = asyncio.run(abandon_claim())
    db.execute(text("DELETE FROM procrastinate_workers WHERE id=:id"), {"id": worker_id})
    db.commit()
    assert jobs.recover_stalled_queue(settings) == 1
    queue = jobs.make_queue(settings, transcriber=SyntheticTranscriber())
    queue.run_worker(queues=["speech"], concurrency=1, wait=False, install_signal_handlers=False)
    db.expire_all()
    assert db.get(Job, operation.id).status == "review_ready"


def test_lesson_transcript_is_versioned_and_never_automatically_approved(authenticated, owner, settings, db):
    from curious_relay.models.application import ContentVersion, Lesson

    client, _ = authenticated
    settings.transcription_enabled = True
    token = db.get(AccessToken, client.cookies.get("relay_session"))
    key = LocalMediaStore(settings.media_root).put(b"synthetic owned lesson")
    media = Media(
        household_id=owner["household_id"],
        key=key,
        content_type="video/mp4",
        purpose="lesson",
        size=22,
        sha256=hashlib.sha256(b"synthetic owned lesson").hexdigest(),
    )
    db.add(media)
    db.flush()
    lesson = Lesson(
        household_id=owner["household_id"],
        title="Synthetic lesson",
        media_id=media.id,
        duration_ms=2000,
        rights_basis="Original synthetic test material",
        permissions={"processing": True, "display": True, "indexing": False},
    )
    db.add(lesson)
    db.flush()
    job = Job(
        household_id=owner["household_id"],
        kind="lesson_transcription",
        media_id=media.id,
        resource_id=lesson.id,
        revision=lesson.revision,
        auth_session_id=token.id,
    )
    db.add(job)
    db.commit()
    jobs = job_module()
    jobs.run_operation(settings, job.id, transcriber=SyntheticTranscriber())
    jobs.run_operation(settings, job.id, transcriber=SyntheticTranscriber())
    db.expire_all()
    version = db.get(ContentVersion, db.get(Lesson, lesson.id).transcript_version_id)
    assert version.status == "pending_review"
    assert version.approved_at is None
    assert version.payload["acquisition"] == "local_transcription"
    assert db.get(Lesson, lesson.id).duration_ms == 1200
    assert db.scalar(select(func.count()).select_from(ContentVersion)) == 1


def test_subprocess_failure_removes_private_temporary_outputs(settings, tmp_path):
    jobs = job_module()
    model = tmp_path / "model"
    model.mkdir()
    (model / "model.bin").write_bytes(b"not a real speech model")
    settings.whisper_model_path = str(model)
    input_path = tmp_path / "invalid.bin"
    input_path.write_bytes(b"This is not an audio recording.")
    with pytest.raises(RuntimeError):
        jobs.SubprocessSpeechProvider(settings).transcribe(input_path)
    assert list((settings.media_root / ".work").iterdir()) == []


def test_duplicate_outbox_events_share_one_pending_queue_delivery(operation, settings, db):
    jobs = job_module()
    db.add(Outbox(household_id=operation.household_id, kind="operation", resource_id=operation.id))
    db.commit()
    jobs.initialize_queue(settings)
    assert jobs.dispatch_outbox(settings) >= 2
    assert db.scalar(text("SELECT count(*) FROM procrastinate_jobs WHERE status='todo'")) == 1
    assert db.scalar(select(func.count()).select_from(Outbox).where(Outbox.dispatched_at.is_(None))) == 0
