from curious_relay.models.application import Item
from sqlalchemy import select


def test_explicit_memory_is_scoped_correctable_and_deletable(authenticated, db, owner):
    client, headers = authenticated
    profile = client.post("/api/children", json={"display_name": "Memory learner"}, headers=headers).json()
    body = {
        "child_id": profile["id"],
        "kind": "interest",
        "value": "Robotics",
        "visibility": "child_and_caregivers",
    }
    created = client.post("/api/caregiver/memories", json=body, headers=headers)
    assert created.status_code == 200, created.text
    memory = created.json()
    assert memory["provenance"]["actor_id"] == owner["caregiver_id"]
    changed = client.patch(
        "/api/caregiver/memories/" + memory["id"],
        json={"value": "Space robots", "expected_revision": 1},
        headers=headers,
    )
    assert changed.status_code == 200, changed.text
    assert (
        client.patch(
            "/api/caregiver/memories/" + memory["id"],
            json={"value": "Stale", "expected_revision": 1},
            headers=headers,
        ).status_code
        == 409
    )
    assert client.delete("/api/caregiver/memories/" + memory["id"], headers=headers).status_code == 200
    db.expire_all()
    stored = db.scalar(select(Item).where(Item.id == memory["id"]))
    assert stored.payload == {} and stored.title == "Deleted memory"


def test_child_only_sees_own_shared_memory(authenticated, db, owner):
    client, headers = authenticated
    a = client.post("/api/children", json={"display_name": "One"}, headers=headers).json()
    b = client.post("/api/children", json={"display_name": "Two"}, headers=headers).json()
    for child_id, visibility, text in [
        (a["id"], "child_and_caregivers", "shared"),
        (a["id"], "caregivers", "private"),
        (b["id"], "child_and_caregivers", "sibling"),
    ]:
        assert (
            client.post(
                "/api/caregiver/memories",
                json={"child_id": child_id, "kind": "preference", "value": text, "visibility": visibility},
                headers=headers,
            ).status_code
            == 200
        )
    client.post("/api/auth/child", json={"child_id": a["id"]}, headers=headers)
    result = client.get("/api/memories")
    assert result.status_code == 200 and [m["value"] for m in result.json()["items"]] == ["shared"]
    assert (
        client.post(
            "/api/caregiver/memories",
            json={"child_id": a["id"], "kind": "interest", "value": "attempt"},
            headers=headers,
        ).status_code
        == 403
    )
