from test_reading_curriculum import child_session
from test_social_stories import create_profile


def test_child_relationship_references_are_scoped_and_removal_preserves_saved_text(
    authenticated, credentials
):
    client, headers = authenticated
    profile = create_profile(client, headers)
    sibling = create_profile(client, headers, "River")
    path = "/api/caregiver/social/relationships"
    created = client.post(
        path,
        headers=headers,
        json={
            "child_id": profile["id"],
            "label": "Aunt Jo",
            "relationship_label": "Aunt",
            "interests": ["gardening", "stories"],
        },
    )
    assert created.status_code == 201, created.text
    card_id = created.json()["id"]
    assert (
        client.post(
            path + f"/{card_id}/approve",
            headers=headers,
            json={"payload_hash": created.json()["payload_hash"]},
        ).status_code
        == 200
    )
    child_session(client, headers, profile)
    assert client.get("/api/social/relationships").json()["items"][0]["interests"] == ["gardening", "stories"]
    body = {"relationship_id": card_id, "text": "What did you plant this year?"}
    saved = client.post("/api/communication/phrases", headers=headers, json=body)
    assert saved.status_code == 200 and saved.json()["relationship_id"] == card_id
    phrase_id = saved.json()["id"]

    assert client.post("/api/auth/reauth", headers=headers, json=credentials).status_code == 200
    child_session(client, headers, sibling)
    assert client.get("/api/social/relationships").json()["items"] == []
    assert client.post("/api/communication/phrases", headers=headers, json=body).status_code == 404
    assert (
        client.patch(f"/api/communication/phrases/{phrase_id}", headers=headers, json=body).status_code == 404
    )

    assert client.post("/api/auth/reauth", headers=headers, json=credentials).status_code == 200
    assert client.delete(path + f"/{card_id}", headers=headers).status_code == 200
    child_session(client, headers, profile)
    assert client.get("/api/social/relationships").json()["items"] == []
    standalone = client.get("/api/communication").json()["phrases"][0]
    assert standalone["text"] == body["text"] and not standalone.get("relationship_id")
    edited = client.patch(
        f"/api/communication/phrases/{phrase_id}", headers=headers, json={"text": "How is the garden?"}
    )
    assert edited.status_code == 200 and edited.json()["text"] == "How is the garden?"
    assert client.delete(f"/api/communication/phrases/{phrase_id}", headers=headers).status_code == 200
    assert client.get("/api/communication").json()["phrases"] == []
