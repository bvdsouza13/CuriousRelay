"""Real derived-store adapters. Neither store makes authorization decisions."""

from neo4j import Query

from .types import Candidate, GraphPath, ProviderFailure, ProviderUnavailable, RetrievalRequest, Scope

SOCCER_QUERY = """
MATCH (d:Drill)-[:DEVELOPS]->(skill:SoccerSkill)
MATCH (d)-[:SUPPORTED_BY]->(c:Chunk)-[:PART_OF]->(s:SourceDocument)
WHERE d.scope_key=$scope AND c.scope_key=$scope AND s.scope_key=$scope
  AND skill.scope_key=$scope AND skill.canonical_id=$skill
  AND d.canonical_id IN $eligible AND d.domain=$domain
RETURN d.canonical_id AS activity_id, d.version_id AS activity_version_id,
 c.canonical_id AS chunk_id, c.version_id AS version_id,
 s.canonical_id AS source_id, s.version_id AS source_version_id, d.domain AS domain,
 [skill.version_id,d.version_id,c.version_id,s.version_id] AS nodes,
 ['DEVELOPS','SUPPORTED_BY','PART_OF'] AS relationships
LIMIT $limit
"""
READING_QUERY = """
MATCH (q:Question)-[:ASSESSES]->(skill:ReadingSkill)
MATCH (q)-[:ANSWER_SUPPORTED_BY]->(p:Passage)-[:HAS_SOURCE]->(s:SourceDocument)<-[:PART_OF]-(c:Chunk)
WHERE p.scope_key=$scope AND q.scope_key=$scope AND skill.scope_key=$scope
  AND c.scope_key=$scope AND s.scope_key=$scope AND skill.canonical_id=$skill
  AND p.canonical_id IN $eligible AND p.domain=$domain
  AND q.passage_version_id=p.version_id
RETURN DISTINCT p.canonical_id AS activity_id, p.version_id AS activity_version_id,
 c.canonical_id AS chunk_id, c.version_id AS version_id,
 s.canonical_id AS source_id, s.version_id AS source_version_id, p.domain AS domain,
 [skill.version_id,q.version_id,p.version_id,s.version_id,c.version_id] AS nodes,
 ['ASSESSES','ANSWER_SUPPORTED_BY','HAS_SOURCE','PART_OF'] AS relationships
LIMIT $limit
"""
CHUNKS_QUERY = """
MATCH (c:Chunk)-[:PART_OF]->(s:SourceDocument)
WHERE c.scope_key=$scope AND s.scope_key=$scope AND s.domain=$domain
  AND s.activity_id IN $eligible
RETURN DISTINCT c.canonical_id AS chunk_id LIMIT $limit
"""

RESOURCE_QUERY = """
MATCH (c:Chunk)-[:PART_OF]->(s:SourceDocument)-[:ABOUT]->(skill)
WHERE c.scope_key=$scope AND s.scope_key=$scope AND skill.scope_key=$scope
  AND skill.canonical_id=$skill AND s.activity_id IN $eligible AND s.domain=$domain
RETURN s.activity_id AS activity_id, s.activity_version_id AS activity_version_id,
 c.canonical_id AS chunk_id, c.version_id AS version_id,
 s.canonical_id AS source_id, s.version_id AS source_version_id, s.domain AS domain,
 [skill.version_id,s.version_id,c.version_id] AS nodes,
 ['ABOUT','PART_OF'] AS relationships LIMIT $limit
"""

NODE_TYPES = {
    "Learner",
    "Topic",
    "SourceDocument",
    "Chunk",
    "Video",
    "VideoSegment",
    "VisualAsset",
    "SoccerProfile",
    "SoccerSkill",
    "Drill",
    "Equipment",
    "SoccerPractice",
    "SkillObservation",
    "ReadingProfile",
    "ReadingSkill",
    "Passage",
    "Question",
    "ReadingAttempt",
}
RELATION_TYPES = {
    "HAS_PROFILE",
    "INTERESTED_IN",
    "TARGETS",
    "DEVELOPS",
    "REQUIRES",
    "SUPPORTED_BY",
    "PERFORMED",
    "USED",
    "HAS_OBSERVATION",
    "EVALUATES",
    "HAS_QUESTION",
    "ASSESSES",
    "ANSWER_SUPPORTED_BY",
    "ABOUT",
    "MADE",
    "ANSWERS",
    "PART_OF",
    "DERIVED_FROM",
    "ADAPTED_FROM",
    "HAS_SEGMENT",
    "DEMONSTRATES",
    "TEACHES",
    "ILLUSTRATES",
    "EXPLAINS",
    "BASED_ON",
    "HAS_SOURCE",
}


class Neo4jGraph:
    def __init__(self, driver, *, database: str = "neo4j"):
        if driver is None:
            raise ProviderUnavailable("Neo4j is not configured.")
        self.driver, self.database = driver, database

    def _query(self, query: str, parameters: dict) -> list[dict]:
        try:
            records, _, _ = self.driver.execute_query(
                Query(query, timeout=10), parameters_=parameters, database_=self.database
            )
            return [dict(record) for record in records]
        except Exception:
            raise ProviderFailure("Neo4j operation failed; no private parameters were logged.") from None

    def traverse(self, request: RetrievalRequest) -> list[GraphPath]:
        if not request.eligible_activity_ids:
            return []
        query = SOCCER_QUERY if request.scope.domain == "soccer" else READING_QUERY
        skill = f"{request.scope.domain}-skill-{request.target_skill}"
        parameters = {
            "scope": request.scope.graph_scope,
            "domain": request.scope.domain,
            "skill": skill,
            "eligible": request.eligible_activity_ids,
            "limit": request.candidate_budget * 4,
        }
        rows = self._query(RESOURCE_QUERY, parameters) + self._query(query, parameters)
        return [GraphPath.model_validate(row) for row in rows]

    def verify_projection(self, scope, evidence):
        rows = self._query(
            "MATCH (c:Chunk)-[:PART_OF]->(s:SourceDocument) "
            "WHERE c.scope_key=$scope AND s.scope_key=$scope AND c.version_id IN $versions "
            "RETURN c.version_id AS chunk,s.version_id AS source",
            {"scope": scope.graph_scope, "versions": [item.version_id for item in evidence]},
        )
        found = {(row["chunk"], row["source"]) for row in rows}
        return all((item.version_id, item.source_version_id) in found for item in evidence)

    def chunks_for_activities(self, request: RetrievalRequest) -> list[str]:
        rows = self._query(
            CHUNKS_QUERY,
            {
                "scope": request.scope.graph_scope,
                "domain": request.scope.domain,
                "eligible": request.eligible_activity_ids,
                "limit": 1000,
            },
        )
        return [row["chunk_id"] for row in rows]

    def upsert_projection(self, scope: Scope, nodes: list[dict], edges: list[tuple[str, str, str]]):
        """Version-keyed idempotent writes. Caller rechecks the canonical outbox version before/after."""
        permitted_properties = {
            "canonical_id",
            "version_id",
            "domain",
            "activity_id",
            "passage_version_id",
            "review_status",
            "source_id",
            "synthetic",
            "kind",
            "activity_version_id",
            "child_id",
            "match_type",
            "evidence_basis",
            "start_ms",
            "end_ms",
        }
        for node in nodes:
            kind = node["kind"]
            allowed = (
                permitted_properties | {"grade_min", "grade_max"}
                if kind == "Passage"
                else permitted_properties
            )
            if kind not in NODE_TYPES or set(node) - allowed:
                raise ValueError("unsupported graph projection fields")
        if any(relation not in RELATION_TYPES for _, relation, _ in edges):
            raise ValueError("unsupported graph relationship")
        # Labels and relationship types come only from the fixed allowlists above, not model text.
        for node in nodes:
            kind = node["kind"]
            self._query(
                f"MERGE (n:RelayEntity:{kind} {{scope_key:$scope, version_id:$version}}) SET n += $props",
                {"scope": scope.graph_scope, "version": node["version_id"], "props": node},
            )
        for left, relation, right in edges:
            self._query(
                f"MATCH (a:RelayEntity {{scope_key:$scope,version_id:$left}}), "
                f"(b:RelayEntity {{scope_key:$scope,version_id:$right}}) MERGE (a)-[:{relation}]->(b)",
                {"scope": scope.graph_scope, "left": left, "right": right},
            )

    def replace_learner_projection(self, scope, child_id, nodes, edges):
        if scope.visibility != "household" or not child_id:
            raise ValueError("Learner replacement requires private household and child scope.")
        if any(node.get("child_id") not in {None, child_id} for node in nodes):
            raise ValueError("Learner projection contains another child.")
        # Validate every label/property/relationship before deleting prior references.
        permitted = {
            "canonical_id",
            "version_id",
            "domain",
            "activity_id",
            "activity_version_id",
            "passage_version_id",
            "review_status",
            "source_id",
            "synthetic",
            "kind",
            "child_id",
            "match_type",
            "evidence_basis",
            "start_ms",
            "end_ms",
        }
        if any(node["kind"] not in NODE_TYPES or set(node) - permitted for node in nodes):
            raise ValueError("Unsupported learner projection properties.")
        if any(relation not in RELATION_TYPES for _, relation, _ in edges):
            raise ValueError("Unsupported learner relationships.")
        from neo4j import unit_of_work

        @unit_of_work(timeout=10)
        def replace(tx):
            tx.run(
                "MATCH (n:RelayEntity) WHERE n.scope_key=$scope AND n.child_id=$child DETACH DELETE n",
                scope=scope.graph_scope,
                child=child_id,
            ).consume()
            for node in nodes:
                tx.run(
                    f"MERGE (n:RelayEntity:{node['kind']} {{scope_key:$scope,version_id:$version}}) "
                    "SET n += $props",
                    scope=scope.graph_scope,
                    version=node["version_id"],
                    props=node,
                ).consume()
            for left, relation, right in edges:
                tx.run(
                    "MATCH (a:RelayEntity {scope_key:$scope,version_id:$left}), "
                    f"(b:RelayEntity {{scope_key:$scope,version_id:$right}}) MERGE (a)-[:{relation}]->(b)",
                    scope=scope.graph_scope,
                    left=left,
                    right=right,
                ).consume()

        try:
            with self.driver.session(database=self.database) as session:
                session.execute_write(replace)
        except Exception:
            raise ProviderFailure("Local learner replacement failed atomically.") from None

    def delete_versions(self, scope: Scope, version_ids: list[str]):
        self._query(
            "MATCH (n:RelayEntity) WHERE n.scope_key=$scope AND n.version_id IN $versions DETACH DELETE n",
            {"scope": scope.graph_scope, "versions": version_ids},
        )

    def verify_absent(self, scope, version_ids):
        rows = self._query(
            "MATCH (n:RelayEntity) WHERE n.scope_key=$scope AND n.version_id IN $versions "
            "RETURN count(n) AS count",
            {"scope": scope.graph_scope, "versions": version_ids},
        )
        return bool(rows) and rows[0]["count"] == 0

    def counts(self):
        return {
            "nodes": self._query(
                "MATCH (n:RelayEntity) RETURN n.kind AS type, count(*) AS count ORDER BY type", {}
            ),
            "relationships": self._query(
                "MATCH (:RelayEntity)-[r]->(:RelayEntity) "
                "RETURN type(r) AS type, count(*) AS count ORDER BY type",
                {},
            ),
        }


class PineconeVectors:
    def __init__(self, *, index, embedding_space: str, dimensions: int):
        if index is None:
            raise ProviderUnavailable("Pinecone is not configured.")
        self.index, self.embedding_space, self.dimensions = index, embedding_space, dimensions

    def _scope(self, scope: Scope):
        if scope.embedding_space != self.embedding_space:
            raise ValueError("incompatible vector index embedding space")

    def search(self, scope: Scope, vector: list[float], chunk_ids: list[str] | None, budget: int):
        self._scope(scope)
        if len(vector) != self.dimensions:
            raise ValueError("vector dimension mismatch")
        if chunk_ids == []:
            return []
        conditions = [{"domain": {"$eq": scope.domain}}, {"embedding_space": {"$eq": self.embedding_space}}]
        if chunk_ids is not None:
            conditions.append({"chunk_id": {"$in": sorted(set(chunk_ids))}})
        try:
            response = self.index.query(
                namespace=scope.namespace,
                vector=vector,
                top_k=budget,
                filter={"$and": conditions},
                include_metadata=True,
                include_values=False,
            )
            raw = response.to_dict() if hasattr(response, "to_dict") else response
            rows = []
            for match in raw["matches"]:
                metadata = match["metadata"]
                if metadata.get("embedding_space") != self.embedding_space:
                    continue
                fields = {name: metadata[name] for name in Candidate.model_fields if name != "score"}
                rows.append(Candidate(**fields, score=match.get("score")))
            return rows
        except Exception:
            raise ProviderFailure("Pinecone query failed or returned malformed metadata.") from None

    def upsert(self, scope: Scope, evidence: list[Candidate], vectors: list[list[float]]):
        self._scope(scope)
        if len(evidence) != len(vectors) or any(len(v) != self.dimensions for v in vectors):
            raise ValueError("vector batch dimensions or length mismatch")
        rows = [
            {
                "id": item.version_id,
                "values": vector,
                "metadata": item.model_dump(include=set(Candidate.model_fields), exclude={"score"})
                | {"embedding_space": self.embedding_space},
            }
            for item, vector in zip(evidence, vectors, strict=True)
        ]
        try:
            self.index.upsert(vectors=rows, namespace=scope.namespace)
        except Exception:
            raise ProviderFailure("Pinecone indexing failed.") from None

    def verify(self, scope: Scope, evidence: list[Candidate]) -> bool:
        self._scope(scope)
        if not evidence:
            return False
        try:
            response = self.index.fetch(ids=[item.version_id for item in evidence], namespace=scope.namespace)
            raw = response.to_dict() if hasattr(response, "to_dict") else response
            return all(
                raw["vectors"].get(item.version_id, {}).get("metadata", {}).get("version_id")
                == item.version_id
                for item in evidence
            )
        except Exception:
            raise ProviderFailure("Pinecone verification failed.") from None

    def delete(self, scope: Scope, chunk_ids: list[str]):
        self._scope(scope)
        try:
            self.index.delete(ids=chunk_ids, namespace=scope.namespace)
        except Exception:
            raise ProviderFailure("Pinecone deletion failed.") from None

    def verify_absent(self, scope, version_ids):
        self._scope(scope)
        try:
            response = self.index.fetch(ids=version_ids, namespace=scope.namespace)
            raw = response.to_dict() if hasattr(response, "to_dict") else response
            return not any(identifier in raw.get("vectors", {}) for identifier in version_ids)
        except Exception:
            raise ProviderFailure("Pinecone deletion verification failed.") from None
