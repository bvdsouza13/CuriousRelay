from datetime import datetime, timezone

from curious_relay.models.application import Draft, JournalEntry
from curious_relay.models.identity import Household
from test_journeys import prepare


def add_entry(db, household, child, instant, text="A saved thought"):
    draft = Draft(household_id=household, child_id=child, prompt_id="best", text=text, status="saved")
    db.add(draft)
    db.flush()
    entry = JournalEntry(
        household_id=household,
        child_id=child,
        draft_id=draft.id,
        prompt_id="best",
        text=text,
        created_at=instant,
    )
    db.add(entry)
    db.flush()
    return entry


def test_week_counts_all_entries_and_local_boundaries(authenticated, db, owner):
    client, _, profile = prepare(authenticated, db, owner)
    db.get(Household, owner["household_id"]).timezone = "America/New_York"
    # 04:30 UTC Monday remains Sunday locally (after the fall DST change).
    boundary = add_entry(
        db, owner["household_id"], profile["id"], datetime(2026, 11, 2, 4, 30, tzinfo=timezone.utc)
    )
    monday = add_entry(
        db, owner["household_id"], profile["id"], datetime(2026, 11, 2, 6, tzinfo=timezone.utc)
    )
    for _ in range(105):
        add_entry(db, owner["household_id"], profile["id"], datetime(2026, 11, 3, 18, tzinfo=timezone.utc))
    db.commit()
    result = client.get("/api/journal/week?week_start=2026-11-04")
    assert result.status_code == 200, result.text
    week = result.json()
    assert week["week_start"] == "2026-11-02"
    assert week["count"] == 2 and week["previous_week_count"] == 1
    assert week["days"][0]["entry_ids"] == [monday.id]
    assert week["days"][1]["entry_count"] == 105
    assert week["highlights"] == []
    db.get(Household, owner["household_id"]).timezone = "UTC"
    db.commit()
    changed = client.get("/api/journal/week?week_start=2026-11-04").json()
    assert changed["timezone"] == "UTC"
    assert changed["count"] == 2 and changed["previous_week_count"] == 0
    assert changed["days"][0]["entry_ids"] == [boundary.id, monday.id]


def test_highlights_are_explicit_idempotent_and_scoped(authenticated, db, owner, credentials):
    client, headers, profile = prepare(authenticated, db, owner)
    entry = add_entry(
        db, owner["household_id"], profile["id"], datetime(2026, 12, 1, 18, tzinfo=timezone.utc)
    )
    db.commit()
    for _ in range(2):
        saved = client.post("/api/journal/highlights", json={"entry_id": entry.id}, headers=headers)
        assert saved.status_code == 200, saved.text
    week = client.get("/api/journal/week?week_start=2026-11-30").json()
    assert len(week["highlights"]) == 1
    highlight_id = week["highlights"][0]["id"]
    client.post("/api/auth/reauth", json=credentials, headers=headers)
    sibling = client.post("/api/children", json={"display_name": "Sibling"}, headers=headers).json()
    client.post("/api/auth/child", json={"child_id": sibling["id"]}, headers=headers)
    assert (
        client.post("/api/journal/highlights", json={"entry_id": entry.id}, headers=headers).status_code
        == 404
    )
    assert client.delete(f"/api/journal/highlights/{highlight_id}", headers=headers).status_code == 404
    assert client.get("/api/journal/week?week_start=2026-11-30").json()["count"] == 0


def test_guided_day_resumes_drafts_and_save_retries(authenticated, db, owner):
    client, headers, _ = prepare(authenticated, db, owner)
    first = client.post("/api/journal/day/start", json={}, headers=headers)
    assert first.status_code == 200, first.text
    day = first.json()
    assert len(day["sections"]) == 3
    draft = day["sections"][0]["draft"]
    body = {"revision": draft["revision"], "text": "I made a bridge."}
    first_saved = client.post(f"/api/journal/drafts/{draft['id']}/save", json=body, headers=headers)
    retry = client.post(f"/api/journal/drafts/{draft['id']}/save", json=body, headers=headers)
    assert first_saved.json()["id"] == retry.json()["id"]
    resumed = client.post("/api/journal/day/start", json={}, headers=headers).json()
    assert resumed["id"] == day["id"]
    assert resumed["sections"][0]["entry"]["text"] == "I made a bridge."
    assert resumed["sections"][1]["draft"]["id"] == day["sections"][1]["draft"]["id"]
    assert resumed["sections"][1]["entry"] is None


def test_extreme_week_dates_are_rejected(authenticated, db, owner):
    client, _, _ = prepare(authenticated, db, owner)
    for day in ("0001-01-01", "9999-12-31"):
        response = client.get(f"/api/journal/week?week_start={day}")
        assert response.status_code == 422


def test_deleting_a_saved_entry_removes_its_highlight_record(authenticated, db, owner, credentials):
    from curious_relay.models.application import Item

    client, headers, profile = prepare(authenticated, db, owner)
    entry = add_entry(db, owner["household_id"], profile["id"], datetime(2026, 12, 1, tzinfo=timezone.utc))
    db.commit()
    highlight = client.post("/api/journal/highlights", json={"entry_id": entry.id}, headers=headers)
    assert highlight.status_code == 200
    assert client.post("/api/auth/reauth", json=credentials, headers=headers).status_code == 200
    deleted = client.delete(f"/api/caregiver/journals/{entry.id}", headers=headers)
    assert deleted.status_code == 200, deleted.text
    assert db.get(Item, highlight.json()["id"]) is None


def test_waiting_highlight_request_cannot_recreate_reference_to_deleted_entry(authenticated, app, db, owner):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    import pytest
    from curious_relay.models.application import Item
    from sqlalchemy import event, select

    client, headers, profile = prepare(authenticated, db, owner)
    entry = add_entry(db, owner["household_id"], profile["id"], datetime(2026, 12, 1, tzinfo=timezone.utc))
    db.commit()
    entry_id = entry.id
    deleting = db.scalar(select(JournalEntry).where(JournalEntry.id == entry_id).with_for_update())
    attempted = Event()

    def observe_lookup(conn, cursor, statement, parameters, context, executemany):
        if "FROM journal_entries" in statement:
            attempted.set()

    event.listen(app.state.engine, "before_cursor_execute", observe_lookup)
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(
                client.post, "/api/journal/highlights", json={"entry_id": entry_id}, headers=headers
            )
            try:
                assert attempted.wait(5)
                with pytest.raises(TimeoutError):
                    pending.result(timeout=0.4)
            finally:
                db.delete(deleting)
                db.commit()
            response = pending.result(timeout=5)
        assert response.status_code == 404
        assert not list(db.scalars(select(Item).where(Item.kind == "journal_highlight")))
    finally:
        event.remove(app.state.engine, "before_cursor_execute", observe_lookup)
