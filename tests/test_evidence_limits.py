"""On-demand coach calls obey the same household budgets as background work."""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Event
from types import SimpleNamespace

import pytest
from curious_relay.models.application import Item
from sqlalchemy import select


@pytest.fixture
def live_evidence(authenticated, db, owner, monkeypatch):
    from curious_relay import api_integrations
    from curious_relay.integrations.demo import make_demo_service
    from curious_relay.integrations.types import GenerationResult
    from test_journeys import prepare

    client, headers, profile = prepare(authenticated, db, owner)
    calls = []
    entered, release = Event(), Event()
    state = {"block": False, "fail": False}

    @contextmanager
    def components(config, loader):
        service = make_demo_service()
        original = service.embedder

        class Embeddings:
            space_id, dimensions = original.space_id, original.dimensions

            def embed(self, texts, policy):
                calls.append(("embedding", sum(map(len, texts))))
                if state["block"]:
                    entered.set()
                    assert release.wait(15), "Test provider was not released"
                return original.embed(texts, policy)

        class Generation:
            def generate(self, prompt, policy):
                from curious_relay.integrations.types import ProviderFailure

                calls.append(("generation", len(prompt)))
                if state["fail"]:
                    raise ProviderFailure("Synthetic provider interruption")
                source = json.loads(prompt.split("Sources: ", 1)[1])[0]
                sentence = re.split(r"(?<=[.!?])\s+", source["text"].strip())[0]
                return GenerationResult(
                    text=json.dumps({"statements": [{"chunk_id": source["chunk_id"], "quote": sentence}]}),
                    provider="contract-fixture",
                    model="synthetic-no-network",
                )

        service.embedder = Embeddings()
        yield service, Generation()

    monkeypatch.setattr(api_integrations, "live_components", components)
    monkeypatch.setattr(
        api_integrations,
        "IntegrationSettings",
        lambda: SimpleNamespace(
            generation_model="synthetic-no-network", availability=lambda: {"configured": True}
        ),
    )

    def limits(**values):
        record = db.scalar(
            select(Item).where(Item.household_id == owner["household_id"], Item.kind == "ai_usage_limits")
        )
        if record is None:
            record = Item(household_id=owner["household_id"], kind="ai_usage_limits", title="Test limits")
            db.add(record)
        record.payload = values
        db.commit()

    def request():
        return client.post(
            "/api/coaches/reading/evidence",
            headers=headers,
            json={"mode": "live", "target_skill": "recall", "audience_age": 8, "reading_challenge": 5},
        )

    def usage():
        from curious_relay.catalog_operations import usage_state

        db.expire_all()
        return usage_state(db, owner["household_id"])["used"]

    return SimpleNamespace(
        request=request,
        limits=limits,
        usage=usage,
        calls=calls,
        state=state,
        entered=entered,
        release=release,
    )


def test_live_child_evidence_honors_zero_generation_limit(live_evidence):
    live_evidence.limits(generation_requests_per_day=0)
    response = live_evidence.request()
    assert response.status_code == 429, response.text
    assert not live_evidence.calls


def test_live_evidence_reserves_both_legs_and_charges_actual_provider_text(live_evidence):
    live_evidence.limits(generation_requests_per_day=2)
    response = live_evidence.request()
    assert response.status_code == 200, response.text
    assert response.json()["sources"]
    used = live_evidence.usage()
    assert used["generation_requests_per_day"] == 2
    assert used["characters_per_day"] == sum(characters for _, characters in live_evidence.calls)
    assert used["concurrent_jobs"] == 0
    before = len(live_evidence.calls)
    assert live_evidence.request().status_code == 429
    assert len(live_evidence.calls) == before


def test_character_limit_rejects_before_dispatch_and_releases_slot(live_evidence):
    live_evidence.limits(characters_per_day=0, concurrent_jobs=1)
    response = live_evidence.request()
    assert response.status_code == 429, response.text
    assert not live_evidence.calls
    assert live_evidence.usage()["concurrent_jobs"] == 0


def test_concurrent_child_evidence_reserves_one_household_slot(live_evidence):
    live_evidence.limits(concurrent_jobs=1)
    live_evidence.state["block"] = True
    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(live_evidence.request)
        try:
            assert live_evidence.entered.wait(10)
            second = executor.submit(live_evidence.request).result(timeout=10)
            assert second.status_code == 429, second.text
        finally:
            live_evidence.release.set()
        response = first.result(timeout=15)
    assert response.status_code == 200, response.text
    assert live_evidence.usage()["concurrent_jobs"] == 0


def test_provider_failure_releases_live_evidence_slot(live_evidence):
    live_evidence.limits(concurrent_jobs=1)
    live_evidence.state["fail"] = True
    assert live_evidence.request().status_code == 503
    assert live_evidence.usage()["concurrent_jobs"] == 0
    live_evidence.state["fail"] = False
    assert live_evidence.request().status_code == 200


def test_live_evidence_and_background_jobs_share_concurrency_budget(live_evidence, db, owner):
    from curious_relay.catalog_operations import enqueue_work
    from fastapi import HTTPException

    live_evidence.limits(concurrent_jobs=1)
    live_evidence.state["block"] = True
    with ThreadPoolExecutor(max_workers=1) as executor:
        first = executor.submit(live_evidence.request)
        try:
            assert live_evidence.entered.wait(10)
            with pytest.raises(HTTPException) as failure:
                enqueue_work(
                    db,
                    SimpleNamespace(household_id=owner["household_id"], caregiver_id="test-owner"),
                    "source_import",
                    {"manifest": {}},
                    "blocked-by-child-evidence",
                )
            assert failure.value.status_code == 429
        finally:
            db.rollback()
            live_evidence.release.set()
        assert first.result(timeout=15).status_code == 200


def test_expired_evidence_slot_recovers_after_process_loss(live_evidence, db, owner):
    from datetime import timedelta

    from curious_relay.models.application import now

    live_evidence.limits(concurrent_jobs=1)
    db.add(
        Item(
            household_id=owner["household_id"],
            kind="ai_usage_reservation",
            title="Interrupted synthetic evidence request",
            status="processing",
            payload={
                "kind": "coach_evidence",
                "day": now().date().isoformat(),
                "request_units": 2,
                "characters": 10,
                "lease_until": (now() - timedelta(seconds=1)).isoformat(),
            },
        )
    )
    db.commit()
    assert live_evidence.request().status_code == 200
    assert live_evidence.usage()["concurrent_jobs"] == 0
    assert live_evidence.usage()["generation_requests_per_day"] == 4
