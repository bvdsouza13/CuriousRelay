def test_feature_rollback_preserves_original_flows(authenticated, app, db, owner):
    from curious_relay.models.application import Item
    from test_journeys import prepare

    client, headers, profile = prepare(authenticated, db, owner)
    guided = client.post("/api/journal/day/start", headers=headers, json={})
    assert guided.status_code == 200, guided.text
    record = guided.json()["id"]
    for feature in ("guided_journal", "starter_setup", "social_practice", "video_library"):
        setattr(app.state.settings, feature + "_enabled", False)
    assert not any(client.get("/api/features").json()["features"].values())
    for path in ("/api/journal/week", "/api/social/stories", "/api/coaches/soccer/videos"):
        assert client.get(path).status_code == 404
    assert client.get("/api/journal").status_code == 200
    assert client.get("/api/reading/passages").status_code == 200
    assert db.get(Item, record).status == "active"
    app.state.settings.guided_journal_enabled = True
    assert client.post("/api/journal/day/start", headers=headers, json={}).json()["id"] == record
