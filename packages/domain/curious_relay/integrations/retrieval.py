from collections.abc import Callable

from .types import Candidate, CanonicalEvidence, EvidenceBundle, RetrievalRequest, Scope


def evidence_identity(candidate):
    return tuple(getattr(candidate, name) for name in Candidate.model_fields if name != "score")


class RetrievalService:
    def __init__(
        self,
        graph,
        vectors,
        embedder,
        canonical_loader: Callable[[Candidate, Scope], CanonicalEvidence | None],
        *,
        mode: str = "live",
        allow_unreviewed_fixture: bool = False,
    ):
        if allow_unreviewed_fixture and mode != "explicit_local_fixture":
            raise ValueError("unreviewed samples require explicitly selected isolated fixture mode")
        self.graph, self.vectors, self.embedder = graph, vectors, embedder
        self.canonical_loader = canonical_loader
        self.mode, self.allow_unreviewed_fixture = mode, allow_unreviewed_fixture

    def _canonical(self, candidate: Candidate, request: RetrievalRequest) -> CanonicalEvidence | None:
        item = self.canonical_loader(candidate, request.scope)
        if item is None or item.deleted or not item.current:
            return None
        if not item.approved or not item.ready:
            if not (self.allow_unreviewed_fixture and item.synthetic):
                return None
        for field in (
            "chunk_id",
            "version_id",
            "source_id",
            "source_version_id",
            "activity_id",
            "activity_version_id",
            "domain",
        ):
            if getattr(item, field) != getattr(candidate, field):
                return None
        if item.domain != request.scope.domain or item.activity_id not in request.eligible_activity_ids:
            return None
        if item.visibility != request.scope.visibility:
            return None
        if item.visibility == "household" and item.household_id != request.scope.household_id:
            return None
        if item.child_ids and request.scope.child_id not in item.child_ids:
            return None
        return item

    def retrieve(self, request: RetrievalRequest) -> EvidenceBundle:
        result = EvidenceBundle(mode=self.mode, baseline=request.baseline, status="no_evidence")
        if not request.eligible_activity_ids:
            return result
        if request.scope.embedding_space != self.embedder.space_id:
            raise ValueError("query and document embedding spaces are incompatible")
        paths = self.graph.traverse(request) if request.baseline == "graph_vector" else []
        if request.baseline == "graph_vector" and not paths:
            return result
        if request.baseline == "graph_vector":
            allowed_ids = [path.chunk_id for path in paths]
        elif request.baseline == "filtered_vector":
            allowed_ids = self.graph.chunks_for_activities(request)
        else:
            allowed_ids = None  # Experimental ablation; canonical hard constraints still apply after search.
        if allowed_ids == []:
            return result
        vector = self.embedder.embed([request.query], request.policy)[0]
        candidates = self.vectors.search(request.scope, vector, allowed_ids, request.candidate_budget)
        allowed_set = set(allowed_ids) if allowed_ids is not None else None
        permitted_paths = {evidence_identity(path) for path in paths}
        seen = set()
        for candidate in candidates:
            if allowed_set is not None and candidate.chunk_id not in allowed_set:
                result.rejected_count += 1
                continue
            if request.baseline == "graph_vector" and evidence_identity(candidate) not in permitted_paths:
                result.rejected_count += 1
                continue
            item = self._canonical(candidate, request)
            if item is None:
                result.rejected_count += 1
                continue
            if item.chunk_id in seen:
                continue
            seen.add(item.chunk_id)
            result.evidence.append(item)
            if len(result.evidence) == request.context_budget:
                break
        accepted = {evidence_identity(item) for item in result.evidence}
        result.paths = [path for path in paths if evidence_identity(path) in accepted]
        result.status = "ready" if result.evidence else "no_evidence"
        return result
