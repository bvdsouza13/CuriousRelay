from copy import deepcopy

from curious_relay.models.application import ContentVersion, Item, ReadingSession
from sqlalchemy import func, select
from test_journeys import prepare


def author(client, headers, kind, title, payload, **version):
    return client.post(
        "/api/caregiver/catalog",
        headers=headers,
        json={"kind": kind, "title": title, "payload": payload, **version},
    )


def approve(client, headers, row):
    result = client.post(
        f"/api/caregiver/catalog/{row['id']}/publish",
        headers=headers,
        json={
            "payload_hash": row["payload_hash"],
            "decision": "approved",
            "reason": "Reviewed exact content",
        },
    )
    assert result.status_code == 200, result.text


def child_session(client, headers, profile):
    assert (
        client.post("/api/auth/child", headers=headers, json={"child_id": profile["id"]}).status_code == 200
    )


def start(client, headers, passage_id, **options):
    result = client.post("/api/reading/sessions", headers=headers, json={"passage_id": passage_id, **options})
    assert result.status_code == 200, result.text
    session = result.json()
    return session, f"/api/reading/sessions/{session['id']}"


def test_legacy_session_and_grade_filter(authenticated, db, owner, credentials):
    client, headers, profile = prepare(authenticated, db, owner)
    shelf = client.get("/api/reading/passages").json()["items"]
    old = shelf[0]
    assert client.get("/api/reading/passages?grade=12").json()["items"] == []
    assert client.get("/api/reading/passages?grade=13").status_code == 422
    session, path = start(client, headers, old["id"])
    assert client.post(path + "/state", headers=headers, json={"action": "pause"}).status_code == 200

    assert client.post("/api/auth/reauth", headers=headers, json=credentials).status_code == 200
    previous = db.scalar(select(ContentVersion).where(ContentVersion.version == old["version_id"]))
    payload = deepcopy(previous.payload)
    db.commit()
    payload.update(grade_min="12", grade_max="11", challenge=2)
    version = {"canonical_id": previous.canonical_id, "base_version_id": previous.id}
    assert author(client, headers, "passage", "Reversed grades", payload, **version).status_code == 422
    payload.update(grade_min="11", grade_max="12")
    response = author(client, headers, "passage", "Senior reading", payload, **version)
    assert response.status_code == 201, response.text
    approved = response.json()
    approve(client, headers, approved)
    child_session(client, headers, profile)

    assert client.get("/api/reading/passages?grade=K").json()["items"] == []
    assert client.get("/api/reading/passages?grade=12&challenge=1").json()["items"] == []
    matched = client.get("/api/reading/passages?grade=12&challenge=2").json()["items"]
    assert [r["version_id"] for r in matched] == [approved["version"]]
    assert matched[0]["grade_min"] == "11" and matched[0]["grade_max"] == "12"
    resumed = client.post(path + "/state", headers=headers, json={"action": "resume"})
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["passage"]["version_id"] == old["version_id"]
    assert resumed.json()["passage"]["grade_min"] is None
    assert resumed.json()["questions"] == session["questions"]


def test_private_assessment_fields_not_exposed(authenticated, db, owner):
    client, headers, _ = prepare(authenticated, db, owner)
    shelf = client.get("/api/reading/passages")
    session, path = start(client, headers, shelf.json()["items"][0]["id"], mode="independent")
    assert not session["strategies"]
    for content in (shelf.text, client.get(path).text):
        for field in ("acceptable_answers", "rubric", "evidence_locations", "hints"):
            assert f'"{field}"' not in content
    assert all(not q["permitted_visual_ids"] for q in session["questions"])


def test_learning_strategy_records_assistance_and_independent_check_cannot_open_it(
    authenticated, db, owner, credentials
):
    client, headers, profile = prepare(authenticated, db, owner)
    assert client.post("/api/auth/reauth", headers=headers, json=credentials).status_code == 200
    passage = db.scalar(select(ContentVersion).where(ContentVersion.kind == "passage"))
    payload = deepcopy(passage.payload)
    db.commit()
    skill = payload["questions"][0]["skill"]
    strategy = author(
        client,
        headers,
        "reading_strategy",
        "Look for clues",
        {
            "domain": "reading",
            "stage": "before",
            "guidance": "Read the heading and notice words that signal the topic.",
            "skills": [skill],
            "usage_basis": "original",
            "organizer_type": "prediction",
            "organizer_prompts": ["What do you notice?", "What might the text explain?"],
        },
    )
    assert strategy.status_code == 201, strategy.text
    approve(client, headers, strategy.json())
    payload["strategy_version_ids"] = [strategy.json()["version"]]
    missing = deepcopy(payload)
    missing["strategy_version_ids"] = ["foreign-strategy"]
    assert author(client, headers, "passage", "Missing strategy", missing).status_code == 422
    passage_response = author(client, headers, "passage", "Passage with supports", payload)
    assert passage_response.status_code == 201, passage_response.text
    reviewed_passage = passage_response.json()
    approve(client, headers, reviewed_passage)
    child_session(client, headers, profile)

    independent, path = start(client, headers, reviewed_passage["canonical_id"], mode="independent")
    route = "/strategies/" + strategy.json()["version"]
    assert independent["strategies"] == []
    assert client.post(path + route, headers=headers).status_code == 403

    learning, path = start(client, headers, reviewed_passage["canonical_id"])
    assert learning["strategies"][0]["stage"] == "before"
    assert "guidance" not in learning["strategies"][0]
    assert not learning["assistance"]
    opened = client.post(path + route, headers=headers)
    assert opened.status_code == 200, opened.text
    assert opened.json()["organizer_prompts"] == ["What do you notice?", "What might the text explain?"]
    events = client.get(path + "/events").json()["items"]
    assert any(
        event["event"] == "reading_strategy" and event["asset_version"] == strategy.json()["version"]
        for event in events
    )
    question_id = learning["questions"][0]["id"]
    assert client.get(path).json()["assistance"][question_id]["kind"] == "reading_strategy"


def test_ixl_open_not_assessment(authenticated, db, owner, credentials):
    client, headers, profile = prepare(authenticated, db, owner)
    assert client.post("/api/auth/reauth", headers=headers, json=credentials).status_code == 200
    payload = {
        "provider": "ixl",
        "url": "https://www.ixl.com/ela/grade-1",
        "grade_min": "1",
        "grade_max": "1",
        "skills": ["recall"],
        "access_note": "Some practice may require an IXL account.",
        "reviewed_date": "2026-12-01",
        "review_status": "reviewed",
    }
    for unsafe_url in ("http://www.ixl.com/ela/grade-1", "https://www.ixl.com.attacker.test/"):
        assert (
            author(
                client, headers, "external_resource", "Invalid link", {**payload, "url": unsafe_url}
            ).status_code
            == 422
        )
    response = author(client, headers, "external_resource", "First-grade IXL", payload)
    assert response.status_code == 201, response.text
    row = response.json()
    assert client.get("/api/coaches/reading/external-resources").json()["items"] == []
    approve(client, headers, row)
    child_session(client, headers, profile)
    assert client.get("/api/coaches/reading/external-resources?grade=K").json()["items"] == []
    items = client.get("/api/coaches/reading/external-resources?grade=1&skill=recall").json()["items"]
    assert len(items) == 1
    assert items[0]["provider"] == "ixl" and items[0]["access_note"] == payload["access_note"]
    before = client.get("/api/wallet").json()
    link = client.get(
        f"/api/coaches/reading/external-resources/{row['version']}/open", follow_redirects=False
    )
    assert link.status_code == 303 and link.headers["location"] == payload["url"]
    assert link.headers["referrer-policy"] == "no-referrer"
    assert client.get("/api/wallet").json() == before
    assert db.scalar(select(func.count()).select_from(ReadingSession)) == 0
    assert db.scalar(select(func.count()).select_from(Item).where(Item.kind == "learning_event")) == 0


def test_coverage_counts_only_applicable_passages_and_children_see_only_approved(
    authenticated, db, owner, credentials
):
    client, headers, profile = prepare(authenticated, db, owner)
    assert client.post("/api/auth/reauth", headers=headers, json=credentials).status_code == 200
    passage = db.scalar(select(ContentVersion).where(ContentVersion.kind == "passage"))
    payload = deepcopy(passage.payload)
    db.commit()
    first_skill = payload["questions"][0]["skill"]
    payload["grade_min"], payload["grade_max"] = "K", "1"
    reviewed = author(client, headers, "passage", "K and 1 shelf", payload)
    assert reviewed.status_code == 201, reviewed.text
    approve(client, headers, reviewed.json())
    draft = author(client, headers, "passage", "Draft K and 1 shelf", payload)
    assert draft.status_code == 201, draft.text

    path = "/api/coaches/reading/coverage"
    result = client.get(path)
    assert result.status_code == 200, result.text
    rows = {row["grade"]: row for row in result.json()["grades"]}
    assert list(rows) == ["PK", "K", *[str(grade) for grade in range(1, 13)]]
    for grade in ("1", "K"):
        assert rows[grade]["approved"] == 1 and rows[grade]["draft"] == 1
        assert rows[grade]["skills"][first_skill] == {"approved": 1, "draft": 1}
    assert rows["12"]["approved"] == rows["12"]["draft"] == 0
    assert result.json()["unclassified"]["draft"] > 0

    child_session(client, headers, profile)
    child_coverage = client.get(path)
    assert child_coverage.status_code == 200, child_coverage.text
    assert '"draft"' not in child_coverage.text
    rows = {row["grade"]: row for row in child_coverage.json()["grades"]}
    assert rows["K"]["approved"] == 1
    assert rows["K"]["skills"][first_skill] == {"approved": 1}


def test_reading_with_an_adult_records_support_before_any_answer(authenticated, db, owner):
    client, headers, _ = prepare(authenticated, db, owner)
    passage = client.get("/api/reading/passages").json()["items"][0]
    session, path = start(client, headers, passage["id"], read_with_adult=True)
    assert all(session["assistance"][q["id"]]["kind"] == "read_aloud" for q in session["questions"])
    question = session["questions"][0]
    response = (
        question["options"]
        if question["type"] == "sequence"
        else (question["options"][0] if question["type"] == "choice" else "My response")
    )
    result = client.post(
        path + "/answer", headers=headers, json={"question_id": question["id"], "response": response}
    )
    assert result.status_code == 200, result.text
    assert result.json()["assistance_classification"] == "assisted"
