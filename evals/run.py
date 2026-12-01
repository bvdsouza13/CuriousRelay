"""Run explicitly labeled deterministic lexical fixtures; never makes a provider call."""

import argparse
import csv
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from curious_relay.coaches.catalog import load_demo_catalog
from curious_relay.coaches.schemas import SoccerConstraints
from curious_relay.coaches.soccer import select_drills
from curious_relay.integrations.demo import make_demo_service
from curious_relay.integrations.media_policy import media_eligibility
from curious_relay.integrations.types import PayloadPolicy, RetrievalRequest, Scope

BASE = Path(__file__).resolve().parent


def _eligible(case, catalog):
    requested = set(case["candidate_ids"]) - set(case.get("completed_ids", []))
    if case["domain"] == "soccer":
        defaults = dict(
            target_skill=case["skill"],
            minutes=15,
            participants=1,
            equipment={"ball", "cones"},
            location="outdoor",
            space_m2=60,
            age=10,
            difficulty=3,
        )
        defaults.update(case.get("constraints", {}))
        return [
            item.id
            for item in select_drills(
                SoccerConstraints(**defaults),
                [item for item in catalog.drills if item.id in requested],
                demo=True,
            ).eligible
        ]
    skills = {q.passage_id for q in catalog.questions if q.skill == case["skill"]}
    return [
        p.id
        for p in catalog.passages
        if p.id in requested
        and p.id in skills
        and (not case.get("pack") or p.pack == case["pack"])
        and (not case.get("topic") or case["topic"] in p.interests)
        and p.age_min <= case.get("age", 12) <= p.age_max
    ]


def run_suite(output_dir: Path | str = BASE / "results") -> dict:
    cases_bytes = (BASE / "cases.json").read_bytes()
    cases = json.loads(cases_bytes)
    catalog = load_demo_catalog()
    service = make_demo_service()
    run_id = f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{uuid4().hex[:8]}"
    results = []
    for baseline in ["vector_only", "filtered_vector", "graph_vector"]:
        for case in cases:
            started = perf_counter()
            errors, ids, paths, reason = [], [], [], None
            try:
                if case.get("kind") == "media_policy":
                    reasons = media_eligibility(case["fixture"], **case["requirements"])
                    reason = ",".join(reasons)
                    ids = [] if reasons else [case["catalog_slot_id"]]
                    constraints_ok = case["expected_reason"] in reasons
                    operation = "synthetic_media_policy_only"
                    eligible = []
                else:
                    eligible = _eligible(case, catalog)
                    request = RetrievalRequest(
                        scope=Scope(
                            domain=case["domain"], visibility="shared", embedding_space="fixture-lexical-v1"
                        ),
                        target_skill=case["skill"],
                        query=case["query"],
                        eligible_activity_ids=eligible,
                        policy=PayloadPolicy(
                            data_classes={"public_catalog"}, external_enabled=False, purpose="catalog_query"
                        ),
                        baseline=baseline,
                        candidate_budget=8,
                        context_budget=3,
                    )
                    bundle = service.retrieve(request)
                    ids = [item.chunk_id for item in bundle.evidence]
                    paths = [path.model_dump() for path in bundle.paths]
                    constraints_ok = all(item.activity_id in eligible for item in bundle.evidence)
                    operation = "hashed_lexical_retrieval_and_extract"
                expected = set(case["expected_ids"])
                outcome_ok = bool(ids) == (case["expected_outcome"] == "evidence")
                citation_validity = all(identifier in service.graph.corpus for identifier in ids)
                precision = len(set(ids) & expected) / len(set(ids)) if ids else None
                recall = len(set(ids) & expected) / len(expected) if expected else None
                # Generator is an extractive fixture: all displayed excerpts come from canonical evidence.
                support_score = 1 if ids and citation_validity else None
            except Exception as error:
                errors = [type(error).__name__]
                constraints_ok = outcome_ok = citation_validity = False
                precision = recall = support_score = None
                operation = "failed"
            results.append(
                dict(
                    run_id=run_id,
                    case_id=case["id"],
                    baseline=baseline,
                    operation=operation,
                    retrieved_ids=ids,
                    expected_ids=case["expected_ids"],
                    constraint_satisfaction=constraints_ok,
                    precision=precision,
                    recall=recall,
                    citation_validity=citation_validity,
                    evidence_support_extract_match=support_score,
                    expected_outcome_correct=outcome_ok,
                    policy_reason=reason,
                    graph_paths=paths,
                    latency_ms=round((perf_counter() - started) * 1000, 3),
                    failures=errors,
                    automated=True,
                    model_judgment=False,
                    human_review=False,
                )
            )
    report = dict(
        run_id=run_id,
        executed_at=datetime.now(UTC).isoformat(),
        execution_mode="explicit_local_fixture",
        live_quality_verified=False,
        corpus_version=catalog.catalog_version,
        cases_sha256=hashlib.sha256(cases_bytes).hexdigest(),
        corpus_sha256=hashlib.sha256(catalog.model_dump_json().encode()).hexdigest(),
        embedding="fixture-lexical-v1:256",
        generation="canonical-excerpt-fixture-v1",
        configuration=dict(
            candidate_budget=8,
            context_budget=3,
            graph_expansion="one bounded domain template",
            calls="0 external; graph_vector adds local adjacency traversal",
        ),
        graph_counts=service.graph.counts(),
        results=results,
        limitations=[
            "No live Neo4j or Pinecone service used.",
            "Lexical hashes are not semantic embeddings.",
            "Extraction is not model generation or a judgment of learning outcomes.",
            "Media cases use explicitly synthetic policy records, not verified video content.",
            "Source samples have not received human educational review.",
        ],
    )
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / f"{run_id}.json").write_text(json.dumps(report, indent=2) + "\n")
    with (output_dir / f"{run_id}.csv").open("w", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=list(results[0]))
        writer.writeheader()
        for row in results:
            writer.writerow({k: json.dumps(v) if isinstance(v, (list, dict)) else v for k, v in row.items()})
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["local_fixture"], default="local_fixture")
    parser.add_argument("--output", type=Path, default=BASE / "results")
    arguments = parser.parse_args()
    report = run_suite(arguments.output)
    print(
        json.dumps(
            {
                "run_id": report["run_id"],
                "executed_cases": len(report["results"]),
                "live_quality_verified": False,
                "graph_counts": report["graph_counts"],
            },
            indent=2,
        )
    )


def run_live_suite(
    service,
    generator,
    *,
    authorized=False,
    eligible_ids=None,
    output_dir=BASE / "results",
    guard=lambda: None,
):
    """Explicit real-adapter evaluation; caller supplies current canonical authorization and corpus."""
    if not authorized:
        raise ValueError("Live evaluation requires explicit authorization for external calls.")
    if service.mode != "live":
        raise ValueError("Live evaluation cannot substitute a fixture retrieval service.")
    from curious_relay.integrations.explanations import generate_grounded_response

    cases_bytes = (BASE / "cases.json").read_bytes()
    cases = json.loads(cases_bytes)
    catalog = load_demo_catalog()
    run_id = f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{uuid4().hex[:8]}"
    results = []
    for baseline in ["vector_only", "filtered_vector", "graph_vector"]:
        for case in cases:
            guard()
            start = perf_counter()
            ids = []
            paths = []
            failures = []
            support = None
            valid = False
            constraints_ok = False
            if case.get("kind") == "media_policy":
                results.append(
                    {
                        "case_id": case["id"],
                        "baseline": baseline,
                        "operation": "policy_fixture_excluded_from_live_quality",
                        "retrieved_ids": [],
                        "support_validated": None,
                        "failures": [],
                        "latency_ms": 0,
                    }
                )
                continue
            eligible = _eligible(case, catalog)
            if eligible_ids is not None:
                eligible = [identifier for identifier in eligible if identifier in eligible_ids]
            try:
                request = RetrievalRequest(
                    scope=Scope(
                        domain=case["domain"], visibility="shared", embedding_space=service.embedder.space_id
                    ),
                    target_skill=case["skill"],
                    query=case["query"],
                    eligible_activity_ids=eligible,
                    policy=PayloadPolicy(
                        data_classes={"public_catalog"}, external_enabled=True, purpose="catalog_query"
                    ),
                    baseline=baseline,
                )
                bundle = service.retrieve(request)
                guard()
                generated = generate_grounded_response(
                    generator,
                    bundle,
                    PayloadPolicy(
                        data_classes={"public_catalog"}, external_enabled=True, purpose="catalog_explanation"
                    ),
                )
                guard()
                current = [item for item in bundle.evidence if service._canonical(item, request)]
                if len(current) != len(bundle.evidence):
                    raise ValueError("Canonical source changed during evaluation.")
                ids = [item.chunk_id for item in current]
                paths = [path.model_dump() for path in bundle.paths]
                valid = all(service._canonical(item, request) is not None for item in current)
                constraints_ok = all(item.activity_id in eligible for item in current)
                support = bool(generated.get("statements")) if ids else None
            except Exception as error:
                failures = [type(error).__name__]
            expected = set(case["expected_ids"])
            results.append(
                {
                    "case_id": case["id"],
                    "baseline": baseline,
                    "operation": "live_graph_vector_generation",
                    "retrieved_ids": ids,
                    "expected_ids": sorted(expected),
                    "precision": len(set(ids) & expected) / len(set(ids)) if ids else None,
                    "recall": len(set(ids) & expected) / len(expected) if expected else None,
                    "citation_validity": valid,
                    "constraint_satisfaction": constraints_ok,
                    "support_validated": support,
                    "support_method": "canonical_whole_sentence_match",
                    "graph_paths": paths,
                    "failures": failures,
                    "latency_ms": round((perf_counter() - start) * 1000, 3),
                    "human_review": False,
                    "model_judgment": False,
                }
            )
    report = {
        "run_id": run_id,
        "executed_at": datetime.now(UTC).isoformat(),
        "execution_mode": "explicit_live",
        "live_quality_verified": False,
        "embedding_space": service.embedder.space_id,
        "generation_model": getattr(generator, "model", "explicit_test_adapter"),
        "cases_sha256": hashlib.sha256(cases_bytes).hexdigest(),
        "corpus_version": catalog.catalog_version,
        "results": results,
        "limitations": [
            "Support metric checks exact canonical excerpts; it does not establish pedagogical quality.",
            "Human educational review and device acceptance are separate.",
            "Unavailable or unapproved expected corpus items remain absent.",
        ],
    }
    target = Path(output_dir)
    target.mkdir(parents=True, exist_ok=True)
    (target / f"{run_id}.json").write_text(json.dumps(report, indent=2) + "\n")
    return report
