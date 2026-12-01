"""Keep derived stores on approved instructional metadata and exact SQL versions."""

import json
from types import SimpleNamespace

import pytest
from curious_relay.api_common import payload_hash
from curious_relay.coaches.catalog import load_demo_catalog
from curious_relay.integrations.canonical import canonical_loader, has_indexing_grant, project_all
from curious_relay.integrations.stores import Neo4jGraph
from curious_relay.integrations.types import Scope
from curious_relay.models.application import ContentVersion
from sqlalchemy import select


def test_approved_passage_projects_grade_metadata_without_assessment_details():
    catalog = load_demo_catalog()
    demo = catalog.passages[0]
    raw_question = next(question for question in catalog.questions if question.passage_id == demo.id)
    question = raw_question.model_dump(mode="json") | {
        "rubric": "TEST_PRIVATE_RUBRIC",
        "hints": ["TEST_PRIVATE_HINT"],
    }
    payload = demo.model_dump(mode="json") | {
        "grade_min": "2",
        "grade_max": "3",
        "strategy_version_ids": ["TEST_PRIVATE_STRATEGY"],
        "questions": [question],
    }
    row = ContentVersion(
        canonical_id=demo.id,
        version=demo.version_id,
        kind="passage",
        title=demo.title,
        payload=payload,
        payload_hash=payload_hash(payload),
        status="approved",
        indexing_status="ready",
    )
    evidence, nodes, edges = project_all(row)
    writes = []

    class RecordingDriver:
        def execute_query(self, query, *, parameters_, database_):
            writes.append(parameters_)
            return [], None, None

    scope = Scope(domain="reading", visibility="shared", embedding_space="review-fixture")
    Neo4jGraph(RecordingDriver()).upsert_projection(scope, nodes, edges)
    passage_node = next(call["props"] for call in writes if call.get("props", {}).get("kind") == "Passage")
    assert passage_node["grade_min"] == "2"
    assert passage_node["grade_max"] == "3"
    assert evidence[0].text == demo.text
    rendered = json.dumps([evidence[0].model_dump(), writes])
    for private_value in (
        "TEST_PRIVATE_RUBRIC",
        "TEST_PRIVATE_HINT",
        "TEST_PRIVATE_STRATEGY",
        "acceptable_answers",
        "evidence_locations",
    ):
        assert private_value not in rendered
    row.status = "pending_review"
    assert "grade_min" not in next(node for node in project_all(row)[1] if node["kind"] == "Passage")


@pytest.mark.parametrize("kind", ["social_story", "support_card", "external_resource", "building_project"])
def test_new_catalog_kinds_do_not_receive_external_grants_or_projections(db, owner, kind):
    payload = {"title": "Private material", "domain": "reading", "contains_child_data": False}
    row = ContentVersion(
        household_id=owner["household_id"],
        canonical_id=f"{kind}-sample",
        version=f"{kind}-v1",
        kind=kind,
        title="Private material",
        payload=payload,
        payload_hash=payload_hash(payload),
        status="approved",
        indexing_status="ready",
    )
    db.add(row)
    db.commit()
    actual = db.scalar(select(ContentVersion).where(ContentVersion.version == f"{kind}-v1"))
    assert not has_indexing_grant(db, actual)
    with pytest.raises(ValueError, match="nonpersonal instructional sources"):
        project_all(actual)


def test_url_only_youtube_embed_has_no_external_text_projection():
    payload = {
        "domain": "soccer",
        "provider": "youtube",
        "url": "https://www.youtube.com/watch?v=NU4Dc8hMczI",
        "instructions": ["TEST_ORIGINAL_FALLBACK"],
        "segments": [],
        "contains_child_data": False,
    }
    row = ContentVersion(
        canonical_id="video-candidate",
        version="video-v1",
        kind="video",
        title="Soccer video candidate",
        payload=payload,
        payload_hash=payload_hash(payload),
        status="approved",
        indexing_status="ready",
    )
    with pytest.raises(ValueError, match="no reviewed instructional text"):
        project_all(row)


def test_canonical_loader_rejects_foreign_stale_and_retired_passage_hits(db, owner):
    from curious_relay.models.application import Item
    from curious_relay.models.identity import Caregiver

    demo = load_demo_catalog().passages[0]
    payload = demo.model_dump(mode="json")
    row = ContentVersion(
        household_id=owner["household_id"],
        canonical_id=demo.id,
        version=demo.version_id,
        kind="passage",
        title=demo.title,
        payload=payload,
        payload_hash=payload_hash(payload),
        status="approved",
        indexing_status="ready",
    )
    db.add(row)
    db.get(Caregiver, owner["caregiver_id"]).is_superuser = True
    db.flush()
    db.add(
        Item(
            household_id=row.household_id,
            kind="catalog_indexing_grant",
            title="Synthetic test grant",
            status="approved",
            payload={
                "content_version_id": row.id,
                "payload_hash": row.payload_hash,
                "external_enabled": True,
                "visibility": "shared",
                "authorized_by": owner["caregiver_id"],
            },
        )
    )
    db.commit()
    evidence = project_all(row)[0][0]
    scope = Scope(domain="reading", visibility="shared", embedding_space="review-fixture")
    principal = SimpleNamespace(household_id=row.household_id, demo=False, role="caregiver")
    load = canonical_loader(db, principal)
    assert load(evidence, scope) == evidence
    assert load(evidence.model_copy(update={"version_id": "stale-projection"}), scope) is None

    foreign = SimpleNamespace(household_id="another-family", demo=False, role="caregiver")
    assert canonical_loader(db, foreign)(evidence, scope) is None

    row.status = "retired"
    db.commit()
    assert load(evidence, scope) is None
