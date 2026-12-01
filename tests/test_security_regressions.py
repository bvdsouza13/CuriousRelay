from curious_relay.models.application import Item, Job, Media
from curious_relay.models.identity import Household, Membership
from curious_relay.storage import LocalMediaStore
from sqlalchemy import select
from test_journeys import prepare


def restrict(db, owner, permissions):
    membership = db.scalar(select(Membership).where(Membership.caregiver_id == owner["caregiver_id"]))
    membership.permissions = permissions
    db.commit()


def test_caregiver_without_journal_grant_cannot_read_draft_or_recognition(
    authenticated, db, owner, credentials
):
    client, headers, profile = prepare(authenticated, db, owner)
    draft = client.post(
        "/api/journal/drafts", json={"prompt_id": "best", "text": "Private."}, headers=headers
    ).json()
    job = Job(
        household_id=owner["household_id"],
        child_id=profile["id"],
        kind="diary_transcription",
        resource_id=draft["id"],
        status="review_ready",
        result={"text": "Private recognized text."},
    )
    db.add(job)
    db.commit()
    client.post("/api/auth/reauth", json=credentials, headers=headers)
    restrict(db, owner, ["settings:manage"])
    assert client.get(f"/api/journal/drafts/{draft['id']}").status_code in {403, 409}
    assert client.get(f"/api/jobs/{job.id}").status_code == 403
    assert client.post(f"/api/jobs/{job.id}/cancel", json={}, headers=headers).status_code == 403
    assert (
        client.post("/api/auth/child", json={"child_id": profile["id"]}, headers=headers).status_code == 403
    )


def test_generic_settings_console_does_not_expose_financial_records(authenticated, db, owner):
    client, headers = authenticated
    record = Item(
        household_id=owner["household_id"],
        kind="financial_record",
        title="Private balance",
        payload={"amount": "123.45"},
    )
    content = Item(
        household_id=owner["household_id"],
        kind="game",
        title="Approved game",
        payload={"url": "https://example.com/original"},
    )
    db.add_all([record, content])
    db.commit()
    restrict(db, owner, ["settings:manage"])
    assert client.get("/api/caregiver/items?kind=financial_record").status_code == 403
    assert "Private balance" not in client.get("/api/caregiver/items").text
    assert (
        client.patch(
            f"/api/caregiver/items/{record.id}", json={"payload": {"amount": "9"}}, headers=headers
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/caregiver/items/{content.id}",
            json={"payload": {"url": "https://example.com/new"}},
            headers=headers,
        ).status_code
        == 403
    )


def test_household_disable_blocks_direct_media_and_job_access(authenticated, db, owner, settings):
    client, headers, profile = prepare(authenticated, db, owner)
    key = LocalMediaStore(settings.media_root).put(b"private")
    media = Media(
        household_id=owner["household_id"],
        child_id=profile["id"],
        key=key,
        content_type="audio/wav",
        purpose="diary",
        size=7,
        sha256="a" * 64,
    )
    job = Job(
        household_id=owner["household_id"],
        child_id=profile["id"],
        kind="diary_transcription",
        resource_id="draft",
        status="review_ready",
        result={"text": "private"},
    )
    household = db.get(Household, owner["household_id"])
    household.modules = {**household.modules, "journal": False}
    db.add_all([media, job])
    db.commit()
    assert client.get(f"/api/media/{media.id}").status_code in {403, 404}
    assert client.get(f"/api/jobs/{job.id}").status_code == 403


def test_invalid_reading_response_is_not_participation(authenticated, db, owner):
    client, headers, _ = prepare(authenticated, db, owner)
    passage = client.get("/api/reading/passages").json()["items"][0]
    session = client.post(
        "/api/reading/sessions", json={"passage_id": passage["id"], "mode": "independent"}, headers=headers
    ).json()
    question = session["questions"][0]
    response = client.post(
        f"/api/reading/sessions/{session['id']}/answer",
        json={"question_id": question["id"], "response": "    "},
        headers=headers,
    )
    assert response.status_code == 422
    current = client.get(f"/api/reading/sessions/{session['id']}").json()
    assert current["responses"] == {}


def test_overlapping_financial_files_report_existing_rows(authenticated):
    client, headers = authenticated
    header = "date,type,symbol,quantity,amount,currency\n"
    first = "2026-01-01,buy,ABC,2,10,USD\n"

    def preview(text):
        r = client.post(
            "/api/caregiver/finance/preview",
            files={"file": ("sample.csv", text.encode(), "text/csv")},
            headers=headers,
        )
        assert r.status_code == 200, r.text
        return r.json()

    initial = preview(header + first)
    result = client.post(
        "/api/caregiver/finance/import",
        json={"preview_id": initial["preview_id"], "preview_hash": initial["preview_hash"]},
        headers=headers,
    )
    assert result.status_code == 200, result.text
    overlap = preview(header + first + "2026-01-02,buy,XYZ,1,5,USD\n")
    assert [r["status"] for r in overlap["rows"]] == ["duplicate", "valid"]


def test_reading_organizer_requires_deliberate_learning_exposure(authenticated, db, owner):
    client, headers, _ = prepare(authenticated, db, owner)
    passage_id = "passage-quiet-ball"
    session = client.post(
        "/api/reading/sessions", json={"passage_id": passage_id, "mode": "learning"}, headers=headers
    ).json()
    question = next(q for q in session["questions"] if q["permitted_visual_ids"])
    asset = question["permitted_visual_ids"][0]
    path = f"/api/visuals/{asset}?session_id={session['id']}"
    assert client.get(path).status_code == 409
    assert (
        client.post(f"/api/visuals/{asset}/exposure?session_id={session['id']}", headers=headers).status_code
        == 200
    )
    current = client.get(f"/api/reading/sessions/{session['id']}").json()
    assert current["assistance"][question["id"]]["kind"] == "answer_revealing_visual"
    independent = client.post(
        "/api/reading/sessions", json={"passage_id": passage_id, "mode": "independent"}, headers=headers
    ).json()
    assert all(not q["permitted_visual_ids"] for q in independent["questions"])
    assert (
        client.post(
            f"/api/visuals/{asset}/exposure?session_id={independent['id']}", headers=headers
        ).status_code
        == 403
    )


def test_reading_selection_separates_topic_challenge_and_audience(authenticated, db, owner):
    client, _, _ = prepare(authenticated, db, owner)
    result = client.get("/api/reading/passages?skill=sequencing&topic=space&challenge=1&age=8")
    assert result.status_code == 200
    assert all(
        "space" in p["interests"] and p["challenge"] <= 1 and p["age_min"] <= 8 <= p["age_max"]
        for p in result.json()["items"]
    )
    assert client.get("/api/reading/passages?skill=invalid").status_code == 422


def test_dashboard_omits_disabled_module_data(authenticated, db, owner):
    from curious_relay.models.identity import Household

    client, _, _ = prepare(authenticated, db, owner)
    household = db.get(Household, owner["household_id"])
    household.modules = {**household.modules, "rewards": False, "soccer": False, "routines": False}
    db.commit()
    view = client.get("/api/dashboard").json()
    assert view["points"] is None and view["routines"] == [] and view["pending_confirmations"] == 0
    assert client.get("/api/wallet").status_code == 403
