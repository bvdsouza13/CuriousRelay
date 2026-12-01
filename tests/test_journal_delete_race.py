"""Real PostgreSQL overlap and persistent cleanup state; no live object-store calls."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event, current_thread
from types import SimpleNamespace

import pytest
from botocore.exceptions import BotoCoreError, ClientError
from curious_relay import api_journal
from curious_relay.api_family import delete_journal
from curious_relay.auth import Principal
from curious_relay.jobs import claim_operation, cleanup_expired_media
from curious_relay.models.application import Draft, Job, JournalEntry, Media
from curious_relay.models.identity import ChildProfile
from curious_relay.storage import LocalMediaStore
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session


def saved_journal(db, owner, settings):
    profile = ChildProfile(household_id=owner["household_id"], display_name="Synthetic child")
    db.add(profile)
    db.flush()
    draft = Draft(
        household_id=owner["household_id"], child_id=profile.id, prompt_id="best",
        text="Synthetic saved reflection", status="saved",
    )
    key = LocalMediaStore(settings.media_root).put(b"synthetic recording")
    media = Media(
        household_id=owner["household_id"], child_id=profile.id, key=key,
        content_type="audio/wav", purpose="diary", size=19, sha256="0" * 64,
    )
    db.add_all([draft, media])
    db.flush()
    entry = JournalEntry(
        household_id=owner["household_id"], child_id=profile.id, draft_id=draft.id,
        prompt_id="best", text=draft.text,
    )
    operation = Job(
        household_id=owner["household_id"], child_id=profile.id, resource_id=draft.id,
        media_id=media.id, kind="diary_transcription", status="canceled",
        result={"text": "Synthetic recognition preview"},
    )
    db.add_all([entry, operation])
    db.commit()
    return entry.id, draft.id, operation.id, media.id, key


def caregiver(owner):
    return Principal(
        household_id=owner["household_id"], caregiver_id=owner["caregiver_id"],
        role="caregiver", permissions=["*"], demo=True,
    )


def request_for(settings):
    return SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(settings=settings)))


def test_deleting_saved_journal_while_late_worker_claims_preserves_deletion(settings, db, owner):
    entry_id, draft_id, job_id, media_id, key = saved_journal(db, owner, settings)
    worker_has_draft = Event()
    deletion_progress = Event()
    engine = create_engine(settings.database_url)

    # Hold the worker after its first durable lock. Release it when deletion either
    # waits for that same resource or holds its job lock (the previous deadlock).
    # Actual database locks and commits decide the outcome; no operation is mocked.
    def before_sql(connection, cursor, statement, parameters, context, many):
        if (
            current_thread().name.startswith("journal-deletion")
            and "FROM journal_drafts" in statement
            and "FOR UPDATE" in statement
        ):
            deletion_progress.set()

    def after_sql(connection, cursor, statement, parameters, context, many):
        thread = current_thread().name
        if (
            thread.startswith("journal-worker")
            and "FROM journal_drafts" in statement
            and "FOR UPDATE" in statement
        ):
            worker_has_draft.set()
            assert deletion_progress.wait(5), "Deletion did not enter its database transaction"
        if (
            thread.startswith("journal-deletion")
            and "FROM operations" in statement
            and "FOR UPDATE" in statement
        ):
            deletion_progress.set()

    def remove_entry():
        assert worker_has_draft.wait(5), "Worker did not claim its resource lock"
        with Session(engine) as session:
            return delete_journal(entry_id, session, request_for(settings), caregiver(owner))

    event.listen(Engine, "before_cursor_execute", before_sql)
    event.listen(Engine, "after_cursor_execute", after_sql)
    try:
        with (
            ThreadPoolExecutor(1, thread_name_prefix="journal-worker") as workers,
            ThreadPoolExecutor(1, thread_name_prefix="journal-deletion") as deletions,
        ):
            worker = workers.submit(claim_operation, settings, job_id)
            deletion = deletions.submit(remove_entry)
            assert worker.result(timeout=10) is None
            assert deletion.result(timeout=10)["status"] == "deleted"
    finally:
        deletion_progress.set()
        event.remove(Engine, "before_cursor_execute", before_sql)
        event.remove(Engine, "after_cursor_execute", after_sql)
        engine.dispose()

    db.expire_all()
    assert db.get(JournalEntry, entry_id) is None
    assert db.get(Draft, draft_id).text == ""
    assert db.get(Draft, draft_id).status == "deleted"
    assert db.get(Job, job_id).result == {}
    assert db.get(Job, job_id).status == "canceled"
    assert db.get(Media, media_id).cleanup_status == "complete"
    assert not LocalMediaStore(settings.media_root).exists(key)


@pytest.mark.parametrize("error", [
    ClientError({"Error": {"Code": "SlowDown", "Message": "synthetic failure"}}, "DeleteObject"),
    BotoCoreError(),
    OSError("synthetic storage unavailable"),
], ids=["client-error", "sdk-error", "normalized-storage-error"])
def test_journal_delete_commits_retryable_media_cleanup(settings, db, owner, monkeypatch, error):
    entry_id, draft_id, job_id, media_id, key = saved_journal(db, owner, settings)

    class UnavailableStore:
        def delete(self, key):
            raise error

    monkeypatch.setattr(api_journal, "media_store", lambda settings: UnavailableStore())
    result = delete_journal(entry_id, db, request_for(settings), caregiver(owner))
    assert result["status"] == "deleted"
    # A fresh connection proves these are committed markers, not merely ORM state.
    engine = create_engine(settings.database_url)
    try:
        with Session(engine) as verification:
            assert verification.get(JournalEntry, entry_id) is None
            assert verification.get(Draft, draft_id).text == ""
            assert verification.get(Job, job_id).result == {}
            media = verification.get(Media, media_id)
            assert media.deleted_at is not None
            assert media.cleanup_status == "failed"
        assert LocalMediaStore(settings.media_root).exists(key)
        assert cleanup_expired_media(settings) == 1
        with Session(engine) as verification:
            assert verification.get(Media, media_id).cleanup_status == "complete"
            assert verification.get(Job, job_id).result == {}
        assert not LocalMediaStore(settings.media_root).exists(key)
    finally:
        engine.dispose()
