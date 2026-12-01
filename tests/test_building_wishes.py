"""Approved building content and wish detail review preserve reward decisions."""

from io import BytesIO

import pytest
from curious_relay.api_common import payload_hash
from curious_relay.lifecycle import collect_scope
from curious_relay.models.application import ContentVersion, Media, RewardRequest
from PIL import Image
from sqlalchemy import select


def open_profile(client, headers, label):
    response = client.post("/api/children", headers=headers, json={"display_name": label})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def enter(client, headers, child_id):
    assert client.post("/api/auth/child", headers=headers, json={"child_id": child_id}).status_code == 200


def leave(client, headers, credentials):
    assert client.post("/api/auth/reauth", headers=headers, json=credentials).status_code == 200


def add_wish(client, headers, **fields):
    return client.post("/api/wishlist", headers=headers, json={"title": "Space rover", **fields})


@pytest.mark.parametrize(
    "url",
    [
        "http://shop.example/rover",
        "javascript:alert(1)",
        "https://shop.example@elsewhere.example/rover",
        "https://",
        "https://shop.example\\@elsewhere.example/rover",
    ],
)
def test_product_reference_requires_plain_https(authenticated, url):
    client, headers = authenticated
    enter(client, headers, open_profile(client, headers, "Builder"))
    assert add_wish(client, headers, product_url=url).status_code == 422


def test_material_edit_keeps_link_and_reserved_points_while_details_wait_for_review(
    authenticated, credentials, db
):
    client, headers = authenticated
    child_id = open_profile(client, headers, "Builder")
    reward = client.post(
        "/api/caregiver/items",
        headers=headers,
        json={"kind": "reward", "title": "Build together", "child_id": child_id, "payload": {"points": 6}},
    ).json()
    assert (
        client.post(
            "/api/caregiver/wallet/corrections",
            headers=headers,
            json={
                "child_id": child_id,
                "amount": 16,
                "reason": "Fixture points",
                "request_key": "build-fixture",
            },
        ).status_code
        == 200
    )
    enter(client, headers, child_id)
    wish = add_wish(client, headers, category="space", product_url="https://shop.example/first").json()
    path = f"/api/wishlist/{wish['id']}"
    approval = f"/api/caregiver/wishlist/{wish['id']}/approve"
    leave(client, headers, credentials)
    approved = client.post(
        approval,
        headers=headers,
        json={"reward_id": reward["id"], "revision": wish["revision"]},
    )
    assert approved.status_code == 200, approved.text
    enter(client, headers, child_id)
    first = client.post(f"{path}/request", headers=headers, json={"request_key": "wish-reserve"})
    assert first.status_code == 200, first.text
    retry = client.post(f"{path}/request", headers=headers, json={"request_key": "wish-reserve"})
    assert retry.json() == first.json()
    double = client.post(f"{path}/request", headers=headers, json={"request_key": "same-wish-new-key"})
    assert double.status_code == 409
    notes = client.patch(path, headers=headers, json={"title": "Space rover", "notes": "After school"})
    assert notes.json()["status"] == "approved"
    assert notes.json()["product_url"] == "https://shop.example/first"
    edited = client.patch(
        path, headers=headers, json={"title": "Space rover", "product_url": "https://shop.example/another"}
    )
    assert edited.status_code == 200, edited.text
    changed = edited.json()
    assert changed["status"] == "awaiting_review"
    assert changed["reward_id"] is None
    assert changed["linked_reward_id"] == reward["id"]
    assert changed["reward_target"] == {"title": "Build together", "points": 6}
    assert (
        client.post(f"{path}/request", headers=headers, json={"request_key": "next-reserve"}).status_code
        == 409
    )
    wallet = client.get("/api/wallet").json()
    assert wallet["available"] == 10 and wallet["reserved"] == 6
    [reservation] = list(db.scalars(select(RewardRequest)))
    assert reservation.title == "Build together" and reservation.points == 6
    leave(client, headers, credentials)
    stale = client.post(
        approval, headers=headers, json={"reward_id": reward["id"], "revision": wish["revision"]}
    )
    assert stale.status_code == 409


def test_sanitized_wish_image_is_scoped_and_removed_with_wish(authenticated, credentials, db, owner):
    client, headers = authenticated
    child_id = open_profile(client, headers, "Builder")
    sibling = open_profile(client, headers, "Sibling")
    reward = client.post(
        "/api/caregiver/items",
        headers=headers,
        json={"kind": "reward", "title": "Sketch a rover", "child_id": child_id, "payload": {"points": 5}},
    ).json()
    enter(client, headers, child_id)
    wish = add_wish(client, headers, category="space").json()
    path = f"/api/wishlist/{wish['id']}"
    illustration = f"{path}/illustration"
    png = BytesIO()
    Image.new("RGB", (20, 10), "orange").save(png, format="PNG")
    uploaded = client.post(
        illustration,
        headers=headers,
        data={"consent": "true"},
        files={
            "file": ("rover.png", png.getvalue(), "image/png"),
        },
    )
    assert uploaded.status_code == 200, uploaded.text
    rev = uploaded.json()
    image_id = rev["illustration_asset_id"]
    assert client.get(illustration).status_code == 404
    scope = {"type": "profile", "id": child_id}
    rows = collect_scope(db, owner["household_id"], scope, "export")
    assert image_id in {media.id for media in rows["media"]}
    assert wish["id"] in {item.id for item in rows["items"]}
    leave(client, headers, credentials)
    assert client.get(illustration).headers["content-type"] == "image/png"
    assert client.get(f"/api/media/{image_id}").status_code == 404
    approved = client.post(
        f"/api/caregiver/wishlist/{wish['id']}/approve",
        headers=headers,
        json={"reward_id": reward["id"], "revision": rev["revision"]},
    )
    assert approved.status_code == 200, approved.text
    enter(client, headers, sibling)
    assert client.get(illustration).status_code == 404
    assert add_wish(client, headers, illustration_asset_id=image_id).status_code == 422
    leave(client, headers, credentials)
    enter(client, headers, child_id)
    assert client.get(illustration).headers["content-type"] == "image/png"
    assert client.delete(path, headers=headers).status_code == 200
    assert client.get(illustration).status_code == 404
    db.expire_all()
    assert db.get(Media, image_id).deleted_at is not None
    assert wish["id"] not in {
        item.id for item in collect_scope(db, owner["household_id"], scope, "export")["items"]
    }


def test_building_collection_contains_only_local_approved_projects(authenticated, db, owner):
    client, headers = authenticated
    household_id = owner["household_id"]
    for category, status in [("space", "approved"), ("robots", "pending_review")]:
        payload = {
            "category": category,
            "materials": ["scrap paper"],
            "steps": ["Fold three landing legs."],
            "illustration": "/building/lander.png",
            "illustration_alt": "Three folded paper legs",
            "usage_basis": "Original family practice",
        }
        db.add(
            ContentVersion(
                household_id=household_id,
                canonical_id=f"build-{category}",
                version="fixture-v1",
                kind="building_project",
                title=f"Build in {category}",
                status=status,
                payload=payload,
                payload_hash=payload_hash(payload),
            )
        )
    db.commit()
    enter(client, headers, open_profile(client, headers, "Builder"))
    response = client.get("/api/building/projects?category=space")
    assert response.status_code == 200, response.text
    [project] = response.json()["projects"]
    assert project["steps"] == ["Fold three landing legs."]
    assert project["illustration"] == "/building/lander.png"
    assert "usage_basis" not in project
    assert client.get("/api/building/projects?category=robots").json()["projects"] == []
