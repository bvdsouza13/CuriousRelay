from datetime import datetime, timezone

from curious_relay.auth import Principal
from curious_relay.models.application import ContentVersion, Item, RoutineCompletion
from curious_relay.models.identity import ChildProfile, Household
from sqlalchemy import select
from test_journeys import prepare


def test_due_routine_priority_local_day_and_completion(authenticated, db, owner):
    from curious_relay.next_activity import choose_next_activity

    client, headers, child = prepare(authenticated, db, owner)
    family = db.get(Household, owner["household_id"])
    family.timezone = "America/New_York"
    for routine in db.scalars(select(Item).where(Item.kind == "routine")):
        routine.status = "deleted"
    routine = Item(
        household_id=family.id,
        child_id=child["id"],
        kind="routine",
        title="Evening routine",
        payload={"weekdays": [6], "reminder_time": "19:00"},
        status="approved",
    )
    db.add(routine)
    db.commit()
    principal = Principal(
        household_id=family.id,
        caregiver_id=owner["caregiver_id"],
        child_id=child["id"],
        role="child",
        permissions=[],
        demo=False,
    )
    # UTC Monday is still Sunday after the fall DST boundary.
    at = datetime(2026, 11, 2, 1, tzinfo=timezone.utc)
    result = choose_next_activity(db, principal, at)
    assert result["kind"] == "routine" and result["resource_id"] == routine.id
    db.add(
        RoutineCompletion(
            household_id=family.id, child_id=child["id"], routine_id=routine.id, occurrence="2026-11-01"
        )
    )
    db.commit()
    assert choose_next_activity(db, principal, at) is None
    db.get(ChildProfile, child["id"]).modules = {"routines": False}
    db.commit()
    assert choose_next_activity(db, principal, at) is None


def test_next_approved_only_paused_first_and_open_has_no_points(authenticated, db, owner):
    client, headers, profile = prepare(authenticated, db, owner)
    # An approved passage is selected even though demo drafts exist elsewhere.
    passage = db.scalar(select(ContentVersion).where(ContentVersion.kind == "passage"))
    passage.status = "approved"
    db.commit()
    started = client.post(
        "/api/reading/sessions",
        json={"passage_id": passage.canonical_id, "mode": "learning"},
        headers=headers,
    ).json()
    client.post(f"/api/reading/sessions/{started['id']}/state", json={"action": "pause"}, headers=headers)
    before = client.get("/api/wallet").json()
    dashboard = client.get("/api/dashboard").json()
    assert dashboard["next_activity"]["kind"] == "reading_session"
    assert dashboard["next_activity"]["resource_id"] == started["id"]
    assert len(dashboard["alternatives"]) <= 2
    assert client.get("/api/wallet").json()["balance"] == before["balance"]
    passage.status = "retired"
    db.commit()
    guarded = client.post(
        f"/api/reading/sessions/{started['id']}/state",
        headers=headers,
        json={"action": "resume", "expected_current_version": passage.version},
    )
    assert guarded.status_code == 409
    assert (
        client.post(
            f"/api/reading/sessions/{started['id']}/state", headers=headers, json={"action": "resume"}
        ).status_code
        == 200
    )  # Existing pinned shelf resume is preserved.
    result = client.get("/api/dashboard").json()["next_activity"]
    assert not result or result["kind"] != "reading_session"


def today_passage(authenticated, db, owner, starter_id, *, audience_age=8, mode="learning"):
    from curious_relay.api_common import payload_hash
    from curious_relay.starter_packs import load_pack

    client, headers, child = prepare(authenticated, db, owner)
    profile = db.get(ChildProfile, child["id"])
    profile.modules = {"reading": True}
    profile.preferences = profile.preferences | {
        "coaches": {"reading": {"audience_age": audience_age, "mode": mode}}
    }
    db.get(Household, owner["household_id"]).timezone = "UTC"
    resource = next(row for row in load_pack("phase1", 1)["resources"] if row["id"] == starter_id)
    payload = resource["payload"] | {"strategy_version_ids": []}
    passage = ContentVersion(
        canonical_id=payload["id"],
        version=payload["version_id"],
        kind="passage",
        title=resource["title"],
        status="approved",
        household_id=owner["household_id"],
        child_id=child["id"],
        payload=payload,
        payload_hash=payload_hash(payload),
    )
    db.add(passage)
    db.commit()
    return client, headers, passage


def test_older_reading_session_completed_today_advances_recommendation(authenticated, db, owner):
    from datetime import timedelta

    from curious_relay.models.application import ReadingSession

    client, headers, passage = today_passage(authenticated, db, owner, "reading-3-narrative")
    assert client.get("/api/dashboard").json()["next_activity"]["resource_id"] == passage.canonical_id
    started = client.post(
        "/api/reading/sessions",
        headers=headers,
        json={"passage_id": passage.canonical_id, "passage_version_id": passage.version, "mode": "learning"},
    )
    assert started.status_code == 200, started.text
    session = started.json()
    db.get(ReadingSession, session["id"]).created_at = datetime.now(timezone.utc) - timedelta(days=1)
    db.commit()
    path = f"/api/reading/sessions/{session['id']}"
    for index, question in enumerate(session["questions"]):
        answer = client.post(
            path + "/answer",
            headers=headers,
            json={
                "question_id": question["id"],
                "response": question["options"][0] if index == 0 else "",
                "skip": index > 0,
            },
        )
        assert answer.status_code == 200, answer.text
    finished = client.post(path + "/finish", headers=headers)
    assert finished.json()["status"] == "completed"
    assert client.get("/api/dashboard").json()["next_activity"] is None


def test_today_pre_k_launch_records_adult_assistance_even_with_independent_default(authenticated, db, owner):
    client, headers, _ = today_passage(
        authenticated, db, owner, "reading-pk-narrative", audience_age=4, mode="independent"
    )
    activity = client.get("/api/dashboard").json()["next_activity"]
    assert activity["kind"] == "reading"
    assert activity["mode"] == "learning" and activity["read_with_adult"] is True
    started = client.post(
        "/api/reading/sessions",
        headers=headers,
        json={
            "passage_id": activity["resource_id"],
            "passage_version_id": activity["version_id"],
            "mode": activity["mode"],
            "read_with_adult": activity["read_with_adult"],
        },
    )
    assert started.status_code == 200, started.text
    session = started.json()
    choice = session["questions"][0]
    answer = client.post(
        f"/api/reading/sessions/{session['id']}/answer",
        headers=headers,
        json={"question_id": choice["id"], "response": choice["options"][0]},
    )
    assert answer.status_code == 200, answer.text
    assert answer.json()["assistance_classification"] == "assisted"
