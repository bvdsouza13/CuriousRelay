"""Opt-in actual GGUF → LangGraph → exact parent approval → child Today."""

import os
from copy import deepcopy

import pytest
from curious_relay.agents.supervisor_provider import get_supervisor_provider
from curious_relay.api_common import payload_hash
from curious_relay.coaches.catalog import load_demo_catalog
from curious_relay.models.application import ContentVersion, Item
from curious_relay.starter_packs import load_pack
from sqlalchemy import select
from test_experience_workflows import learner
from test_supervisor_review import edit, plan, post_decision, queued
from test_supervisor_review import studio as _studio_fixture

studio = _studio_fixture
pytestmark = pytest.mark.skipif(
    os.getenv("RELAY_RUN_LOCAL_SUPERVISOR") != "1", reason="Actual local supervisor opt-in"
)


def test_actual_local_model_coordinates_and_applies_two_specialists(studio, db, owner):
    client, headers, settings = studio
    settings = settings.model_copy(
        update={
            "supervisor_gguf": os.getenv("RELAY_TEST_SUPERVISOR_GGUF", settings.supervisor_gguf),
            "supervisor_evaluated_sha256": os.getenv(
                "RELAY_TEST_SUPERVISOR_EVALUATED_SHA256", settings.supervisor_evaluated_sha256
            ),
            "supervisor_python": os.getenv("RELAY_TEST_SUPERVISOR_PYTHON", settings.supervisor_python),
        }
    )
    studio = client, headers, settings
    child = learner(client, headers)
    fixture = next(r for r in load_pack("phase1", 1)["resources"] if r["id"] == "reading-3-narrative")
    passage = deepcopy(fixture["payload"]) | {"strategy_version_ids": []}
    drill = load_demo_catalog().drills[0].model_dump(mode="json") | {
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
    for kind, payload in [("passage", passage), ("drill", drill)]:
        db.add(
            ContentVersion(
                household_id=owner["household_id"],
                child_id=child,
                canonical_id=payload["id"],
                version=payload["version_id"],
                kind=kind,
                title=payload["title"],
                status="approved",
                payload=payload,
                payload_hash=payload_hash(payload),
            )
        )
    db.commit()
    provider = get_supervisor_provider(settings)
    assert provider.mode == "local_model", "Configure the evaluated local artifact and runtime"
    try:
        run = plan(
            studio,
            owner,
            queued(
                studio,
                child,
                domains=None,
                goal="Prepare 25 minutes of reading and soccer with a ball and no cones outdoors.",
                minutes=25,
                equipment=["ball"],
                space={"location": "outdoor", "space_m2": 12},
            ),
            provider,
        )
        assert run["status"] == "awaiting_review", run
        assert run["mode"] == "local_model", run
        assert {s["specialist"] for s in run["trace"]} == {"reading", "soccer"}
        assert not run["preview"]["unresolved"], run
        daily = run["preview"]["effects"][0]
        assert daily["kind"] == "save_daily_plan" and len(daily["candidate_ids"]) == 2
        revised = edit(studio, run, [daily | {"candidate_ids": list(reversed(daily["candidate_ids"]))}])
        assert revised.status_code == 200, revised.text
        applied = post_decision(studio, revised.json())
        assert applied.status_code == 200, applied.text
        assert post_decision(studio, revised.json()).json()["result_ids"] == applied.json()["result_ids"]
        [saved] = list(db.scalars(select(Item).where(Item.kind == "daily_plan")))
        assert saved.child_id == child and {item["kind"] for item in saved.payload["items"]} == {
            "reading",
            "soccer",
        }
        assert client.post("/api/auth/child", headers=headers, json={"child_id": child}).status_code == 200
        response = client.get("/api/dashboard")
        assert response.status_code == 200, response.text
        assert passage["title"] in response.text and drill["title"] in response.text
    finally:
        provider.close()
