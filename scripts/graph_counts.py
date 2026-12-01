"""Report actual local-fixture or Neo4j counts without claiming connectivity from a fixture run."""

import argparse
import json
from collections import Counter
from pathlib import Path

from curious_relay.integrations.config import IntegrationSettings
from curious_relay.integrations.demo import DemoGraph
from curious_relay.integrations.stores import Neo4jGraph
from curious_relay.integrations.types import IntegrationError

LEARNER_TYPES = {
    "Learner",
    "SoccerProfile",
    "ReadingProfile",
    "SoccerPractice",
    "SkillObservation",
    "ReadingAttempt",
}
MEDIA_TYPES = {"Video", "VideoSegment", "VisualAsset"}


def category(kind: str) -> str:
    if kind in LEARNER_TYPES:
        return "learner_projections"
    if kind in MEDIA_TYPES:
        return "media"
    return "content"


def relationship_categories(rows: list[dict]) -> dict[str, int]:
    counts = Counter({"content": 0, "learner_projections": 0, "media": 0})
    for row in rows:
        endpoints = {category(row["source_type"]), category(row["target_type"])}
        group = (
            "learner_projections"
            if "learner_projections" in endpoints
            else ("media" if "media" in endpoints else "content")
        )
        counts[group] += int(row["count"])
    return dict(counts)


def demo_counts() -> dict:
    graph = DemoGraph()
    result = graph.counts()
    result["relationship_categories"] = relationship_categories(
        [
            {"source_type": graph.nodes[left]["kind"], "target_type": graph.nodes[right]["kind"], "count": 1}
            for left, _, right in graph.edges
        ]
    )
    result["live_connectivity_verified"] = False
    return result


def live_counts(config: IntegrationSettings) -> dict:
    from neo4j import GraphDatabase, Query

    if not config.neo4j_uri or not config.neo4j_password:
        raise ValueError("RELAY_NEO4J_URI and RELAY_NEO4J_PASSWORD are required for live graph counts.")
    with GraphDatabase.driver(
        config.neo4j_uri,
        auth=(config.neo4j_user, config.neo4j_password),
        connection_timeout=10,
        max_transaction_retry_time=10,
    ) as driver:
        graph = Neo4jGraph(driver, database=config.neo4j_database)
        actual = graph.counts()
        rows, _, _ = driver.execute_query(
            Query(
                "MATCH (a:RelayEntity)-[r]->(b:RelayEntity) "
                "RETURN a.kind AS source_type, b.kind AS target_type, count(r) AS count",
                timeout=10,
            ),
            database_=config.neo4j_database,
        )
        categories = Counter({"content": 0, "learner_projections": 0, "media": 0})
        for row in actual["nodes"]:
            categories[category(row["type"])] += int(row["count"])
        return actual | {
            "mode": "live_neo4j",
            "categories": dict(categories),
            "relationship_categories": relationship_categories([dict(row) for row in rows]),
            "live_connectivity_verified": True,
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["demo", "live", "local"], required=True)
    args = parser.parse_args()
    try:
        if args.mode == "local":
            credentials = json.loads(Path(".local/graph-runtime/credentials.json").read_text())
            from urllib.parse import urlparse

            if urlparse(credentials["uri"]).hostname not in {"localhost", "127.0.0.1", "::1"}:
                raise ValueError("The local graph mode requires a loopback server.")
            result = live_counts(
                IntegrationSettings(
                    neo4j_uri=credentials["uri"],
                    neo4j_user=credentials["user"],
                    neo4j_password=credentials["password"],
                )
            )
            result["mode"] = "local_neo4j"
        else:
            result = demo_counts() if args.mode == "demo" else live_counts(IntegrationSettings())
    except (IntegrationError, ValueError):
        parser.exit(2, "Graph counts unavailable. Check the selected mode and server configuration.\n")
    except Exception:
        parser.exit(2, "Live graph count query failed; connection details were not logged.\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
