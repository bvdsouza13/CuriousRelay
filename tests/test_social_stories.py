from datetime import timedelta
from io import BytesIO

import pytest
from curious_relay import lifecycle
from curious_relay.models.application import Media, now
from fastapi.testclient import TestClient
from PIL import Image
from test_lifecycle import confirm, preview, scope
from test_reading_curriculum import approve, author, child_session


def story_payload(**changes):
    return {
        "situation": "The class moved the game indoors because it started raining.",
        "example": "It can take time to get used to a different plan.",
        "choices": [
            {"id": "ask", "label": "Ask what comes next", "response": "That gives you time to get ready."},
            {"id": "pause", "label": "Take a pause", "response": "You can take a moment before deciding."},
        ],
        **changes,
    }


def create_profile(client, headers, name="Sky"):
    response = client.post("/api/children", headers=headers, json={"display_name": name})
    assert response.status_code == 201, response.text
    return response.json()


def publish_story(client, headers, title="A changed plan", **changes):
    response = author(client, headers, "social_story", title, story_payload(**changes))
    assert response.status_code == 201, response.text
    story = response.json()
    approve(client, headers, story)
    return story


def play(client, headers, story):
    response = client.post(f"/api/social/stories/{story['version']}/sessions", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def act(client, headers, session, action, **data):
    return client.patch(
        f"/api/social/sessions/{session['id']}",
        headers=headers,
        json={"revision": session["revision"], "action": action, **data},
    )


def test_story_drafts_are_private_and_approval_covers_the_exact_version(authenticated, credentials):
    client, headers = authenticated
    profile = create_profile(client, headers)
    invalid_choices = [
        {"id": "same", "label": "Ask", "response": "One"},
        {"id": "same", "label": "Pause", "response": "Two"},
    ]
    assert (
        author(client, headers, "social_story", "Invalid", story_payload(choices=invalid_choices)).status_code
        == 422
    )
    assert author(client, headers, "social_story", "Invalid", story_payload(score=1)).status_code == 422
    response = author(client, headers, "social_story", "A changed plan", story_payload())
    assert response.status_code == 201, response.text
    story = response.json()
    child_session(client, headers, profile)
    assert client.get("/api/social/stories").json()["items"] == []
    assert client.post(f"/api/social/stories/{story['version']}/sessions", headers=headers).status_code == 404

    assert client.post("/api/auth/reauth", headers=headers, json=credentials).status_code == 200
    path = f"/api/caregiver/catalog/{story['id']}/publish"
    stale = client.post(
        path,
        headers=headers,
        json={"payload_hash": "invalid", "decision": "approved", "reason": "Reviewed"},
    )
    assert stale.status_code == 409
    approve(client, headers, story)
    child_session(client, headers, profile)
    first = play(client, headers, story)
    assert first["story"]["choices"] == [
        {"id": "ask", "label": "Ask what comes next"},
        {"id": "pause", "label": "Take a pause"},
    ]
    assert first["reflection"] is None and "score" not in first
    assert play(client, headers, story)["id"] == first["id"]


def test_story_choices_require_current_revision_and_skip_does_not_award(authenticated):
    client, headers = authenticated
    profile = create_profile(client, headers)
    story = publish_story(client, headers)
    child_session(client, headers, profile)
    initial = play(client, headers, story)
    assert act(client, headers, initial, "choose", choice_id="missing").status_code == 422
    assert act(client, headers, initial, "finish").status_code == 409
    chosen = act(client, headers, initial, "choose", choice_id="ask")
    assert chosen.status_code == 200, chosen.text
    assert chosen.json()["reflection"] == "That gives you time to get ready."
    assert act(client, headers, initial, "choose", choice_id="pause").status_code == 409
    restarted = act(client, headers, chosen.json(), "restart").json()
    assert restarted["reflection"] is None and restarted["selected_choice_id"] is None
    wallet = client.get("/api/wallet").json()
    skipped = act(client, headers, restarted, "skip")
    assert skipped.status_code == 200 and skipped.json()["status"] == "skipped"
    assert client.get("/api/wallet").json() == wallet


def test_revision_preserves_pinned_sessions_but_withdrawal_revokes_them(authenticated, credentials):
    client, headers = authenticated
    profile = create_profile(client, headers)
    story = publish_story(client, headers)
    child_session(client, headers, profile)
    session = play(client, headers, story)
    stopped = act(client, headers, session, "pause")
    assert stopped.status_code == 200 and stopped.json()["status"] == "paused"

    assert client.post("/api/auth/reauth", headers=headers, json=credentials).status_code == 200
    revised = author(
        client,
        headers,
        "social_story",
        "Updated plan",
        story_payload(situation="The music room is now open."),
        canonical_id=story["canonical_id"],
        base_version_id=story["id"],
    )
    assert revised.status_code == 201, revised.text
    approve(client, headers, revised.json())
    child_session(client, headers, profile)
    assert client.post(f"/api/social/stories/{story['version']}/sessions", headers=headers).status_code == 404
    resumed = act(client, headers, stopped.json(), "resume")
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["story"]["title"] == "A changed plan"
    assert play(client, headers, revised.json())["story"]["title"] == "Updated plan"

    assert client.post("/api/auth/reauth", headers=headers, json=credentials).status_code == 200
    withdrawn = client.post(f"/api/caregiver/social/stories/{story['version']}/withdraw", headers=headers)
    assert withdrawn.status_code == 200, withdrawn.text
    child_session(client, headers, profile)
    assert client.get(f"/api/social/sessions/{session['id']}").status_code == 404
    assert act(client, headers, resumed.json(), "choose", choice_id="ask").status_code == 404


def test_revising_a_child_scoped_story_preserves_its_scope(authenticated, credentials, db, owner):
    from curious_relay.api_catalog import AuthorInput, create_version, serialized

    client, headers = authenticated
    profile = create_profile(client, headers)
    sibling = create_profile(client, headers, "River")
    seeded = create_version(
        db,
        owner["household_id"],
        AuthorInput(kind="social_story", title="For Sky", payload=story_payload()),
        child_id=profile["id"],
    )
    first = serialized(seeded)
    db.commit()
    approve(client, headers, first)
    revised = author(
        client,
        headers,
        "social_story",
        "Still for Sky",
        story_payload(),
        canonical_id=first["canonical_id"],
        base_version_id=first["id"],
    )
    assert revised.status_code == 201, revised.text
    version = revised.json()
    approve(client, headers, version)
    child_session(client, headers, sibling)
    assert client.get("/api/social/stories").json()["items"] == []
    assert (
        client.post(f"/api/social/stories/{version['version']}/sessions", headers=headers).status_code == 404
    )
    assert client.post("/api/auth/reauth", headers=headers, json=credentials).status_code == 200
    child_session(client, headers, profile)
    assert play(client, headers, version)["story"]["title"] == "Still for Sky"


def test_private_story_illustration_and_session_follow_family_scope_and_erasure(
    authenticated, credentials, db, owner, app, settings
):
    import asyncio

    from conftest import csrf_headers
    from curious_relay.onboarding import FamilyInput, atomic_identity, provision_family
    from sqlalchemy.ext.asyncio import create_async_engine

    client, headers = authenticated
    profile = create_profile(client, headers)
    image = BytesIO()
    Image.new("RGB", (2, 2), "skyblue").save(image, format="PNG")
    uploaded = client.post(
        "/api/caregiver/social/illustrations",
        headers=headers,
        data={"rights_basis": "owned"},
        files={"file": ("private.png", image.getvalue(), "image/png")},
    )
    assert uploaded.status_code == 201, uploaded.text
    media = uploaded.json()
    story = publish_story(
        client, headers, illustration_asset_id=media["id"], illustration_alt="A blue square."
    )
    child_session(client, headers, profile)
    session = play(client, headers, story)
    illustration_url = session["story"]["illustration_url"]
    picture = client.get(illustration_url)
    assert picture.status_code == 200 and picture.headers["content-type"] == "image/png"
    assert client.get(f"/api/media/{media['id']}").status_code == 404

    other_credentials = {"email": "other@example.com", "password": credentials["password"]}

    async def create_other_family():
        engine = create_async_engine(settings.database_url)
        try:
            async with atomic_identity(engine) as identity:
                await provision_family(
                    identity, settings, FamilyInput(household_name="Other", **other_credentials)
                )
        finally:
            await engine.dispose()

    asyncio.run(create_other_family())
    with TestClient(app) as other:
        other_headers = csrf_headers(other)
        assert other.post("/api/auth/login", headers=other_headers, json=other_credentials).status_code == 200
        other_profile = create_profile(other, other_headers)
        child_session(other, other_headers, other_profile)
        assert other.get(f"/api/social/sessions/{session['id']}").status_code == 404
        assert other.get(illustration_url).status_code == 404
        assert other.get("/api/social/stories").json()["items"] == []

    assert client.post("/api/auth/reauth", headers=headers, json=credentials).status_code == 200
    family_rows = lifecycle.collect_scope(db, owner["household_id"], scope(), "export")
    assert session["id"] in {row.id for row in family_rows["story_sessions"]}
    assert media["id"] in {row.id for row in family_rows["media"]}
    db.commit()
    proposal = preview(client, headers, "content", story["id"])
    assert proposal["counts"]["media"] == 1
    assert confirm(client, headers, proposal).status_code == 200
    child_session(client, headers, profile)
    assert client.get(illustration_url).status_code == 404
    assert client.get(f"/api/social/sessions/{session['id']}").status_code == 404


@pytest.mark.parametrize("unavailable", ["expired", "deleted"])
def test_unavailable_story_illustration_blocks_approval_but_allows_exact_rejection(
    authenticated, db, unavailable
):
    client, headers = authenticated
    image = BytesIO()
    Image.new("RGB", (2, 2), "skyblue").save(image, format="PNG")
    upload = client.post(
        "/api/caregiver/social/illustrations",
        headers=headers,
        data={"rights_basis": "owned"},
        files={"file": ("private.png", image.getvalue(), "image/png")},
    )
    assert upload.status_code == 201, upload.text
    media_id = upload.json()["id"]
    created = author(
        client,
        headers,
        "social_story",
        "Illustrated draft",
        story_payload(illustration_asset_id=media_id, illustration_alt="A blue square."),
    )
    assert created.status_code == 201, created.text
    draft = created.json()
    media = db.get(Media, media_id)
    if unavailable == "expired":
        media.expires_at = now() - timedelta(seconds=1)
    else:
        media.deleted_at = now()
    db.commit()

    review_path = f"/api/caregiver/catalog/{draft['id']}/publish"
    review = {"payload_hash": draft["payload_hash"], "reason": "The illustration is unavailable."}
    assert (
        client.post(review_path, headers=headers, json=review | {"decision": "approved"}).status_code == 422
    )
    stale = review | {"decision": "rejected", "payload_hash": "0" * 64}
    assert client.post(review_path, headers=headers, json=stale).status_code == 409
    rejected = client.post(review_path, headers=headers, json=review | {"decision": "rejected"})
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "rejected"


def test_withdrawn_source_blocks_the_copied_story_and_its_pending_revision(authenticated, credentials):
    client, headers = authenticated
    profile = create_profile(client, headers)
    source = publish_story(client, headers, "Original template")
    provenance = {
        "source_story_version_id": source["id"],
        "source_story_payload_hash": source["payload_hash"],
    }
    copy = publish_story(client, headers, "Practice copy", **provenance)
    revised = author(
        client,
        headers,
        "social_story",
        "Edited practice copy",
        story_payload(),
        canonical_id=copy["canonical_id"],
        base_version_id=copy["id"],
    )
    assert revised.status_code == 201, revised.text
    draft = revised.json()
    assert {key: draft["payload"][key] for key in provenance} == provenance

    child_session(client, headers, profile)
    session = play(client, headers, copy)
    assert client.post("/api/auth/reauth", headers=headers, json=credentials).status_code == 200
    assert (
        client.post(
            f"/api/caregiver/social/stories/{source['version']}/withdraw", headers=headers
        ).status_code
        == 200
    )
    rejected_approval = client.post(
        f"/api/caregiver/catalog/{draft['id']}/publish",
        headers=headers,
        json={"payload_hash": draft["payload_hash"], "decision": "approved", "reason": "Stale review"},
    )
    assert rejected_approval.status_code == 422, rejected_approval.text

    child_session(client, headers, profile)
    assert client.get("/api/social/stories").json()["items"] == []
    assert client.get(f"/api/social/sessions/{session['id']}").status_code == 404


def test_erasing_a_story_erases_copied_descendants_and_all_their_versions(authenticated, db):
    from curious_relay.models.application import ContentVersion

    client, headers = authenticated
    source = publish_story(client, headers, "Original")
    copy = publish_story(
        client,
        headers,
        "Adapted",
        source_story_version_id=source["id"],
        source_story_payload_hash=source["payload_hash"],
    )
    copy_of_copy = publish_story(
        client,
        headers,
        "Adapted again",
        source_story_version_id=copy["id"],
        source_story_payload_hash=copy["payload_hash"],
    )
    revised = author(
        client,
        headers,
        "social_story",
        "Revised adaptation",
        story_payload(),
        canonical_id=copy["canonical_id"],
        base_version_id=copy["id"],
    )
    assert revised.status_code == 201, revised.text
    draft = revised.json()
    proposal = preview(client, headers, "content", source["id"])
    assert proposal["counts"]["content_versions"] == 4
    assert confirm(client, headers, proposal).status_code == 200
    for version in (source, copy, copy_of_copy, draft):
        row = db.get(ContentVersion, version["id"])
        assert row.status == "deleted" and row.payload == {}
    assert (
        client.post(
            f"/api/caregiver/catalog/{draft['id']}/publish",
            headers=headers,
            json={"payload_hash": draft["payload_hash"], "decision": "approved", "reason": "Old review"},
        ).status_code
        == 404
    )


def test_erasing_an_activity_removes_its_title_from_a_saved_daily_plan(authenticated, db, owner):
    from curious_relay.models.application import ContentVersion, Item
    from curious_relay.models.identity import Household
    from curious_relay.seed import seed_household
    from sqlalchemy import select

    client, headers = authenticated
    profile = create_profile(client, headers)
    seed_household(db, db.get(Household, owner["household_id"]))
    passage = db.scalar(select(ContentVersion).where(ContentVersion.kind == "passage"))
    plan = Item(
        household_id=owner["household_id"],
        child_id=profile["id"],
        kind="daily_plan",
        title="Daily activity plan",
        status="approved",
        payload={
            "day": "2026-12-01",
            "items": [
                {
                    "kind": "reading",
                    "resource_id": passage.canonical_id,
                    "version_id": passage.version,
                    "title": passage.title,
                }
            ],
        },
    )
    db.add(plan)
    db.commit()
    proposal = preview(client, headers, "content", passage.id)
    assert confirm(client, headers, proposal).status_code == 200
    db.refresh(plan)
    assert plan.status == "deleted" and plan.payload == {}


def test_ordinary_source_revision_keeps_a_reviewed_copy_readable(authenticated, credentials):
    client, headers = authenticated
    profile = create_profile(client, headers)
    source = publish_story(client, headers, "First version")
    copy = publish_story(
        client,
        headers,
        "Reviewed copy",
        source_story_version_id=source["id"],
        source_story_payload_hash=source["payload_hash"],
    )
    child_session(client, headers, profile)
    session = play(client, headers, copy)
    paused = act(client, headers, session, "pause").json()
    assert client.post("/api/auth/reauth", headers=headers, json=credentials).status_code == 200
    revised = author(
        client,
        headers,
        "social_story",
        "Revised source",
        story_payload(situation="The meeting moved into the hall."),
        canonical_id=source["canonical_id"],
        base_version_id=source["id"],
    )
    assert revised.status_code == 201, revised.text
    approve(client, headers, revised.json())
    child_session(client, headers, profile)
    resumed = act(client, headers, paused, "resume")
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["story"]["title"] == "Reviewed copy"
