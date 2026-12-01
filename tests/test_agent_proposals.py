from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from curious_relay.models.agents import ProposalRecord
from curious_relay.models.application import ContentVersion, Item, now
from curious_relay.models.identity import ChildProfile, Household
from sqlalchemy import func, select


@pytest.fixture
def proposal_context(authenticated, db, owner):
    client, headers = authenticated
    child = ChildProfile(household_id=owner["household_id"], display_name="Fixture")
    db.add(child)
    db.flush()
    source = Item(
        household_id=child.household_id, child_id=child.id, kind="routine", title="Stretch", payload={}
    )
    db.add(source)
    db.commit()
    data = {
        "kind": "planner",
        "child_id": child.id,
        "goal": "stretch",
        "request_key": "one",
        "input_refs": [source.id],
    }
    return client, headers, data, source


def test_proposal_preview_concurrent_apply_and_scope(proposal_context, db):
    client, headers, data, source = proposal_context
    endpoint = "/api/agents/proposals"
    before = db.scalar(select(func.count()).select_from(Item))
    response = client.post(endpoint, headers=headers, json=data)
    assert response.status_code == 200, response.text
    proposal = response.json()
    assert proposal["source_refs"] == [source.id] and proposal["review_status"] == "pending"
    assert db.scalar(select(func.count()).select_from(Item)) == before
    assert client.post(endpoint, headers=headers, json=data).json()["id"] == proposal["id"]
    assert client.post(endpoint, headers=headers, json=data | {"goal": "changed"}).status_code == 409
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(lambda _: client.post(f"{endpoint}/{proposal['id']}/apply", headers=headers), range(2))
        )
    assert [r.status_code for r in results] == [200, 200]
    assert db.scalar(select(func.count()).select_from(Item)) == before + 1
    assert (
        client.post(
            endpoint, headers=headers, json=data | {"authorized_scope": {"household_id": "other"}}
        ).status_code
        == 422
    )


def test_cancel_stale_expired_and_cross_family(proposal_context, db):
    client, headers, data, source = proposal_context
    path = "/api/agents/proposals"

    def proposal(key):
        r = client.post(path, headers=headers, json=data | {"request_key": key})
        assert r.status_code == 200, r.text
        return path + "/" + r.json()["id"]

    cancelled = proposal("cancel")
    assert client.post(cancelled + "/cancel", headers=headers).json()["review_status"] == "cancelled"
    assert client.post(cancelled + "/apply", headers=headers).status_code == 409
    expired = proposal("expire")
    db.get(ProposalRecord, expired.split("/")[-1]).expires_at = now() - timedelta(seconds=1)
    db.commit()
    assert client.post(expired + "/apply", headers=headers).status_code == 409
    stale = proposal("stale")
    source.title = "Caregiver changed the routine"
    db.commit()
    assert client.post(stale + "/apply", headers=headers).status_code == 409
    other = Household(display_name="Other")
    db.add(other)
    db.flush()
    other_source = Item(
        household_id=other.id, kind="routine", title="Other family's private routine", payload={}
    )
    db.add(other_source)
    db.commit()
    response = client.post(
        path, headers=headers, json=data | {"input_refs": [other_source.id], "request_key": "other"}
    )
    assert response.status_code == 409 and other_source.title not in response.text


def test_curator_only_applies_a_reviewable_draft(proposal_context, db):
    client, headers, data, routine = proposal_context
    source = ContentVersion(
        household_id=routine.household_id,
        kind="source",
        title="Stretching basics",
        canonical_id="test-source",
        version="v1",
        status="approved",
        payload_hash="a" * 64,
        payload={
            "text": "Stretch slowly.",
            "domain": "soccer",
            "publisher": "Fixture",
            "usage_status": "owned",
            "contains_child_data": False,
        },
    )
    db.add(source)
    db.commit()
    path = "/api/agents/proposals"
    r = client.post(path, headers=headers, json=data | {"kind": "curator", "input_refs": [source.id]})
    assert r.status_code == 200, r.text
    applied = client.post(path + "/" + r.json()["id"] + "/apply", headers=headers)
    assert applied.status_code == 200, applied.text
    draft = db.scalar(select(ContentVersion).where(ContentVersion.kind == "discovery"))
    assert draft.status == "pending_review" and draft.child_id == data["child_id"]


def test_hourly_budget_counts_attempts(proposal_context, db):
    client, headers, data, source = proposal_context
    db.add_all(
        [
            ProposalRecord(
                household_id=source.household_id,
                child_id=source.child_id,
                kind="planner",
                request_key=str(i),
                request_hash="0" * 64,
                status="cancelled",
                details={},
                expires_at=now(),
            )
            for i in range(30)
        ]
    )
    db.commit()
    assert client.post("/api/agents/proposals", headers=headers, json=data).status_code == 429


def test_local_worker_only_sees_current_authorization_and_scrubs_inputs(
    proposal_context, settings, db, monkeypatch
):
    from curious_relay import api_agents
    from curious_relay.agents import worker
    from curious_relay.jobs import dispatch_outbox, initialize_queue, make_queue
    from curious_relay.models.identity import Membership
    from sqlalchemy import text

    class FixtureProvider:
        locality = "local"
        eligible_data_classes = {"family"}
        evaluated = True
        calls = 0

        def choose(self, goal, rows, *, timeout):
            self.calls += 1
            return rows[0].ref

    provider = FixtureProvider()
    monkeypatch.setattr(api_agents, "configured_provider", lambda: provider)
    monkeypatch.setattr(worker, "configured_provider", lambda: provider)
    client, headers, data, source = proposal_context
    path = "/api/agents/proposals"
    pending = client.post(path, headers=headers, json=data).json()
    assert pending["review_status"] == "planning" and provider.calls == 0
    initialize_queue(settings)
    assert dispatch_outbox(settings) == 1
    args = db.execute(
        text("SELECT args FROM procrastinate_jobs WHERE task_name=:name"), {"name": worker.TASK}
    ).scalar_one()
    assert set(args) == {"household_id", "proposal_id"}
    queue = make_queue(settings)
    try:
        queue.run_worker(queues=["agents"], concurrency=1, wait=False, install_signal_handlers=False)
    finally:
        queue.close()
    result = client.get(path + "/" + pending["id"]).json()
    assert result["review_status"] == "pending" and result["mode"] == "local"
    assert "work" not in db.get(ProposalRecord, pending["id"]).details
    worker.run_proposal(settings, **args)
    assert provider.calls == 1
    second = client.post(path, headers=headers, json=data | {"request_key": "revoked"}).json()
    member = db.scalar(select(Membership).where(Membership.household_id == source.household_id))
    member.permissions = []
    db.commit()
    worker.run_proposal(settings, source.household_id, second["id"])
    db.expire_all()
    failed = db.get(ProposalRecord, second["id"])
    assert failed.status == "failed" and "work" not in failed.details and provider.calls == 1


def test_parent_edits_weekdays_and_title_in_explicit_apply(proposal_context, db):
    client, headers, data, source = proposal_context
    url = "/api/agents/proposals"
    row = client.post(url, json=data, headers=headers).json()
    response = client.post(
        url + "/" + row["id"] + "/apply", headers=headers, json={"title": "Monday stretch", "weekdays": [0]}
    )
    assert response.status_code == 200, response.text
    routine = db.scalar(select(Item).where(Item.title == "Monday stretch"))
    assert routine.payload["weekdays"] == [0] and routine.payload["points"] == 0


def test_caregiver_only_private_goals_excluded(proposal_context, db):
    client, headers, data, source = proposal_context
    hidden = Item(
        household_id=source.household_id,
        child_id=source.child_id,
        kind="memory",
        title="Private",
        payload={"kind": "chosen_goal", "visibility": "caregivers", "value": "Private family note"},
    )
    db.add(hidden)
    db.commit()
    response = client.post("/api/agents/proposals", headers=headers, json=data | {"input_refs": [hidden.id]})
    assert response.status_code == 409 and "Private family note" not in response.text


def test_specialists_follow_caregiver_constraints_and_never_return_answer_or_award(proposal_context, db):
    from curious_relay.models.application import Ledger, Practice, ReadingSession
    from curious_relay.seed import seed_household

    client, headers, data, source = proposal_context
    home = db.get(Household, source.household_id)
    seed_household(db, home)
    profile = db.get(ChildProfile, data["child_id"])
    eligible_drill = db.scalar(
        select(ContentVersion)
        .where(
            ContentVersion.kind == "drill", ContentVersion.payload["skills"][0].as_string() == "close_control"
        )
        .limit(1)
    )
    passage = db.scalar(select(ContentVersion).where(ContentVersion.kind == "passage").limit(1))
    for row in (eligible_drill, passage):
        row.status = "approved"
    drill = eligible_drill.payload
    reading = passage.payload
    profile.preferences = {
        "coaches": {
            "reading": {
                "challenge": reading["challenge"],
                "audience_age": reading["age_min"],
                "skill": reading["questions"][0]["skill"],
                "mode": "independent",
            },
            "soccer": {
                "target_skill": drill["skills"][0],
                "minutes": drill["duration_minutes"],
                "participants": drill["min_participants"],
                "equipment": drill["required_equipment"],
                "location": drill["allowed_locations"][0],
                "age": drill["age_min"],
                "space_m2": drill["space_m2"],
                "difficulty": drill["difficulty"],
            },
        }
    }
    db.commit()
    for kind, row in (("reading", passage), ("soccer", eligible_drill)):
        result = client.post(
            "/api/agents/proposals",
            headers=headers,
            json=data | {"kind": kind, "input_refs": [row.id], "request_key": kind},
        )
        assert result.status_code == 200, result.text
        proposal = result.json()
        assert (
            proposal["source_refs"] == [row.id] and proposal["proposed_actions"][0]["kind"] == "add_routine"
        )
        assert all(key not in result.text for key in ['"answers"', '"questions"', '"responses"', '"score"'])
    for model in (Ledger, ReadingSession, Practice):
        assert not db.scalar(select(model.id).where(model.child_id == profile.id).limit(1))
    prefs = profile.preferences["coaches"]
    profile.preferences = {"coaches": prefs | {"soccer": prefs["soccer"] | {"minutes": 1}}}
    db.commit()
    stale = client.post("/api/agents/proposals/" + proposal["id"] + "/apply", headers=headers)
    assert stale.status_code == 409
