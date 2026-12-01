from datetime import datetime, timezone

import pytest
from curious_relay.api_common import payload_hash
from curious_relay.auth import Principal
from curious_relay.models.application import ContentVersion, Item
from curious_relay.models.identity import ChildProfile, Household
from curious_relay.starter_packs import load_pack
from fastapi import HTTPException
from sqlalchemy import func, select
from test_experience_workflows import approve_story, learner, routine

AT = datetime(2026, 12, 1, 20, tzinfo=timezone.utc)


def parent(owner, child_id):
    return Principal(
        household_id=owner["household_id"],
        caregiver_id=owner["caregiver_id"],
        child_id=child_id,
        role="caregiver",
        permissions=["*"],
        demo=False,
    )


def read(db, p, specialist):
    from curious_relay.agents.specialist_services import propose_specialist
    from curious_relay.agents.supervisor_schemas import Delegation

    return propose_specialist(db, p, p.child_id, Delegation(task_id=specialist, specialist=specialist), at=AT)


def count(db, model, kind):
    return db.scalar(select(func.count()).select_from(model).where(model.kind == kind))


def test_multi_specialist_reads_have_no_side_effects(authenticated, db, owner):
    client, headers = authenticated
    child_id = learner(client, headers)
    p = parent(owner, child_id)
    routine(db, p.household_id, child_id)
    approve_story(client, headers, situation="Private story body must stay out of specialist results.")
    resource = next(row for row in load_pack("phase1", 1)["resources"] if row["id"] == "reading-3-narrative")
    payload = resource["payload"] | {"strategy_version_ids": []}
    db.add(
        ContentVersion(
            household_id=p.household_id,
            child_id=child_id,
            canonical_id=payload["id"],
            version=payload["version_id"],
            kind="passage",
            title=resource["title"],
            status="approved",
            payload=payload,
            payload_hash=payload_hash(payload),
        )
    )
    db.add(
        Item(
            household_id=p.household_id,
            child_id=child_id,
            kind="journal",
            title="Private diary",
            payload={"text": "Hidden diary entry"},
        )
    )
    db.commit()
    before = count(db, Item, "routine"), count(db, ContentVersion, "social_story")
    results = [read(db, p, name) for name in ("reading", "soccer", "routines", "discoveries", "social")]
    assert [result.status for result in results] == ["ready", "empty", "ready", "empty", "ready"]
    assert (count(db, Item, "routine"), count(db, ContentVersion, "social_story")) == before
    public = " ".join(result.model_dump_json() for result in results)
    for text in ("Hidden diary entry", "Private story body", "acceptable_answers", "rubric", "hints"):
        assert text not in public


def test_sibling_and_family_candidates_rejected(authenticated, db, owner):
    from curious_relay.agents.supervisor_schemas import AddRoutine
    from curious_relay.supervisor_actions import apply_effects

    client, headers = authenticated
    child_id = learner(client, headers)
    p = parent(owner, child_id)
    sibling = learner(client, headers)
    sibling_routine = routine(db, p.household_id, sibling)
    other_p = parent(owner, sibling)
    candidate = next(c for c in read(db, other_p, "routines").candidates if c.source_id == sibling_routine.id)
    assert candidate.source_id not in {c.source_id for c in read(db, p, "routines").candidates}
    with pytest.raises(HTTPException, match="eligible"):
        apply_effects(db, p, child_id, AT.date(), [AddRoutine(candidate_id=candidate.id)], [candidate], at=AT)
    from curious_relay.agents.specialist_services import propose_specialist
    from curious_relay.agents.supervisor_schemas import Delegation

    foreign_family = Household(display_name="Other family")
    db.add(foreign_family)
    db.flush()
    foreign_child = ChildProfile(household_id=foreign_family.id, display_name="Other learner")
    db.add(foreign_child)
    db.flush()
    with pytest.raises(HTTPException, match="not found"):
        propose_specialist(db, p, foreign_child.id, Delegation(specialist="reading"), at=AT)


def test_unknown_duration_not_fabricated(authenticated, db, owner):
    client, headers = authenticated
    child_id = learner(client, headers)
    p = parent(owner, child_id)
    row = routine(db, p.household_id, child_id)
    before = next(c for c in read(db, p, "routines").candidates if c.source_id == row.id)
    assert before.estimated_minutes is None and before.duration_kind == "unknown"
    row.payload = row.payload | {"points": 3}
    db.commit()
    after = next(c for c in read(db, p, "routines").candidates if c.source_id == row.id)
    assert after.source_hash != before.source_hash


def test_candidate_pool_does_not_change_today_shortlist(authenticated, db, owner):
    from curious_relay.next_activity import eligible_activity_pool, next_activities

    client, headers = authenticated
    child_id = learner(client, headers)
    p = parent(owner, child_id)
    for _ in range(5):
        routine(db, p.household_id, child_id)
    today = next_activities(db, p, AT)
    pool = eligible_activity_pool(db, p, AT)
    assert len(today) == 3 and len(pool) == 5
    assert [card["resource_id"] for card in today] == [candidate.source_id for candidate in pool[:3]]


def test_parent_transaction_can_rollback_all_new_records(authenticated, db, owner):
    from curious_relay.agents.supervisor_schemas import AddRoutine, CreateStoryDraft, SaveDailyPlan
    from curious_relay.supervisor_actions import apply_effects

    client, headers = authenticated
    child_id = learner(client, headers)
    p = parent(owner, child_id)
    routine(db, p.household_id, child_id)
    approve_story(client, headers)
    routine_choice = read(db, p, "routines").candidates[0]
    story_choice = read(db, p, "social").candidates[0]
    before = (
        count(db, Item, "routine"),
        count(db, Item, "daily_plan"),
        count(db, ContentVersion, "social_story"),
    )
    ids = apply_effects(
        db,
        p,
        child_id,
        AT.date(),
        [
            SaveDailyPlan(candidate_ids=[routine_choice.id]),
            AddRoutine(candidate_id=routine_choice.id),
            CreateStoryDraft(candidate_id=story_choice.id),
        ],
        [routine_choice, story_choice],
        at=AT,
    )
    assert len(ids) == 3
    assert db.get(ContentVersion, ids[-1]).child_id == child_id
    db.rollback()
    assert (
        count(db, Item, "routine"),
        count(db, Item, "daily_plan"),
        count(db, ContentVersion, "social_story"),
    ) == before


def test_decisions_and_effects_accept_only_closed_shapes():
    from curious_relay.agents.supervisor_schemas import ProposedEffect, SupervisorDecision
    from pydantic import TypeAdapter, ValidationError

    decisions = TypeAdapter(SupervisorDecision)
    effects = TypeAdapter(ProposedEffect)
    assert (
        decisions.validate_python({"kind": "delegate", "delegations": [{"specialist": "soccer"}]}).kind
        == "delegate"
    )
    with pytest.raises(ValidationError):
        decisions.validate_python(
            {"kind": "delegate", "delegations": [{"specialist": "soccer", "child_id": "other"}]}
        )
    with pytest.raises(ValidationError):
        effects.validate_python({"kind": "publish", "candidate_id": "some-id"})


def test_soccer_uses_source_duration_and_intersects_request_constraints(authenticated, db, owner):
    from curious_relay.agents.specialist_services import propose_specialist
    from curious_relay.agents.supervisor_schemas import Delegation, SaveDailyPlan, SpaceConstraints
    from curious_relay.coaches.catalog import load_demo_catalog
    from curious_relay.next_activity import next_activities
    from curious_relay.supervisor_actions import apply_effects

    client, headers = authenticated
    child_id = learner(client, headers)
    p = parent(owner, child_id)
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
    row = ContentVersion(
        household_id=p.household_id,
        child_id=child_id,
        canonical_id=drill.id,
        version=drill.version_id,
        kind="drill",
        title=drill.title,
        status="approved",
        payload=payload,
        payload_hash=payload_hash(payload),
    )
    db.add(row)
    db.commit()
    suitable = Delegation(
        specialist="soccer", equipment=["ball"], minutes=8, space=SpaceConstraints(space_m2=12)
    )
    [choice] = propose_specialist(db, p, child_id, suitable, at=AT).candidates
    assert choice.source_id == row.id
    assert choice.estimated_minutes == 6 and choice.duration_kind == "source"
    assert choice.allowed_locations == ["outdoor"]
    for change in ({"equipment": []}, {"minutes": 5}, {"space": SpaceConstraints(location="indoor")}):
        result = propose_specialist(db, p, child_id, suitable.model_copy(update=change), at=AT)
        assert result.status == "empty"

    [unplanned] = next_activities(db, p, AT)
    assert unplanned["estimated_minutes"] == 10
    [plan_id] = apply_effects(
        db, p, child_id, AT.date(), [SaveDailyPlan(candidate_ids=[choice.id])], [choice], at=AT
    )
    db.commit()
    [saved] = db.get(Item, plan_id).payload["items"]
    assert saved["estimated_minutes"] == 6
    assert saved["duration_kind"] == "source"
    [planned] = next_activities(db, p, AT)
    assert planned["estimated_minutes"] == 6
    assert planned["duration_kind"] == "source"
    assert next_activities(db, p, AT, respect_plan=False) == [unplanned]


def test_parent_time_allocation_is_saved_and_shown_as_estimate(authenticated, db, owner):
    from curious_relay.agents.supervisor_schemas import SaveDailyPlan
    from curious_relay.next_activity import next_activities
    from curious_relay.supervisor_actions import apply_effects

    client, headers = authenticated
    child_id = learner(client, headers)
    p = parent(owner, child_id)
    routine(db, p.household_id, child_id)
    [choice] = read(db, p, "routines").candidates
    assert choice.estimated_minutes is None
    [plan_id] = apply_effects(
        db,
        p,
        child_id,
        AT.date(),
        [SaveDailyPlan(candidate_ids=[choice.id])],
        [choice],
        at=AT,
        allocations={choice.id: 7},
    )
    db.commit()
    [saved] = db.get(Item, plan_id).payload["items"]
    assert saved["estimated_minutes"] == 7 and saved["duration_kind"] == "parent_estimate"
    [planned] = next_activities(db, p, AT)
    assert planned["estimated_minutes"] == 7 and planned["duration_kind"] == "parent_estimate"


def test_discovery_draft_keeps_private_exact_source_and_rejects_stale_apply(authenticated, db, owner):
    from curious_relay.agents.supervisor_schemas import CreateDiscoveryDraft
    from curious_relay.supervisor_actions import apply_effects

    client, headers = authenticated
    child_id = learner(client, headers)
    p = parent(owner, child_id)
    payload = {
        "domain": "reading",
        "publisher": "Synthetic fixture",
        "usage_status": "owned",
        "contains_child_data": False,
        "text": "Hidden discovery body",
    }
    source = ContentVersion(
        household_id=p.household_id,
        child_id=child_id,
        canonical_id="guided-reading",
        version="v1",
        kind="source",
        title="Guided reading",
        status="approved",
        payload=payload,
        payload_hash=payload_hash(payload),
    )
    db.add(source)
    db.commit()
    [choice] = read(db, p, "discoveries").candidates
    assert "Hidden discovery body" not in choice.model_dump_json()
    effect = CreateDiscoveryDraft(candidate_id=choice.id)
    [draft_id] = apply_effects(db, p, child_id, AT.date(), [effect], [choice], at=AT)
    draft = db.get(ContentVersion, draft_id)
    assert draft.child_id == child_id and draft.status == "pending_review"
    assert draft.payload["source_version_id"] == source.id
    assert draft.payload["source_payload_hash"] == source.payload_hash
    db.rollback()
    source.payload = payload | {"text": "Revised instructional text"}
    source.payload_hash = payload_hash(source.payload)
    db.commit()
    with pytest.raises(HTTPException, match="eligible"):
        apply_effects(db, p, child_id, AT.date(), [effect], [choice], at=AT)
    assert count(db, ContentVersion, "discovery") == 0
