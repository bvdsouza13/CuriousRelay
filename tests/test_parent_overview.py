def test_overview_is_scoped_and_counts_only_returned_tasks(authenticated):
    client, _ = authenticated
    response = client.get("/api/parent/overview")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == sum(body["counts"].values()) == len(body["tasks"])
    assert client.get("/api/parent/overview?child_id=missing").status_code == 404


def test_counts_follow_grants_child_and_current_status(authenticated, db, owner):
    from curious_relay.models.application import Item, Practice
    from curious_relay.models.identity import ChildProfile, Household, Membership
    from sqlalchemy import select

    client, _ = authenticated
    home = owner["household_id"]
    other = Household(display_name="Unrelated")
    first, second = [ChildProfile(display_name=name, household_id=home) for name in ("First", "Second")]
    db.add_all([other, first, second])
    db.flush()
    db.add_all(
        [
            Item(household_id=hh, child_id=child, kind="wishlist", title=title, status="awaiting_review")
            for hh, child, title in [
                (home, first.id, "Our wish"),
                (home, second.id, "Sibling"),
                (other.id, None, "Other"),
            ]
        ]
    )
    practice = Practice(
        household_id=home,
        child_id=first.id,
        drill_id="drill",
        drill_version="v1",
        snapshot={"title": "Our drill"},
        duration_minutes=10,
        request_key="one",
    )
    db.add(practice)
    db.commit()
    scoped = "/api/parent/overview?child_id=" + first.id
    result = client.get(scoped).json()
    assert {t["title"] for t in result["tasks"]} == {"Our wish", "Our drill"}
    member = db.scalar(select(Membership).where(Membership.household_id == home))
    member.permissions = ["confirm_practice"]
    db.commit()
    result = client.get(scoped).json()
    assert result["counts"] == {"practice": 1} and result["total"] == 1
    assert client.get(scoped).json() == result
    db.refresh(practice)
    assert practice.status == "pending"
    practice.status = "confirmed"
    db.commit()
    assert client.get(scoped).json()["tasks"] == []


def test_superseded_versions_and_supporting_permissions(authenticated, db, owner):
    from datetime import timedelta

    from curious_relay.models.application import ContentVersion, Item, now
    from curious_relay.models.identity import Membership
    from sqlalchemy import select

    client, _ = authenticated
    home = owner["household_id"]
    for i in (1, 2):
        db.add(
            ContentVersion(
                household_id=home,
                kind="passage",
                canonical_id="story",
                version=str(i),
                title=f"Story {i}",
                payload={},
                payload_hash="0" * 64,
                created_at=now() + timedelta(seconds=i),
            )
        )
    db.add(Item(household_id=home, kind="project", title="Build", status="pending_review"))
    db.commit()
    url = "/api/parent/overview"
    body = client.get(url).json()
    assert {t["title"] for t in body["tasks"]} == {"Story 2", "Build"}
    supporting = next(t for t in body["tasks"] if t["kind"] == "supporting")
    assert "/parent/library/activities?" in supporting["href"] and "kind=project" in supporting["href"]
    member = db.scalar(select(Membership).where(Membership.household_id == home))
    member.permissions = ["content:approve"]
    db.commit()
    assert client.get(url).json()["counts"] == {"content": 1}
