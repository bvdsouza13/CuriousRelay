"""Caregiver evidence is additive, version-pinned, private, and non-awarding."""

import copy

import pytest
from curious_relay.api_evidence import router


@pytest.fixture
def evidence_context(authenticated, app, db, owner, credentials):
    from curious_relay.models.identity import Household
    from curious_relay.seed import seed_household

    if "/api/caregiver/evidence" not in app.openapi()["paths"]:
        app.include_router(router, prefix="/api")
    client, headers = authenticated
    seed_household(db, db.get(Household, owner["household_id"]))
    child = client.post("/api/children", headers=headers, json={"display_name": "Evidence child"}).json()
    client.post("/api/auth/child", headers=headers, json={"child_id": child["id"]})
    passage = client.get("/api/reading/passages").json()["items"][0]
    session = client.post(
        "/api/reading/sessions", headers=headers, json={"passage_id": passage["id"], "mode": "learning"}
    ).json()
    question = session["questions"][0]
    answer = question["options"][0] if question.get("options") else "My original response"
    client.post(
        f"/api/reading/sessions/{session['id']}/answer",
        headers=headers,
        json={"question_id": question["id"], "response": answer},
    )
    session = client.get(f"/api/reading/sessions/{session['id']}").json()
    drill = client.post(
        "/api/soccer/select",
        headers=headers,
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
    ).json()["eligible"][0]
    practice = client.post(
        "/api/soccer/practices",
        headers=headers,
        json={
            "drill_id": drill["id"],
            "drill_version": drill["version"],
            "duration_minutes": 10,
            "request_key": "evidence-practice",
        },
    ).json()
    client.post("/api/auth/reauth", headers=headers, json=credentials)
    return client, headers, child, session, question, practice


def test_reading_correction_retains_original_response_and_appends_history(evidence_context):
    client, headers, child, session, question, _ = evidence_context
    original = copy.deepcopy(session["responses"])
    body = {
        "session_id": session["id"],
        "question_id": question["id"],
        "expected_passage_version": session["passage"]["version_id"],
        "expected_question_version": question["version_id"],
        "score": None,
        "reason": "Needs a careful caregiver review; do not infer correctness.",
        "request_key": "correction-one",
    }
    first = client.post("/api/caregiver/evidence/reading-corrections", headers=headers, json=body)
    assert first.status_code == 201, first.text
    again = client.post("/api/caregiver/evidence/reading-corrections", headers=headers, json=body)
    assert again.json()["id"] == first.json()["id"]
    second = client.post(
        "/api/caregiver/evidence/reading-corrections",
        headers=headers,
        json={
            **body,
            "score": 1,
            "reason": "Caregiver checked the response against the passage.",
            "request_key": "correction-two",
        },
    )
    assert second.status_code == 201
    view = client.get(f"/api/caregiver/evidence?child_id={child['id']}").json()
    current = view["reading_sessions"][0]["questions"][0]
    assert current["response"] == original[question["id"]]
    assert len(current["corrections"]) == 2
    assert current["corrections"][0]["original_response"] == original[question["id"]]
    assert "acceptable_answers" not in str(view)
    assert client.delete(
        f"/api/caregiver/evidence/reading-corrections/{first.json()['id']}", headers=headers
    ).status_code in {404, 405}


def test_stale_versions_are_rejected_and_observation_never_confirms_practice(evidence_context):
    client, headers, child, session, question, practice = evidence_context
    response = client.post(
        "/api/caregiver/evidence/reading-corrections",
        headers=headers,
        json={
            "session_id": session["id"],
            "question_id": question["id"],
            "expected_passage_version": "wrong-version",
            "expected_question_version": question["version_id"],
            "score": 1,
            "reason": "Must not apply to a different passage version.",
            "request_key": "stale",
        },
    )
    assert response.status_code == 409
    body = {
        "practice_id": practice["id"],
        "context": "Practiced in the yard with a caregiver watching.",
        "metric_name": "controlled touches",
        "metric_value": "12",
        "metric_unit": "count",
        "request_key": "observation-one",
    }
    added = client.post("/api/caregiver/evidence/observations", headers=headers, json=body)
    assert added.status_code == 201, added.text
    assert added.json()["metric"]["value"] == "12"
    invalid = client.post(
        "/api/caregiver/evidence/observations",
        headers=headers,
        json={**body, "metric_value": "NaN", "request_key": "invalid"},
    )
    assert invalid.status_code == 422
    record = client.get(f"/api/caregiver/evidence?child_id={child['id']}").json()["practices"][0]
    assert record["status"] == "pending" and len(record["observations"]) == 1


def test_child_cannot_write_caregiver_evidence(evidence_context):
    client, headers, child, _, _, practice = evidence_context
    client.post("/api/auth/child", headers=headers, json={"child_id": child["id"]})
    assert client.get(f"/api/caregiver/evidence?child_id={child['id']}").status_code == 403
    result = client.post(
        "/api/caregiver/evidence/observations",
        headers=headers,
        json={
            "practice_id": practice["id"],
            "context": "Attempt to write a caregiver-only observation.",
            "request_key": "child-forged",
        },
    )
    assert result.status_code == 403
