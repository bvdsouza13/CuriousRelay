"""Canonical authored content, explicit scoped processing, and durable imports."""

import copy
import json

import pytest
from sqlalchemy import select


@pytest.fixture
def studio(authenticated, app, db, owner):
    from curious_relay.api_catalog import router
    from curious_relay.models.identity import Household
    from curious_relay.seed import seed_household

    if "/api/caregiver/catalog" not in app.openapi()["paths"]:
        app.include_router(router, prefix="/api")
    seed_household(db, db.get(Household, owner["household_id"]))
    return authenticated


def test_authoring_pins_new_passage_questions_and_requires_exact_approval(studio, db, owner):
    from curious_relay.models.application import ContentVersion

    client, headers = studio
    source = db.scalar(select(ContentVersion).where(ContentVersion.kind == "passage"))
    payload = copy.deepcopy(source.payload)
    payload["title"] = "Caregiver edited passage"
    db.commit()
    result = client.post(
        "/api/caregiver/catalog",
        headers=headers,
        json={
            "kind": "passage",
            "title": payload["title"],
            "payload": payload,
            "canonical_id": source.canonical_id,
            "base_version_id": source.id,
        },
    )
    assert result.status_code == 201, result.text
    version = result.json()
    assert version["status"] == "pending_review"
    assert all(q["passage_version_id"] == version["version"] for q in version["payload"]["questions"])
    assert version["payload"]["origin"] == "caregiver_authored"
    stale = client.post(
        f"/api/caregiver/catalog/{version['id']}/publish",
        headers=headers,
        json={"payload_hash": "wrong", "decision": "approved", "reason": "Reviewed by caregiver"},
    )
    assert stale.status_code == 409
    approved = client.post(
        f"/api/caregiver/catalog/{version['id']}/publish",
        headers=headers,
        json={
            "payload_hash": version["payload_hash"],
            "decision": "approved",
            "reason": "Reviewed by caregiver",
        },
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    db.expire_all()
    assert db.get(ContentVersion, source.id).status == "retired"
    assert db.get(ContentVersion, version["id"]).payload["questions"][0]["acceptable_answers"]


def test_private_source_is_household_only_and_never_accepts_child_data(studio, db):
    from curious_relay.models.application import ContentVersion

    client, headers = studio
    drill = db.scalar(select(ContentVersion).where(ContentVersion.kind == "drill"))
    drill.status = "approved"
    db.commit()
    body = {
        "kind": "source",
        "title": "Owned curriculum",
        "payload": {
            "domain": "soccer",
            "text": "Keep the ball close with small controlled touches.",
            "publisher": "Caregiver",
            "usage_status": "owned",
            "visibility": "household",
            "skills": ["close_control"],
            "activity_ids": [drill.canonical_id],
            "contains_child_data": False,
        },
    }
    response = client.post("/api/caregiver/catalog", headers=headers, json=body)
    assert response.status_code == 201, response.text
    row = response.json()
    client.post(
        f"/api/caregiver/catalog/{row['id']}/publish",
        headers=headers,
        json={
            "payload_hash": row["payload_hash"],
            "decision": "approved",
            "reason": "Owned instructional curriculum",
        },
    )
    enable = {
        "payload_hash": row["payload_hash"],
        "visibility": "household",
        "purpose": "instructional_retrieval",
        "acknowledge_instructional_only": True,
    }
    denied = client.post(
        f"/api/caregiver/integrations/catalog/{row['id']}/enable",
        headers=headers,
        json={**enable, "visibility": "shared"},
    )
    assert denied.status_code == 422
    accepted = client.post(
        f"/api/caregiver/integrations/catalog/{row['id']}/enable", headers=headers, json=enable
    )
    assert accepted.status_code == 200, accepted.text
    body["payload"]["contains_child_data"] = True
    sensitive = client.post("/api/caregiver/catalog", headers=headers, json=body).json()
    client.post(
        f"/api/caregiver/catalog/{sensitive['id']}/publish",
        headers=headers,
        json={
            "payload_hash": sensitive["payload_hash"],
            "decision": "approved",
            "reason": "Local resource review",
        },
    )
    denied = client.post(
        f"/api/caregiver/integrations/catalog/{sensitive['id']}/enable",
        headers=headers,
        json={**enable, "payload_hash": sensitive["payload_hash"]},
    )
    assert denied.status_code == 422


def test_source_import_extracts_only_in_worker_and_survives_reconciliation(studio, settings, db):
    from curious_relay.catalog_operations import reconcile_catalog_work, run_catalog_work
    from curious_relay.models.application import ContentVersion, Job

    client, headers = studio
    manifest = {
        "title": "Original markdown",
        "domain": "reading",
        "publisher": "Caregiver",
        "usage_status": "owned",
        "visibility": "household",
        "contains_child_data": False,
        "skills": ["recall"],
        "activity_ids": [],
    }
    response = client.post(
        "/api/caregiver/catalog/import",
        headers=headers,
        files={"file": ("lesson.md", b"# Story\nA kite rose in the wind.", "text/markdown")},
        data={"manifest": json.dumps(manifest), "request_key": "import-1"},
    )
    assert response.status_code == 202, response.text
    operation_id = response.json()["job_id"]
    assert db.get(Job, operation_id).status == "queued"
    assert run_catalog_work(settings, operation_id) == "review_ready"
    db.expire_all()
    job = db.get(Job, operation_id)
    content = db.get(ContentVersion, job.result["content_version_id"])
    assert content.status == "pending_review" and content.payload["text"].startswith("# Story")
    assert content.payload["visibility"] == "household"
    assert reconcile_catalog_work(settings) == 0


def test_media_segments_require_observed_basis_and_valid_ranges(studio):
    client, headers = studio
    payload = {
        "domain": "soccer",
        "creator": "Original coach",
        "language": "en",
        "provider": "owned",
        "duration_ms": 10000,
        "availability": "unavailable",
        "embed_permission": False,
        "age_review": "Caregiver review pending",
        "contains_child_data": False,
        "segments": [
            {
                "start_ms": 0,
                "end_ms": 11000,
                "description": "Footwork",
                "match_type": "exact",
                "evidence_basis": "transcript",
                "reviewed": True,
                "activity_ids": [],
                "skills": ["close_control"],
            }
        ],
    }
    response = client.post(
        "/api/caregiver/catalog",
        headers=headers,
        json={"kind": "video", "title": "Footwork", "payload": payload},
    )
    assert response.status_code == 422
    payload["segments"][0].update(end_ms=10000, match_type="related")
    response = client.post(
        "/api/caregiver/catalog",
        headers=headers,
        json={"kind": "video", "title": "Footwork", "payload": payload},
    )
    assert response.status_code == 201, response.text


def test_import_quota_is_reserved_under_household_lock(studio, db, owner):
    from concurrent.futures import ThreadPoolExecutor
    from types import SimpleNamespace

    from curious_relay.catalog_operations import enqueue_work
    from curious_relay.models.application import Item
    from fastapi import HTTPException
    from sqlalchemy.orm import Session

    db.add(
        Item(
            household_id=owner["household_id"],
            kind="ai_usage_limits",
            title="Limits",
            payload={"import_requests_per_day": 1, "concurrent_jobs": 1},
        )
    )
    db.commit()

    def enqueue(index):
        with Session(db.bind) as session:
            try:
                job = enqueue_work(
                    session,
                    SimpleNamespace(**owner),
                    "source_import",
                    {"text": "Instruction"},
                    f"parallel-{index}",
                )
                session.commit()
                return job.id
            except HTTPException as error:
                session.rollback()
                return error.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(enqueue, [1, 2]))
    assert results.count(429) == 1
    assert sum(isinstance(result, str) for result in results) == 1


def test_source_projection_preserves_cue_provenance_and_omits_uncertain_text(db, owner):
    from curious_relay.api_common import payload_hash
    from curious_relay.integrations.canonical import project_all
    from curious_relay.models.application import ContentVersion

    payload = {
        "domain": "soccer",
        "contains_child_data": False,
        "visibility": "household",
        "skills": ["turning"],
        "text": "Reviewed text and uncertain text.",
        "cues": [
            {"id": "cue-safe", "text": "Turn slowly.", "start_ms": 0, "end_ms": 1200, "uncertain": False},
            {
                "id": "cue-uncertain",
                "text": "Uncertain instruction.",
                "start_ms": 1200,
                "end_ms": 2000,
                "uncertain": True,
            },
        ],
    }
    row = ContentVersion(
        household_id=owner["household_id"],
        canonical_id="source-test",
        version="v1",
        kind="source",
        title="Reviewed transcript",
        payload=payload,
        payload_hash=payload_hash(payload),
        status="approved",
        indexing_status="ready",
    )
    db.add(row)
    db.flush()
    evidence, nodes, edges = project_all(row)
    assert len(evidence) == 1 and evidence[0].text == "Turn slowly."
    assert evidence[0].cue_ids == ["cue-safe"] and evidence[0].start_ms == 0
    assert evidence[0].visibility == "household" and evidence[0].household_id == owner["household_id"]
    assert all("text" not in node for node in nodes)


def test_destination_cutover_refuses_unverified_versions(studio, db, owner):
    from curious_relay.models.identity import Caregiver
    db.get(Caregiver, owner["caregiver_id"]).is_superuser = True
    db.commit()
    client, headers = studio
    response = client.post(
        "/api/caregiver/integrations/destinations/cutover",
        headers=headers,
        json={"destination": "unconfigured", "reviewed_evaluation": True, "reason": "Fixture review"},
    )
    assert response.status_code == 409


def test_live_evaluation_never_silently_substitutes_fixture(tmp_path):
    from curious_relay.integrations.demo import make_demo_service

    from evals.run import run_live_suite

    with pytest.raises(ValueError, match="explicit authorization"):
        run_live_suite(make_demo_service(), None, output_dir=tmp_path)
    with pytest.raises(ValueError, match="fixture"):
        run_live_suite(make_demo_service(), None, authorized=True, output_dir=tmp_path)


def test_authored_reviewed_visual_is_canonical_and_independent_check_hides_answers(studio, db, credentials):
    from curious_relay.models.application import ContentVersion

    client, headers = studio
    source = db.scalar(
        select(ContentVersion).where(
            ContentVersion.kind == "visual", ContentVersion.payload["domain"].as_string() == "reading"
        )
    )
    payload = copy.deepcopy(source.payload)
    payload["answer_revealing"] = True
    payload["alt_text"] = "Caregiver reviewed organizer"
    db.commit()
    created = client.post(
        "/api/caregiver/catalog",
        headers=headers,
        json={"kind": "visual", "title": "New organizer", "payload": payload},
    )
    assert created.status_code == 201, created.text
    visual = created.json()
    approved = client.post(
        f"/api/caregiver/catalog/{visual['id']}/publish",
        headers=headers,
        json={
            "payload_hash": visual["payload_hash"],
            "decision": "approved",
            "reason": "Organizer checked against exact story",
        },
    )
    assert approved.status_code == 200, approved.text
    child = client.post("/api/children", headers=headers, json={"display_name": "Visual fixture"}).json()
    client.post("/api/auth/child", headers=headers, json={"child_id": child["id"]})
    session = client.post(
        "/api/reading/sessions",
        headers=headers,
        json={"passage_id": payload["activity_id"], "mode": "learning"},
    ).json()
    assert any(visual["canonical_id"] in q["permitted_visual_ids"] for q in session["questions"])
    response = client.post(
        f"/api/visuals/{visual['canonical_id']}/exposure?session_id={session['id']}", headers=headers
    )
    assert response.status_code == 200, response.text
    assert response.json()["alt_text"] == "Caregiver reviewed organizer"
    independent = client.post(
        "/api/reading/sessions",
        headers=headers,
        json={"passage_id": payload["activity_id"], "mode": "independent"},
    ).json()
    assert all(visual["canonical_id"] not in q["permitted_visual_ids"] for q in independent["questions"])
    assert (
        client.post(
            f"/api/visuals/{visual['canonical_id']}/exposure?session_id={independent['id']}", headers=headers
        ).status_code
        == 403
    )


def test_publication_commit_cannot_retire_a_concurrently_published_newer_version(studio, db, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    from curious_relay import api_catalog
    from curious_relay.models.application import ContentVersion

    client, headers = studio
    body = {
        "kind": "source",
        "title": "Concurrent curriculum",
        "payload": {
            "domain": "reading",
            "text": "A kite rises.",
            "publisher": "Original author",
            "usage_status": "owned",
            "visibility": "household",
            "contains_child_data": False,
            "skills": ["recall"],
        },
    }
    first = client.post("/api/caregiver/catalog", headers=headers, json=body).json()
    committed, release = Event(), Event()
    original = api_catalog.decide

    def pause_after_commit(identifier, *args, **kwargs):
        result = original(identifier, *args, **kwargs)
        if identifier == first["id"]:
            committed.set()
            assert release.wait(10)
        return result

    monkeypatch.setattr(api_catalog, "decide", pause_after_commit)
    with ThreadPoolExecutor(max_workers=1) as executor:
        pending = executor.submit(
            client.post,
            f"/api/caregiver/catalog/{first['id']}/publish",
            headers=headers,
            json={
                "payload_hash": first["payload_hash"],
                "decision": "approved",
                "reason": "First exact version reviewed",
            },
        )
        assert committed.wait(10)
        second = client.post(
            "/api/caregiver/catalog",
            headers=headers,
            json={**body, "canonical_id": first["canonical_id"], "base_version_id": first["id"]},
        ).json()
        # Generic review route must have the same atomic retirement semantics.
        response = client.post(
            f"/api/caregiver/review/{second['id']}/approve",
            headers=headers,
            json={"payload_hash": second["payload_hash"]},
        )
        release.set()
        assert pending.result().status_code == 200
        assert response.status_code == 200, response.text
    db.expire_all()
    assert db.get(ContentVersion, first["id"]).status == "retired"
    assert db.get(ContentVersion, second["id"]).status == "approved"


def test_unlinked_source_refuses_enable_and_linked_source_is_canonically_retrievable(studio, db, owner):
    from types import SimpleNamespace

    from curious_relay.integrations.canonical import canonical_loader, project_all
    from curious_relay.integrations.types import Scope
    from curious_relay.models.application import ContentVersion

    client, headers = studio
    payload = {
        "domain": "soccer",
        "text": "Use soft controlled touches.",
        "publisher": "Original caregiver author",
        "usage_status": "owned",
        "visibility": "household",
        "contains_child_data": False,
        "skills": ["close_control"],
    }
    original = client.post(
        "/api/caregiver/catalog",
        headers=headers,
        json={"kind": "source", "title": "Skill note", "payload": payload},
    ).json()
    client.post(
        f"/api/caregiver/catalog/{original['id']}/publish",
        headers=headers,
        json={
            "payload_hash": original["payload_hash"],
            "decision": "approved",
            "reason": "Instructional text review",
        },
    )
    enable = {
        "payload_hash": original["payload_hash"],
        "visibility": "household",
        "acknowledge_instructional_only": True,
    }
    assert (
        client.post(
            f"/api/caregiver/integrations/catalog/{original['id']}/enable", headers=headers, json=enable
        ).status_code
        == 422
    )
    drill = db.scalar(select(ContentVersion).where(ContentVersion.kind == "drill"))
    drill.status = "approved"
    db.commit()
    linked = client.post(
        "/api/caregiver/catalog",
        headers=headers,
        json={
            "kind": "source",
            "title": "Skill note",
            "payload": payload | {"activity_ids": [drill.canonical_id]},
            "canonical_id": original["canonical_id"],
            "base_version_id": original["id"],
        },
    ).json()
    client.post(
        f"/api/caregiver/catalog/{linked['id']}/publish",
        headers=headers,
        json={
            "payload_hash": linked["payload_hash"],
            "decision": "approved",
            "reason": "Exact activity association review",
        },
    )
    assert (
        client.post(
            f"/api/caregiver/integrations/catalog/{linked['id']}/enable",
            headers=headers,
            json=enable | {"payload_hash": linked["payload_hash"]},
        ).status_code
        == 200
    )
    db.expire_all()
    row = db.get(ContentVersion, linked["id"])
    row.indexing_status = "ready"
    db.commit()
    candidate = project_all(row)[0][0]
    principal = SimpleNamespace(
        household_id=owner["household_id"], role="caregiver", child_id=None, demo=False
    )
    scope = Scope(
        domain="soccer", visibility="household", household_id=owner["household_id"], embedding_space="fixture"
    )
    assert canonical_loader(db, principal)(candidate, scope).text == "Use soft controlled touches."
    db.commit()
    client.post(
        f"/api/caregiver/integrations/catalog/{linked['id']}/disable",
        headers=headers,
        json={"payload_hash": linked["payload_hash"]},
    )
    assert canonical_loader(db, principal)(candidate, scope) is None


def test_reviewed_video_segments_enable_scoped_index_and_owned_label_cannot_bypass_permission(studio, db):
    from curious_relay.integrations.canonical import project_all
    from curious_relay.models.application import ContentVersion

    client, headers = studio
    drill = db.scalar(select(ContentVersion).where(ContentVersion.kind == "drill"))
    drill.status = "approved"
    db.commit()
    payload = {
        "domain": "soccer",
        "creator": "Synthetic original coach",
        "language": "en",
        "provider": "owned",
        "duration_ms": 10000,
        "availability": "unavailable",
        "embed_permission": False,
        "age_review": "Synthetic reviewed metadata",
        "contains_child_data": False,
        "segments": [
            {
                "start_ms": 0,
                "end_ms": 5000,
                "description": "Use controlled touches.",
                "match_type": "related",
                "evidence_basis": "curator_notes",
                "reviewed": True,
                "activity_ids": [drill.canonical_id],
                "skills": ["close_control"],
            }
        ],
    }
    created = client.post(
        "/api/caregiver/catalog",
        headers=headers,
        json={"kind": "video", "title": "Synthetic reviewed clip", "payload": payload},
    )
    assert created.status_code == 201, created.text
    row = created.json()
    assert row["payload"]["activity_ids"] == [drill.canonical_id]
    client.post(
        f"/api/caregiver/catalog/{row['id']}/publish",
        headers=headers,
        json={
            "payload_hash": row["payload_hash"],
            "decision": "approved",
            "reason": "Synthetic test fixture review",
        },
    )
    response = client.post(
        f"/api/caregiver/integrations/catalog/{row['id']}/enable",
        headers=headers,
        json={
            "payload_hash": row["payload_hash"],
            "visibility": "household",
            "acknowledge_instructional_only": True,
        },
    )
    assert response.status_code == 200, response.text
    db.expire_all()
    evidence, nodes, edges = project_all(db.get(ContentVersion, row["id"]))
    assert evidence[0].activity_id == drill.canonical_id
    assert any(relation == "HAS_SEGMENT" for _, relation, _ in edges)
    assert not any(relation == "DEMONSTRATES" for _, relation, _ in edges)
    db.commit()
    response = client.post(
        "/api/caregiver/catalog",
        headers=headers,
        json={
            "kind": "video",
            "title": "Untrusted owned label",
            "payload": payload | {"availability": "available", "url": "https://external.invalid/video"},
        },
    )
    assert response.status_code == 422


def test_source_cue_metadata_rejects_invalid_spans_before_publication(studio):
    client, headers = studio
    response = client.post(
        "/api/caregiver/catalog",
        headers=headers,
        json={
            "kind": "source",
            "title": "Malformed source cue",
            "payload": {
                "domain": "reading",
                "publisher": "Original author",
                "usage_status": "owned",
                "text": "A safe story.",
                "contains_child_data": False,
                "cues": [
                    {"id": "cue", "text": "A safe story.", "start_ms": 500, "end_ms": 100, "uncertain": False}
                ],
            },
        },
    )
    assert response.status_code == 422


def test_reviewed_visual_explicit_skill_and_source_provenance_are_projected(studio, db, owner):
    from curious_relay.models.identity import Caregiver
    db.get(Caregiver, owner["caregiver_id"]).is_superuser = True
    from curious_relay.api_common import payload_hash
    from curious_relay.integrations.canonical import project_all, supplemental_projection
    from curious_relay.models.application import ContentVersion, Item

    client, headers = studio
    original = db.scalar(
        select(ContentVersion).where(
            ContentVersion.kind == "visual", ContentVersion.payload["domain"].as_string() == "soccer"
        )
    )
    payload = copy.deepcopy(original.payload)
    drill = db.scalar(
        select(ContentVersion).where(
            ContentVersion.canonical_id == payload["activity_id"], ContentVersion.kind == "drill"
        )
    )
    drill.status = "approved"
    payload["explained_skills"] = [drill.payload["skills"][0]]
    source_payload = {
        "domain": "soccer",
        "text": "Original reviewed movement note.",
        "publisher": "Synthetic author",
        "usage_status": "owned",
        "visibility": "shared",
        "contains_child_data": False,
        "skills": drill.payload["skills"],
        "activity_ids": [drill.canonical_id],
        "activity_version_ids": [drill.version],
    }
    source = ContentVersion(
        household_id=owner["household_id"],
        kind="source",
        canonical_id="visual-source-fixture",
        version="source-v1",
        title="Synthetic visual source",
        payload=source_payload,
        payload_hash=payload_hash(source_payload),
        status="approved",
    )
    db.add(source)
    db.flush()
    grant = Item(
        household_id=owner["household_id"],
        kind="catalog_indexing_grant",
        title="Synthetic grant",
        payload={
            "content_version_id": source.id,
            "payload_hash": source.payload_hash,
            "external_enabled": True,
            "visibility": "shared",
            "authorized_by": owner["caregiver_id"],
        },
    )
    db.add(grant)
    db.commit()
    created = client.post(
        "/api/caregiver/catalog",
        headers=headers,
        json={"kind": "visual", "title": "Explicit reviewed explanation", "payload": payload},
    )
    assert created.status_code == 201, created.text
    visual = created.json()
    assert (
        client.post(
            f"/api/caregiver/catalog/{visual['id']}/publish",
            headers=headers,
            json={
                "payload_hash": visual["payload_hash"],
                "decision": "approved",
                "reason": "Diagram explains the named reviewed skill.",
            },
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/caregiver/catalog/{visual['id']}/relationships",
            headers=headers,
            json={
                "payload_hash": visual["payload_hash"],
                "target_version_id": source.id,
                "relation": "BASED_ON",
                "reason": "Diagram was authored from the exact reviewed source.",
            },
        ).status_code
        == 201
    )
    db.expire_all()
    nodes, edges = supplemental_projection(db, drill)
    assert (visual["version"], "EXPLAINS", "soccer-skill-" + payload["explained_skills"][0]) in edges
    assert (visual["version"], "BASED_ON", project_all(source)[0][0].version_id) in edges
    grant.status = "revoked"
    db.commit()
    assert not any(relation == "BASED_ON" for _, relation, _ in supplemental_projection(db, drill)[1])
    payload["explained_skills"] = ["inference"]
    assert (
        client.post(
            "/api/caregiver/catalog",
            headers=headers,
            json={"kind": "visual", "title": "Wrong coach skill", "payload": payload},
        ).status_code
        == 422
    )
