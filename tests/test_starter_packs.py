from curious_relay.models.application import ContentVersion, Item
from curious_relay.models.identity import ChildProfile
from sqlalchemy import select


def selection(client, headers):
    child = client.post(
        "/api/children", json={"display_name": "Starter reader", "age_range": "8–10"}, headers=headers
    )
    assert child.status_code == 201, child.text
    return {
        "child_id": child.json()["id"],
        "pack_id": "phase1",
        "version": 1,
        "selected_resource_ids": ["reading-3-narrative"],
        "routine_template_ids": [],
    }


def test_starter_review_is_explicit_and_retry_is_idempotent(authenticated, db, owner):
    client, headers = authenticated
    body = selection(client, headers)
    response = client.post("/api/caregiver/starter-packs/preview", json=body, headers=headers)
    assert response.status_code == 200, response.text
    preview = response.json()
    reviewed = [r["id"] for r in preview["resources"]]
    assert len(reviewed) >= 2  # dependent strategy is visible for review
    apply = body | {
        "preview_hash": preview["preview_hash"],
        "reviewed_resource_ids": [],
        "request_key": "first",
    }
    assert client.post("/api/caregiver/starter-packs/apply", json=apply, headers=headers).status_code == 422
    assert not list(
        db.scalars(select(ContentVersion).where(ContentVersion.household_id == owner["household_id"]))
    )
    apply["reviewed_resource_ids"] = reviewed
    first = client.post("/api/caregiver/starter-packs/apply", json=apply, headers=headers)
    assert first.status_code == 200, first.text
    retry = client.post("/api/caregiver/starter-packs/apply", json=apply, headers=headers)
    assert retry.json() == first.json()
    rows = list(
        db.scalars(select(ContentVersion).where(ContentVersion.household_id == owner["household_id"]))
    )
    assert len(rows) == len(reviewed)
    assert all(r.child_id == body["child_id"] and r.status == "approved" for r in rows)
    passage = next(r for r in rows if r.kind == "passage")
    assert passage.payload["strategy_version_ids"] == [
        next(r for r in rows if r.kind == "reading_strategy").version
    ]
    assert all(r.indexing_status == "disabled" for r in rows)


def test_starter_stale_preview_and_key_conflict(authenticated, db):
    client, headers = authenticated
    body = selection(client, headers)
    preview = client.post("/api/caregiver/starter-packs/preview", json=body, headers=headers)
    assert preview.status_code == 200, preview.text
    apply = body | {
        "preview_hash": preview.json()["preview_hash"],
        "reviewed_resource_ids": [r["id"] for r in preview.json()["resources"]],
        "request_key": "one",
    }
    profile = db.get(ChildProfile, body["child_id"])
    profile.age_range = "14–16"
    db.commit()
    assert client.post("/api/caregiver/starter-packs/apply", json=apply, headers=headers).status_code == 409
    fresh = client.post("/api/caregiver/starter-packs/preview", json=body, headers=headers).json()
    apply["preview_hash"] = fresh["preview_hash"]
    assert client.post("/api/caregiver/starter-packs/apply", json=apply, headers=headers).status_code == 200
    assert (
        client.post(
            "/api/caregiver/starter-packs/apply", json=apply | {"selected_resource_ids": []}, headers=headers
        ).status_code
        == 409
    )


def test_starter_reapplication_preserves_customized_routines(authenticated, db):
    from curious_relay.starter_packs import load_pack

    client, headers = authenticated
    body = selection(client, headers)
    template = load_pack("phase1", 1)["routines"][0]["id"]
    body.update(selected_resource_ids=[], routine_template_ids=[template])
    preview = client.post("/api/caregiver/starter-packs/preview", json=body, headers=headers).json()
    apply = body | {
        "preview_hash": preview["preview_hash"],
        "reviewed_resource_ids": [],
        "request_key": "routines1",
    }
    first = client.post("/api/caregiver/starter-packs/apply", json=apply, headers=headers)
    assert first.status_code == 200, first.text
    routine = db.get(Item, first.json()["routines"][0])
    routine.title = "My custom routine"
    db.commit()
    preview = client.post("/api/caregiver/starter-packs/preview", json=body, headers=headers).json()
    again = client.post(
        "/api/caregiver/starter-packs/apply",
        json=apply | {"preview_hash": preview["preview_hash"], "request_key": "routines2"},
        headers=headers,
    )
    assert again.status_code == 200, again.text
    assert first.json()["routines"] == again.json()["routines"]
    db.refresh(routine)
    assert routine.title == "My custom routine"


def test_starter_rejects_unknown_disabled_or_foreign_target(authenticated, db, owner):
    client, headers = authenticated
    body = selection(client, headers)
    for changes, code in [
        ({"pack_id": "unknown"}, 422),
        ({"child_id": "not-owned"}, 404),
        ({"selected_resource_ids": ["unknown"]}, 422),
    ]:
        assert (
            client.post(
                "/api/caregiver/starter-packs/preview", json=body | changes, headers=headers
            ).status_code
            == code
        )
    profile = db.get(ChildProfile, body["child_id"])
    profile.modules = profile.modules | {"reading": False}
    db.commit()
    response = client.post("/api/caregiver/starter-packs/preview", json=body, headers=headers)
    assert response.status_code == 200, response.text
    assert not response.json()["resources"]
    assert response.json()["skipped"]


def apply_current_preview(client, headers, body, request_key):
    response = client.post("/api/caregiver/starter-packs/preview", json=body, headers=headers)
    assert response.status_code == 200, response.text
    preview = response.json()
    response = client.post(
        "/api/caregiver/starter-packs/apply",
        json=body
        | {
            "preview_hash": preview["preview_hash"],
            "reviewed_resource_ids": [item["id"] for item in preview["resources"]],
            "request_key": request_key,
        },
        headers=headers,
    )
    assert response.status_code == 200, response.text
    return preview, response.json()


def test_starter_retired_strategy_blocks_only_passages_that_require_it(authenticated, db):
    client, headers = authenticated
    body = selection(client, headers)
    _, strategy = apply_current_preview(
        client, headers, body | {"selected_resource_ids": ["strategy-story-map"]}, "strategy-1"
    )
    row = db.get(ContentVersion, strategy["created"][0])
    row.status = "retired"
    db.commit()
    preview, applied = apply_current_preview(
        client,
        headers,
        body
        | {
            "selected_resource_ids": [
                "reading-3-narrative",
                "reading-3-informational",
                "soccer-close-control",
            ]
        },
        "mixed-1",
    )
    assert {resource["id"] for resource in preview["resources"]} == {
        "reading-3-informational",
        "strategy-context",
        "soccer-close-control",
    }
    assert [entry["id"] for entry in preview["skipped"]] == ["reading-3-narrative"]
    assert len(applied["created"]) == 3


def test_starter_video_duplicate_in_family_is_skipped_without_reusing_sibling_draft(authenticated, db):
    client, headers = authenticated
    first = selection(client, headers)
    video = "video-close-control"
    _, draft = apply_current_preview(client, headers, first | {"selected_resource_ids": [video]}, "video-1")
    sibling = client.post(
        "/api/children", json={"display_name": "Sibling", "age_range": "8–10"}, headers=headers
    )
    assert sibling.status_code == 201, sibling.text
    second = first | {
        "child_id": sibling.json()["id"],
        "selected_resource_ids": [video, "soccer-close-control"],
    }
    preview, applied = apply_current_preview(client, headers, second, "video-2")
    assert [resource["id"] for resource in preview["resources"]] == ["soccer-close-control"]
    assert [entry["id"] for entry in preview["skipped"]] == [video]
    assert draft["drafts"][0] not in str(preview)
    assert len(applied["created"]) == 1 and not applied["drafts"] and not applied["reused"]
    assert len(list(db.scalars(select(ContentVersion).where(ContentVersion.kind == "video")))) == 1


def test_starter_routine_task_selection_applies_only_chosen_tasks(authenticated, db):
    client, headers = authenticated
    body = selection(client, headers) | {
        "selected_resource_ids": [],
        "routine_template_ids": ["routine-morning", "routine-after-school"],
        "routine_task_ids": ["routine-morning-bag"],
    }
    preview, applied = apply_current_preview(client, headers, body, "one-task")
    assert [routine["id"] for routine in preview["routines"]] == ["routine-morning"]
    assert [task["id"] for task in preview["routines"][0]["payload"]["tasks"]] == ["routine-morning-bag"]
    assert [db.get(Item, item_id).title for item_id in applied["routines"]] == ["Check water and school bag"]
    invalid = client.post(
        "/api/caregiver/starter-packs/preview",
        json=body | {"routine_task_ids": ["routine-evening-put-away"]},
        headers=headers,
    )
    assert invalid.status_code == 422


def test_starter_all_reading_grades_and_phase_two_resources_can_be_activated(authenticated, db):
    from curious_relay.starter_packs import load_pack

    client, headers = authenticated
    body = selection(client, headers)
    phase_one = load_pack("phase1", 1)
    passages = [row["id"] for row in phase_one["resources"] if row["kind"] == "passage"]
    _, phase_one_result = apply_current_preview(
        client, headers, body | {"selected_resource_ids": passages}, "all-reading"
    )
    assert len(phase_one_result["created"]) == 36
    phase_two = load_pack("phase2", 1)
    phase_two_resources = [row["id"] for row in phase_two["resources"]]
    _, phase_two_result = apply_current_preview(
        client,
        headers,
        body | {"pack_id": "phase2", "selected_resource_ids": phase_two_resources},
        "phase-two",
    )
    assert len(phase_two_result["created"]) == 18
    assert (
        len(
            list(
                db.scalars(select(Item).where(Item.kind == "support_card", Item.child_id == body["child_id"]))
            )
        )
        == 6
    )
