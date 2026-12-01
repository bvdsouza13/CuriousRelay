from hashlib import sha256
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator


class IntegrationError(RuntimeError):
    """Safe public error; never attach provider response bodies or request payloads."""


class ProcessingDenied(IntegrationError):
    pass


class ProviderUnavailable(IntegrationError):
    pass


class ProviderFailure(IntegrationError):
    pass


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PayloadPolicy(Model):
    data_classes: set[str]
    external_enabled: bool = False
    instructional_only: bool = False
    purpose: Literal["catalog_embedding", "catalog_query", "catalog_explanation"]

    def require_external(self):
        # Strict public-catalog-only initial release. Consent cannot override this boundary.
        if self.data_classes != {"public_catalog"} and not (
            self.data_classes == {"instructional_resource"} and self.instructional_only
        ):
            raise ProcessingDenied("External processing is restricted to public instructional catalog text.")
        if not self.external_enabled:
            raise ProcessingDenied("External catalog processing is disabled.")


class Scope(Model):
    """Construct from an authenticated principal and server configuration, never request namespace text."""

    domain: Literal["soccer", "reading"]
    visibility: Literal["shared", "household"]
    household_id: str | None = None
    child_id: str | None = None
    embedding_space: str = Field(min_length=1)

    @model_validator(mode="after")
    def household_required(self):
        if self.visibility == "household" and not self.household_id:
            raise ValueError("household scope requires an authenticated household")
        return self

    @property
    def namespace(self) -> str:
        space = sha256(self.embedding_space.encode()).hexdigest()[:20]
        owner = (
            "shared" if self.visibility == "shared" else sha256(self.household_id.encode()).hexdigest()[:24]
        )
        return f"{owner}-{self.domain}-{space}"

    @property
    def graph_scope(self) -> str:
        return "shared" if self.visibility == "shared" else f"household:{self.household_id}"


class RetrievalRequest(Model):
    scope: Scope
    target_skill: str
    query: str = Field(min_length=1, max_length=2000)
    eligible_activity_ids: list[str]
    policy: PayloadPolicy
    candidate_budget: int = Field(default=8, ge=1, le=40)
    context_budget: int = Field(default=3, ge=1, le=10)
    baseline: Literal["vector_only", "filtered_vector", "graph_vector"] = "graph_vector"


class Candidate(Model):
    activity_id: str
    activity_version_id: str
    chunk_id: str
    version_id: str
    source_id: str
    source_version_id: str
    domain: Literal["soccer", "reading"]
    score: float | None = None


class GraphPath(Candidate):
    nodes: list[str]
    relationships: list[str]


class CanonicalEvidence(Candidate):
    title: str
    text: str
    approved: bool
    current: bool
    deleted: bool
    ready: bool
    visibility: Literal["shared", "household"]
    household_id: str | None = None
    child_ids: list[str] = Field(default_factory=list)
    synthetic: bool = False
    url: str | None = None
    cue_ids: list[str] = Field(default_factory=list)
    start_ms: int | None = None
    end_ms: int | None = None


class EvidenceBundle(Model):
    evidence: list[CanonicalEvidence] = Field(default_factory=list)
    paths: list[GraphPath] = Field(default_factory=list)
    mode: str
    baseline: str
    status: Literal["ready", "no_evidence"]
    rejected_count: int = 0


class GenerationResult(Model):
    text: str
    provider: str
    model: str
    usage: dict | None = None


class EmbeddingProvider(Protocol):
    space_id: str
    dimensions: int

    def embed(self, texts: list[str], policy: PayloadPolicy) -> list[list[float]]: ...


class GenerationProvider(Protocol):
    def generate(self, prompt: str, policy: PayloadPolicy) -> GenerationResult: ...
