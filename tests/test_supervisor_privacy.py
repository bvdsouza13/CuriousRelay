"""Exercise parent authorization, scoped observations and late-result fencing."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import timedelta
from threading import Event

import pytest
from curious_relay.agents.supervisor_schemas import DelegateDecision, Delegation
from curious_relay.agents.supervisor_worker import run_supervisor
from curious_relay.api_common import payload_hash
from curious_relay.integrations.workflows import open_postgres_checkpointer
from curious_relay.jobs import postgres_dsn
from curious_relay.models.application import ContentVersion, Item, now
from curious_relay.models.identity import AccessToken, ChildProfile, Household, Membership
from curious_relay.starter_packs import load_pack
from sqlalchemy import select
from test_experience_workflows import learner, routine
from test_supervisor_review import ROOT, Planner, decision, edit, plan, queued, start
from test_supervisor_review import studio as _studio_fixture

studio = _studio_fixture


def attempts(studio, row, child_id):
    client, headers, _ = studio
    url = f"{ROOT}/{row['id']}"
    return [
        start(studio, child_id, key="unauthorized"),
        client.get(ROOT, params={"child_id": child_id}),
        client.get(url),
        client.post(
            f"{url}/messages",
            headers=headers,
            json={"expected_revision": row["revision"], "text": "Try again", "request_key": "turn"},
        ),
        edit(studio, row, row["preview"]["effects"]),
        client.post(f"{url}/decision", headers=headers, json=decision(row)),
        client.post(f"{url}/decision", headers=headers, json=decision(row, "reject")),
        client.post(f"{url}/cancel", headers=headers),
    ]


@pytest.mark.parametrize(
    "actor", ["other household", "sibling", "settings only", "approval only", "stale authentication"]
)
def test_every_supervisor_route_rejects_unauthorized_actor(studio, db, owner, credentials, actor):
    client, headers, settings = studio
    child = learner(client, headers)
    sibling = learner(client, headers)
    routine(db, owner["household_id"], child)
    row = plan(studio, owner, queued(studio, child, goal="UNAUTHORIZED-PLAN-CANARY"))
    assert row["status"] == "awaiting_review", row
    assert client.get(ROOT, params={"child_id": sibling}).json() == {"runs": []}

    if actor == "other household":
        second = Household(display_name="Different household", demo=settings.demo)
        db.add(second)
        db.flush()
        db.add(Membership(household_id=second.id, caregiver_id=owner["caregiver_id"], permissions=["*"]))
        db.commit()
        login = client.post(
            "/api/auth/login", headers=headers, json=credentials | {"household_id": second.id}
        )
        assert login.status_code == 200, login.text
        assert login.json()["household"]["id"] == second.id
        expected = 404
    elif actor == "sibling":
        login = client.post("/api/auth/child", headers=headers, json={"child_id": sibling})
        assert login.status_code == 200, login.text
        expected = 403
    elif actor == "stale authentication":
        token = db.scalar(select(AccessToken).where(AccessToken.user_id == owner["caregiver_id"]))
        token.reauthenticated_at = now() - timedelta(seconds=settings.recent_auth_seconds + 1)
        db.commit()
        expected = 403
    else:
        membership = db.scalar(select(Membership).where(Membership.household_id == owner["household_id"]))
        membership.permissions = ["settings:manage"] if actor == "settings only" else ["content:approve"]
        db.commit()
        expected = 403

    for response in attempts(studio, row, child):
        assert response.status_code == expected, (response.request.url, response.text)
        assert "UNAUTHORIZED-PLAN-CANARY" not in response.text
    assert db.get(Item, row["id"]).status == "awaiting_review"


def test_same_caregiver_cannot_attach_sibling_candidate_to_preview(studio, db, owner):
    client, headers, _ = studio
    first_child, sibling = learner(client, headers), learner(client, headers)
    routine(db, owner["household_id"], first_child)
    routine(db, owner["household_id"], sibling)
    row = plan(studio, owner, queued(studio, first_child))
    sibling_plan = plan(studio, owner, queued(studio, sibling, key="sibling"))
    assert row["status"] == sibling_plan["status"] == "awaiting_review"
    [sibling_candidate] = sibling_plan["preview"]["candidates"]
    assert sibling_candidate["id"] not in {c["id"] for c in row["preview"]["candidates"]}
    attempted = edit(studio, row, [{"kind": "save_daily_plan", "candidate_ids": [sibling_candidate["id"]]}])
    assert attempted.status_code == 422, attempted.text


def test_reasoning_and_checkpoint_exclude_journal_answers_and_private_prompt(studio, db, owner):
    client, headers, settings = studio
    child = learner(client, headers)
    fixture = next(row for row in load_pack("phase1", 1)["resources"] if row["id"] == "reading-3-narrative")
    source = fixture["payload"] | {"strategy_version_ids": []}
    source = deepcopy(source)
    question = source["questions"][0]
    question["acceptable_answers"] = ["SECRET-ACCEPTABLE-ANSWER"]
    question["rubric"] = "SECRET-RUBRIC"
    question["hints"] = ["SECRET-HINT"]
    db.add_all(
        [
            ContentVersion(
                household_id=owner["household_id"],
                child_id=child,
                canonical_id=source["id"],
                version=source["version_id"],
                kind="passage",
                title=fixture["title"],
                status="approved",
                payload=source,
                payload_hash=payload_hash(source),
            ),
            Item(
                household_id=owner["household_id"],
                child_id=child,
                kind="journal",
                title="SECRET-JOURNAL-TITLE",
                payload={"text": "SECRET-JOURNAL-TEXT"},
            ),
        ]
    )
    db.commit()

    seen = []

    class Spy(Planner):
        def decide(self, context, *, timeout):
            seen.append(deepcopy(context))
            return super().decide(context, timeout=timeout)

    private_goal = "PRIVATE-GOAL-CANARY"
    row = plan(studio, owner, queued(studio, child, domains=("reading",), goal=private_goal), Spy())
    assert row["status"] == "awaiting_review", row
    [candidate] = row["preview"]["candidates"]
    assert candidate["domain"] == "reading"
    assert len(seen) == 2 and seen[1]["observations"][0]["status"] == "ready"
    assert private_goal in str(seen)
    with open_postgres_checkpointer(postgres_dsn(settings), household_id=owner["household_id"]) as saver:
        checkpoints = list(saver.list({"configurable": {"thread_id": row["id"]}}))
    assert checkpoints
    assert private_goal not in str(checkpoints)
    assert candidate["title"] not in str(checkpoints)
    for secret in (
        "SECRET-JOURNAL-TITLE",
        "SECRET-JOURNAL-TEXT",
        "SECRET-ACCEPTABLE-ANSWER",
        "SECRET-RUBRIC",
        "SECRET-HINT",
    ):
        assert secret not in str((seen, checkpoints, row))


@pytest.mark.parametrize("event", ["cancel", "revoke"])
def test_in_flight_provider_result_cannot_outlive_cancel_or_revocation(studio, db, owner, event):
    client, headers, settings = studio
    child = learner(client, headers)
    routine(db, owner["household_id"], child)
    row = queued(studio, child)
    entered, release = Event(), Event()

    class BlockedProvider:
        mode = "local_model"

        def decide(self, context, *, timeout):
            entered.set()
            if not release.wait(15):
                raise RuntimeError("Fixture failed to release provider")
            return DelegateDecision(delegations=[Delegation(specialist="routines")])

    with ThreadPoolExecutor(max_workers=1) as executor:
        worker = executor.submit(
            run_supervisor,
            settings,
            owner["household_id"],
            row["id"],
            row["revision"],
            provider=BlockedProvider(),
        )
        try:
            assert entered.wait(10)
            if event == "cancel":
                response = client.post(f"{ROOT}/{row['id']}/cancel", headers=headers)
                assert response.status_code == 200, response.text
                assert response.json()["status"] == "cancelled"
            else:
                membership = db.scalar(
                    select(Membership).where(Membership.household_id == owner["household_id"])
                )
                membership.permissions = ["settings:manage"]
                db.commit()
        finally:
            release.set()
        worker.result(timeout=20)
    record = db.get(Item, row["id"])
    assert record.status == ("cancelled" if event == "cancel" else "failed")
    assert record.payload["preview"] is None
    assert not db.scalars(select(Item).where(Item.kind.in_(["supervisor_step", "daily_plan"]))).all()


def test_model_never_receives_old_candidates_after_child_module_is_disabled(studio, db, owner):
    client, headers, _ = studio
    child = learner(client, headers)
    routine(db, owner["household_id"], child)
    seen = []

    class ChangingModuleProvider:
        mode = "local_model"

        def decide(self, context, *, timeout):
            seen.append(deepcopy(context))
            if len(seen) == 1:
                return DelegateDecision(delegations=[Delegation(specialist="routines")])
            if len(seen) == 2:
                assert context["observations"][0]["candidate_ids"]
                profile = db.get(ChildProfile, child)
                profile.modules = profile.modules | {"routines": False}
                db.commit()
                return DelegateDecision(delegations=[Delegation(specialist="soccer")])
            return Planner().decide(context, timeout=timeout)

    result = plan(
        studio, owner, queued(studio, child, domains=("routines", "soccer")), ChangingModuleProvider()
    )
    assert len(seen) >= 2
    for context in seen[2:]:
        assert "routines" not in context["allowed_specialists"]
        assert "routines" not in {obs["specialist"] for obs in context["observations"]}
    if result["preview"]:
        assert "routines" not in {candidate["domain"] for candidate in result["preview"]["candidates"]}
