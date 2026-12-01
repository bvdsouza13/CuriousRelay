"""Capture immutable cleanup references before canonical text is scrubbed."""

from sqlalchemy import select

from curious_relay.models.application import Item, Job

from .canonical import project_all
from .config import IntegrationSettings
from .destinations import destination_config, space_for
from .types import ProviderUnavailable, Scope


def lifecycle_projection_manifest(db, household_id, version_rows, child_ids, whole_household):
    config = IntegrationSettings()
    entries = []
    receipts = list(
        db.scalars(select(Item).where(Item.household_id == household_id, Item.kind == "embedding_receipt"))
    )
    for row in version_rows:
        destinations = {
            r.payload.get("destination", "primary")
            for r in receipts
            if r.payload.get("content_version_id") == row.id
        }
        attempted = list(
            db.scalars(
                select(Job).where(Job.resource_id == row.id, Job.kind == "catalog_index", Job.attempts > 0)
            )
        )
        destinations.update(job.result.get("destination", "primary") for job in attempted)
        if row.indexing_status in {"ready", "processing", "pending_verification"}:
            destinations.add("primary")
        if not destinations:
            continue
        try:
            evidence, nodes, _ = project_all(row)
        except (ValueError, KeyError, TypeError):
            entries.append({"unresolved_content_version_id": row.id})
            continue
        for destination in destinations:
            selected = destination_config(config, destination)
            first = evidence[0]
            scope = Scope(
                domain=first.domain,
                visibility=first.visibility,
                household_id=household_id,
                embedding_space=space_for(selected),
            )
            entries.append(
                {
                    "destination": destination,
                    "scope": scope.model_dump(),
                    "vector_ids": [item.version_id for item in evidence],
                    "graph_ids": [
                        node["version_id"]
                        for node in nodes
                        if node["kind"] not in {"SoccerSkill", "ReadingSkill", "Equipment", "Topic"}
                    ],
                }
            )
    learner_used = bool(
        db.scalar(
            select(Item.id)
            .where(Item.household_id == household_id, Item.kind == "learner_projection_receipt")
            .limit(1)
        )
    )
    return {
        "household_id": household_id,
        "entries": entries,
        "child_ids": child_ids,
        "whole_household": whole_household,
        "learner_used": learner_used,
    }


def cleanup_lifecycle_derived(settings, manifest):
    from .runtime import live_components

    config = IntegrationSettings()
    for entry in manifest.get("entries", []):
        if "unresolved_content_version_id" in entry:
            raise ValueError(
                "Previously indexed content lacks a valid cleanup manifest; reconciliation is required."
            )
        selected = destination_config(config, entry["destination"])
        if not selected.availability()["configured"]:
            raise ProviderUnavailable(
                "Previously used derived stores are unavailable; erasure remains pending."
            )
        with live_components(selected, lambda candidate, scope: None) as (service, _):
            scope = Scope.model_validate(entry["scope"])
            service.vectors.delete(scope, entry["vector_ids"])
            service.graph.delete_versions(scope, entry["graph_ids"])
            if not service.vectors.verify_absent(
                scope, entry["vector_ids"]
            ) or not service.graph.verify_absent(scope, entry["graph_ids"]):
                raise ProviderUnavailable("Derived deletion has not yet been verified.")
    if manifest.get("learner_used"):
        from neo4j import GraphDatabase

        from .learner_projection import require_local_graph
        from .stores import Neo4jGraph

        require_local_graph(config)
        with GraphDatabase.driver(
            config.neo4j_uri, auth=(config.neo4j_user, config.neo4j_password)
        ) as driver:
            graph = Neo4jGraph(driver, database=config.neo4j_database)
            graph._query(
                "MATCH (n:RelayEntity) WHERE n.scope_key=$scope AND n.child_id IN $children DETACH DELETE n",
                {"scope": "household:" + manifest["household_id"], "children": manifest["child_ids"]},
            )
            remaining = graph._query(
                "MATCH (n:RelayEntity) WHERE n.scope_key=$scope AND n.child_id IN $children "
                "RETURN count(n) AS count",
                {"scope": "household:" + manifest["household_id"], "children": manifest["child_ids"]},
            )
            if remaining and remaining[0]["count"]:
                raise ProviderUnavailable("Learner projection deletion remains pending.")
