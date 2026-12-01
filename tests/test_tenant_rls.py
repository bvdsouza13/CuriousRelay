from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from curious_relay.db import TenantSession
from curious_relay.hosted import check_database_roles
from curious_relay.models.application import ContentVersion
from curious_relay.models.identity import ChildProfile, Household
from curious_relay.models.social import StorySession
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from scripts.configure_database_roles import grant_service_roles


def test_real_runtime_role_scopes_reads_writes_and_pool_reuse(settings, monkeypatch):
    monkeypatch.setenv("RELAY_DATABASE_URL", settings.database_url)
    command.upgrade(Config("alembic.ini"), "head")
    admin = create_engine(settings.database_url, hide_parameters=True)
    suffix = uuid4().hex
    roles = [prefix + suffix for prefix in ["app_", "identity_", "worker_"]]
    engines = []
    try:
        from curious_relay.integrations.workflows import open_postgres_checkpointer
        from curious_relay.jobs import initialize_queue, postgres_dsn

        initialize_queue(settings)
        with open_postgres_checkpointer(postgres_dsn(settings), migrate=True):
            pass
        with admin.begin() as connection:
            for role in roles:
                connection.exec_driver_sql(f'CREATE ROLE "{role}" LOGIN')
            grant_service_roles(connection, *roles)
        with Session(admin, expire_on_commit=False) as db:
            a, b = Household(display_name="First"), Household(display_name="Second")
            db.add_all([a, b])
            db.flush()
            story_rows = []
            for household, label in ((a, "A"), (b, "B")):
                profile = ChildProfile(household_id=household.id, display_name=label)
                story = ContentVersion(
                    household_id=household.id,
                    canonical_id="test-story",
                    version=label,
                    kind="social_story",
                    title=f"Scoped story {label}",
                    payload={},
                    payload_hash="0" * 64,
                )
                db.add_all((profile, story))
                db.flush()
                attempt = StorySession(
                    household_id=household.id, child_id=profile.id, story_version_id=story.id
                )
                db.add(attempt)
                story_rows.append((profile, story, attempt))
            db.commit()
        for role in roles:
            engines.append(
                create_engine(
                    make_url(settings.database_url).set(username=role, password=None),
                    pool_size=1,
                    max_overflow=0,
                    hide_parameters=True,
                )
            )
        check_database_roles(*engines)
        from conftest import csrf_headers
        from fastapi.testclient import TestClient
        from test_registration import PASSWORD, register_verified

        from services.api.main import create_app

        role_settings = settings.model_copy(
            update={
                "database_url": engines[0].url.render_as_string(hide_password=False),
                "identity_database_url": engines[1].url.render_as_string(hide_password=False),
                "worker_database_url": engines[2].url.render_as_string(hide_password=False),
                "supervisor_enabled": True,
            }
        )
        app = create_app(role_settings)
        app.state.settings = role_settings.model_copy(
            update={"registration_mode": "hosted", "canonical_origin": "https://test.example"}
        )
        messages = []
        app.state.capture_mail = lambda recipient, purpose, url: messages.append((recipient, purpose, url))
        from curious_relay.lifecycle import run_lifecycle_operation
        from curious_relay.transcription import LocalWhisperProvider
        from test_lifecycle import scope

        app.state.settings.transcription_enabled = True
        monkeypatch.setattr(LocalWhisperProvider, "available", property(lambda self: True))
        with TestClient(app) as first, TestClient(app) as second:
            family_children = []
            for client, email in [(first, "first@example.org"), (second, "second@example.org")]:
                headers = csrf_headers(client)
                register_verified((client, headers, messages), email)
                client.post(
                    "/api/auth/login", headers=headers, json={"email": email, "password": PASSWORD}
                ).raise_for_status()
                actual = client.post(
                    "/api/children", headers=headers, json={"display_name": email.split("@")[0]}
                )
                actual.raise_for_status()
                family_children.append(actual.json()["id"])
            first_headers, second_headers = csrf_headers(first), csrf_headers(second)
            routine = first.post(
                "/api/caregiver/items",
                headers=first_headers,
                json={
                    "kind": "routine",
                    "title": "Pack paper",
                    "child_id": family_children[0],
                    "payload": {"weekdays": list(range(7)), "reminder_time": "00:00", "points": 0},
                },
            )
            routine.raise_for_status()
            workflow = first.post(
                "/api/agents/workflows",
                headers=first_headers,
                json={
                    "kind": "daily_plan",
                    "child_id": family_children[0],
                    "goal": "Pack paper",
                    "request_key": "tenant-workflow",
                },
            )
            workflow.raise_for_status()
            proposal = workflow.json()
            assert proposal["status"] == "awaiting_review"
            path = f"/api/agents/workflows/{proposal['id']}"
            decision = {"decision": "apply", "preview_hash": proposal["preview_hash"]}
            assert second.get(path).status_code == 404
            assert second.post(f"{path}/decision", headers=second_headers, json=decision).status_code == 404
            applied = first.post(f"{path}/decision", headers=first_headers, json=decision)
            assert applied.is_success, applied.text
            assert applied.json()["status"] == "applied"
            # The supervisor uses the same non-owner roles and checkpoint policy.
            from curious_relay.agents.supervisor_provider import RulesSupervisorProvider
            from curious_relay.agents.supervisor_worker import run_supervisor
            from curious_relay.supervisor_service import today

            with Session(admin) as clock_db:
                home = clock_db.get(Household, first.get("/api/me").json()["household"]["id"])
                household_id, local_date = home.id, today(home).isoformat()
            started = first.post(
                "/api/agents/supervisor/runs",
                headers=first_headers,
                json={
                    "child_id": family_children[0],
                    "goal": "Plan a routine",
                    "domains": ["routines"],
                    "local_date": local_date,
                    "request_key": "tenant-supervisor",
                },
            )
            assert started.status_code == 202, started.text
            supervisor = started.json()
            supervisor_path = f"/api/agents/supervisor/runs/{supervisor['id']}"
            run_supervisor(
                role_settings.model_copy(update={"database_url": role_settings.worker_database_url}),
                household_id,
                supervisor["id"],
                supervisor["revision"],
                provider=RulesSupervisorProvider(),
            )
            supervisor = first.get(supervisor_path).json()
            assert supervisor["status"] == "awaiting_review", supervisor
            assert second.get(supervisor_path).status_code == 404
            approved_supervisor = first.post(
                supervisor_path + "/decision",
                headers=first_headers,
                json={
                    "decision": "apply",
                    "revision": supervisor["revision"],
                    "preview_hash": supervisor["preview"]["preview_hash"],
                    "request_key": "role-apply",
                },
            )
            assert approved_supervisor.is_success, approved_supervisor.text
            assert approved_supervisor.json()["status"] == "applied"
            uploaded = first.post(
                "/api/caregiver/lessons/media",
                headers=first_headers,
                data={"title": "Original test recording", "rights_basis": "Original test fixture"},
                files={"file": ("test.wav", b"test audio fixture", "audio/wav")},
            )
            uploaded.raise_for_status()
            job_id = uploaded.json()["job_id"]
            media_url = first.get("/api/lessons").json()["items"][0]["media_url"]
            response = first.get(media_url)
            assert (
                response.content == b"test audio fixture" and "no-store" in response.headers["Cache-Control"]
            )
            assert not second.get("/api/lessons").json()["items"]
            assert second.get(media_url).status_code == 404
            assert second.get("/api/jobs/" + job_id).status_code == 404
            assert second.post("/api/jobs/" + job_id + "/cancel", headers=second_headers).status_code == 404
            assert first.get("/api/jobs/" + job_id).json()["status"] == "queued"
            export = first.post(
                "/api/lifecycle/exports",
                headers=first_headers,
                json={"scope": scope("profile", family_children[0]), "request_key": "isolated-export"},
            )
            export.raise_for_status()
            export_id = export.json()["id"]
            worker_settings = role_settings.model_copy(
                update={"database_url": role_settings.worker_database_url}
            )
            from curious_relay.jobs import run_operation
            from test_jobs import SyntheticTranscriber

            worker_settings.transcription_enabled = True
            with engines[2].connect() as unscoped_worker:
                assert unscoped_worker.scalar(text("SELECT count(*) FROM media")) == 0
                assert unscoped_worker.scalar(text("SELECT count(*) FROM operations")) == 0
                assert unscoped_worker.scalar(text("SELECT count(*) FROM children")) == 0
            assert (
                run_operation(worker_settings, job_id, transcriber=SyntheticTranscriber()) == "review_ready"
            )
            assert run_lifecycle_operation(worker_settings, export_id) == "complete"
            assert second.get("/api/lifecycle/exports/" + export_id + "/download").status_code == 404
            assert first.get("/api/lifecycle/exports/" + export_id + "/download").is_success
            assert first.get("/api/children/" + family_children[1]).status_code == 404
            assert second.get("/api/children/" + family_children[0]).status_code == 404
            assert first.get("/api/me").json()["children"][0]["id"] == family_children[0]
            assert second.get("/api/me").json()["children"][0]["id"] == family_children[1]
        from curious_relay.jobs import scheduler_tick
        from curious_relay.models.application import Item

        with Session(admin) as db, db.begin():
            expired = db.get(Item, proposal["id"])
            expired.payload = expired.payload | {"expires_at": "2000-01-01T00:00:00+00:00"}

        tick = scheduler_tick(worker_settings)
        assert tick["dispatched"] >= 1
        assert tick["workflows_cleaned"] >= 1
        with open_postgres_checkpointer(postgres_dsn(settings)) as saver:
            assert saver.get_tuple({"configurable": {"thread_id": proposal["id"]}}) is None
        with engines[1].connect() as identity:
            with pytest.raises(DBAPIError):
                identity.execute(
                    text("UPDATE caregivers SET is_superuser=true WHERE email='first@example.org'")
                )
            identity.rollback()
        with admin.begin() as connection:
            connection.exec_driver_sql(f'CREATE POLICY unwanted_worker ON items TO "{roles[2]}" USING(true)')
        with pytest.raises(ValueError, match="Worker|worker|policies"):
            check_database_roles(*engines)
        with admin.begin() as connection:
            connection.exec_driver_sql("DROP POLICY unwanted_worker ON items")
        with TenantSession(engines[0]) as db:
            assert db.scalar(text("SELECT current_user")) == roles[0]
            assert not list(db.scalars(select(ChildProfile)))
            assert not list(db.scalars(select(StorySession)))
            db.rollback()
            db.info["household_id"] = a.id
            assert list(db.scalars(select(ChildProfile.display_name))) == ["A"]
            assert list(db.scalars(select(StorySession.id))) == [story_rows[0][2].id]
            db.commit()
            assert list(db.scalars(select(ChildProfile.display_name))) == ["A"]
            db.add(ChildProfile(household_id=b.id, display_name="Other"))
            with pytest.raises(DBAPIError):
                db.flush()
            db.rollback()
            foreign_child = db.scalar(select(ChildProfile.id))
            db.commit()
            db.info["household_id"] = b.id
            db.add(Item(household_id=b.id, child_id=foreign_child, kind="test", title="Wrong family"))
            with pytest.raises(DBAPIError):
                db.flush()
            db.rollback()
            db.info["household_id"] = b.id
            assert list(db.scalars(select(ChildProfile.display_name))) == ["B"]
            assert list(db.scalars(select(StorySession.id))) == [story_rows[1][2].id]
            db.add(
                StorySession(
                    household_id=b.id,
                    child_id=story_rows[1][0].id,
                    story_version_id=story_rows[0][1].id,
                )
            )
            with pytest.raises(DBAPIError):
                db.flush()
            db.rollback()
        with engines[0].connect() as pooled:
            assert pooled.scalar(text("SELECT count(*) FROM children")) == 0
    finally:
        for engine in engines:
            engine.dispose()
        with admin.begin() as connection:
            for role in roles:
                # This test database and these unique roles are created solely for this test.
                connection.exec_driver_sql(f'DROP OWNED BY "{role}"')
                connection.exec_driver_sql(f'DROP ROLE "{role}"')
        admin.dispose()
