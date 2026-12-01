"""Durable instructional guards and remote-write race regression using local deterministic ports."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Event
from types import SimpleNamespace

import pytest
from sqlalchemy import select


def approved_drill(db, owner):
    from curious_relay.models.application import ContentVersion, Item
    from curious_relay.models.identity import Caregiver, Household
    from curious_relay.seed import seed_household

    db.get(Caregiver, owner["caregiver_id"]).is_superuser = True  # Explicit synthetic publisher.
    seed_household(db, db.get(Household, owner["household_id"]))
    row = db.scalar(select(ContentVersion).where(ContentVersion.kind == "drill"))
    row.status = "approved"
    db.add(
        Item(
            household_id=owner["household_id"],
            kind="catalog_indexing_grant",
            title="Synthetic grant",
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
    return row


def test_revocation_cleanup_waits_for_inflight_upsert_and_verifies_empty(
    authenticated, db, owner, settings, monkeypatch
):
    from curious_relay.integrations import runtime
    from curious_relay.integrations.config import IntegrationSettings

    row = approved_drill(db, owner)
    writing, release, removed = Event(), Event(), Event()
    values = {}

    class Vectors:
        def upsert(self, scope, evidence, vectors):
            writing.set()
            assert release.wait(10)
            values.update({item.version_id: item for item in evidence})

        def verify(self, scope, evidence):
            return all(item.version_id in values for item in evidence)

        def search(self, scope, vector, ids, budget):
            return [item for item in values.values() if item.chunk_id in ids]

        def delete(self, scope, ids):
            for identifier in ids:
                values.pop(identifier, None)
            removed.set()

        def verify_absent(self, scope, ids):
            return not any(identifier in values for identifier in ids)

    class Graph:
        def upsert_projection(self, *args):
            pass

        def traverse(self, request):
            return []

        def verify_projection(self, scope, evidence):
            return True

        def delete_versions(self, *args):
            pass

        def verify_absent(self, *args):
            return True

    class Embedder:
        space_id = "fixture-test"

        def embed(self, texts, policy):
            policy.require_external()
            return [[1, 0] for _ in texts]

    @contextmanager
    def components(config, loader):
        yield SimpleNamespace(vectors=Vectors(), graph=Graph(), embedder=Embedder()), None

    monkeypatch.setattr(runtime, "live_components", components)
    config = IntegrationSettings(catalog_external_enabled=True)
    client, headers = authenticated
    with ThreadPoolExecutor(max_workers=2) as pool:
        indexing = pool.submit(runtime.index_content_version, settings, row.id, integration_settings=config)
        assert writing.wait(10)
        response = client.post(
            f"/api/caregiver/integrations/catalog/{row.id}/disable",
            headers=headers,
            json={"payload_hash": row.payload_hash},
        )
        assert response.status_code == 200, response.text
        cleanup = pool.submit(runtime.remove_content_version, settings, row.id, integration_settings=config)
        assert not removed.wait(0.1)
        release.set()
        with pytest.raises(ValueError, match="changed|deleted|retired|permission"):
            indexing.result(timeout=10)
        assert cleanup.result(timeout=10) == "removed"
    assert values == {}


def test_generation_rechecks_current_membership_after_provider_result(authenticated, db, owner, settings):
    import json
    import re

    from curious_relay.catalog_operations import run_catalog_work
    from curious_relay.integrations.canonical import projection
    from curious_relay.integrations.types import GenerationResult
    from curious_relay.models.application import Job
    from curious_relay.models.identity import Membership
    from sqlalchemy.orm import Session

    row = approved_drill(db, owner)
    item = projection(row)[0]
    client, headers = authenticated
    response = client.post(
        "/api/caregiver/integrations/generation",
        headers=headers,
        json={"content_version_ids": [row.id], "domain": "soccer", "request_key": "generation-revoke"},
    )
    assert response.status_code == 202, response.text
    operation_id = response.json()["job_id"]

    class RevokingProvider:
        def generate(self, prompt, policy):
            with Session(db.bind) as separate:
                member = separate.scalar(
                    select(Membership).where(Membership.household_id == owner["household_id"])
                )
                member.active = False
                separate.commit()
            return GenerationResult(
                text=json.dumps(
                    {
                        "statements": [
                            {"chunk_id": item.chunk_id, "quote": re.split(r"(?<=[.!?])\s+", item.text)[0]}
                        ]
                    }
                ),
                provider="local-test",
                model="fixture",
            )

    assert run_catalog_work(settings, operation_id, generator=RevokingProvider()) == "canceled"
    db.expire_all()
    assert db.get(Job, operation_id).result == {}


def test_remove_event_fans_out_to_previously_used_destinations(db, owner, settings):
    from curious_relay.jobs import dispatch_outbox, initialize_queue
    from curious_relay.models.application import Item, Job, Outbox

    row = approved_drill(db, owner)
    row.status = "retired"
    db.add(
        Item(
            household_id=row.household_id,
            kind="embedding_receipt",
            title="Synthetic previous destination",
            status="ready",
            payload={"content_version_id": row.id, "destination": "previous"},
        )
    )
    db.add(Outbox(household_id=row.household_id, kind="remove_index", resource_id=row.id))
    db.commit()
    initialize_queue(settings)
    dispatch_outbox(settings)
    dispatch_outbox(settings)
    db.expire_all()
    jobs = list(db.scalars(select(Job).where(Job.resource_id == row.id, Job.kind == "catalog_remove")))
    assert {job.result["destination"] for job in jobs} == {"primary", "previous"}


def test_destination_cutover_and_rollback_require_exact_readback_receipts(db, owner):
    from curious_relay.integrations.config import IntegrationSettings
    from curious_relay.integrations.destinations import cutover_destination, destination_config, receipt
    from fastapi import HTTPException

    row = approved_drill(db, owner)
    config = IntegrationSettings(
        catalog_external_enabled=True,
        neo4j_uri="bolt://localhost",
        neo4j_password="fixture",
        pinecone_api_key="fixture",
        pinecone_host="https://fixture.invalid",
        openai_api_key="fixture",
        embedding_destinations={
            "next": {
                "embedding_model": "text-embedding-3-large",
                "embedding_dimensions": 1024,
                "pinecone_host": "https://next.invalid",
            }
        },
    )
    with pytest.raises(HTTPException):
        cutover_destination(db, owner["household_id"], "next", True, "Reviewed fixture", config=config)
    receipt(db, row, "primary", config, graph_ready=True, vector_ready=True)
    receipt(db, row, "next", destination_config(config, "next"), graph_ready=True, vector_ready=False)
    db.flush()
    with pytest.raises(HTTPException):
        cutover_destination(db, owner["household_id"], "next", True, "Reviewed fixture", config=config)
    receipt(db, row, "next", destination_config(config, "next"), graph_ready=True, vector_ready=True)
    db.flush()
    assert (
        cutover_destination(db, owner["household_id"], "next", True, "Reviewed fixture", config=config)[
            "active"
        ]
        == "next"
    )
    db.flush()
    assert (
        cutover_destination(
            db,
            owner["household_id"],
            "primary",
            True,
            "Rollback to reviewed fixture",
            rollback=True,
            config=config,
        )["active"]
        == "primary"
    )
