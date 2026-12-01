"""Persisted reference-only LangGraph workflows with exact caregiver review."""

from datetime import timedelta
from io import BytesIO

import pytest
from curious_relay.api_common import payload_hash
from curious_relay.integrations.workflows import cleanup_workflow_state, open_postgres_checkpointer
from curious_relay.jobs import postgres_dsn
from curious_relay.models.application import ContentVersion, Item, Media, ReadingSession, now
from curious_relay.models.identity import ChildProfile, Household, Membership
from curious_relay.starter_packs import load_pack
from PIL import Image
from sqlalchemy import select

ROOT = "/api/agents/workflows"


def learner(client, headers):
    response = client.post("/api/children", headers=headers, json={"display_name": "Workflow learner"})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def routine(db, household_id, child_id):
    row = Item(
        household_id=household_id,
        child_id=child_id,
        kind="routine",
        title="Pack art supplies",
        status="approved",
        payload={"weekdays": list(range(7)), "reminder_time": "00:00", "points": 0},
    )
    db.add(row)
    db.commit()
    return row


def start(client, headers, child_id, kind, key, goal="Keep practice simple"):
    response = client.post(
        ROOT,
        headers=headers,
        json={
            "kind": kind,
            "child_id": child_id,
            "goal": goal,
            "request_key": key,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def decide(client, headers, row, decision="apply"):
    return client.post(
        f"{ROOT}/{row['id']}/decision",
        headers=headers,
        json={
            "decision": decision,
            "preview_hash": row["preview_hash"],
        },
    )


def test_daily_plan_pauses_in_postgres_and_applies_once(authenticated, db, owner, settings):
    client, headers = authenticated
    child_id = learner(client, headers)
    approved = routine(db, owner["household_id"], child_id)
    private_goal = "Pack art supplies with a private fictional goal"
    workflow = start(client, headers, child_id, "daily_plan", "plan", private_goal)
    assert workflow["status"] == "awaiting_review"
    assert workflow["activities"][0]["resource_id"] == approved.id
    with open_postgres_checkpointer(postgres_dsn(settings), household_id=owner["household_id"]) as saver:
        checkpoint = saver.get_tuple({"configurable": {"thread_id": workflow["id"]}})
        assert checkpoint is not None
        assert "parent_review" in str(checkpoint)
        assert private_goal not in str(checkpoint)
        assert approved.title not in str(checkpoint)
    assert start(client, headers, child_id, "daily_plan", "plan", private_goal)["id"] == workflow["id"]
    result = decide(client, headers, workflow)
    assert result.status_code == 200, result.text
    applied = result.json()
    assert applied["status"] == "applied"
    assert decide(client, headers, workflow).json()["result_id"] == applied["result_id"]
    [plan] = list(db.scalars(select(Item).where(Item.kind == "daily_plan")))
    assert plan.child_id == child_id and plan.payload["items"][0]["resource_id"] == approved.id


def test_changed_preferences_and_current_permission_block_resume(authenticated, db, owner):
    client, headers = authenticated
    child_id = learner(client, headers)
    routine(db, owner["household_id"], child_id)
    workflow = start(client, headers, child_id, "daily_plan", "stale")
    profile = db.get(ChildProfile, child_id)
    profile.preferences = {"external_video_enabled": True}
    db.commit()
    assert decide(client, headers, workflow).status_code == 409
    rejected = decide(client, headers, workflow, "reject")
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "rejected"
    next_workflow = start(client, headers, child_id, "daily_plan", "revoke")
    membership = db.scalar(select(Membership).where(Membership.household_id == owner["household_id"]))
    membership.permissions = ["settings:manage"]
    db.commit()
    assert decide(client, headers, next_workflow).status_code == 403
    assert not list(db.scalars(select(Item).where(Item.kind == "daily_plan")))


def test_workflow_denies_child_other_household_and_expired_resume(
    authenticated, db, owner, credentials, settings
):
    client, headers = authenticated
    child_id = learner(client, headers)
    routine(db, owner["household_id"], child_id)
    workflow = start(client, headers, child_id, "daily_plan", "isolation")
    assert client.post("/api/auth/child", headers=headers, json={"child_id": child_id}).status_code == 200
    assert client.get(f"{ROOT}/{workflow['id']}").status_code == 403
    assert client.post("/api/auth/reauth", headers=headers, json=credentials).status_code == 200
    record = db.get(Item, workflow["id"])
    record.payload = record.payload | {"expires_at": (now() - timedelta(seconds=1)).isoformat()}
    second = Household(display_name="Second workflow family", demo=settings.demo)
    db.add(second)
    db.flush()
    db.add(Membership(household_id=second.id, caregiver_id=owner["caregiver_id"], permissions=["*"]))
    db.commit()
    assert decide(client, headers, workflow).status_code == 409
    assert cleanup_workflow_state(settings) == 1
    with open_postgres_checkpointer(postgres_dsn(settings), household_id=owner["household_id"]) as saver:
        assert saver.get_tuple({"configurable": {"thread_id": workflow["id"]}}) is None
    db.refresh(record)
    assert record.status == "expired" and "goal" not in record.payload
    login = client.post("/api/auth/login", headers=headers, json=credentials | {"household_id": second.id})
    assert login.status_code == 200, login.text
    assert login.json()["household"]["id"] == second.id
    assert client.get(f"{ROOT}/{workflow['id']}").status_code == 404
    assert decide(client, headers, workflow).status_code == 404


def approve_story(client, headers, **fields):
    draft = client.post(
        "/api/caregiver/catalog",
        headers=headers,
        json={
            "kind": "social_story",
            "title": "Taking turns",
            "payload": {
                "title": "Taking turns",
                "situation": "Sometimes friends wait for a turn.",
                "example": "I can tell my friend when I am ready.",
                **fields,
                "choices": [
                    {
                        "id": "ask",
                        "label": "Ask for a turn",
                        "response": "A friend may tell you when they are done.",
                    },
                    {
                        "id": "wait",
                        "label": "Wait nearby",
                        "response": "It is okay to choose something else.",
                    },
                ],
            },
        },
    )
    assert draft.status_code == 201, draft.text
    template = draft.json()
    approved = client.post(
        f"/api/caregiver/catalog/{template['id']}/publish",
        headers=headers,
        json={
            "decision": "approved",
            "reason": "Reviewed original story.",
            "payload_hash": template["payload_hash"],
        },
    )
    assert approved.status_code == 200, approved.text
    return template


def test_story_workflow_revalidates_source_and_never_publishes_draft(authenticated, db):
    client, headers = authenticated
    child_id = learner(client, headers)
    template = approve_story(client, headers)
    workflow = start(client, headers, child_id, "story_draft", "story")
    assert workflow["story"]["source_title"] == "Taking turns"
    result = decide(client, headers, workflow)
    assert result.status_code == 200, result.text
    copy = db.get(ContentVersion, result.json()["result_id"])
    assert copy.id != template["id"] and copy.child_id == child_id and copy.status == "pending_review"
    next_workflow = start(client, headers, child_id, "story_draft", "story-withdraw")
    source = db.get(ContentVersion, template["id"])
    source.status = "retired"
    db.commit()
    assert decide(client, headers, next_workflow).status_code == 409
    app = client.app
    app.state.settings = app.state.settings.model_copy(update={"social_practice_enabled": False})
    assert client.get(f"{ROOT}/{workflow['id']}").status_code == 404


@pytest.mark.parametrize("kind", ["routine", "reading", "reading_session", "soccer"])
def test_source_change_invisible_on_card_blocks_daily_plan_apply(authenticated, db, owner, kind):
    client, headers = authenticated
    child_id = learner(client, headers)
    household_id = owner["household_id"]
    if kind == "routine":
        source = routine(db, household_id, child_id)
        source_id = source.id
    else:
        starter_id = "soccer-close-control" if kind == "soccer" else "reading-3-narrative"
        activity = next(item for item in load_pack("phase1", 1)["resources"] if item["id"] == starter_id)
        payload = activity["payload"]
        source = ContentVersion(
            household_id=household_id,
            child_id=child_id,
            kind=activity["kind"],
            canonical_id=payload["id"],
            version=payload["version_id"],
            title=activity["title"],
            status="approved",
            payload=payload,
            payload_hash=payload_hash(payload),
        )
        db.add(source)
        source_id = source.canonical_id
        if kind == "reading_session":
            session = ReadingSession(
                household_id=household_id,
                child_id=child_id,
                passage_id=source.canonical_id,
                passage_version=source.version,
                snapshot=payload,
                mode="learning",
                status="paused",
            )
            db.add(session)
            db.flush()
            source_id = session.id
        db.commit()

    proposed = start(client, headers, child_id, "daily_plan", "source-edited")
    [card] = proposed["activities"]
    assert card["kind"] == kind and card["resource_id"] == source_id
    if kind == "routine":
        change = client.patch(
            f"/api/caregiver/items/{source.id}",
            headers=headers,
            json={"payload": source.payload | {"points": 25, "instructions": ["Use the blue bag."]}},
        )
        assert change.status_code == 200, change.text
    elif kind == "reading_session":
        session.snapshot = session.snapshot | {"text": "The saved passage snapshot changed."}
    elif kind == "reading":
        source.payload = source.payload | {"text": "The words in this reading activity changed."}
        source.payload_hash = payload_hash(source.payload)
    else:
        source.payload = source.payload | {"steps": ["Try a shorter first touch."]}
        source.payload_hash = payload_hash(source.payload)
    db.commit()
    result = decide(client, headers, proposed)
    assert result.status_code == 409, result.text
    assert not db.scalar(select(Item).where(Item.kind == "daily_plan"))


def test_expired_story_asset_workflow_can_still_be_rejected(authenticated, db):
    client, headers = authenticated
    child_id = learner(client, headers)
    image = BytesIO()
    Image.new("RGB", (2, 2), "skyblue").save(image, format="PNG")
    upload = client.post(
        "/api/caregiver/social/illustrations",
        headers=headers,
        data={"rights_basis": "owned"},
        files={"file": ("private.png", image.getvalue(), "image/png")},
    )
    assert upload.status_code == 201, upload.text
    media_id = upload.json()["id"]
    approve_story(client, headers, illustration_asset_id=media_id, illustration_alt="Blue square")
    workflow = start(client, headers, child_id, "story_draft", "expired-source-image")
    db.get(Media, media_id).expires_at = now() - timedelta(seconds=1)
    db.commit()
    result = decide(client, headers, workflow)
    assert result.status_code in {409, 422}, result.text
    rejection = decide(client, headers, workflow, "reject")
    assert rejection.status_code == 200, rejection.text
    assert rejection.json()["status"] == "rejected"
