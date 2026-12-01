"""Exercise both phases through real registered-family API entry points."""

from functools import partial
from io import BytesIO

from curious_relay.models.application import ContentVersion, Item
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from services.api.main import create_app


def request(client, headers, method, path, body=None, *, status=200, **kwargs):
    response = client.request(method, f"/api{path}", headers=headers, json=body, **kwargs)
    assert response.status_code == status, f"{method} {path}: {response.status_code} {response.text}"
    return response


def register(client, name):
    headers = {"Origin": "http://localhost", "x-csrftoken": client.get("/api/auth/csrf").json()["csrf_token"]}
    send = partial(request, client, headers)
    login = {"email": f"{name.lower()}@example.com", "password": "Synthetic-phase12-family-password!"}
    send(
        "POST", "/auth/setup", login | {"display_name": f"{name} Parent", "household_name": f"{name} Family"}
    )
    identity = send("GET", "/me").json()
    assert identity["children"] == []
    profile = {"display_name": name, "age_range": "8–10", "preferences": {"external_video_enabled": True}}
    child = send("POST", "/children", profile, status=201).json()
    return send, login, identity["household"]["id"], child["id"]


def activate(send, child_id, phase, ids, **selection):
    body = {"child_id": child_id, "pack_id": f"phase{phase}", "version": 1, "selected_resource_ids": ids}
    body.update(selection)
    path = "/caregiver/starter-packs"
    review = send("POST", path + "/preview", body).json()
    body.update(
        preview_hash=review["preview_hash"],
        reviewed_resource_ids=[row["id"] for row in review["resources"]],
        request_key=f"fresh-phase-{phase}",
    )
    return send("POST", path + "/apply", body).json()


def publish_video(send, row):
    body = {
        "canonical_id": row.canonical_id,
        "base_version_id": row.id,
        "kind": "video",
        "title": row.title,
        "payload": row.payload | {"availability": "available", "age_review": "Checked for this learner."},
    }
    updated = send("POST", "/caregiver/catalog", body, status=201).json()
    review = {
        "decision": "approved",
        "reason": "Fixture attestation for the exact draft.",
        "payload_hash": updated["payload_hash"],
    }
    send("POST", f"/caregiver/catalog/{updated['id']}/publish", review)
    return f"/coaches/soccer/videos/{updated['canonical_id']}/playback?version_id={updated['version']}"


def test_fresh_local_family_completes_both_phases_and_other_family_cannot_follow_ids(settings, db):
    flags = {"registration_mode": "local_signup", "allowed_origins": ["http://localhost"]}
    app = create_app(settings.model_copy(update=flags))
    local = {"base_url": "http://localhost", "client": ("127.0.0.1", 43015)}
    with TestClient(app, **local) as family, TestClient(app, **local) as other:
        send, login, household, child = register(family, "Cedar")
        foreign, _, other_household, other_child = register(other, "Maple")
        assert household != other_household
        assert db.scalar(select(ContentVersion).where(ContentVersion.household_id == household)) is None

        first = activate(
            send,
            child,
            1,
            ["reading-3-narrative", "ixl-3-ela", "soccer-close-control", "video-close-control"],
            routine_template_ids=["routine-morning"],
            routine_task_ids=["routine-morning-bag"],
        )
        assert len(first["created"]) == 4 and len(first["drafts"]) == len(first["routines"]) == 1
        second = activate(send, child, 2, ["story-join-activity", "support-join", "building-space-lander"])
        assert len(second["created"]) == 3
        draft_video = db.get(ContentVersion, first["drafts"][0])
        db.commit()  # Release the test snapshot before the checkpointer creates concurrent indexes.
        playback = publish_video(send, draft_video)
        reward = {"kind": "reward", "title": "Build together", "child_id": child, "payload": {"points": 6}}
        reward_id = send("POST", "/caregiver/items", reward).json()["id"]
        relationship = {"child_id": child, "label": "Aunt Jo", "interests": ["building"]}
        card = send("POST", "/caregiver/social/relationships", relationship, status=201).json()
        relationship_path = f"/caregiver/social/relationships/{card['id']}"
        send("POST", relationship_path + "/approve", {"payload_hash": card["payload_hash"]})
        send("POST", "/auth/child", {"child_id": child})

        [ixl] = send("GET", "/coaches/reading/external-resources?grade=3").json()["items"]
        ixl_path = ixl["open_path"].removeprefix("/api")
        link = send("GET", ixl_path, status=303, follow_redirects=False)
        assert link.headers["location"] == "https://www.ixl.com/ela/grade-3"
        assert send("GET", "/wallet").json()["balance"] == 0
        [passage] = send("GET", "/reading/passages?grade=3").json()["items"]
        start = {"passage_id": passage["id"], "passage_version_id": passage["version_id"], "mode": "learning"}
        session = send("POST", "/reading/sessions", start).json()
        reading = f"/reading/sessions/{session['id']}"
        assert "acceptable_answers" not in str(session)
        strategy = f"{reading}/strategies/{session['strategies'][0]['version_id']}"
        assert send("POST", strategy).json()["guidance"]
        question, *later = session["questions"]
        send("POST", reading + "/answer", {"question_id": question["id"], "response": question["options"][0]})
        for question in later:
            send("POST", reading + "/answer", {"question_id": question["id"], "skip": True})
        assert send("POST", reading + "/finish").json()["awarded_points"] == 5
        descriptor = send("GET", playback).json()
        assert descriptor["playback_allowed"] and descriptor["transcript_version_id"] is None

        soccer = send("GET", "/coaches/preferences").json()["soccer"]
        [drill] = send("POST", "/soccer/select", soccer).json()["eligible"]
        practice = {
            "drill_id": drill["id"],
            "drill_version": drill["version"],
            "duration_minutes": 4,
            "request_key": "first-practice",
        }
        practice_id = send("POST", "/soccer/practices", practice).json()["id"]

        day = send("POST", "/journal/day/start").json()
        draft = day["sections"][0]["draft"]
        draft_path = f"/journal/drafts/{draft['id']}"
        saved = {"revision": draft["revision"], "text": "I enjoyed building with my family."}
        entry = send("POST", draft_path + "/save", saved).json()
        highlight_input = {"entry_id": entry["id"]}
        highlight_id = send("POST", "/journal/highlights", highlight_input).json()["id"]
        week = send("GET", "/journal/week").json()
        assert week["count"] == 1 and week["highlights"][0]["id"] == highlight_id

        [story] = send("GET", "/social/stories").json()["items"]
        story_start = f"/social/stories/{story['version_id']}/sessions"
        story_session = send("POST", story_start).json()
        story_path = f"/social/sessions/{story_session['id']}"
        choice = {
            "action": "choose",
            "choice_id": story_session["story"]["choices"][0]["id"],
            "revision": story_session["revision"],
        }
        chosen = send("PATCH", story_path, choice).json()
        assert chosen["reflection"]
        finished = send("PATCH", story_path, {"action": "finish", "revision": chosen["revision"]})
        assert finished.json()["status"] == "completed"
        [support] = send("GET", "/social/support-cards").json()["items"]
        help_input = {"support_card_id": support["id"], "audience": "child"}
        assert (
            send("POST", "/social/compose-help", help_input).json()["text"] == "Is there room for me to join?"
        )
        [child_card] = send("GET", "/social/relationships").json()["items"]
        starter = {"relationship_id": child_card["id"], "text": "What would you like to build?"}
        phrase_id = send("POST", "/communication/phrases", starter).json()["id"]

        [project] = send("GET", "/building/projects?category=space").json()["projects"]
        assert project["steps"] and project["illustration_alt"]
        wish = send("POST", "/wishlist", {"title": project["title"], "category": "space"}).json()
        wish_path = f"/wishlist/{wish['id']}"
        image = BytesIO()
        Image.new("RGB", (16, 16), "white").save(image, format="PNG")
        files = {"file": ("lander.png", image.getvalue(), "image/png")}
        updated = send("POST", wish_path + "/illustration", data={"consent": "true"}, files=files).json()
        send("POST", "/auth/reauth", login)
        confirm = f"/caregiver/practices/{practice_id}/confirm"
        approval = f"/caregiver{wish_path}/approve"
        wish_review = {"reward_id": reward_id, "revision": updated["revision"]}
        assert send("POST", confirm).json()["awarded_points"] == 5
        send("POST", approval, wish_review)
        send("POST", "/auth/child", {"child_id": child})
        assert send("GET", wish_path + "/illustration").headers["content-type"] == "image/png"
        send("POST", wish_path + "/request", {"request_key": "reserve"})
        wallet = send("GET", "/wallet").json()
        assert wallet["reserved"] == 6 and wallet["available"] == 4

        foreign_preview = {"child_id": child, "pack_id": "phase2", "version": 1}
        withdraw = f"/caregiver/social/stories/{story['version_id']}/withdraw"
        for path, data in (
            ("/caregiver/starter-packs/preview", foreign_preview),
            (confirm, None),
            (approval, wish_review),
            (withdraw, None),
        ):
            foreign("POST", path, data, status=404)
        foreign("DELETE", f"/caregiver/journals/{entry['id']}", status=404)
        foreign("DELETE", f"/caregiver/social/support-cards/{support['id']}", status=404)
        foreign("DELETE", relationship_path, status=404)
        foreign("POST", "/auth/child", {"child_id": other_child})
        foreign("GET", ixl_path, status=404, follow_redirects=False)
        drill_path = f"/soccer/drills/{drill['id']}?version={drill['version']}"
        for path in (reading, playback, drill_path, draft_path, story_path, wish_path + "/illustration"):
            foreign("GET", path, status=404)
        for path, data in (
            (strategy, None),
            (story_start, None),
            ("/social/compose-help", help_input),
            ("/journal/highlights", highlight_input),
            (wish_path + "/request", {"request_key": "foreign"}),
        ):
            foreign("POST", path, data, status=404)
        foreign("DELETE", f"/journal/highlights/{highlight_id}", status=404)
        foreign("PATCH", f"/communication/phrases/{phrase_id}", starter, status=404)
        assert foreign("GET", "/building/projects").json()["projects"] == []
        assert foreign("GET", "/journal/week").json()["count"] == 0
        assert foreign("POST", "/journal/day/start").json()["id"] != day["id"]
        assert db.get(Item, highlight_id).payload == highlight_input
