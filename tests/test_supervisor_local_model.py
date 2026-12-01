"""Opt-in actual GGUF plan evaluation and parent approval through child Today."""

import json
import os
from copy import deepcopy
from pathlib import Path
from statistics import median
from time import perf_counter

import pytest
from curious_relay.agents.supervisor_provider import RulesSupervisorProvider, get_supervisor_provider
from curious_relay.api_common import payload_hash
from curious_relay.coaches.catalog import load_demo_catalog
from curious_relay.models.application import ContentVersion, Item
from curious_relay.starter_packs import load_pack
from sqlalchemy import select
from test_experience_workflows import learner
from test_supervisor_review import ROOT, edit, plan, post_decision, queued
from test_supervisor_review import studio as _studio_fixture

studio = _studio_fixture
pytestmark = pytest.mark.skipif(
    os.getenv("RELAY_RUN_LOCAL_SUPERVISOR") != "1", reason="Actual local supervisor opt-in"
)


def model_settings(settings):
    return settings.model_copy(
        update={
            "supervisor_gguf": os.getenv("RELAY_TEST_SUPERVISOR_GGUF", settings.supervisor_gguf),
            "supervisor_evaluated_sha256": os.getenv(
                "RELAY_TEST_SUPERVISOR_EVALUATED_SHA256", settings.supervisor_evaluated_sha256
            ),
            "supervisor_python": os.getenv("RELAY_TEST_SUPERVISOR_PYTHON", settings.supervisor_python),
        }
    )


def seed_sources(db, owner, child):
    fixture = next(r for r in load_pack("phase1", 1)["resources"] if r["id"] == "reading-3-narrative")
    passage = deepcopy(fixture["payload"]) | {"strategy_version_ids": []}
    drill = load_demo_catalog().drills[0].model_dump(mode="json") | {
        "skills": ["close_control"],
        "duration_minutes": 6,
        "required_equipment": ["ball"],
        "equipment_counts": {"ball": 1},
        "allowed_locations": ["outdoor"],
        "space_m2": 10,
        "difficulty": 1,
        "age_min": 7,
        "age_max": 10,
        "min_participants": 1,
        "max_participants": 1,
    }
    for kind, payload in [("passage", passage), ("drill", drill)]:
        db.add(
            ContentVersion(
                household_id=owner["household_id"],
                child_id=child,
                canonical_id=payload["id"],
                version=payload["version_id"],
                kind=kind,
                title=payload["title"],
                status="approved",
                payload=payload,
                payload_hash=payload_hash(payload),
            )
        )
    db.commit()
    return passage, drill


def test_actual_local_model_coordinates_and_applies_two_specialists(studio, db, owner):
    client, headers, settings = studio
    settings = model_settings(settings)
    studio = client, headers, settings
    child = learner(client, headers)
    passage, drill = seed_sources(db, owner, child)
    provider = get_supervisor_provider(settings)
    assert provider.mode == "local_model", "Configure the evaluated local artifact and runtime"
    try:
        run = plan(
            studio,
            owner,
            queued(
                studio,
                child,
                domains=None,
                goal="Prepare 25 minutes of reading and soccer with a ball and no cones outdoors.",
                minutes=25,
                equipment=["ball"],
                space={"location": "outdoor", "space_m2": 12},
            ),
            provider,
        )
        assert run["status"] == "awaiting_review", run
        assert run["mode"] == "local_model", run
        assert {s["specialist"] for s in run["trace"]} == {"reading", "soccer"}
        assert not run["preview"]["unresolved"], run
        daily = run["preview"]["effects"][0]
        assert daily["kind"] == "save_daily_plan" and len(daily["candidate_ids"]) == 2
        revised = edit(studio, run, [daily | {"candidate_ids": list(reversed(daily["candidate_ids"]))}])
        assert revised.status_code == 200, revised.text
        applied = post_decision(studio, revised.json())
        assert applied.status_code == 200, applied.text
        assert post_decision(studio, revised.json()).json()["result_ids"] == applied.json()["result_ids"]
        [saved] = list(db.scalars(select(Item).where(Item.kind == "daily_plan")))
        assert saved.child_id == child and {item["kind"] for item in saved.payload["items"]} == {
            "reading",
            "soccer",
        }
        assert client.post("/api/auth/child", headers=headers, json={"child_id": child}).status_code == 200
        response = client.get("/api/dashboard")
        assert response.status_code == 200, response.text
        assert passage["title"] in response.text and drill["title"] in response.text
    finally:
        provider.close()


MINUTES = 25
CONSTRAINTS = {"minutes": MINUTES, "equipment": ["ball"], "space": {"location": "outdoor", "space_m2": 12}}
CORRECTION = "Include both reading and soccer in the plan."


def measure_revision(result, db, elapsed, expected_domains):
    record = db.get(Item, result["id"], populate_existing=True)
    usage = {key: record.payload[key] for key in ("decisions", "calls", "input_tokens", "output_tokens")}
    db.rollback()
    assert usage["decisions"] <= 4 and usage["calls"] <= 6
    assert usage["input_tokens"] <= 24000 and usage["output_tokens"] <= 4000
    preview = result["preview"] or {}
    effects = preview.get("effects", [])
    candidates = {row["id"]: row for row in preview.get("candidates", [])}
    ids = effects[0]["candidate_ids"] if len(effects) == 1 and effects[0]["kind"] == "save_daily_plan" else []
    selected = [candidates[identifier] for identifier in ids]
    domains = sorted(row["domain"] for row in selected)
    durations = [row["estimated_minutes"] for row in selected]
    valid = (
        result["status"] == "awaiting_review"
        and not preview["unresolved"]
        and domains == sorted(expected_domains)
        and all(value is not None for value in durations)
        and sum(durations) <= MINUTES
    )
    return {
        "valid": valid,
        "status": result["status"],
        "served_mode": result["mode"],
        "selected_domains": domains,
        "selected_total_minutes": sum(value for value in durations if value is not None),
        "latency_s": round(elapsed, 4),
        **usage,
    }


def summarize(rows):
    initial = [row["initial"] for row in rows]
    corrected = [row["correction"] for row in rows if row["correction"] is not None]
    final = [row["correction"] or row["initial"] for row in rows]
    return {
        "cases": len(rows),
        "first_valid": sum(row["valid"] for row in initial),
        "valid_after_at_most_one_scripted_correction": sum(row["valid"] for row in final),
        "scripted_corrections": len(corrected),
        "cold_initial_s": initial[0]["latency_s"],
        "warm_initial_median_s": median(row["latency_s"] for row in initial[1:]),
        "correction_median_s": median(row["latency_s"] for row in corrected) if corrected else None,
        **{
            key: sum(row[key] for row in initial + corrected)
            for key in ("decisions", "calls", "input_tokens", "output_tokens")
        },
    }


def test_actual_local_model_and_rules_paired_mixed_goal_outcomes(studio, db, owner):
    client, headers, settings = studio
    settings = model_settings(settings)
    studio = client, headers, settings
    child = learner(client, headers)
    seed_sources(db, owner, child)
    cases_file = Path(__file__).resolve().parents[1] / "evals" / "supervisor_cases.json"
    cases = json.loads(cases_file.read_text())[30:35]
    assert len(cases) == 5
    assert all(set(case["expected"]) == {"reading", "soccer"} for case in cases)
    model = get_supervisor_provider(settings)
    assert model.mode == "local_model", "Configure the evaluated local artifact and runtime"
    results = {}
    try:
        for provider in (model, RulesSupervisorProvider()):
            rows = []
            for index, case in enumerate(cases, start=30):
                started = perf_counter()
                run = queued(
                    studio,
                    child,
                    key=f"{provider.mode}-{index}",
                    domains=None,
                    goal=case["goal"],
                    **CONSTRAINTS,
                )
                run = plan(studio, owner, run, provider)
                initial = measure_revision(run, db, perf_counter() - started, case["expected"])
                correction = None
                if not initial["valid"]:
                    started = perf_counter()
                    response = client.post(
                        f"{ROOT}/{run['id']}/messages",
                        headers=headers,
                        json={
                            "text": CORRECTION,
                            "expected_revision": run["revision"],
                            "request_key": "correction",
                        },
                    )
                    assert response.status_code == 202, response.text
                    revised = plan(studio, owner, response.json(), provider)
                    correction = measure_revision(revised, db, perf_counter() - started, case["expected"])
                rows.append({"case_index": index, "initial": initial, "correction": correction})
            results[provider.mode] = {"summary": summarize(rows), "cases": rows}
    finally:
        model.close()

    if destination := os.getenv("RELAY_TEST_SUPERVISOR_COMPARISON_OUTPUT"):
        output = Path(destination)
        output.parent.mkdir(parents=True, exist_ok=True)
        artifact = {
            "model_sha256": settings.supervisor_evaluated_sha256,
            "case_file": "evals/supervisor_cases.json",
            "constraints": CONSTRAINTS,
            "scripted_correction": CORRECTION,
            "modes": results,
        }
        output.write_text(json.dumps(artifact, indent=2) + "\n")
    assert all(row["initial"]["served_mode"] == "local_model" for row in results["local_model"]["cases"]), (
        "One or more initial model cases used fallback"
    )
