from datetime import datetime
from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

Kind = Literal["planner", "curator", "reading", "soccer"]


class AgentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    kind: Kind
    goal: str = Field(min_length=1, max_length=300)
    child_id: str = Field(min_length=1, max_length=36)
    input_refs: list[Annotated[str, Field(min_length=1, max_length=100)]] = Field(
        default_factory=list, max_length=8
    )
    request_key: str = Field(min_length=1, max_length=100)


class Candidate(BaseModel):
    ref: str
    title: str
    fingerprint: str = ""
    required_permission: str | None = None


class Action(BaseModel):
    kind: Literal["add_routine", "draft_library_item"]
    title: str
    source_ref: str
    weekdays: list[int] | None = None


class AgentProposal(BaseModel):
    id: str
    kind: Kind
    child_id: str
    source_refs: list[str]
    proposed_actions: list[Action]
    explanation: str
    review_status: Literal["planning", "pending", "applied", "cancelled", "expired", "empty", "failed"]
    expires_at: datetime
    mode: Literal["deterministic", "local"]


class AgentReasoningProvider(Protocol):
    locality: str
    eligible_data_classes: set[str]
    evaluated: bool

    def choose(self, goal: str, rows: list[Candidate], *, timeout: float) -> str: ...


class ProposalEdits(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str | None = Field(default=None, min_length=1, max_length=200)
    weekdays: list[Annotated[int, Field(strict=True, ge=0, le=6)]] | None = Field(
        default=None, min_length=1, max_length=7
    )
