# ruff: noqa: F811 -- imported pytest fixtures are injected by parameter name.

from datetime import date

import pytest
from curious_relay.agents.supervisor_schemas import SupervisorRequest
from curious_relay.supervisor_service import build_preview
from test_supervisor_review import studio  # noqa: F401


def test_missing_requested_specialist_is_visible():
    request = SupervisorRequest(
        child_id="child",
        goal="Read and play",
        domains=["reading", "soccer"],
        local_date=date.today(),
        request_key="key",
        minutes=20,
    )
    preview = build_preview(request, [], [], {}, 1, "settings", request.local_date)
    assert any("reading" in item for item in preview["unresolved"])
    assert any("soccer" in item for item in preview["unresolved"])


def test_free_text_constraints_and_later_corrections():
    from curious_relay.supervisor_service import request_constraints

    request = SupervisorRequest(
        child_id="a",
        goal="25 minutes of reading and soccer with a ball and no cones indoors",
        request_key="b",
        local_date=date.today(),
    )
    effective, excluded, unresolved = request_constraints(request, [])
    assert effective.minutes == 25
    assert effective.space.location == "indoor"
    assert "cones" in excluded
    assert not unresolved
    effective, _, _ = request_constraints(request, [{"text": "Make it 15 minutes outdoors"}])
    assert effective.minutes == 15 and effective.space.location == "outdoor"


def test_rollup_quota_is_shared_with_original_proposal_endpoint(studio, db, owner):
    from datetime import timedelta

    from curious_relay.models.agents import ProposalRecord
    from curious_relay.models.application import now
    from test_experience_workflows import learner
    from test_supervisor_review import queued, start

    client, headers, _ = studio
    child = learner(client, headers)
    for i in range(29):
        db.add(
            ProposalRecord(
                household_id=owner["household_id"],
                child_id=child,
                kind="planner",
                request_key=str(i),
                request_hash="0" * 64,
                status="pending",
                details={},
                expires_at=now() + timedelta(hours=24),
            )
        )
    db.commit()
    queued(studio, child)
    assert start(studio, child, key="another").status_code == 429
    response = client.post(
        "/api/agents/proposals",
        headers=headers,
        json=dict(kind="planner", goal="Routine", child_id=child, request_key="another"),
    )
    assert response.status_code == 429, response.text


def test_parent_turn_replaces_structured_duration_and_location(studio, db, owner):
    from test_experience_workflows import learner, routine
    from test_supervisor_review import ROOT, edit, plan, post_decision, queued

    client, headers, _ = studio
    child = learner(client, headers)
    routine(db, owner["household_id"], child)
    row = plan(
        studio, owner, queued(studio, child, minutes=30, space={"location": "outdoor", "space_m2": 25})
    )
    followup = client.post(
        f"{ROOT}/{row['id']}/messages",
        headers=headers,
        json={
            "text": "We have only 10 minutes now. Move practice inside.",
            "expected_revision": 1,
            "request_key": "turn",
        },
    )
    assert followup.status_code == 202
    revised = plan(studio, owner, followup.json())
    from curious_relay.models.application import Item

    constraints = db.get(Item, row["id"]).payload["constraints"]
    assert constraints["minutes"] == 10
    assert constraints["space"] == {"location": "indoor", "space_m2": 25}
    candidate = revised["preview"]["candidates"][0]["id"]
    allocated = edit(studio, revised, revised["preview"]["effects"], {candidate: 20})
    assert allocated.status_code == 200
    assert any("exceed" in issue for issue in allocated.json()["preview"]["unresolved"])
    assert post_decision(studio, allocated.json()).status_code == 409


def test_followup_equipment_changes_replace_the_prior_availability():
    from curious_relay.supervisor_service import request_constraints

    request = SupervisorRequest(
        child_id="child",
        goal="Soccer with no cones",
        equipment=["ball", "cones", "net"],
        local_date=date.today(),
        request_key="key",
    )
    restricted = [{"text": "We only have a ball now"}]
    effective, excluded, unresolved = request_constraints(request, restricted)
    assert effective.equipment == ["ball"] and excluded == {"cones"} and not unresolved
    effective, excluded, unresolved = request_constraints(
        request, [*restricted, {"text": "Cones are available now."}]
    )
    assert set(effective.equipment) == {"ball", "cones"} and not excluded and not unresolved


def test_negative_or_uncertain_location_never_authorizes_outdoor_only_drill():
    from curious_relay.agents.supervisor_schemas import Candidate, SaveDailyPlan, SpaceConstraints
    from curious_relay.supervisor_service import request_constraints

    drill = Candidate(
        id="drill",
        source_id="drill",
        source_kind="drill",
        source_hash="a" * 64,
        title="Field practice",
        domain="soccer",
        allowed_locations=["outdoor"],
    )
    request = SupervisorRequest(
        child_id="child",
        goal="Practice today",
        request_key="key",
        local_date=date.today(),
        space=SpaceConstraints(location="indoor"),
    )
    for statement in [
        "We cannot go outside.",
        "We can’t practice outdoors.",
        "Outside is not possible.",
        "Practice without going outdoors.",
        "Maybe outside?",
        "If we can go outside",
        "Going outside would be dangerous.",
    ]:
        effective, excluded, constraints = request_constraints(request, [{"text": statement}])
        assert effective.space.location == "indoor", statement
        preview = build_preview(
            effective,
            [drill],
            [SaveDailyPlan(candidate_ids=["drill"])],
            {},
            2,
            "settings",
            request.local_date,
            excluded=excluded,
            constraints=constraints,
        )
        assert preview["unresolved"], statement


@pytest.mark.parametrize(
    "statement, field",
    [
        ("We don't have 60 minutes.", "time"),
        ("If we have 60 minutes, we could practice.", "time"),
        ("60 minutes might be possible.", "time"),
        ("I don't think cones are available.", "equipment"),
        ("What if cones are available?", "equipment"),
        ("We have cones if we can borrow them.", "equipment"),
        ("Maybe we only have a ball.", "equipment"),
        ("It is false that we only have a ball.", "equipment"),
    ],
)
def test_uncertain_correction_preserves_limits_until_confirmed(statement, field):
    from curious_relay.supervisor_service import request_constraints

    request = SupervisorRequest(
        child_id="child",
        goal="Soccer without cones",
        equipment=["net"],
        minutes=15,
        local_date=date.today(),
        request_key="key",
    )
    turns = [{"text": statement}]
    effective, excluded, issues = request_constraints(request, turns)
    assert effective.minutes == 15 and effective.equipment == ["net"] and excluded == {"cones"}
    assert issues
    answer = "No more than 30 minutes." if field == "time" else "We can now use cones."
    effective, excluded, issues = request_constraints(request, turns + [{"text": answer}])
    assert not issues
    if field == "time":
        assert effective.minutes == 30
    else:
        assert effective.equipment == ["net", "cones"] and not excluded


def test_uncertain_initial_goal_needs_clarification_for_unstructured_fields():
    from curious_relay.supervisor_service import request_constraints

    request = SupervisorRequest(
        child_id="child",
        goal="Maybe we have 60 minutes and only a ball.",
        local_date=date.today(),
        request_key="key",
    )
    effective, excluded, issues = request_constraints(request, [])
    assert effective.minutes is None and effective.equipment is None and not excluded
    assert len(issues) == 2

    structured = request.model_copy(update={"minutes": 15, "equipment": ["net"]})
    effective, excluded, issues = request_constraints(structured, [])
    assert effective.minutes == 15 and effective.equipment == ["net"] and not excluded
    assert not issues


@pytest.mark.parametrize("field", ["minutes", "equipment"])
def test_uncertain_correction_cannot_apply_disallowed_drill(studio, db, owner, field):
    from curious_relay.api_coach_profiles import preferences
    from curious_relay.api_common import payload_hash
    from curious_relay.models.application import ContentVersion
    from curious_relay.models.identity import ChildProfile
    from sqlalchemy import select
    from test_experience_workflows import learner
    from test_supervisor_local_model import seed_sources
    from test_supervisor_review import ROOT, daily_plans, plan, post_decision, queued

    client, headers, _ = studio
    child = learner(client, headers)
    seed_sources(db, owner, child)
    profile = db.get(ChildProfile, child)
    coaches = preferences(profile)
    coaches["soccer"].update(minutes=30, equipment=["ball", "cones"])
    profile.preferences = profile.preferences | {"coaches": coaches}
    drill = db.scalar(
        select(ContentVersion).where(ContentVersion.kind == "drill", ContentVersion.child_id == child)
    )
    if field == "minutes":
        drill.payload = drill.payload | {"duration_minutes": 20}
        statement = "We don't have 60 minutes."
    else:
        drill.payload = drill.payload | {"required_equipment": ["cones"], "equipment_counts": {"cones": 1}}
        statement = "What if cones are available?"
    drill.payload_hash = payload_hash(drill.payload)
    db.commit()
    row = plan(
        studio,
        owner,
        queued(
            studio,
            child,
            domains=["soccer"],
            goal="Practice without cones",
            minutes=15,
            equipment=["ball"],
            space={"location": "outdoor", "space_m2": 12},
        ),
    )
    turn = client.post(
        f"{ROOT}/{row['id']}/messages",
        headers=headers,
        json={"text": statement, "expected_revision": row["revision"], "request_key": "change"},
    )
    assert turn.status_code == 202, turn.text
    revised = plan(studio, owner, turn.json())
    assert not revised["preview"]["candidates"]
    assert revised["preview"]["unresolved"]
    assert post_decision(studio, revised).status_code == 409
    assert not daily_plans(db)

    answer = "No more than 30 minutes." if field == "minutes" else "We can now use cones."
    confirmed = client.post(
        f"{ROOT}/{row['id']}/messages",
        headers=headers,
        json={"text": answer, "expected_revision": revised["revision"], "request_key": "confirm"},
    )
    assert confirmed.status_code == 202, confirmed.text
    corrected = plan(studio, owner, confirmed.json())
    assert corrected["preview"]["candidates"], (corrected["trace"], corrected["preview"]["unresolved"])
    assert not corrected["preview"]["unresolved"]
    assert post_decision(studio, corrected).status_code == 200
    assert daily_plans(db)


def test_equipment_free_goal_excludes_available_equipment_from_initial_plan(studio, db, owner):
    from test_experience_workflows import learner
    from test_supervisor_local_model import seed_sources
    from test_supervisor_review import ROOT, daily_plans, plan, post_decision, queued

    client, headers, _ = studio
    child = learner(client, headers)
    seed_sources(db, owner, child)
    row = plan(
        studio,
        owner,
        queued(
            studio,
            child,
            domains=["soccer"],
            goal="Soccer with no equipment",
            minutes=15,
            equipment=["ball"],
            space={"location": "outdoor", "space_m2": 12},
        ),
    )
    assert not row["preview"]["candidates"]
    assert post_decision(studio, row).status_code == 409
    assert not daily_plans(db)

    confirmed = client.post(
        f"{ROOT}/{row['id']}/messages",
        headers=headers,
        json={
            "text": "We can now use a ball.",
            "expected_revision": row["revision"],
            "request_key": "confirm",
        },
    )
    assert confirmed.status_code == 202, confirmed.text
    corrected = plan(studio, owner, confirmed.json())
    [candidate] = corrected["preview"]["candidates"]
    assert candidate["equipment"] == ["ball"]
    assert post_decision(studio, corrected).status_code == 200
    assert daily_plans(db)
