"""Explicit deterministic fixtures: actual local relationship traversal, hashed lexical similarity.

This mode does not verify Neo4j, Pinecone, semantic embedding quality or a generation provider.
"""

import hashlib
import math
import re
from collections import Counter

from curious_relay.coaches.catalog import load_demo_catalog

from .retrieval import RetrievalService
from .types import Candidate, CanonicalEvidence, GraphPath, RetrievalRequest


class DemoGraph:
    def __init__(self):
        catalog = load_demo_catalog()
        self.nodes: dict[str, dict] = {}
        self.edges: list[tuple[str, str, str]] = []
        self.corpus: dict[str, CanonicalEvidence] = {}
        self.activities = {}

        def node(kind, identifier, version_id=None, **props):
            version_id = version_id or identifier
            self.nodes[version_id] = dict(kind=kind, canonical_id=identifier, version_id=version_id, **props)
            return version_id

        for activity in [*catalog.drills, *catalog.passages]:
            domain = "soccer" if activity.id.startswith("drill-") else "reading"
            self.activities[activity.id] = activity
            node(
                "Drill" if domain == "soccer" else "Passage",
                activity.id,
                activity.version_id,
                domain=domain,
                synthetic=True,
                review_status=activity.review_status,
            )
            source_id = activity.source_ids[0] if domain == "soccer" else f"source-{activity.id}-v1"
            source_version = f"{source_id}:1"
            chunk_id = f"chunk-{activity.id}"
            chunk_version = f"{chunk_id}-v1"
            node("SourceDocument", source_id, source_version, domain=domain, activity_id=activity.id)
            node("Chunk", chunk_id, chunk_version, domain=domain, activity_id=activity.id)
            self.edges.append((chunk_version, "PART_OF", source_version))
            text = (
                activity.description + " " + activity.setup + " " + " ".join(activity.steps)
                if domain == "soccer"
                else activity.text
            )
            self.corpus[chunk_id] = CanonicalEvidence(
                activity_id=activity.id,
                activity_version_id=activity.version_id,
                chunk_id=chunk_id,
                version_id=chunk_version,
                source_id=source_id,
                source_version_id=source_version,
                domain=domain,
                title=activity.title,
                text=text,
                approved=False,
                current=True,
                deleted=False,
                ready=False,
                visibility="shared",
                synthetic=True,
                url=f"/api/sources/{source_id}",
            )
            if domain == "soccer":
                self.edges.append((activity.version_id, "SUPPORTED_BY", chunk_version))
                for skill in activity.skills:
                    skill_id = node("SoccerSkill", f"soccer-skill-{skill}", domain=domain)
                    self.edges.append((activity.version_id, "DEVELOPS", skill_id))
                for equipment in activity.required_equipment:
                    equipment_id = node("Equipment", f"equipment-{equipment}")
                    self.edges.append((activity.version_id, "REQUIRES", equipment_id))
            else:
                self.edges.append((activity.version_id, "HAS_SOURCE", source_version))
                for interest in activity.interests:
                    topic = node("Topic", f"topic-{interest}")
                    self.edges.append((activity.version_id, "ABOUT", topic))
        for question in catalog.questions:
            node(
                "Question",
                question.id,
                question.version_id,
                domain="reading",
                passage_version_id=question.passage_version_id,
            )
            skill_id = node("ReadingSkill", f"reading-skill-{question.skill}", domain="reading")
            self.edges.extend(
                [
                    (question.passage_version_id, "HAS_QUESTION", question.version_id),
                    (question.version_id, "ASSESSES", skill_id),
                    (question.version_id, "ANSWER_SUPPORTED_BY", question.passage_version_id),
                ]
            )
        for visual in catalog.visuals:
            node("VisualAsset", visual.id, visual.version_id, domain=visual.domain)
            self.edges.append((visual.version_id, "ILLUSTRATES", visual.activity_version_id))
        # Slots with no verified identity are not invented Video nodes or provenance relationships.
        self.edges = list(dict.fromkeys(self.edges))

    def traverse(self, request: RetrievalRequest) -> list[GraphPath]:
        skill_node = f"{request.scope.domain}-skill-{request.target_skill}"
        relation = "DEVELOPS" if request.scope.domain == "soccer" else "ASSESSES"
        paths = []
        for start, rel, end in self.edges:
            if rel != relation or end != skill_node:
                continue
            if request.scope.domain == "soccer":
                activity_version = start
                via = []
            else:
                passage_edges = [
                    target
                    for origin, edge, target in self.edges
                    if origin == start and edge == "ANSWER_SUPPORTED_BY"
                ]
                if not passage_edges:
                    continue
                activity_version, via = passage_edges[0], [start]
            activity = self.nodes[activity_version]
            if activity["canonical_id"] not in request.eligible_activity_ids:
                continue
            if request.scope.domain == "soccer":
                chunk_versions = [
                    target
                    for origin, edge, target in self.edges
                    if origin == activity_version and edge == "SUPPORTED_BY"
                ]
            else:
                sources = {
                    target
                    for origin, edge, target in self.edges
                    if origin == activity_version and edge == "HAS_SOURCE"
                }
                chunk_versions = [
                    origin for origin, edge, target in self.edges if edge == "PART_OF" and target in sources
                ]
            for chunk_version in chunk_versions:
                item = self.corpus[self.nodes[chunk_version]["canonical_id"]]
                if request.scope.domain == "soccer":
                    nodes = [skill_node, activity_version, chunk_version, item.source_version_id]
                    relations = ["DEVELOPS", "SUPPORTED_BY", "PART_OF"]
                else:
                    nodes = [skill_node, *via, activity_version, item.source_version_id, chunk_version]
                    relations = ["ASSESSES", "ANSWER_SUPPORTED_BY", "HAS_SOURCE", "PART_OF"]
                paths.append(
                    GraphPath(
                        **item.model_dump(include=set(Candidate.model_fields)),
                        nodes=nodes,
                        relationships=relations,
                    )
                )
        return paths[: request.candidate_budget * 4]

    def chunks_for_activities(self, request: RetrievalRequest):
        return [
            key
            for key, value in self.corpus.items()
            if value.domain == request.scope.domain and value.activity_id in request.eligible_activity_ids
        ]

    def counts(self):
        types = Counter(node["kind"] for node in self.nodes.values())
        relations = Counter(relation for _, relation, _ in self.edges)
        return {
            "mode": "explicit_local_fixture",
            "nodes": dict(sorted(types.items())),
            "relationships": dict(sorted(relations.items())),
            "categories": {
                "content": sum(count for kind, count in types.items() if kind != "VisualAsset"),
                "learner_projections": 0,
                "media": types["VisualAsset"],
            },
        }


class DemoLexicalEmbedding:
    space_id = "fixture-lexical-v1"
    dimensions = 256

    def embed(self, texts, policy):
        vectors = []
        for text in texts:
            vector = [0.0] * self.dimensions
            for word in re.findall(r"[a-z]+", text.lower()):
                index = int.from_bytes(hashlib.sha256(word.encode()).digest()[:4]) % self.dimensions
                vector[index] += 1
            magnitude = math.sqrt(sum(value * value for value in vector)) or 1
            vectors.append([value / magnitude for value in vector])
        return vectors


class DemoLexicalVectors:
    def __init__(self, corpus, embedding):
        self.corpus, self.embedding = corpus, embedding

    def search(self, scope, vector, chunk_ids, budget):
        candidates = []
        for key, item in self.corpus.items():
            if item.domain != scope.domain or (chunk_ids is not None and key not in chunk_ids):
                continue
            doc_vector = self.embedding.embed([item.text], None)[0]
            score = sum(a * b for a, b in zip(vector, doc_vector, strict=True))
            if score > 0:
                candidates.append(
                    Candidate(
                        **item.model_dump(include=set(Candidate.model_fields), exclude={"score"}), score=score
                    )
                )
        return sorted(candidates, key=lambda item: (-item.score, item.chunk_id))[:budget]


def make_demo_service() -> RetrievalService:
    graph, embedder = DemoGraph(), DemoLexicalEmbedding()
    return RetrievalService(
        graph,
        DemoLexicalVectors(graph.corpus, embedder),
        embedder,
        lambda candidate, scope: graph.corpus.get(candidate.chunk_id),
        mode="explicit_local_fixture",
        allow_unreviewed_fixture=True,
    )
