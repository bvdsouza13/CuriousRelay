"""Live adapter construction and durable canonical indexing; disabled unless explicitly configured."""

from contextlib import contextmanager
from types import SimpleNamespace

from neo4j import GraphDatabase
from pinecone import Pinecone

from .canonical import allowed_rows, has_indexing_grant, project_all
from .config import IntegrationSettings
from .ingestion import verify_index_readiness
from .processing_lock import processing_barrier
from .providers import OpenAIEmbeddingProvider, OpenAIGenerationProvider
from .retrieval import RetrievalService
from .stores import Neo4jGraph, PineconeVectors
from .types import PayloadPolicy, ProviderUnavailable, RetrievalRequest, Scope


@contextmanager
def live_components(config: IntegrationSettings, loader):
    if not config.availability()["configured"]:
        raise ProviderUnavailable("Live catalog retrieval is disabled or missing configuration.")
    driver = GraphDatabase.driver(
        config.neo4j_uri,
        auth=(config.neo4j_user, config.neo4j_password),
        connection_timeout=10,
        max_transaction_retry_time=10,
    )
    pinecone = Pinecone(api_key=config.pinecone_api_key)
    index = pinecone.Index(host=config.pinecone_host)
    embedder = OpenAIEmbeddingProvider(
        api_key=config.openai_api_key, model=config.embedding_model, dimensions=config.embedding_dimensions
    )
    graph = Neo4jGraph(driver, database=config.neo4j_database)
    vectors = PineconeVectors(index=index, embedding_space=embedder.space_id, dimensions=embedder.dimensions)
    try:
        yield (
            RetrievalService(graph, vectors, embedder, loader),
            OpenAIGenerationProvider(api_key=config.openai_api_key, model=config.generation_model),
        )
    finally:
        driver.close()
        index.close()
        pinecone.close()


@processing_barrier("content")
def index_content_version(
    settings,
    content_version_id: str,
    *,
    integration_settings=None,
    operation_id=None,
    generation=None,
    destination="primary",
):
    from curious_relay.jobs import transaction
    from curious_relay.models.application import ContentVersion

    from .destinations import destination_config

    config = destination_config(integration_settings or IntegrationSettings(), destination)
    with transaction(settings) as db:
        row = db.get(ContentVersion, content_version_id)
        if row is None or not has_indexing_grant(db, row):
            raise ValueError("content has no current approved external-publication grant")
        expected_hash, expected_version = row.payload_hash, row.version
        principal = SimpleNamespace(
            household_id=row.household_id, role="caregiver", child_id=None, demo=False
        )
        evidence_items, nodes, edges = project_all(row)
        from .canonical import supplemental_projection

        extra_nodes, extra_edges = supplemental_projection(db, row)
        nodes.extend(extra_nodes)
        edges.extend(extra_edges)
        evidence = evidence_items[0]
        from .destinations import receipt

        receipt(db, row, destination, config, graph_ready=False, vector_ready=False)
        skill = (
            row.payload["skills"][0]
            if row.kind == "drill"
            else row.payload["questions"][0]["skill"]
            if row.kind == "passage"
            else (
                row.payload.get("skills")
                or [s for segment in row.payload.get("segments", []) for s in segment.get("skills", [])]
            )[0]
        )

    def guard(db):
        if operation_id is not None:
            from curious_relay.models.application import Job, now

            job = db.get(Job, operation_id)
            if (
                not job
                or job.generation != generation
                or job.status != "processing"
                or not job.lease_until
                or job.lease_until <= now()
            ):
                raise ValueError("catalog operation was superseded or expired")
        fresh = db.get(ContentVersion, content_version_id)
        from curious_relay.lifecycle import is_erased

        from .canonical import instructional_rows

        if is_erased(db, principal.household_id, content_id=content_version_id):
            raise ValueError("Content was erased.")
        current_ids = {
            r.id
            for r in allowed_rows(db, principal, evidence.domain)
            + instructional_rows(db, principal, evidence.domain)
        }
        if (
            fresh is None
            or fresh.id not in current_ids
            or fresh.version != expected_version
            or fresh.payload_hash != expected_hash
            or not has_indexing_grant(db, fresh)
        ):
            raise ValueError("content was changed, deleted, retired or lost publication permission")
        return fresh

    with live_components(config, lambda candidate, scope: None) as (service, _):
        scope = Scope(
            domain=evidence.domain,
            visibility=evidence.visibility,
            household_id=principal.household_id,
            embedding_space=service.embedder.space_id,
        )
        policy = PayloadPolicy(
            data_classes={"public_catalog"}
            if evidence.visibility == "shared"
            else {"instructional_resource"},
            instructional_only=True,
            external_enabled=config.catalog_external_enabled,
            purpose="catalog_embedding",
        )
        with transaction(settings) as db:
            guard(db)
        values = []
        for start in range(0, len(evidence_items), 64):
            with transaction(settings) as db:
                guard(db)
            values.extend(
                service.embedder.embed([item.text for item in evidence_items[start : start + 64]], policy)
            )
        with transaction(settings) as db:
            guard(db)
        service.graph.upsert_projection(scope, nodes, edges)
        with transaction(settings) as db:
            guard(db)
        service.vectors.upsert(scope, evidence_items, values)
        request = RetrievalRequest(
            scope=scope,
            target_skill=skill,
            query=skill,
            eligible_activity_ids=sorted({item.activity_id for item in evidence_items}),
            policy=policy,
        )
        ready = verify_index_readiness(
            service.graph, service.vectors, service.embedder, request, evidence_items, values
        )
        with transaction(settings) as db:
            from sqlalchemy import select

            # Publication/version mutations use the same canonical row lock.
            db.scalar(select(ContentVersion).where(ContentVersion.id == content_version_id).with_for_update())
            fresh = guard(db)
            from .destinations import active_destination, receipt

            receipt(db, fresh, destination, config, graph_ready=ready, vector_ready=ready)
            if destination == active_destination(db, fresh.household_id):
                fresh.indexing_status = "ready" if ready else "pending_verification"
        return "ready" if ready else "pending_verification"


@processing_barrier("content")
def remove_content_version(
    settings,
    content_version_id: str,
    *,
    integration_settings=None,
    operation_id=None,
    generation=None,
    destination="primary",
):
    from curious_relay.jobs import transaction
    from curious_relay.models.application import ContentVersion

    from .destinations import destination_config

    config = destination_config(integration_settings or IntegrationSettings(), destination)

    def deletion_guard(db):
        row = db.get(ContentVersion, content_version_id)
        if row is None or (
            row.status not in {"retired", "deleted", "rejected"} and has_indexing_grant(db, row)
        ):
            raise ValueError("content is active again; stale deletion is not authorized")
        if operation_id is not None:
            from curious_relay.models.application import Job, now

            job = db.get(Job, operation_id)
            if (
                not job
                or job.generation != generation
                or job.status != "processing"
                or not job.lease_until
                or job.lease_until <= now()
            ):
                raise ValueError("catalog deletion was superseded or expired")
        return row

    with transaction(settings) as db:
        row = deletion_guard(db)
        evidence_items, nodes, _ = project_all(row)
        evidence = evidence_items[0]
        household_id = row.household_id
    with live_components(config, lambda candidate, scope: None) as (service, _):
        scope = Scope(
            domain=evidence.domain,
            visibility=evidence.visibility,
            household_id=household_id,
            embedding_space=service.embedder.space_id,
        )
        with transaction(settings) as db:
            deletion_guard(db)
        service.vectors.delete(scope, [item.version_id for item in evidence_items])
        # Keep shared skill/equipment references used by other content.
        versions = [
            n["version_id"]
            for n in nodes
            if n["kind"] in {"Chunk", "SourceDocument", "Question", "Video", "VideoSegment", "VisualAsset"}
        ]
        with transaction(settings) as db:
            deletion_guard(db)
        service.graph.delete_versions(scope, versions)
        if not service.vectors.verify_absent(
            scope, [item.version_id for item in evidence_items]
        ) or not service.graph.verify_absent(scope, versions):
            return "pending_verification"
    with transaction(settings) as db:
        from sqlalchemy import select

        db.scalar(select(ContentVersion).where(ContentVersion.id == content_version_id).with_for_update())
        row = deletion_guard(db)
        from curious_relay.models.application import Item

        for receipt_row in db.scalars(
            select(Item).where(Item.household_id == row.household_id, Item.kind == "embedding_receipt")
        ):
            if (
                receipt_row.payload.get("content_version_id") == row.id
                and receipt_row.payload.get("destination") == destination
            ):
                receipt_row.status = "removed"
        row.indexing_status = "deletion_pending"
    return "removed"
