from concurrent.futures import ThreadPoolExecutor

from curious_relay.models.application import Ledger, Wallet
from curious_relay.models.identity import Household
from curious_relay.rewards import award
from curious_relay.seed import seed_household
from sqlalchemy import select
from sqlalchemy.orm import Session


def prepare(authenticated, db, owner):
    client, headers = authenticated
    seed_household(db, db.get(Household, owner["household_id"]))
    response = client.post(
        "/api/children", json={"display_name": "Sky", "age_range": "8–10"}, headers=headers
    )
    assert response.status_code == 201, response.text
    profile = response.json()
    selected = client.post("/api/auth/child", json={"child_id": profile["id"]}, headers=headers)
    assert selected.status_code == 200, selected.text
    return client, headers, profile


def test_reading_keys_are_private_and_deliberate_finish_awards_once(authenticated, db, owner):
    client, headers, profile = prepare(authenticated, db, owner)
    listing = client.get("/api/reading/passages")
    assert listing.status_code == 200, listing.text
    assert "acceptable_answers" not in listing.text and "rubric" not in listing.text
    passage = listing.json()["items"][0]
    response = client.post(
        "/api/reading/sessions", json={"passage_id": passage["id"], "mode": "independent"}, headers=headers
    )
    assert response.status_code == 200, response.text
    assert "acceptable_answers" not in response.text and "rubric" not in response.text
    session = response.json()
    assert (
        client.post(f"/api/reading/sessions/{session['id']}/finish", json={}, headers=headers).status_code
        == 409
    )
    for i, q in enumerate(session["questions"]):
        answer = q.get("options", [""])[0] if q.get("options") else "My retelling of the passage."
        if q["type"] == "sequence":
            answer = q["options"]
        result = client.post(
            f"/api/reading/sessions/{session['id']}/answer",
            json={"question_id": q["id"], "response": answer, "skip": i > 0},
            headers=headers,
        )
        assert result.status_code == 200, result.text
    finished = client.post(f"/api/reading/sessions/{session['id']}/finish", json={}, headers=headers)
    assert finished.status_code == 200, finished.text
    assert finished.json()["awarded_points"] == 5
    assert (
        client.post(f"/api/reading/sessions/{session['id']}/finish", json={}, headers=headers).json()[
            "awarded_points"
        ]
        == 0
    )
    assert client.get("/api/wallet").json()["balance"] == 5


def test_soccer_requires_real_caregiver_confirmation(authenticated, db, owner, credentials):
    client, headers, profile = prepare(authenticated, db, owner)
    selected = client.post(
        "/api/soccer/select",
        json={
            "target_skill": "close_control",
            "minutes": 20,
            "participants": 1,
            "equipment": ["ball", "cones"],
            "location": "outdoor",
            "space_m2": 100,
            "age": 9,
            "difficulty": 5,
        },
        headers=headers,
    )
    assert selected.status_code == 200, selected.text
    drill = selected.json()["eligible"][0]
    practice = client.post(
        "/api/soccer/practices",
        json={
            "drill_id": drill["id"],
            "drill_version": drill["version"],
            "duration_minutes": 10,
            "request_key": "practice-1",
        },
        headers=headers,
    )
    assert practice.status_code == 200, practice.text
    id = practice.json()["id"]
    assert client.get("/api/wallet").json()["balance"] == 0
    assert client.post(f"/api/caregiver/practices/{id}/confirm", json={}, headers=headers).status_code == 403
    assert client.post("/api/auth/reauth", json=credentials, headers=headers).status_code == 200
    confirmation = client.post(f"/api/caregiver/practices/{id}/confirm", json={}, headers=headers)
    assert confirmation.status_code == 200, confirmation.text
    assert confirmation.json()["awarded_points"] == 5
    assert (
        client.post(f"/api/caregiver/practices/{id}/confirm", json={}, headers=headers).json()[
            "awarded_points"
        ]
        == 0
    )


def test_journal_explicit_save_revision_and_sibling_isolation(authenticated, db, owner, credentials):
    client, headers, profile = prepare(authenticated, db, owner)
    r = client.post(
        "/api/journal/drafts", json={"prompt_id": "best", "text": "My own words."}, headers=headers
    )
    assert r.status_code == 200, r.text
    draft = r.json()
    assert client.get("/api/journal").json()["entries"] == []
    edited = client.patch(
        f"/api/journal/drafts/{draft['id']}",
        json={"revision": 1, "text": "My corrected words."},
        headers=headers,
    )
    assert edited.status_code == 200, edited.text
    assert (
        client.post(
            f"/api/journal/drafts/{draft['id']}/save", json={"revision": 1, "text": "Old"}, headers=headers
        ).status_code
        == 409
    )
    saved = client.post(
        f"/api/journal/drafts/{draft['id']}/save",
        json={"revision": 2, "text": "My corrected words."},
        headers=headers,
    )
    assert saved.status_code == 200, saved.text
    assert client.get("/api/journal").json()["entries"][0]["text"] == "My corrected words."
    client.post("/api/auth/reauth", json=credentials, headers=headers)
    sibling = client.post("/api/children", json={"display_name": "River"}, headers=headers).json()
    client.post("/api/auth/child", json={"child_id": sibling["id"]}, headers=headers)
    assert client.get(f"/api/journal/drafts/{draft['id']}").status_code == 404
    assert client.get("/api/journal").json()["entries"] == []


def test_authorized_captions_need_exact_review_and_untimed_text_stays_untimed(authenticated):
    client, headers = authenticated
    response = client.post(
        "/api/caregiver/lessons/import",
        data={
            "title": "Original lesson",
            "rights_basis": "I authored this instructional text.",
            "format": "txt",
            "duration_ms": "10000",
        },
        files={"file": ("lesson.txt", b"Pass gently to your partner.", "text/plain")},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    lesson = response.json()
    assert lesson["cues"] == [] and lesson["transcript_status"] == "unsynchronized"
    review = client.get("/api/caregiver/review").json()["items"][0]
    assert (
        client.post(
            f"/api/caregiver/review/{review['id']}/approve",
            json={"payload_hash": "incorrect"},
            headers=headers,
        ).status_code
        == 409
    )
    approved = client.post(
        f"/api/caregiver/review/{review['id']}/approve",
        json={"payload_hash": review["payload_hash"]},
        headers=headers,
    )
    assert approved.status_code == 200, approved.text


def test_concurrent_award_has_one_canonical_ledger_entry(authenticated, db, owner, app):
    client, headers = authenticated
    profile = client.post("/api/children", json={"display_name": "Concurrent"}, headers=headers).json()

    def attempt(_):
        with Session(app.state.engine) as other:
            result = award(other, owner["household_id"], profile["id"], "same-completion", 5, "Participation")
            other.commit()
            return result

    with ThreadPoolExecutor(max_workers=5) as pool:
        assert sum(pool.map(attempt, range(10))) == 5
    assert len(list(db.scalars(select(Ledger).where(Ledger.child_id == profile["id"])))) == 1
    assert db.scalar(select(Wallet).where(Wallet.child_id == profile["id"])).balance == 5


def test_caregiver_point_correction_is_idempotent_and_append_only(authenticated, db, owner):
    client, headers = authenticated
    profile = client.post("/api/children", json={"display_name": "Points"}, headers=headers).json()
    body = {"child_id": profile["id"], "amount": 10, "reason": "Correct a missed entry", "request_key": "one"}
    assert (
        client.post("/api/caregiver/wallet/corrections", json=body, headers=headers).json()["balance"] == 10
    )
    assert (
        client.post("/api/caregiver/wallet/corrections", json=body, headers=headers).json()["balance"] == 10
    )
    assert (
        client.post(
            "/api/caregiver/wallet/corrections",
            json={**body, "amount": -11, "request_key": "two"},
            headers=headers,
        ).status_code
        == 409
    )
    assert len(list(db.scalars(select(Ledger).where(Ledger.child_id == profile["id"])))) == 1
