"""Privacy, canonical authority and genuine traversal boundaries for coach retrieval."""

import json

import httpx
import pytest


def test_private_data_is_blocked_before_any_provider_dispatch():
    from curious_relay.integrations.providers import OpenAIEmbeddingProvider
    from curious_relay.integrations.types import PayloadPolicy, ProcessingDenied

    calls = []
    client = httpx.Client(transport=httpx.MockTransport(lambda r: calls.append(r)))
    provider = OpenAIEmbeddingProvider(
        api_key="test-key", model="text-embedding-3-small", dimensions=3, client=client
    )
    for kind in ["journal", "diary_audio", "child_response", "financial", "profile", "conversation"]:
        with pytest.raises(ProcessingDenied):
            provider.embed(
                ["private"],
                PayloadPolicy(data_classes={kind}, external_enabled=True, purpose="catalog_embedding"),
            )
    assert not calls


def test_embedding_adapter_sorts_returned_indexes_and_rejects_space_mismatch():
    from curious_relay.integrations.providers import OpenAIEmbeddingProvider
    from curious_relay.integrations.types import PayloadPolicy, ProviderFailure

    def handler(request):
        assert request.url.path == "/v1/embeddings"
        payload = json.loads(request.content)
        assert payload["model"] == "text-embedding-3-small"
        return httpx.Response(
            200,
            json={
                "model": payload["model"],
                "data": [
                    {"index": 1, "embedding": [0.0, 1.0, 0.0]},
                    {"index": 0, "embedding": [1.0, 0.0, 0.0]},
                ],
            },
        )

    provider = OpenAIEmbeddingProvider(
        api_key="test-key",
        model="text-embedding-3-small",
        dimensions=3,
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    policy = PayloadPolicy(
        data_classes={"public_catalog"}, external_enabled=True, purpose="catalog_embedding"
    )
    assert provider.embed(["passing", "receiving"], policy) == [[1, 0, 0], [0, 1, 0]]
    provider.dimensions = 2
    with pytest.raises(ProviderFailure):
        provider.embed(["passing", "receiving"], policy)


def test_generation_uses_responses_endpoint_and_never_stores_or_calls_tools():
    from curious_relay.integrations.providers import OpenAIGenerationProvider
    from curious_relay.integrations.types import PayloadPolicy

    def handler(request):
        payload = json.loads(request.content)
        assert request.url.path == "/v1/responses"
        assert payload["store"] is False
        assert "tools" not in payload
        return httpx.Response(
            200,
            json={
                "model": "configured-model",
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "content": [{"type": "output_text", "text": "A supported explanation."}],
                    }
                ],
                "usage": {"input_tokens": 5, "output_tokens": 4},
            },
        )

    provider = OpenAIGenerationProvider(
        api_key="test", model="configured-model", client=httpx.Client(transport=httpx.MockTransport(handler))
    )
    result = provider.generate(
        "approved catalog text",
        PayloadPolicy(data_classes={"public_catalog"}, external_enabled=True, purpose="catalog_explanation"),
    )
    assert result.text == "A supported explanation."
    assert result.usage["output_tokens"] == 4


def test_missing_provider_configuration_is_unavailable_not_fixture():
    from curious_relay.integrations.providers import OpenAIEmbeddingProvider
    from curious_relay.integrations.types import PayloadPolicy, ProviderUnavailable

    provider = OpenAIEmbeddingProvider(api_key="", model="text-embedding-3-small", dimensions=3)
    with pytest.raises(ProviderUnavailable):
        provider.embed(
            ["soccer"],
            PayloadPolicy(
                data_classes={"public_catalog"}, external_enabled=True, purpose="catalog_embedding"
            ),
        )


def request(domain="soccer", skill="passing", ids=None):
    from curious_relay.integrations.types import PayloadPolicy, RetrievalRequest, Scope

    return RetrievalRequest(
        scope=Scope(domain=domain, visibility="shared", embedding_space="fixture-lexical-v1"),
        target_skill=skill,
        query="passing partner gate",
        eligible_activity_ids=ids or [],
        policy=PayloadPolicy(
            data_classes={"public_catalog"}, external_enabled=False, purpose="catalog_query"
        ),
    )


def test_demo_graph_paths_follow_assessed_reading_skill_not_topic():
    from curious_relay.integrations.demo import make_demo_service

    service = make_demo_service()
    result = service.retrieve(request("reading", "inference", ["passage-shared-goal", "passage-quiet-ball"]))
    assert [item.activity_id for item in result.evidence] == ["passage-shared-goal"]
    assert result.paths
    assert "ASSESSES" in result.paths[0].relationships
    assert result.mode == "explicit_local_fixture"


def test_canonical_tombstone_and_version_change_override_derived_results():
    from curious_relay.integrations.demo import make_demo_service

    service = make_demo_service()
    original = service.canonical_loader
    service.canonical_loader = lambda candidate, scope: original(candidate, scope).model_copy(
        update={"deleted": True}
    )
    assert service.retrieve(request(ids=["drill-partner-gate"])).evidence == []
    service.canonical_loader = lambda candidate, scope: original(candidate, scope).model_copy(
        update={"version_id": "new-version"}
    )
    assert service.retrieve(request(ids=["drill-partner-gate"])).evidence == []


def test_empty_eligible_set_never_broadens_to_all_content():
    from curious_relay.integrations.demo import make_demo_service

    assert make_demo_service().retrieve(request()).evidence == []


def test_scope_namespaces_and_embedding_spaces_are_separate():
    from curious_relay.integrations.types import Scope

    a = Scope(domain="reading", visibility="household", household_id="one", embedding_space="model-a")
    b = Scope(domain="reading", visibility="household", household_id="two", embedding_space="model-a")
    assert a.namespace != b.namespace
    assert a.namespace != a.model_copy(update={"embedding_space": "model-b"}).namespace
    with pytest.raises(ValueError):
        Scope(domain="reading", visibility="household", embedding_space="model-a")


def test_pinecone_filter_uses_exact_chunk_ids_and_compatible_space():
    from curious_relay.integrations.stores import PineconeVectors
    from curious_relay.integrations.types import Scope

    class Index:
        def query(self, **kwargs):
            self.kwargs = kwargs
            return {"matches": []}

    index = Index()
    store = PineconeVectors(index=index, embedding_space="space-v1", dimensions=2)
    scope = Scope(domain="soccer", visibility="shared", embedding_space="space-v1")
    store.search(scope, [0.1, 0.2], ["chunk-allowed"], 3)
    filters = index.kwargs["filter"]["$and"]
    assert {"chunk_id": {"$in": ["chunk-allowed"]}} in filters
    assert {"domain": {"$eq": "soccer"}} in filters
    assert index.kwargs["namespace"] == scope.namespace
    assert index.kwargs["include_metadata"] is True


def test_bounded_workflow_calls_authorization_and_keeps_only_references_in_state():
    from curious_relay.integrations.demo import make_demo_service
    from curious_relay.integrations.workflows import build_coach_workflow

    calls = []
    service = make_demo_service()
    graph = build_coach_workflow(
        service,
        lambda state: calls.append(state["request_id"]),
        lambda state: request(ids=["drill-partner-gate"]),
        lambda bundle: None,
    )
    result = graph.invoke({"request_id": "authorized-request"}, {"recursion_limit": 12})
    assert calls == ["authorized-request", "authorized-request"]
    assert result["evidence_ids"]
    assert "text" not in result and "query" not in result


def test_checkpoint_expiry_deletes_threads_and_rejects_future_deadlines():
    from datetime import UTC, datetime, timedelta

    from curious_relay.integrations.workflows import cleanup_expired_threads

    class Saver:
        def __init__(self):
            self.deleted = []

        def delete_thread(self, identifier):
            self.deleted.append(identifier)

    saver = Saver()
    now = datetime.now(UTC)
    deleted = cleanup_expired_threads(
        saver, [("expired", now - timedelta(seconds=1)), ("active", now + timedelta(days=1))], now
    )
    assert deleted == ["expired"]
    assert saver.deleted == ["expired"]


def test_evaluation_executes_fourteen_cases_and_exports_actual_results(tmp_path):
    from evals.run import run_suite

    report = run_suite(tmp_path)
    assert len(report["results"]) == 42
    assert report["execution_mode"] == "explicit_local_fixture"
    assert report["live_quality_verified"] is False
    assert {r["baseline"] for r in report["results"]} == {"vector_only", "filtered_vector", "graph_vector"}
    assert list(tmp_path.glob("*.json")) and list(tmp_path.glob("*.csv"))


def test_local_ingestion_preserves_short_passages_and_blocks_paths_outside_root(tmp_path):
    from curious_relay.integrations.ingestion import chunk_text, extract_local_text

    source = tmp_path / "passage.md"
    source.write_text("# A title\n\nOne short passage stays together.")
    text = extract_local_text(source, tmp_path)
    assert chunk_text(text, kind="passage") == [text]
    with pytest.raises(ValueError):
        extract_local_text(tmp_path / ".." / "outside.txt", tmp_path)
    pieces = chunk_text(" ".join(str(n) for n in range(15)), max_words=6, overlap_words=2)
    assert pieces == ["0 1 2 3 4 5", "4 5 6 7 8 9", "8 9 10 11 12 13", "12 13 14"]


def test_grounded_generation_rejects_invented_citations_or_changed_quotes():
    from curious_relay.integrations.demo import make_demo_service
    from curious_relay.integrations.explanations import validate_grounded_response

    bundle = make_demo_service().retrieve(request(ids=["drill-partner-gate"]))
    item = bundle.evidence[0]
    sentence = item.text.split(". ", 1)[0] + "."
    valid = {"statements": [{"chunk_id": item.chunk_id, "quote": sentence}]}
    assert validate_grounded_response(valid, bundle)["statements"][0]["quote"] == sentence
    with pytest.raises(ValueError):
        validate_grounded_response({"statements": [{"chunk_id": "invented", "quote": "hello"}]}, bundle)
    with pytest.raises(ValueError):
        validate_grounded_response(
            {"statements": [{"chunk_id": item.chunk_id, "quote": "Use six players."}]}, bundle
        )


def test_publication_resume_rechecks_exact_hash_before_side_effect():
    from curious_relay.integrations.workflows import build_publication_workflow
    from langgraph.checkpoint.memory import InMemorySaver
    from langgraph.types import Command

    published = []
    graph = build_publication_workflow(
        lambda state: None,
        lambda state: None,
        lambda state: published.append(state),
        checkpointer=InMemorySaver(),
    )
    config = {"configurable": {"thread_id": "synthetic-test-thread"}, "recursion_limit": 12}
    initial = graph.invoke(
        {"request_id": "r1", "content_version_id": "v1", "payload_hash": "hash-v1"}, config
    )
    assert initial["status"] == "awaiting_review"
    assert not published
    with pytest.raises(ValueError):
        graph.invoke(Command(resume={"approved": True, "payload_hash": "different-hash"}), config)
    assert not published


def test_neo4j_template_uses_relationships_and_scoped_parameters_not_query_interpolation():
    from curious_relay.integrations.stores import Neo4jGraph

    class Driver:
        def execute_query(self, query, **kwargs):
            self.query, self.parameters = str(query), kwargs["parameters_"]
            return [], None, None

    driver = Driver()
    graph = Neo4jGraph(driver)
    graph.traverse(request(ids=["drill-partner-gate"]))
    assert "[:DEVELOPS]" in driver.query and "[:SUPPORTED_BY]" in driver.query
    assert "drill-partner-gate" not in driver.query
    assert driver.parameters["eligible"] == ["drill-partner-gate"]
    assert driver.parameters["scope"] == "shared"


def test_live_service_refuses_unapproved_fixture_records():
    from curious_relay.integrations.demo import make_demo_service

    service = make_demo_service()
    service.mode = "live"
    service.allow_unreviewed_fixture = False
    assert service.retrieve(request(ids=["drill-partner-gate"])).evidence == []


def test_evidence_api_explicit_demo_is_scoped_and_omits_technical_paths(app, authenticated, db):
    from curious_relay.api_integrations import router
    from curious_relay.models.identity import Household
    from curious_relay.seed import seed_household
    from sqlalchemy import select

    seed_household(db, db.scalar(select(Household)))

    if not any(getattr(route, "path", "") == "/api/coaches/{domain}/evidence" for route in app.routes):
        app.include_router(router, prefix="/api")
    client, headers = authenticated
    child = client.post("/api/children", json={"display_name": "Synthetic River"}, headers=headers).json()
    client.post("/api/auth/child", json={"child_id": child["id"]}, headers=headers)
    body = {
        "mode": "demo",
        "target_skill": "close_control",
        "activity_ids": ["drill-close-gates"],
        "soccer": {
            "target_skill": "close_control",
            "minutes": 8,
            "participants": 1,
            "equipment": ["ball", "cones"],
            "location": "outdoor",
            "space_m2": 25,
            "age": 8,
            "difficulty": 1,
        },
    }
    response = client.post("/api/coaches/soccer/evidence", json=body, headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["sources"]
    assert "paths" not in response.json() and "graph_paths" not in response.text
    assert "acceptable_answers" not in response.text and "rubric" not in response.text
    live = client.post("/api/coaches/soccer/evidence", json=body | {"mode": "live"}, headers=headers)
    assert live.status_code == 503
    assert client.get("/api/caregiver/evaluation/status").status_code == 403


def test_readiness_requires_fresh_query_results_not_only_upsert_acknowledgments():
    from curious_relay.integrations.demo import make_demo_service
    from curious_relay.integrations.ingestion import verify_index_readiness

    service = make_demo_service()
    req = request(ids=["drill-partner-gate"])
    expected = service.graph.traverse(req)

    class PendingVectorStore:
        def verify(self, scope, evidence):
            return True

        def search(self, scope, vector, ids, budget):
            return []

    assert not verify_index_readiness(
        service.graph, PendingVectorStore(), service.embedder, req, expected, [[0.0] * 256 for _ in expected]
    )


def _catalog_operation(db):
    from curious_relay.models.application import ContentVersion, Item, Job
    from curious_relay.models.identity import Caregiver, Household
    from curious_relay.seed import seed_household
    from sqlalchemy import select

    household = db.scalar(select(Household))
    seed_household(db, household)
    row = db.scalar(select(ContentVersion).where(ContentVersion.kind == "drill"))
    row.status = "approved"  # Explicit synthetic test approval, not a review of production samples.
    actor = db.scalar(select(Caregiver))
    actor.is_superuser = True  # This fixture issues a platform publication grant.
    db.add(
        Item(
            household_id=household.id,
            kind="catalog_indexing_grant",
            title="Synthetic test grant",
            status="approved",
            payload={
                "content_version_id": row.id,
                "payload_hash": row.payload_hash,
                "external_enabled": True,
                "visibility": "shared",
                "authorized_by": actor.id,
            },
        )
    )
    job = Job(
        household_id=household.id,
        kind="catalog_index",
        resource_id=row.id,
        result={"expected_hash": row.payload_hash, "expected_version": row.version},
    )
    db.add(job)
    db.commit()
    return row, job


def test_catalog_worker_has_an_independent_disabled_gate(settings, db, owner):
    from curious_relay.integrations.config import IntegrationSettings
    from curious_relay.jobs import run_catalog_operation

    row, job = _catalog_operation(db)
    calls = []
    result = run_catalog_operation(
        settings, job.id, indexer=lambda *a, **kw: calls.append(a), integration_settings=IntegrationSettings()
    )
    assert result == "disabled"
    assert not calls
    db.expire_all()
    assert job.status == "disabled"
    assert row.indexing_status == "disabled"


def test_catalog_worker_retries_are_bounded_and_do_not_depend_on_speech(settings, db, owner):
    from datetime import timedelta

    from curious_relay.integrations.config import IntegrationSettings
    from curious_relay.jobs import run_catalog_operation
    from curious_relay.models.application import now

    row, job = _catalog_operation(db)
    configured = IntegrationSettings(
        catalog_external_enabled=True,
        neo4j_uri="bolt://invalid",
        neo4j_password="synthetic",
        pinecone_api_key="synthetic",
        pinecone_host="invalid",
        openai_api_key="synthetic",
    )

    def pending(*args, **kwargs):
        return "pending_verification"  # Service double: no network call is performed.

    assert settings.transcription_enabled is False
    for attempt in range(3):
        outcome = run_catalog_operation(settings, job.id, indexer=pending, integration_settings=configured)
        db.expire_all()
        if attempt < 2:
            assert outcome == "retry"
            job.lease_until = now() - timedelta(seconds=1)
            db.commit()
    assert outcome == "failed"
    db.expire_all()
    assert job.attempts == 3 and row.indexing_status == "failed"


def test_catalog_reconciliation_caps_false_queue_success(settings, db, owner):
    from curious_relay.integrations.catalog_jobs import reconcile_catalog_operations
    from curious_relay.jobs import dispatch_outbox, initialize_queue
    from curious_relay.models.application import Outbox
    from sqlalchemy import text

    row, job = _catalog_operation(db)
    initialize_queue(settings)
    db.add(Outbox(household_id=job.household_id, kind="catalog_operation", resource_id=job.id))
    db.commit()
    for attempt in range(3):
        assert dispatch_outbox(settings) >= 1
        db.execute(text("UPDATE procrastinate_jobs SET status='succeeded' WHERE status='todo'"))
        db.commit()
        assert reconcile_catalog_operations(settings) >= 1
        db.expire_all()
        assert job.status == ("failed" if attempt == 2 else "queued")
    assert row.indexing_status == "failed"
    assert job.attempts == 0  # Queue status never proves a canonical attempt actually started.


def test_catalog_publication_grant_can_be_revoked_without_external_calls(authenticated, db):
    from curious_relay.integrations.canonical import has_indexing_grant
    from curious_relay.models.application import Outbox
    from sqlalchemy import select

    row, job = _catalog_operation(db)
    client, headers = authenticated
    stale = client.post(
        f"/api/caregiver/integrations/catalog/{row.id}/disable",
        json={"payload_hash": "stale"},
        headers=headers,
    )
    assert stale.status_code == 409
    revoked = client.post(
        f"/api/caregiver/integrations/catalog/{row.id}/disable",
        json={"payload_hash": row.payload_hash},
        headers=headers,
    )
    assert revoked.status_code == 200, revoked.text
    db.expire_all()
    assert not has_indexing_grant(db, row)
    assert row.indexing_status == "deletion_pending"
    assert job.status == "canceled"
    assert db.scalar(select(Outbox.id).where(Outbox.kind == "remove_index", Outbox.resource_id == row.id))


def test_orphan_janitor_removes_only_old_untracked_uuid_objects(settings, db, tmp_path):
    import os
    from datetime import timedelta
    from uuid import uuid4

    from curious_relay.jobs import cleanup_orphaned_media
    from curious_relay.models.application import now
    from curious_relay.storage import LocalMediaStore

    store = LocalMediaStore(settings.media_root)
    old = store.put(b"abandoned synthetic recording")
    recent = store.put(b"new upload still in transaction")
    old_time = (now() - timedelta(hours=25)).timestamp()
    os.utime(store.path(old), (old_time, old_time))
    outside = tmp_path / "outside.txt"
    outside.write_text("keep me")
    (settings.media_root / f"{uuid4()}.wav").symlink_to(outside)
    result = cleanup_orphaned_media(settings)
    assert result["deleted"] == 1
    assert not store.exists(old) and store.exists(recent)
    assert outside.read_text() == "keep me"


def test_work_janitor_handles_crash_directories_without_following_symlinks(settings, tmp_path):
    import os
    from datetime import timedelta

    from curious_relay.jobs import cleanup_abandoned_work
    from curious_relay.models.application import now

    root = settings.media_root
    old = root / ".work" / "speech-abcdefgh"
    recent = root / ".materialized" / "relay-private-media-abcdefgh"
    old_materialized = root / ".materialized" / "relay-private-media-ijklmnop"
    for directory in [old, recent, old_materialized]:
        directory.mkdir(parents=True)
        (directory / "result.json").write_text("synthetic private temporary words")
    outside = tmp_path / "outside-secret"
    outside.mkdir()
    (outside / "keep.txt").write_text("must survive")
    (old / "outside-link").symlink_to(outside, target_is_directory=True)
    (root / ".work" / "speech-symlink1").symlink_to(outside, target_is_directory=True)
    cutoff = (now() - timedelta(hours=25)).timestamp()
    for directory in [old, old_materialized]:
        os.utime(directory, (cutoff, cutoff))
    assert cleanup_abandoned_work(settings)["deleted"] == 2
    assert not old.exists() and not old_materialized.exists()
    assert recent.exists() and (outside / "keep.txt").read_text() == "must survive"


def test_work_janitor_skips_active_inference_and_symlinked_parent(settings, tmp_path):
    import fcntl
    import os
    from datetime import timedelta

    from curious_relay.jobs import cleanup_abandoned_work
    from curious_relay.models.application import now

    root = settings.media_root
    old = root / ".work" / "speech-abcdefgh"
    old.mkdir(parents=True)
    cutoff = (now() - timedelta(hours=25)).timestamp()
    os.utime(old, (cutoff, cutoff))
    outside = tmp_path / "outside-materialized"
    outside.mkdir()
    (root / ".materialized").symlink_to(outside, target_is_directory=True)
    with (root / ".speech-worker.lock").open("a") as active:
        fcntl.flock(active, fcntl.LOCK_EX)
        result = cleanup_abandoned_work(settings)
        assert result["active"] is True and result["deleted"] == 0
        assert old.exists()
    assert cleanup_abandoned_work(settings)["deleted"] == 1
    assert outside.exists()


def test_pinecone_projection_uses_immutable_record_ids_and_only_supported_metadata():
    from curious_relay.integrations.demo import make_demo_service
    from curious_relay.integrations.stores import PineconeVectors
    from curious_relay.integrations.types import Scope

    item = next(iter(make_demo_service().graph.corpus.values()))

    class Index:
        def upsert(self, **kwargs):
            self.rows = kwargs["vectors"]

    index = Index()
    store = PineconeVectors(index=index, embedding_space="test-space", dimensions=2)
    store.upsert(
        Scope(domain="soccer", visibility="shared", embedding_space="test-space"), [item], [[0.1, 0.2]]
    )
    assert index.rows[0]["id"] == item.version_id
    assert "text" not in index.rows[0]["metadata"]
    assert all(value is not None for value in index.rows[0]["metadata"].values())


def test_expired_audio_also_removes_private_recognition_job_results(settings, db, owner):
    from datetime import timedelta

    from curious_relay.jobs import cleanup_expired_media
    from curious_relay.models.application import Job, Media, now
    from curious_relay.storage import LocalMediaStore

    store = LocalMediaStore(settings.media_root)
    media = Media(
        household_id=owner["household_id"],
        key=store.put(b"synthetic"),
        content_type="audio/wav",
        purpose="diary",
        size=9,
        sha256="0" * 64,
        expires_at=now() - timedelta(seconds=1),
    )
    db.add(media)
    db.flush()
    job = Job(
        household_id=owner["household_id"],
        kind="diary_transcription",
        resource_id="synthetic-draft",
        media_id=media.id,
        status="review_ready",
        result={"text": "Synthetic private draft"},
    )
    db.add(job)
    db.commit()
    assert cleanup_expired_media(settings) == 1
    db.expire_all()
    assert job.result == {} and job.status == "expired"


def test_catalog_late_generation_cannot_claim_success(settings, db, owner):
    from curious_relay.integrations.config import IntegrationSettings
    from curious_relay.jobs import run_catalog_operation, transaction
    from curious_relay.models.application import Job

    row, job = _catalog_operation(db)
    configured = IntegrationSettings(
        catalog_external_enabled=True,
        neo4j_uri="bolt://invalid",
        neo4j_password="synthetic",
        pinecone_api_key="synthetic",
        pinecone_host="invalid",
        openai_api_key="synthetic",
    )

    def replaced(*args, **kwargs):
        with transaction(settings) as separate:
            separate.get(Job, job.id).generation = "new-worker-generation"
        return "ready"

    assert (
        run_catalog_operation(settings, job.id, indexer=replaced, integration_settings=configured)
        == "superseded"
    )
    db.expire_all()
    assert row.indexing_status != "ready"


def test_stale_graph_path_cannot_justify_current_vector_evidence():
    from curious_relay.integrations.demo import make_demo_service

    service = make_demo_service()
    traverse = service.graph.traverse
    service.graph.traverse = lambda req: [
        p.model_copy(update={"version_id": "stale-v0"}) for p in traverse(req)
    ]
    result = service.retrieve(request(ids=["drill-partner-gate"]))
    assert result.evidence == [] and result.paths == []


def test_quote_validation_cannot_strip_safety_negation():
    from curious_relay.integrations.demo import make_demo_service
    from curious_relay.integrations.explanations import validate_grounded_response

    service = make_demo_service()
    bundle = service.retrieve(request(skill="shielding", ids=["drill-shield-shadow"]))
    with pytest.raises(ValueError):
        validate_grounded_response(
            {"statements": [{"chunk_id": "chunk-drill-shield-shadow", "quote": "push or hold."}]}, bundle
        )


def test_generated_response_is_discarded_when_source_permission_changes():
    from curious_relay.integrations.demo import make_demo_service
    from curious_relay.integrations.explanations import prepare_response
    from curious_relay.integrations.types import GenerationResult

    service = make_demo_service()
    req = request(ids=["drill-partner-gate"])
    bundle = service.retrieve(req)
    sentence = bundle.evidence[0].text.split(". ", 1)[0] + "."

    class RevokingProvider:
        def generate(self, prompt, policy):
            service.canonical_loader = lambda candidate, scope: None
            return GenerationResult(
                text=json.dumps(
                    {"statements": [{"chunk_id": "chunk-drill-partner-gate", "quote": sentence}]}
                ),
                provider="test-double",
                model="test-double",
            )

    response = prepare_response(service, req, bundle, provider=RevokingProvider())
    assert response["sources"] == [] and response["statements"] == []


def test_publication_api_records_real_checkpoint_and_rejects_stale_hash(authenticated, db, settings):
    from datetime import timedelta

    from curious_relay.integrations.workflows import cleanup_workflow_state
    from curious_relay.models.application import ContentVersion, Item, now
    from curious_relay.models.identity import Household
    from curious_relay.seed import seed_household
    from sqlalchemy import select, text

    seed_household(db, db.scalar(select(Household)))
    row = db.scalar(select(ContentVersion).where(ContentVersion.kind == "drill"))
    db.commit()
    client, headers = authenticated
    stale = client.post(
        f"/api/caregiver/review/{row.id}/approve", json={"payload_hash": "wrong"}, headers=headers
    )
    assert stale.status_code == 409
    approved = client.post(
        f"/api/caregiver/review/{row.id}/approve", json={"payload_hash": row.payload_hash}, headers=headers
    )
    assert approved.status_code == 200, approved.text
    db.expire_all()
    workflow = db.scalar(select(Item).where(Item.kind == "publication_workflow"))
    assert workflow is not None and workflow.status == "published"
    assert (
        db.scalar(
            text("SELECT count(*) FROM relay_workflows.checkpoints WHERE thread_id=:id"), {"id": workflow.id}
        )
        > 0
    )
    workflow.payload = workflow.payload | {"expires_at": (now() - timedelta(seconds=1)).isoformat()}
    db.commit()
    assert cleanup_workflow_state(settings) == 1
    db.expire_all()
    assert workflow.status == "expired"
    assert (
        db.scalar(
            text("SELECT count(*) FROM relay_workflows.checkpoints WHERE thread_id=:id"), {"id": workflow.id}
        )
        == 0
    )


def test_publication_resume_rejects_deactivated_caregiver(authenticated, db, monkeypatch):
    from curious_relay.integrations import workflows
    from curious_relay.models.application import ContentVersion
    from curious_relay.models.identity import Caregiver, Household
    from curious_relay.seed import seed_household
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    seed_household(db, db.scalar(select(Household)))
    row = db.scalar(select(ContentVersion).where(ContentVersion.kind == "drill"))
    actor_id = db.scalar(select(Caregiver.id))
    db.commit()
    original = workflows.build_publication_workflow

    def disable_during_prepare(authorize, validate, publish, **kwargs):
        calls = 0

        def changing_authorization(state):
            nonlocal calls
            authorize(state)
            calls += 1
            if calls == 1:
                with Session(db.get_bind()) as other:
                    other.get(Caregiver, actor_id).is_active = False
                    other.commit()

        return original(changing_authorization, validate, publish, **kwargs)

    monkeypatch.setattr(workflows, "build_publication_workflow", disable_during_prepare)
    client, headers = authenticated
    response = client.post(
        f"/api/caregiver/review/{row.id}/approve", json={"payload_hash": row.payload_hash}, headers=headers
    )
    assert response.status_code == 403
    db.expire_all()
    assert row.status == "pending_review"


def test_imported_private_media_captions_keep_scope_and_display_permission(
    authenticated, settings, db, owner
):
    from curious_relay.models.application import ContentVersion, Lesson, Media
    from curious_relay.storage import LocalMediaStore

    client, headers = authenticated
    profile = client.post(
        "/api/children", json={"display_name": "Synthetic private lesson learner"}, headers=headers
    ).json()
    media = Media(
        household_id=owner["household_id"],
        child_id=profile["id"],
        purpose="lesson",
        key=LocalMediaStore(settings.media_root).put(b"synthetic instructional media"),
        content_type="audio/wav",
        size=28,
        sha256="0" * 64,
    )
    db.add(media)
    db.commit()
    imported = client.post(
        "/api/caregiver/lessons/import",
        data={
            "title": "Private original",
            "rights_basis": "Original synthetic instructional recording",
            "format": "txt",
            "duration_ms": 1000,
            "media_id": media.id,
        },
        files={"file": ("captions.txt", b"Private synthetic teaching words.", "text/plain")},
        headers=headers,
    )
    assert imported.status_code == 200, imported.text
    lesson = db.get(Lesson, imported.json()["id"])
    version = db.get(ContentVersion, lesson.transcript_version_id)
    assert lesson.child_id == profile["id"] and version.child_id == profile["id"]
    edited = client.patch(
        f"/api/caregiver/lessons/{lesson.id}/transcript",
        json={"expected_version_id": version.id, "cues": []},
        headers=headers,
    )
    assert edited.status_code == 200, edited.text
    db.expire_all()
    assert db.get(ContentVersion, lesson.transcript_version_id).child_id == profile["id"]
    lesson.permissions = {}  # Missing display permission must fail closed even in demonstration mode.
    db.commit()
    assert (
        client.post("/api/auth/child", json={"child_id": profile["id"]}, headers=headers).status_code == 200
    )
    assert client.get("/api/lessons").json()["items"] == []


def test_media_cleanup_does_not_wait_for_job_lock_while_holding_media(settings, db, owner, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from datetime import timedelta
    from threading import Event

    from curious_relay import jobs
    from curious_relay.models.application import Job, Media, now
    from curious_relay.storage import LocalMediaStore
    from sqlalchemy import select

    store = LocalMediaStore(settings.media_root)
    media = Media(
        household_id=owner["household_id"],
        key=store.put(b"synthetic"),
        content_type="audio/wav",
        purpose="diary",
        size=9,
        sha256="0" * 64,
        expires_at=now() - timedelta(seconds=1),
    )
    db.add(media)
    db.flush()
    job = Job(
        household_id=owner["household_id"],
        kind="diary_transcription",
        resource_id="synthetic-draft",
        media_id=media.id,
        status="review_ready",
        result={"text": "Synthetic private draft"},
    )
    db.add(job)
    db.commit()
    removed = Event()
    delete = store.delete

    def record_delete(key):
        delete(key)
        removed.set()

    monkeypatch.setattr(store, "delete", record_delete)
    monkeypatch.setattr(jobs, "media_store", lambda configured: store)
    with ThreadPoolExecutor(max_workers=1) as pool:
        with jobs.transaction(settings) as worker:
            worker.scalar(select(Job).where(Job.id == job.id).with_for_update())
            cleanup = pool.submit(jobs.cleanup_expired_media, settings)
            assert removed.wait(timeout=5), "cleanup waited for Job while retaining Media lock"
            assert cleanup.result(timeout=5) == 1
            expired = worker.scalar(select(Media).where(Media.id == media.id).with_for_update(read=True))
            assert expired.deleted_at is not None
    jobs.cleanup_expired_media(settings)
    db.expire_all()
    assert job.result == {} and job.status == "expired"
