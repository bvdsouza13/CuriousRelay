from test_journeys import prepare


def begin(client, headers):
    passage = client.get("/api/reading/passages").json()["items"][0]
    return client.post("/api/reading/sessions", headers=headers, json={"passage_id": passage["id"]}).json()


def test_pause_resume_abandon_never_awards(authenticated, db, owner):
    client, headers, _ = prepare(authenticated, db, owner)
    session = begin(client, headers)
    path = f"/api/reading/sessions/{session['id']}"
    paused = client.post(path + "/state", headers=headers, json={"action": "pause"})
    assert paused.status_code == 200, paused.text
    assert paused.json()["status"] == "paused"
    assert client.get("/api/reading/sessions").json()["items"][0]["status"] == "paused"
    assert (
        client.post(
            path + "/answer",
            headers=headers,
            json={"question_id": session["questions"][0]["id"], "skip": True},
        ).status_code
        == 409
    )
    assert (
        client.post(path + "/state", headers=headers, json={"action": "resume"}).json()["status"]
        == "in_progress"
    )
    assert (
        client.post(path + "/state", headers=headers, json={"action": "abandon"}).json()["status"]
        == "abandoned"
    )
    assert client.post(path + "/state", headers=headers, json={"action": "resume"}).status_code == 409
    assert client.get("/api/wallet").json()["balance"] == 0


def test_assistance_and_exposure_history_is_append_only_and_version_pinned(authenticated, db, owner):
    client, headers, _ = prepare(authenticated, db, owner)
    session = begin(client, headers)
    path = f"/api/reading/sessions/{session['id']}"
    q = session["questions"][0]
    for _ in range(2):
        assert client.post(path + "/hint", headers=headers, json={"question_id": q["id"]}).status_code == 200
    heard = client.post(
        path + "/assistance", headers=headers, json={"question_id": q["id"], "kind": "read_aloud"}
    )
    assert heard.status_code == 200, heard.text
    value = q["options"][0] if q.get("options") else "My retelling"
    if q["type"] == "sequence":
        value = q["options"]
    for classification in ("assisted", "repeat"):
        result = client.post(
            path + "/answer", headers=headers, json={"question_id": q["id"], "response": value}
        )
        assert result.json()["assistance_classification"] == classification
    record = client.get(path).json()
    history = record["responses"][q["id"]]["history"]
    assert [h["classification"] for h in history] == ["assisted", "repeat"]
    assert history[0]["question_version"] == q["version_id"]
    assert len(record["assistance"][q["id"]]["history"]) == 3
    events = client.get(path + "/events").json()["items"]
    assert {e["event"] for e in events} >= {"passage_exposure", "hint", "read_aloud", "answer"}
    assert all(e["passage_version"] == session["passage"]["version_id"] for e in events)


def test_caregiver_defaults_and_transparent_suggestions(authenticated, db, owner, credentials):
    client, headers, profile = prepare(authenticated, db, owner)
    path = f"/api/caregiver/coach-preferences/{profile['id']}"
    prefs = {
        "reading": {"skill": "inference", "challenge": 2, "topic": "", "mode": "learning"},
        "soccer": {
            "target_skill": "close_control",
            "participants": 1,
            "minutes": 15,
            "equipment": ["ball"],
            "location": "outdoor",
            "space_m2": 100,
            "age": 9,
            "difficulty": 2,
        },
        "use_history": True,
    }
    assert client.put(path, headers=headers, json=prefs).status_code == 403
    client.post("/api/auth/reauth", headers=headers, json=credentials)
    saved = client.put(path, headers=headers, json=prefs)
    assert saved.status_code == 200, saved.text
    client.post("/api/auth/child", headers=headers, json={"child_id": profile["id"]})
    assert client.get("/api/coaches/preferences").json()["reading"]["skill"] == "inference"
    suggestions = client.get("/api/coaches/reading/next").json()
    assert suggestions["basis"] == ["caregiver_defaults", "confirmed_activity_history"]
    assert suggestions["items"] and all(x["reason"] for x in suggestions["items"])
    assert "journal" not in str(suggestions).lower()


def test_practice_correction_retains_evidence_and_points(authenticated, db, owner, credentials):
    client, headers, profile = prepare(authenticated, db, owner)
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
            "request_key": "correction-practice",
        },
    ).json()
    client.post("/api/auth/reauth", headers=headers, json=credentials)
    path = f"/api/caregiver/practices/{practice['id']}"
    assert client.post(path + "/confirm", headers=headers, json={}).json()["awarded_points"] == 5
    correction = {
        "expected_status": "confirmed",
        "status": "voided",
        "duration_minutes": 8,
        "reason": "Recorded against the wrong drill",
        "request_key": "void-one",
    }
    first = client.post(path + "/correct", headers=headers, json=correction)
    assert first.status_code == 200, first.text
    assert client.post(path + "/correct", headers=headers, json=correction).json()["id"] == first.json()["id"]
    assert client.post(path + "/confirm", headers=headers, json={}).json()["awarded_points"] == 0
    assert (
        client.get(f"/api/caregiver/progress?child_id={profile['id']}").json()["soccer"][
            "confirmed_practices"
        ]
        == 0
    )
    client.post("/api/auth/child", headers=headers, json={"child_id": profile["id"]})
    assert client.get("/api/wallet").json()["balance"] == 5
