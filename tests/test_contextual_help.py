from test_reading_curriculum import child_session
from test_social_stories import create_profile


def test_contextual_help_is_a_local_editable_phrase_and_only_approved_cards_are_visible(
    authenticated, credentials
):
    client, headers = authenticated
    profile = create_profile(client, headers)
    path = "/api/caregiver/social/support-cards"
    card = {
        "child_id": profile["id"],
        "label": "Ask for more time",
        "icon": "clock",
        "order": 2,
        "contexts": ["group work", "sports"],
        "child_wording": "Could you wait a moment?",
        "adult_wording": "Can I have more time?",
    }
    created = client.post(path, headers=headers, json=card)
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "draft"
    card_id = created.json()["id"]
    child_session(client, headers, profile)
    assert client.get("/api/social/support-cards").json()["items"] == []
    assert (
        client.post(
            "/api/social/compose-help",
            headers=headers,
            json={"support_card_id": card_id, "audience": "adult"},
        ).status_code
        == 404
    )

    assert client.post("/api/auth/reauth", headers=headers, json=credentials).status_code == 200
    edited = client.patch(path + f"/{card_id}", headers=headers, json={**card, "order": 1})
    assert edited.status_code == 200, edited.text
    assert (
        client.post(
            path + f"/{card_id}/approve",
            headers=headers,
            json={"payload_hash": created.json()["payload_hash"]},
        ).status_code
        == 409
    )
    assert (
        client.post(
            path + f"/{card_id}/approve",
            headers=headers,
            json={"payload_hash": edited.json()["payload_hash"]},
        ).status_code
        == 200
    )
    child_session(client, headers, profile)
    cards = client.get("/api/social/support-cards").json()
    assert [row["id"] for row in cards["items"]] == [card_id]
    adult = cards["trusted_adults"][0]

    action = "/api/social/compose-help"
    body = {"support_card_id": card_id, "audience": "child"}
    before = client.get("/api/communication").json()["phrases"]
    assert client.post(action, headers=headers, json=body).json()["text"] == "Could you wait a moment?"
    composed = client.post(
        action,
        headers=headers,
        json={**body, "audience": "adult", "context": "group work", "trusted_adult_id": adult["id"]},
    )
    assert composed.status_code == 200, composed.text
    assert adult["label"] in composed.json()["text"]
    assert "group work" in composed.json()["text"] and "Can I have more time?" in composed.json()["text"]
    assert client.get("/api/communication").json()["phrases"] == before
    assert client.post(action, headers=headers, json={**body, "context": "other"}).status_code == 422
    assert (
        client.post(action, headers=headers, json={**body, "trusted_adult_id": "foreign"}).status_code == 404
    )
    saved = client.post("/api/communication/phrases", headers=headers, json={"text": "Can I come back soon?"})
    assert saved.status_code == 200 and saved.json()["text"] == "Can I come back soon?"
