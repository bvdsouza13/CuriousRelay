from datetime import datetime, timezone

from curious_relay.routines import due_occurrence


def test_nonexistent_dst_reminder_is_skipped():
    assert (
        due_occurrence(
            {"reminder_time": "02:30"}, "America/New_York", datetime(2026, 3, 8, 12, tzinfo=timezone.utc)
        )
        is None
    )


def test_repeated_dst_reminder_uses_first_occurrence_once():
    first = due_occurrence(
        {"reminder_time": "01:30"}, "America/New_York", datetime(2026, 11, 1, 6, 45, tzinfo=timezone.utc)
    )
    assert first["occurrence"] == "2026-11-01"
    assert first["due_at"] == datetime(2026, 11, 1, 5, 30, tzinfo=timezone.utc)


def test_reminder_not_due_before_time_or_on_excluded_weekday():
    assert (
        due_occurrence(
            {"reminder_time": "18:00"}, "America/New_York", datetime(2026, 11, 29, 15, tzinfo=timezone.utc)
        )
        is None
    )
    assert (
        due_occurrence(
            {"reminder_time": "08:00", "weekdays": [0]},
            "America/New_York",
            datetime(2026, 11, 29, 15, tzinfo=timezone.utc),
        )
        is None
    )


def test_template_preview_exact_apply_and_repeat_do_not_duplicate(authenticated, db, owner):
    from curious_relay.models.application import Item
    from sqlalchemy import select

    client, headers = authenticated
    preview = client.post("/api/caregiver/routine-templates/morning/preview", json={}, headers=headers)
    assert preview.status_code == 200, preview.text
    assert (
        client.post(
            "/api/caregiver/routine-templates/morning/apply", json={"preview_hash": "stale"}, headers=headers
        ).status_code
        == 409
    )
    data = {"preview_hash": preview.json()["preview_hash"]}
    first = client.post("/api/caregiver/routine-templates/morning/apply", json=data, headers=headers)
    second = client.post("/api/caregiver/routine-templates/morning/apply", json=data, headers=headers)
    assert first.status_code == second.status_code == 200
    assert len(list(db.scalars(select(Item).where(Item.kind == "routine")))) == 2


def test_bad_schedule_and_internal_grant_edits_rejected(authenticated, db, owner):
    from curious_relay.models.application import Item

    client, headers = authenticated
    result = client.post(
        "/api/caregiver/items",
        json={"kind": "routine", "title": "Test", "payload": {"reminder_time": "garbage"}},
        headers=headers,
    )
    assert result.status_code == 422
    grant = Item(
        household_id=owner["household_id"], kind="catalog_indexing_grant", title="Protected", payload={}
    )
    db.add(grant)
    db.commit()
    assert (
        client.patch(
            f"/api/caregiver/items/{grant.id}", json={"title": "Changed"}, headers=headers
        ).status_code
        == 403
    )
