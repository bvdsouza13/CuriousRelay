"""Opt-in real local Neo4j checks; no Pinecone, OpenAI, or learner records."""

import json
import os
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

pytestmark = pytest.mark.skipif(
    os.getenv("RELAY_RUN_LOCAL_GRAPH") != "1", reason="Explicit local Neo4j opt-in required"
)


def test_real_local_graph_projects_versioned_sources_and_supports_scoped_traversal():
    from curious_relay.api_common import payload_hash
    from curious_relay.coaches.catalog import load_demo_catalog
    from curious_relay.integrations.canonical import project_all
    from curious_relay.integrations.stores import Neo4jGraph
    from curious_relay.integrations.types import PayloadPolicy, RetrievalRequest, Scope
    from neo4j import GraphDatabase

    config = json.loads(Path(".local/graph-runtime/credentials.json").read_text())
    scope = Scope(
        domain="soccer",
        visibility="household",
        household_id="synthetic-graph-test-" + uuid4().hex,
        embedding_space="local-graph-fixture",
    )
    drill = load_demo_catalog().drills[0]
    row = SimpleNamespace(
        id=uuid4().hex,
        household_id=scope.household_id,
        child_id=None,
        kind="drill",
        canonical_id=drill.id,
        version=drill.version_id,
        title=drill.title,
        payload=drill.model_dump(),
        payload_hash=payload_hash(drill.model_dump()),
        status="approved",
        indexing_status="ready",
    )
    evidence, nodes, edges = project_all(row)
    payload = {
        "domain": "soccer",
        "visibility": "household",
        "contains_child_data": False,
        "skills": drill.skills,
        "activity_ids": [drill.id],
        "activity_version_ids": [drill.version_id],
        "text": "Use controlled touches. Keep a safe distance.",
    }
    source = SimpleNamespace(
        id=uuid4().hex,
        household_id=scope.household_id,
        child_id=None,
        kind="source",
        canonical_id="synthetic-source",
        version=uuid4().hex,
        title="Original test curriculum",
        payload=payload,
        payload_hash=payload_hash(payload),
        status="approved",
        indexing_status="ready",
    )
    source_evidence, source_nodes, source_edges = project_all(source)
    with GraphDatabase.driver(config["uri"], auth=(config["user"], config["password"])) as driver:
        driver.verify_connectivity()
        graph = Neo4jGraph(driver)
        try:
            schema = "\n".join(
                line
                for line in Path("infra/neo4j/schema.cypher").read_text().splitlines()
                if not line.lstrip().startswith("//")
            )
            for statement in schema.split(";"):
                if statement.strip():
                    graph._query(statement, {})
            graph.upsert_projection(scope, nodes + source_nodes, edges + source_edges)
            graph.upsert_projection(scope, nodes + source_nodes, edges + source_edges)
            request = RetrievalRequest(
                scope=scope,
                target_skill=drill.skills[0],
                query="controlled touches",
                eligible_activity_ids=[drill.id],
                policy=PayloadPolicy(data_classes={"public_catalog"}, purpose="catalog_query"),
            )
            paths = graph.traverse(request)
            assert {evidence[0].version_id, source_evidence[0].version_id} <= {
                path.version_id for path in paths
            }
            assert graph.verify_projection(scope, evidence + source_evidence)
            assert not graph.traverse(
                request.model_copy(
                    update={"scope": scope.model_copy(update={"household_id": "another-fixture"})}
                )
            )
            graph.delete_versions(scope, [source_evidence[0].version_id])
            assert graph.verify_absent(scope, [source_evidence[0].version_id])
            assert source_evidence[0].version_id not in {path.version_id for path in graph.traverse(request)}
        finally:
            graph._query(
                "MATCH (n:RelayEntity {scope_key:$scope}) DETACH DELETE n", {"scope": scope.graph_scope}
            )


def test_real_local_learner_replace_removes_interests_targets_and_voided_practice(db, owner):
    from curious_relay.integrations.learner_projection import learner_projection
    from curious_relay.integrations.stores import Neo4jGraph
    from curious_relay.integrations.types import Scope
    from curious_relay.models.application import Practice
    from curious_relay.models.identity import ChildProfile
    from neo4j import GraphDatabase

    config = json.loads(Path(".local/graph-runtime/credentials.json").read_text())
    one = ChildProfile(
        household_id=owner["household_id"],
        display_name="Synthetic one",
        interests=["space"],
        preferences={"coaches": {"soccer": {"target_skill": "turning"}, "reading": {"skill": "recall"}}},
    )
    two = ChildProfile(
        household_id=owner["household_id"], display_name="Synthetic two", interests=["animals"]
    )
    db.add_all([one, two])
    db.flush()
    practice = Practice(
        household_id=owner["household_id"],
        child_id=one.id,
        drill_id="synthetic-drill",
        drill_version="synthetic-drill-v1",
        snapshot={},
        duration_minutes=5,
        status="confirmed",
        request_key="synthetic-graph-practice",
    )
    db.add(practice)
    db.commit()
    scope = Scope(
        domain="soccer",
        visibility="household",
        household_id=owner["household_id"],
        embedding_space="local-reference-only",
    )
    with GraphDatabase.driver(config["uri"], auth=(config["user"], config["password"])) as driver:
        graph = Neo4jGraph(driver)
        try:
            for child in [one, two]:
                nodes, edges = learner_projection(db, owner["household_id"], child.id)
                assert "Synthetic" not in str(nodes)
                graph.replace_learner_projection(scope, child.id, nodes, edges)
            assert (
                graph._query(
                    "MATCH (n:SoccerPractice {scope_key:$scope,child_id:$child}) RETURN count(n) AS count",
                    {"scope": scope.graph_scope, "child": one.id},
                )[0]["count"]
                == 1
            )
            one.interests = []
            one.preferences = {"coaches": {}}
            practice.status = "voided"
            db.commit()
            graph.replace_learner_projection(
                scope, one.id, *learner_projection(db, owner["household_id"], one.id)
            )
            private = graph._query(
                "MATCH (n:RelayEntity {scope_key:$scope,child_id:$child}) OPTIONAL MATCH (n)-[r]->() "
                "RETURN n.kind AS kind,type(r) AS relation",
                {"scope": scope.graph_scope, "child": one.id},
            )
            assert not any(
                row["kind"] == "SoccerPractice"
                or row["relation"] in {"INTERESTED_IN", "TARGETS", "PERFORMED"}
                for row in private
            )
            assert (
                graph._query(
                    "MATCH (n:Learner {scope_key:$scope,child_id:$child}) RETURN count(n) AS count",
                    {"scope": scope.graph_scope, "child": two.id},
                )[0]["count"]
                == 1
            )
        finally:
            graph._query(
                "MATCH (n:RelayEntity {scope_key:$scope}) DETACH DELETE n", {"scope": scope.graph_scope}
            )
