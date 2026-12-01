"""Inspect exact supervisor sources through the scoped and authenticated API."""

from copy import deepcopy
from datetime import timedelta
from urllib.parse import urlencode

import pytest
from curious_relay.api_common import payload_hash
from curious_relay.models.application import ContentVersion, ReadingSession, now
from curious_relay.models.identity import AccessToken, ChildProfile, Household, Membership
from curious_relay.starter_packs import load_pack
from sqlalchemy import select
from test_experience_workflows import learner, routine
from test_supervisor_review import ROOT, plan, queued
from test_supervisor_review import studio as _studio_fixture

studio = _studio_fixture

PASSAGE_TEXT = "The approved passage teaches children to take turns during a game."
PRIVATE_CONTENT = ("PRIVATE-PROMPT", "PRIVATE-HINT", "PRIVATE-ANSWER", "PRIVATE-RUBRIC")
SIBLING_TEXT = "SIBLING-PASSAGE-CANARY"


def content(db, owner, child, kind, canonical_id, version, title, payload):
    row = ContentVersion(
        household_id=owner["household_id"],
        child_id=child,
        kind=kind,
        canonical_id=canonical_id,
        version=version,
        title=title,
        status="approved",
        payload=payload,
        payload_hash=payload_hash(payload),
    )
    db.add(row)
    db.commit()
    return row


def reading_source(db, owner, child, *, version="pinned-reading-v1", text=PASSAGE_TEXT):
    fixture = next(r for r in load_pack("phase1", 1)["resources"] if r["id"] == "reading-3-narrative")
    payload = deepcopy(fixture["payload"]) | {"strategy_version_ids": [], "text": text, "version_id": version}
    prompt, hint, answer, rubric = PRIVATE_CONTENT
    payload["questions"][0].update(prompt=prompt, hints=[hint], acceptable_answers=[answer], rubric=rubric)
    return content(db, owner, child, "passage", payload["id"], version, payload["title"], payload)


def reviewed_source(studio, owner, child, domain, key="source"):
    row = plan(studio, owner, queued(studio, child, key=key, domains=(domain,)))
    assert row["status"] == "awaiting_review", row
    [candidate] = row["preview"]["candidates"]
    return row, candidate


def source_url(row, candidate_id, **override):
    preview = row["preview"]
    query = urlencode({"revision": preview["revision"], "preview_hash": preview["preview_hash"]} | override)
    return f"{ROOT}/{row['id']}/sources/{candidate_id}?{query}"


@pytest.fixture
def reviewed_passage(studio, db, owner):
    client, headers, _ = studio
    child = learner(client, headers)
    source = reading_source(db, owner, child)
    row, candidate = reviewed_source(studio, owner, child, "reading")
    assert candidate["source_id"] == source.id
    return child, source, row, candidate


@pytest.mark.parametrize("feature_enabled", [True, False])
def test_parent_can_read_only_approved_passage_text(studio, db, owner, reviewed_passage, feature_enabled):
    client, headers, settings = studio
    _, source, row, candidate = reviewed_passage
    sibling = learner(client, headers)
    sibling_source = reading_source(db, owner, sibling, version="sibling-reading-v2", text=SIBLING_TEXT)
    client.app.state.settings = settings.model_copy(update={"supervisor_enabled": feature_enabled})

    response = client.get(source_url(row, candidate["id"]))
    assert response.status_code == 200, response.text
    assert response.json() == {
        "title": source.title,
        "kind": "passage",
        "version": source.version,
        "details": [PASSAGE_TEXT],
    }
    assert all(secret not in response.text for secret in (*PRIVATE_CONTENT, SIBLING_TEXT))
    for candidate_id in ("unknown-candidate", sibling_source.id):
        missing = client.get(source_url(row, candidate_id))
        assert missing.status_code == 404, missing.text


@pytest.mark.parametrize(
    "actor", ["foreign household", "selected child", "sibling", "restricted caregiver", "stale auth"]
)
def test_source_endpoint_requires_current_scoped_parent(
    studio, db, owner, credentials, reviewed_passage, actor
):
    client, headers, settings = studio
    child, _, row, candidate = reviewed_passage
    expected = 403
    if actor == "foreign household":
        family = Household(display_name="Other family", demo=settings.demo)
        db.add(family)
        db.flush()
        db.add(Membership(household_id=family.id, caregiver_id=owner["caregiver_id"], permissions=["*"]))
        db.commit()
        response = client.post(
            "/api/auth/login", headers=headers, json=credentials | {"household_id": family.id}
        )
        assert response.status_code == 200, response.text
        assert response.json()["household"]["id"] == family.id
        expected = 404
    elif actor in {"selected child", "sibling"}:
        child_session = learner(client, headers) if actor == "sibling" else child
        response = client.post("/api/auth/child", headers=headers, json={"child_id": child_session})
        assert response.status_code == 200, response.text
    elif actor == "stale auth":
        token = db.scalar(select(AccessToken).where(AccessToken.user_id == owner["caregiver_id"]))
        token.reauthenticated_at = now() - timedelta(seconds=settings.recent_auth_seconds + 1)
        db.commit()
    else:
        membership = db.scalar(select(Membership).where(Membership.household_id == owner["household_id"]))
        membership.permissions = ["settings:manage"]
        db.commit()

    hidden = client.get(source_url(row, candidate["id"]))
    assert hidden.status_code == expected, hidden.text
    assert PASSAGE_TEXT not in hidden.text


@pytest.mark.parametrize("change", ["edited content", "withdrawn source", "disabled module"])
def test_source_endpoint_fences_live_content_changes(studio, db, reviewed_passage, change):
    client, _, _ = studio
    child, source, row, candidate = reviewed_passage
    assert client.get(source_url(row, candidate["id"])).status_code == 200
    if change == "edited content":
        source.payload = source.payload | {"text": "CHANGED-TEXT-CANARY"}
        source.payload_hash = payload_hash(source.payload)
    elif change == "withdrawn source":
        source.status, source.retirement_reason = "retired", "withdrawn"
    else:
        profile = db.get(ChildProfile, child)
        profile.modules = profile.modules | {"reading": False}
    db.commit()

    hidden = client.get(source_url(row, candidate["id"]))
    assert hidden.status_code == 404, hidden.text
    assert PASSAGE_TEXT not in hidden.text and "CHANGED-TEXT-CANARY" not in hidden.text


def test_paused_reading_session_uses_pinned_instructional_source(studio, db, owner):
    client, headers, _ = studio
    child = learner(client, headers)
    sibling = learner(client, headers)
    source = reading_source(db, owner, child)
    sibling_source = reading_source(db, owner, sibling, version="sibling-reading-v2", text=SIBLING_TEXT)
    session = ReadingSession(
        household_id=owner["household_id"],
        child_id=child,
        passage_id=source.canonical_id,
        passage_version=source.version,
        snapshot=source.payload | {"text": "PRIVATE-SESSION-SNAPSHOT"},
        mode="learning",
        status="paused",
        responses={"example": "PRIVATE-CHILD-RESPONSE"},
    )
    db.add(session)
    db.commit()

    row, candidate = reviewed_source(studio, owner, child, "reading")
    assert candidate["source_kind"] == "reading_session" and candidate["id"] == session.id
    response = client.get(source_url(row, candidate["id"]))
    assert response.status_code == 200, response.text
    assert response.json()["version"] == source.version != sibling_source.version
    assert response.json()["details"] == [PASSAGE_TEXT]
    for secret in (*PRIVATE_CONTENT, SIBLING_TEXT, "PRIVATE-SESSION-SNAPSHOT", "PRIVATE-CHILD-RESPONSE"):
        assert secret not in response.text


def test_approved_discovery_source_includes_instructional_text_only(studio, db, owner):
    client, headers, _ = studio
    child = learner(client, headers)
    text = "Pair students and take turns describing how to solve the example."
    source = content(
        db,
        owner,
        child,
        "source",
        "discovery-example",
        "v1",
        "Guided discovery",
        {
            "domain": "reading",
            "publisher": "Synthetic fixtures",
            "usage_status": "owned",
            "contains_child_data": False,
            "text": text,
            "private_note": "PRIVATE-CAREGIVER-NOTE",
        },
    )
    row, candidate = reviewed_source(studio, owner, child, "discoveries")
    response = client.get(source_url(row, candidate["id"]))
    assert response.status_code == 200, response.text
    assert response.json()["version"] == source.version and response.json()["kind"] == "source"
    assert text in response.json()["details"]
    assert "PRIVATE-CAREGIVER-NOTE" not in response.text


def test_source_endpoint_fences_the_displayed_revision_and_hash(studio, db, owner):
    client, headers, _ = studio
    child = learner(client, headers)
    source = routine(db, owner["household_id"], child)
    previous, candidate = reviewed_source(studio, owner, child, "routines")
    assert candidate["id"] == source.id
    assert client.get(source_url(previous, source.id)).status_code == 200

    update = client.patch(
        f"/api/caregiver/items/{source.id}",
        headers=headers,
        json={"payload": source.payload | {"points": 4}},
    )
    assert update.status_code == 200, update.text
    response = client.post(
        f"{ROOT}/{previous['id']}/messages",
        headers=headers,
        json={
            "expected_revision": previous["revision"],
            "text": "Refresh the routine",
            "request_key": "refresh",
        },
    )
    assert response.status_code == 202, response.text
    current = plan(studio, owner, response.json())
    [updated] = current["preview"]["candidates"]
    assert updated["id"] == candidate["id"] and updated["source_hash"] != candidate["source_hash"]
    assert current["revision"] > previous["revision"]

    for url in (
        source_url(previous, source.id),
        source_url(current, source.id, revision=previous["revision"]),
        source_url(current, source.id, preview_hash=previous["preview"]["preview_hash"]),
    ):
        conflict = client.get(url)
        assert conflict.status_code == 409, conflict.text
        assert "4 points" not in conflict.text

    fresh = client.get(source_url(current, source.id))
    assert fresh.status_code == 200, fresh.text
    assert "4 points" in fresh.json()["details"]
