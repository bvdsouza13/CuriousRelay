"""Synthetic PostgreSQL lifecycle authorization, exact previews and private archives."""

import hashlib
import io
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event
from zipfile import ZipFile

from curious_relay import lifecycle
from curious_relay.auth import Principal
from curious_relay.jobs import complete_operation
from curious_relay.models.application import (
    ContentVersion,
    Draft,
    Item,
    Job,
    JournalEntry,
    Media,
    now,
)
from curious_relay.models.identity import ChildProfile, Household, Membership
from curious_relay.models.lifecycle import LifecycleOperation
from curious_relay.storage import LocalMediaStore
from sqlalchemy import inspect, select


def scope(kind="household", identifier=None, journals=False, finance=False):
    return {"type": kind, "id": identifier, "include_journals": journals, "include_finance": finance}


def actor(owner):
    return Principal(
        household_id=owner["household_id"],
        caregiver_id=owner["caregiver_id"],
        role="caregiver",
        permissions=["*"],
        demo=True,
    )


def fixture_data(db, owner, settings):
    household_id = owner["household_id"]
    children = [ChildProfile(household_id=household_id, display_name="Synthetic " + str(i)) for i in range(2)]
    db.add_all(children)
    db.flush()
    records = []
    for index, child in enumerate(children):
        raw = b"synthetic private bytes " + str(index).encode()
        media = Media(
            household_id=household_id,
            child_id=child.id,
            key=LocalMediaStore(settings.media_root).put(raw),
            content_type="image/png",
            purpose="journal_photo",
            size=len(raw),
            sha256=hashlib.sha256(raw).hexdigest(),
        )
        draft = Draft(
            household_id=household_id,
            child_id=child.id,
            prompt_id="best",
            text="private journal " + str(index),
            status="saved",
        )
        db.add_all([media, draft])
        db.flush()
        entry = JournalEntry(
            household_id=household_id, child_id=child.id, draft_id=draft.id, prompt_id="best", text=draft.text
        )
        db.add(entry)
        db.flush()
        db.add(
            Item(
                household_id=household_id,
                child_id=child.id,
                kind="journal_photo",
                title="Photo",
                payload={"media_id": media.id, "entry_id": entry.id},
            )
        )
        records.append((child, media, draft, entry))
    db.add(
        Item(
            household_id=household_id,
            kind="financial_account",
            title="Private account",
            payload={"balance": "123.45"},
        )
    )
    db.add(
        Item(
            household_id=household_id,
            kind="coach_workflow",
            title="Internal",
            payload={"secret": "trace-must-not-export"},
        )
    )
    db.commit()
    return records


def preview(client, headers, kind="household", identifier=None):
    result = client.post(
        "/api/lifecycle/deletions/preview",
        headers=headers,
        json={"scope": scope(kind, identifier), "request_key": str(now().timestamp())},
    )
    assert result.status_code == 200, result.text
    return result.json()


def confirm(client, headers, proposal):
    return client.post(
        f"/api/lifecycle/deletions/{proposal['id']}/confirm",
        headers=headers,
        json={"preview_hash": proposal["preview_hash"], "confirmation": proposal["confirmation"]},
    )


def test_preview_requires_exact_hash_current_records_and_confirmation(authenticated, db, owner, settings):
    client, headers = authenticated
    records = fixture_data(db, owner, settings)
    proposal = preview(client, headers, "profile", records[0][0].id)
    assert proposal["counts"]["journal_entries"] == 1
    assert "private journal" not in json.dumps(proposal)
    wrong = client.post(
        f"/api/lifecycle/deletions/{proposal['id']}/confirm",
        headers=headers,
        json={"preview_hash": "0" * 64, "confirmation": proposal["confirmation"]},
    )
    assert wrong.status_code == 409
    records[0][2].text = "a changed private journal"
    db.commit()
    assert confirm(client, headers, proposal).status_code == 409
    db.refresh(records[0][0])
    assert records[0][0].active
    fresh = preview(client, headers, "profile", records[0][0].id)
    assert confirm(client, headers, fresh).status_code == 200
    assert confirm(client, headers, fresh).status_code == 200
    db.expire_all()
    assert db.get(ChildProfile, records[0][0].id).active is False
    assert db.get(JournalEntry, inspect(records[0][3]).identity[0]) is None
    assert db.get(Draft, records[0][2].id).text == ""
    assert db.get(JournalEntry, records[1][3].id).text == "private journal 1"


def test_foreign_resources_and_granular_export_permissions(authenticated, db, owner, settings):
    client, headers = authenticated
    fixture_data(db, owner, settings)
    foreign = Household(display_name="Unrelated household")
    db.add(foreign)
    db.flush()
    child = ChildProfile(household_id=foreign.id, display_name="Unrelated child")
    db.add(child)
    db.commit()
    result = client.post(
        "/api/lifecycle/deletions/preview",
        headers=headers,
        json={"scope": scope("profile", child.id), "request_key": "foreign-attempt"},
    )
    assert result.status_code == 404
    membership = db.scalar(select(Membership).where(Membership.household_id == owner["household_id"]))
    membership.permissions = ["data:export", "data:delete"]
    db.commit()
    for selected in [scope(journals=True), scope(finance=True), scope("finance")]:
        result = client.post(
            "/api/lifecycle/exports",
            headers=headers,
            json={"scope": selected, "request_key": "private-permission"},
        )
        assert result.status_code == 403
    result = client.post(
        "/api/lifecycle/deletions/preview",
        headers=headers,
        json={"scope": scope(), "request_key": "missing-private-perms"},
    )
    assert result.status_code == 403
    result = client.post(
        "/api/lifecycle/exports", headers=headers, json={"scope": scope(), "request_key": "ordinary-export"}
    )
    assert result.status_code == 200
    assert lifecycle.run_lifecycle_operation(settings, result.json()["id"]) == "complete"
    download = client.get(f"/api/lifecycle/exports/{result.json()['id']}/download")
    assert download.status_code == 200
    with ZipFile(io.BytesIO(download.content)) as archive:
        records = json.loads(archive.read("records.json"))
        assert records["journal_entries"] == records["journal_drafts"] == records["media"] == []
        assert not any(row["kind"].startswith("financial") for row in records["items"])
        assert all(
            "trace-must-not-export" not in archive.read(name).decode(errors="ignore")
            for name in archive.namelist()
        )


def test_profile_export_verified_media_manifest_and_no_sibling_or_storage_keys(
    authenticated, db, owner, settings
):
    client, headers = authenticated
    records = fixture_data(db, owner, settings)
    child, media, _, entry = records[0]
    request = {"scope": scope("profile", child.id, journals=True), "request_key": "same-export-intent"}
    first = client.post("/api/lifecycle/exports", headers=headers, json=request).json()
    duplicate = client.post("/api/lifecycle/exports", headers=headers, json=request).json()
    assert first["id"] == duplicate["id"]
    assert lifecycle.run_lifecycle_operation(settings, first["id"]) == "complete"
    assert lifecycle.run_lifecycle_operation(settings, first["id"]) == "not_claimed"
    response = client.get(f"/api/lifecycle/exports/{first['id']}/download")
    assert response.status_code == 200
    assert "no-store" in response.headers["cache-control"]
    with ZipFile(io.BytesIO(response.content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        data = json.loads(archive.read("records.json"))
        assert [r["id"] for r in data["journal_entries"]] == [entry.id]
        assert "key" not in data["media"][0]
        assert "operations" not in data and "access_tokens" not in data
        for file in manifest["files"]:
            assert hashlib.sha256(archive.read(file["path"])).hexdigest() == file["sha256"]
            assert ".." not in file["path"] and not file["path"].startswith("/")
        assert {file.get("media_id") for file in manifest["files"]} == {None, media.id}
        assert records[1][0].id not in archive.read("records.json").decode()
    # Revoking granular permission invalidates the same archive's download.
    membership = db.scalar(select(Membership).where(Membership.household_id == owner["household_id"]))
    membership.permissions = ["data:export"]
    db.commit()
    assert client.get(f"/api/lifecycle/exports/{first['id']}/download").status_code == 403


def test_failed_storage_and_derived_cleanup_retry_without_restoring_private_records(
    authenticated, db, owner, settings
):
    client, headers = authenticated
    records = fixture_data(db, owner, settings)
    proposal = preview(client, headers, "profile", records[0][0].id)
    assert confirm(client, headers, proposal).status_code == 200
    calls = []

    def fail(settings, step, details, store):
        calls.append(step)
        if step in {"media", "derived"}:
            raise OSError("private provider exception that must never be persisted")
        lifecycle._cleanup_step(settings, step, details, store)

    assert lifecycle.run_lifecycle_operation(settings, proposal["id"], cleanup_handler=fail) == "retry"
    response = client.get(f"/api/lifecycle/operations/{proposal['id']}").json()
    assert response["cleanup"]["media"] == response["cleanup"]["derived"] == "failed"
    assert "private provider exception" not in json.dumps(response)
    db.expire_all()
    assert db.get(JournalEntry, inspect(records[0][3]).identity[0]) is None
    assert lifecycle.run_lifecycle_operation(settings, proposal["id"]) == "complete"
    assert not LocalMediaStore(settings.media_root).exists(records[0][1].key)
    assert LocalMediaStore(settings.media_root).exists(records[1][1].key)


def test_inflight_late_worker_cannot_republish_after_confirmed_profile_erasure(
    authenticated, db, owner, settings
):
    client, headers = authenticated
    record = fixture_data(db, owner, settings)[0]
    operation = Job(
        household_id=owner["household_id"],
        child_id=record[0].id,
        resource_id=record[2].id,
        media_id=record[1].id,
        kind="diary_transcription",
        status="processing",
        lease_until=now() + timedelta(minutes=5),
    )
    db.add(operation)
    db.commit()
    generation = operation.generation
    worker_started, release_worker = Event(), Event()

    def delayed_completion():
        worker_started.set()
        assert release_worker.wait(10)
        return complete_operation(settings, operation.id, generation, {"text": "late private speech"})

    with ThreadPoolExecutor(1) as pool:
        worker = pool.submit(delayed_completion)
        assert worker_started.wait(5)
        proposal = preview(client, headers, "profile", record[0].id)
        assert confirm(client, headers, proposal).status_code == 200
        release_worker.set()
        assert worker.result(timeout=10) is False
    db.expire_all()
    assert db.get(Job, operation.id).generation != generation
    assert db.get(Job, operation.id).result == {}
    assert db.get(Draft, record[2].id).text == ""


def test_finance_erasure_excludes_journals_and_content_erasure_tombstones_versions(
    authenticated, db, owner, settings
):
    client, headers = authenticated
    records = fixture_data(db, owner, settings)
    finance = preview(client, headers, "finance")
    assert finance["counts"]["journal_entries"] == 0
    assert confirm(client, headers, finance).status_code == 200
    assert lifecycle.run_lifecycle_operation(settings, finance["id"]) == "complete"
    db.expire_all()
    assert db.get(JournalEntry, inspect(records[0][3]).identity[0]) is not None
    content = ContentVersion(
        household_id=owner["household_id"],
        canonical_id="private-resource",
        version="1",
        kind="drill",
        title="Private instruction",
        payload={"body": "private instructional content"},
        payload_hash="a" * 64,
        status="approved",
    )
    db.add(content)
    db.commit()
    proposal = preview(client, headers, "content", content.id)
    assert confirm(client, headers, proposal).status_code == 200
    db.expire_all()
    assert db.get(ContentVersion, content.id).payload == {}
    assert lifecycle.is_erased(db, owner["household_id"], content_id="private-resource")


def test_household_erasure_retains_report_and_blocks_application(authenticated, db, owner, settings):
    client, headers = authenticated
    fixture_data(db, owner, settings)
    proposal = preview(client, headers)
    assert confirm(client, headers, proposal).status_code == 200
    assert client.get("/api/me").status_code in {401, 403, 410}
    assert client.get(f"/api/lifecycle/operations/{proposal['id']}").status_code == 200
    assert lifecycle.run_lifecycle_operation(settings, proposal["id"]) == "complete"


def test_export_integrity_error_is_retryable_and_expiry_removes_package(authenticated, db, owner, settings):
    client, headers = authenticated
    child, media, _, _ = fixture_data(db, owner, settings)[0]
    export = client.post(
        "/api/lifecycle/exports",
        headers=headers,
        json={"scope": scope("profile", child.id, journals=True), "request_key": "verified-hash-export"},
    ).json()
    original = LocalMediaStore(settings.media_root).read(media.key)
    LocalMediaStore(settings.media_root).path(media.key).write_bytes(b"corrupted bytes")
    assert lifecycle.run_lifecycle_operation(settings, export["id"]) == "retry"
    LocalMediaStore(settings.media_root).path(media.key).write_bytes(original)
    assert lifecycle.run_lifecycle_operation(settings, export["id"]) == "complete"
    db.expire_all()
    operation = db.get(LifecycleOperation, export["id"])
    key = operation.package_key
    operation.expires_at = now() - timedelta(seconds=1)
    db.commit()
    lifecycle.reconcile_lifecycle(settings)
    db.expire_all()
    assert db.get(LifecycleOperation, export["id"]).status == "expired"
    assert not LocalMediaStore(settings.media_root).exists(key)


def test_existing_export_download_rechecks_ordinary_journal_deletion(authenticated, db, owner, settings):
    client, headers = authenticated
    child, _, _, entry = fixture_data(db, owner, settings)[0]
    export = client.post(
        "/api/lifecycle/exports",
        headers=headers,
        json={"scope": scope("profile", child.id, journals=True), "request_key": "journal-deletion-export"},
    ).json()
    assert lifecycle.run_lifecycle_operation(settings, export["id"]) == "complete"
    assert client.get(f"/api/lifecycle/exports/{export['id']}/download").status_code == 200
    assert client.delete(f"/api/caregiver/journals/{entry.id}", headers=headers).status_code == 200
    assert client.get(f"/api/lifecycle/exports/{export['id']}/download").status_code == 409


def test_export_inflight_erasure_cancels_package_and_tracks_failed_orphan_cleanup(
    authenticated, db, owner, settings, monkeypatch
):
    client, headers = authenticated
    records = fixture_data(db, owner, settings)
    child_id = records[0][0].id
    export = client.post(
        "/api/lifecycle/exports",
        headers=headers,
        json={"scope": scope("profile", child_id, journals=True), "request_key": "concurrent-export"},
    ).json()
    underlying = LocalMediaStore(settings.media_root)
    package_written, resume = Event(), Event()
    keys = []

    class PausedStore:
        def read(self, key):
            return underlying.read(key)

        def put(self, data, suffix):
            key = underlying.put(data, suffix)
            keys.append(key)
            package_written.set()
            assert resume.wait(10)
            return key

        def delete(self, key):
            raise OSError("synthetic storage failure")

    with ThreadPoolExecutor(1) as pool:
        worker = pool.submit(lifecycle.run_lifecycle_operation, settings, export["id"], store=PausedStore())
        assert package_written.wait(10)
        proposal = preview(client, headers, "profile", child_id)
        assert confirm(client, headers, proposal).status_code == 200
        resume.set()
        assert worker.result(timeout=10) == "retry"
    assert client.get(f"/api/lifecycle/exports/{export['id']}/download").status_code == 409
    db.expire_all()
    operation = db.get(LifecycleOperation, export["id"])
    assert operation.status == "canceled"
    assert operation.cleanup["orphan_exports"]["keys"] == keys
    assert underlying.exists(keys[0])
    lifecycle.reconcile_lifecycle(settings)
    assert not underlying.exists(keys[0])


def test_household_erasure_waits_for_inflight_api_write_and_rejects_stale_preview(
    authenticated, db, owner, settings
):
    """Actual PostgreSQL advisory waiting, not a simulated authorization result."""
    import time

    from sqlalchemy import create_engine, event, text
    from sqlalchemy.engine import Engine
    from sqlalchemy.orm import Session

    client, headers = authenticated
    fixture_data(db, owner, settings)
    proposal = preview(client, headers)
    inserting, release_insert = Event(), Event()
    engine = create_engine(settings.database_url, hide_parameters=True)

    def pause_insert(connection, cursor, statement, parameters, context, many):
        if statement.startswith("INSERT INTO items") and "Inflight synthetic goal" in str(parameters):
            inserting.set()
            assert release_insert.wait(10)

    def create_goal():
        return client.post(
            "/api/caregiver/items",
            headers=headers,
            json={
                "kind": "goal",
                "title": "Inflight synthetic goal",
                "payload": {"description": "new authorized record", "target": 1},
            },
        )

    event.listen(Engine, "before_cursor_execute", pause_insert)
    try:
        with ThreadPoolExecutor(2) as pool:
            write = pool.submit(create_goal)
            assert inserting.wait(5)
            deletion = pool.submit(confirm, client, headers, proposal)
            deadline, waiting = time.monotonic() + 5, False
            while time.monotonic() < deadline:
                with engine.connect() as connection:
                    waiting = bool(
                        connection.scalar(
                            text(
                                "SELECT count(*) FROM pg_locks WHERE locktype='advisory' AND NOT granted "
                                "AND database=(SELECT oid FROM pg_database WHERE datname=current_database())"
                            )
                        )
                    )
                if waiting:
                    break
                time.sleep(0.02)
            assert waiting, "Deletion did not wait for the existing authenticated request's shared barrier"
            release_insert.set()
            assert write.result(timeout=10).status_code == 200
            assert deletion.result(timeout=10).status_code == 409
        fresh = preview(client, headers)
        assert confirm(client, headers, fresh).status_code == 200
        with Session(engine) as verification:
            row = verification.scalar(
                select(Item).where(Item.household_id == owner["household_id"], Item.kind == "goal")
            )
            assert row.status == "deleted" and row.payload == {}
        blocked = client.post(
            "/api/children", headers=headers, json={"display_name": "Cannot resurrect household"}
        )
        assert blocked.status_code == 401
    finally:
        release_insert.set()
        event.remove(Engine, "before_cursor_execute", pause_insert)
        engine.dispose()


def test_content_cleanup_follows_recorded_original_derivatives_and_keeps_unrelated_media(
    authenticated, db, owner, settings
):
    client, headers = authenticated
    store = LocalMediaStore(settings.media_root)
    media = []
    for purpose in ["lesson_original", "lesson", "lesson"]:
        data = ("synthetic " + purpose).encode()
        row = Media(
            household_id=owner["household_id"],
            key=store.put(data),
            purpose=purpose,
            content_type="video/mp4",
            size=len(data),
            sha256=hashlib.sha256(data).hexdigest(),
        )
        db.add(row)
        db.flush()
        media.append(row)
    version = ContentVersion(
        household_id=owner["household_id"],
        canonical_id="derived-resource",
        version="1",
        kind="source",
        title="Original resource",
        payload={"original_media_id": media[0].id},
        payload_hash="b" * 64,
    )
    db.add(version)
    db.add(
        Item(
            household_id=owner["household_id"],
            kind="media_derivation",
            title="Converted media",
            payload={"original_media_id": media[0].id, "derivative_media_id": media[1].id},
        )
    )
    db.commit()
    proposal = preview(client, headers, "content", version.id)
    assert proposal["counts"]["media"] == 2
    assert confirm(client, headers, proposal).status_code == 200
    assert lifecycle.run_lifecycle_operation(settings, proposal["id"]) == "complete"
    assert not store.exists(media[0].key) and not store.exists(media[1].key)
    assert store.exists(media[2].key)


def test_legacy_record_export_excludes_internal_keys_sessions_and_workflow_traces(
    authenticated, db, owner, settings
):
    client, _ = authenticated
    records = fixture_data(db, owner, settings)
    result = client.get("/api/caregiver/export")
    assert result.status_code == 200
    data = result.json()["records"]
    assert "operations" not in data
    assert all("key" not in row for row in data["media"])
    assert records[0][1].key not in result.text
    assert "trace-must-not-export" not in result.text


def test_financial_erasure_closes_reads_writes_and_legacy_imports_without_payload_errors(
    authenticated, db, owner, settings
):
    client, headers = authenticated
    fixture_data(db, owner, settings)
    proposal = preview(client, headers, "finance")
    assert confirm(client, headers, proposal).status_code == 200
    for path in ["accounts", "goals", "allocations", "education-plans"]:
        assert client.get("/api/caregiver/money/" + path).status_code == 410
    create = client.post(
        "/api/caregiver/money/accounts",
        headers=headers,
        json={"label": "Not recreated", "currency": "USD", "purpose": "general"},
    )
    assert create.status_code == 410
    imported = client.post(
        "/api/caregiver/finance/preview",
        headers=headers,
        files={"file": ("synthetic.csv", b"date,type,symbol,quantity,amount,currency\n", "text/csv")},
    )
    assert imported.status_code == 410
    apply = client.post(
        "/api/caregiver/finance/import",
        headers=headers,
        json={"preview_id": "erased", "preview_hash": "1" * 64},
    )
    assert apply.status_code == 410
    listed = client.get("/api/caregiver/items?kind=financial_record")
    assert listed.status_code == 410


def test_content_erasure_cleans_referencing_checkpoint_threads_with_durable_retry(
    authenticated, db, owner, monkeypatch, settings
):
    from contextlib import contextmanager

    from curious_relay.integrations import workflows

    client, headers = authenticated
    version = ContentVersion(
        household_id=owner["household_id"],
        canonical_id="checkpoint-resource",
        version="1",
        kind="source",
        title="Instruction",
        payload={},
        payload_hash="a" * 64,
    )
    db.add(version)
    db.flush()
    related = Item(
        household_id=owner["household_id"],
        kind="coach_workflow",
        title="Reference",
        payload={"version_ids": [version.id]},
    )
    unrelated = Item(
        household_id=owner["household_id"],
        kind="coach_workflow",
        title="Unrelated",
        payload={"version_ids": ["another-resource"]},
    )
    db.add_all([related, unrelated])
    db.commit()
    failed, called = [True], []

    class Saver:
        def delete_thread(self, identifier):
            called.append(identifier)
            if failed[0]:
                raise OSError("synthetic checkpoint unavailable")

    @contextmanager
    def checkpointer(dsn):
        yield Saver()

    monkeypatch.setattr(workflows, "open_postgres_checkpointer", checkpointer)
    proposal = preview(client, headers, "content", version.id)
    assert confirm(client, headers, proposal).status_code == 200
    assert lifecycle.run_lifecycle_operation(settings, proposal["id"]) == "retry"
    db.expire_all()
    assert db.get(LifecycleOperation, proposal["id"]).cleanup["checkpoints"]["status"] == "failed"
    failed[0] = False
    assert lifecycle.run_lifecycle_operation(settings, proposal["id"]) == "complete"
    assert called == [related.id, related.id]
    assert db.get(Item, unrelated.id).payload["version_ids"] == ["another-resource"]


def test_profile_erasure_removes_financial_sharing_and_allocations_without_harming_sibling(
    authenticated, db, owner
):
    client, headers = authenticated
    profiles = [ChildProfile(household_id=owner["household_id"], display_name=name) for name in ["A", "B"]]
    db.add_all(profiles)
    db.flush()
    accounts = []
    for child in profiles:
        account = Item(
            household_id=owner["household_id"],
            kind="financial_account",
            title="Private saving",
            payload={
                "currency": "USD",
                "purpose": "education",
                "share_with_child_id": child.id,
                "child_summary": "Synthetic private summary",
            },
        )
        goal = Item(
            household_id=owner["household_id"],
            child_id=child.id,
            kind="financial_goal",
            title="Plan",
            payload={"currency": "USD", "purpose": "education", "target_amount": "100"},
        )
        db.add_all([account, goal])
        db.flush()
        db.add(
            Item(
                household_id=owner["household_id"],
                kind="financial_allocation",
                title="Allocation",
                payload={"account_id": account.id, "goal_id": goal.id, "currency": "USD", "amount": "10"},
            )
        )
        accounts.append(account)
    db.commit()
    proposal = preview(client, headers, "profile", profiles[0].id)
    assert proposal["counts"]["items"] == 3
    assert confirm(client, headers, proposal).status_code == 200
    response = client.get("/api/caregiver/money/accounts")
    assert response.status_code == 200
    assert [r["id"] for r in response.json()["items"]] == [accounts[1].id]
    assert client.get("/api/caregiver/money/goals").status_code == 200


def test_concurrent_export_request_key_is_exactly_idempotent(authenticated, db, owner, settings):
    client, headers = authenticated
    fixture_data(db, owner, settings)
    request = {"scope": scope(), "request_key": "concurrent-same-request-key"}
    with ThreadPoolExecutor(2) as pool:
        responses = list(
            pool.map(lambda _: client.post("/api/lifecycle/exports", headers=headers, json=request), range(2))
        )
    assert [r.status_code for r in responses] == [200, 200]
    assert responses[0].json()["id"] == responses[1].json()["id"]
    conflict = client.post(
        "/api/lifecycle/exports", headers=headers, json=request | {"scope": scope(journals=True)}
    )
    assert conflict.status_code == 409


def test_foreign_operation_selectors_and_child_sessions_cannot_access_lifecycle(
    authenticated, db, owner, settings
):
    client, headers = authenticated
    records = fixture_data(db, owner, settings)
    foreign = Household(display_name="Foreign synthetic household")
    db.add(foreign)
    db.flush()
    operation = LifecycleOperation(
        household_id=foreign.id,
        actor_id=owner["caregiver_id"],
        request_key="foreign-report",
        action="export",
        scope=scope(),
        preview_hash="0" * 64,
        status="complete",
    )
    db.add(operation)
    db.commit()
    assert client.get(f"/api/lifecycle/operations/{operation.id}").status_code == 404
    assert client.get(f"/api/lifecycle/exports/{operation.id}/download").status_code == 404
    assert client.post(f"/api/lifecycle/operations/{operation.id}/retry", headers=headers).status_code == 404
    child = client.post("/api/auth/child", headers=headers, json={"child_id": records[0][0].id})
    assert child.status_code == 200
    assert client.get("/api/lifecycle/operations").status_code == 403
    export = client.post(
        "/api/lifecycle/exports",
        headers=headers,
        json={"scope": scope(), "request_key": "child-export-attempt"},
    )
    assert export.status_code == 403
