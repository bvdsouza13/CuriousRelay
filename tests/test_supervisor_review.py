"""Review and transaction behavior through the real HTTP and PostgreSQL boundaries."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from curious_relay.agents.supervisor_schemas import DelegateDecision, Delegation, FinishDecision
from curious_relay.agents.supervisor_worker import run_supervisor
from curious_relay.api_common import payload_hash
from curious_relay.coaches.catalog import load_demo_catalog
from curious_relay.models.application import ContentVersion, Item, now
from curious_relay.models.identity import ChildProfile, Membership
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from test_experience_workflows import learner, routine

ROOT = "/api/agents/supervisor/runs"


@pytest.fixture
def studio(settings, app, credentials):
    from conftest import csrf_headers

    active = settings.model_copy(update={"supervisor_enabled": True})
    app.state.settings = active
    with TestClient(app) as client:
        headers = csrf_headers(client)
        result = client.post("/api/auth/login", headers=headers, json=credentials)
        assert result.status_code == 200, result.text
        yield client, headers, active


class Planner:
    mode = "local_model"

    def decide(self, context, *, timeout):
        if context["observations"]:
            return FinishDecision()
        return DelegateDecision(delegations=[Delegation(specialist=d) for d in context["requested_domains"]])


def start(studio, child_id, key="request", domains=("routines",), **fields):
    client, headers, _ = studio
    body = {
        "child_id": child_id,
        "goal": "Plan practice today",
        "local_date": datetime.now(ZoneInfo("America/New_York")).date().isoformat(),
        "domains": list(domains) if domains is not None else None,
        "request_key": key,
    } | fields
    return client.post(ROOT, headers=headers, json=body)


def queued(studio, child_id, **fields):
    result = start(studio, child_id, **fields)
    assert result.status_code == 202, result.text
    return result.json()


def plan(studio, owner, row, provider=None):
    client, headers, settings = studio
    run_supervisor(
        settings, owner["household_id"], row["id"], row["revision"], provider=provider or Planner()
    )
    response = client.get(f"{ROOT}/{row['id']}", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def decision(row, action="apply"):
    return {
        "revision": row["revision"],
        "preview_hash": row["preview"]["preview_hash"],
        "request_key": "review",
        "decision": action,
    }


def post_decision(studio, row, action="apply"):
    client, headers, _ = studio
    return client.post(f"{ROOT}/{row['id']}/decision", headers=headers, json=decision(row, action))


def edit(studio, row, effects, allocations=None):
    client, headers, _ = studio
    return client.post(
        f"{ROOT}/{row['id']}/preview",
        headers=headers,
        json={"expected_revision": row["revision"], "effects": effects, "allocations": allocations or {}},
    )


@pytest.fixture
def ready(studio, db, owner):
    client, headers, _ = studio
    child = learner(client, headers)
    source = routine(db, owner["household_id"], child)
    row = plan(studio, owner, queued(studio, child))
    assert row["status"] == "awaiting_review", row
    assert row["preview"]["unresolved"] == []
    return child, source, row


def daily_plans(db):
    return db.scalars(select(Item).where(Item.kind == "daily_plan")).all()


@pytest.mark.parametrize("changed", ["profile", "source", "local day", "permissions"])
def test_live_review_fences_changes(studio, db, owner, ready, monkeypatch, changed):
    child, source, row = ready
    if changed == "profile":
        child = db.get(ChildProfile, child)
        child.preferences = child.preferences | {"external_video_enabled": True}
    elif changed == "source":
        source.payload = source.payload | {"points": 3}
    elif changed == "local day":
        instant = now() + timedelta(days=1)
        monkeypatch.setattr("curious_relay.supervisor_actions.now", lambda: instant)
    else:
        member = db.scalar(select(Membership).where(Membership.household_id == owner["household_id"]))
        member.permissions = ["settings:manage"]
    db.commit()

    response = post_decision(studio, row)
    assert response.status_code == (403 if changed == "permissions" else 409), response.text
    assert daily_plans(db) == []
    if changed != "permissions":
        rejected = post_decision(studio, row, "reject")
        assert rejected.status_code == 200, rejected.text
        assert rejected.json()["status"] == "rejected"


def test_feature_switch_keeps_inspection_rejection_and_cancel(studio, db, ready):
    client, headers, settings = studio
    child, _, row = ready
    pending = queued(studio, child, key="cancel")
    client.app.state.settings = settings.model_copy(update={"supervisor_enabled": False})

    assert start(studio, child, key="disabled").status_code == 403
    assert client.get(ROOT, params={"child_id": child}).status_code == 200
    assert client.get(f"{ROOT}/{row['id']}").status_code == 200
    assert (
        client.post(
            f"{ROOT}/{row['id']}/messages",
            headers=headers,
            json={"expected_revision": row["revision"], "text": "Change the plan", "request_key": "turn"},
        ).status_code
        == 403
    )
    assert edit(studio, row, row["preview"]["effects"]).status_code == 403
    assert post_decision(studio, row).status_code == 403
    assert post_decision(studio, row, "reject").json()["status"] == "rejected"
    cancelled = client.post(f"{ROOT}/{pending['id']}/cancel", headers=headers)
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"
    assert daily_plans(db) == []


def test_disabled_worker_does_not_send_queued_goal_to_provider(studio, db, owner):
    client, headers, settings = studio
    child = learner(client, headers)
    pending = queued(studio, child)

    class Probe(Planner):
        def decide(self, context, *, timeout):
            pytest.fail("A queued goal reached the provider after disabling the feature")

    disabled = settings.model_copy(update={"supervisor_enabled": False})
    run_supervisor(disabled, owner["household_id"], pending["id"], pending["revision"], provider=Probe())
    response = client.get(f"{ROOT}/{pending['id']}")
    assert response.status_code == 200, response.text
    assert response.json()["status"] in {"failed", "cancelled"}
    assert response.json()["preview"] is None
    assert daily_plans(db) == []


def test_apply_rolls_back_first_effect_on_database_failure_and_retries_once(studio, db, ready):
    client, _, _ = studio
    _, source, row = ready
    [activity] = row["preview"]["candidates"]
    revised = edit(
        studio,
        row,
        [
            row["preview"]["effects"][0],
            {"kind": "add_routine", "candidate_id": activity["id"], "title": "Second effect"},
        ],
    )
    assert revised.status_code == 200, revised.text
    revised = revised.json()
    assert post_decision(studio, row).status_code == 409

    db.execute(
        text("""
        CREATE FUNCTION fail_second_effect() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF NEW.kind = 'routine' AND NEW.title = 'Second effect' THEN
                IF NOT EXISTS (SELECT FROM items WHERE kind = 'daily_plan') THEN
                    RAISE EXCEPTION 'daily plan was not inserted before testing rollback';
                END IF;
                RAISE EXCEPTION 'fixture rejects the second effect';
            END IF;
            RETURN NEW;
        END;
        $$;
        CREATE TRIGGER fail_second_effect BEFORE INSERT ON items
        FOR EACH ROW EXECUTE FUNCTION fail_second_effect()
    """)
    )
    db.commit()
    with pytest.raises(DBAPIError, match="fixture rejects the second effect"):
        post_decision(studio, revised)

    assert daily_plans(db) == []
    current = client.get(f"{ROOT}/{row['id']}").json()
    assert current["status"] == "awaiting_review"
    assert current["preview"]["preview_hash"] == revised["preview"]["preview_hash"]
    db.execute(text("DROP TRIGGER fail_second_effect ON items"))
    db.commit()

    first = post_decision(studio, revised)
    again = post_decision(studio, revised)
    assert first.status_code == again.status_code == 200, (first.text, again.text)
    assert first.json()["status"] == "applied"
    assert first.json()["result_ids"] == again.json()["result_ids"]
    assert len(first.json()["result_ids"]) == 2
    [daily] = daily_plans(db)
    assert daily.payload["items"][0]["resource_id"] == source.id
    assert len(db.scalars(select(Item).where(Item.title == "Second effect")).all()) == 1


def test_unknown_duration_needs_parent_allocation_to_meet_budget(studio, db, owner):
    client, headers, _ = studio
    child = learner(client, headers)
    routine(db, owner["household_id"], child)
    row = plan(studio, owner, queued(studio, child, minutes=7))
    assert row["status"] == "awaiting_review", row
    assert row["preview"]["unresolved"]
    [activity] = row["preview"]["candidates"]
    assert activity["estimated_minutes"] is None
    assert post_decision(studio, row).status_code == 409
    assert daily_plans(db) == []

    over = edit(studio, row, row["preview"]["effects"], {activity["id"]: 8})
    assert over.status_code == 200, over.text
    over = over.json()
    assert over["preview"]["unresolved"]
    assert post_decision(studio, over).status_code == 409
    fit = edit(studio, over, over["preview"]["effects"], {activity["id"]: 7})
    assert fit.status_code == 200, fit.text
    assert post_decision(studio, fit.json()).status_code == 200
    [daily] = daily_plans(db)
    [saved] = daily.payload["items"]
    assert (saved["estimated_minutes"], saved["duration_kind"]) == (7, "parent_estimate")


def test_preview_denies_multiple_daily_plan_effects(studio, ready):
    _, _, row = ready
    assert edit(studio, row, row["preview"]["effects"] * 2).status_code == 422


def test_parent_allocation_cannot_shorten_verified_soccer_duration(studio, db, owner):
    client, headers, _ = studio
    child = learner(client, headers)
    drill = load_demo_catalog().drills[0]
    payload = drill.model_dump(mode="json") | {
        "skills": ["close_control"],
        "duration_minutes": 6,
        "required_equipment": ["ball"],
        "equipment_counts": {"ball": 1},
        "allowed_locations": ["outdoor"],
        "space_m2": 10,
        "difficulty": 1,
        "age_min": 7,
        "age_max": 10,
        "min_participants": 1,
        "max_participants": 1,
    }
    db.add(
        ContentVersion(
            household_id=owner["household_id"],
            child_id=child,
            canonical_id=drill.id,
            version=drill.version_id,
            kind="drill",
            title=drill.title,
            status="approved",
            payload=payload,
            payload_hash=payload_hash(payload),
        )
    )
    db.commit()
    row = plan(
        studio,
        owner,
        queued(
            studio,
            child,
            domains=("soccer",),
            minutes=8,
            equipment=["ball"],
            space={"location": "outdoor", "space_m2": 12},
        ),
    )
    assert row["status"] == "awaiting_review", row
    [activity] = row["preview"]["candidates"]
    assert activity["estimated_minutes"] == 6
    attempted = edit(studio, row, row["preview"]["effects"], {activity["id"]: 1})
    assert attempted.status_code == 422, attempted.text


def test_untyped_goal_cannot_silently_drop_an_unavailable_requested_activity(studio, db, owner):
    from curious_relay.agents.supervisor_provider import RulesSupervisorProvider

    client, headers, _ = studio
    child = learner(client, headers)
    routine(db, owner["household_id"], child)
    row = queued(studio, child, domains=None, goal="Plan a routine and soccer practice today")
    result = plan(studio, owner, row, RulesSupervisorProvider())
    assert result["status"] == "awaiting_review", result
    assert {step["specialist"] for step in result["trace"]} >= {"routines", "soccer"}
    assert any("soccer" in issue for issue in result["preview"]["unresolved"])
    assert post_decision(studio, result).status_code == 409
    assert daily_plans(db) == []
