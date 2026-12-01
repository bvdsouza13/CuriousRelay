"""Closed contracts shared by the supervisor's read, review and apply paths."""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from ..coaches.schemas import GradeCode

Domain = Literal["reading", "soccer", "routines", "discoveries", "social"]
Identifier = Annotated[str, Field(min_length=1, max_length=100)]
Minutes = Annotated[int, Field(strict=True, ge=1, le=180)]
Equipment = Annotated[list[Annotated[str, Field(min_length=1, max_length=40)]], Field(max_length=20)]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SpaceConstraints(Contract):
    location: Literal["indoor", "outdoor"] | None = None
    space_m2: float | None = Field(default=None, strict=True, gt=0, le=10000)


class SupervisorRequest(Contract):
    child_id: Identifier
    goal: str = Field(min_length=1, max_length=1000)
    local_date: date
    minutes: Minutes | None = None
    domains: list[Domain] | None = Field(default=None, min_length=1, max_length=5)
    equipment: Equipment | None = None
    space: SpaceConstraints | None = None
    grade: GradeCode | None = None
    request_key: Identifier


class Delegation(Contract):
    specialist: Domain
    task_id: Identifier | None = None
    grade: GradeCode | None = None
    minutes: Minutes | None = None
    equipment: Equipment | None = None
    space: SpaceConstraints | None = None


class DelegateDecision(Contract):
    kind: Literal["delegate"] = "delegate"
    delegations: list[Delegation] = Field(min_length=1, max_length=3)


class ClarifyDecision(Contract):
    kind: Literal["clarify"] = "clarify"
    question: str = Field(min_length=1, max_length=300)


class FinishDecision(Contract):
    kind: Literal["finish"] = "finish"
    candidate_ids: list[Identifier] | None = Field(default=None, max_length=16)


SupervisorDecision = Annotated[
    DelegateDecision | ClarifyDecision | FinishDecision, Field(discriminator="kind")
]


class Candidate(Contract):
    id: Identifier
    domain: Domain
    source_kind: Literal["passage", "reading_session", "drill", "routine", "source", "social_story"]
    source_id: Identifier
    source_version: Identifier | None = None
    source_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    title: str = Field(max_length=200)
    estimated_minutes: int | None = Field(default=None, strict=True, ge=1)
    duration_kind: Literal["source", "estimate", "unknown"] = "unknown"
    equipment: list[str] | None = None
    space: SpaceConstraints | None = None
    allowed_locations: list[Literal["indoor", "outdoor"]] | None = None
    href: str | None = None


class SpecialistResult(Contract):
    task_id: Identifier | None = None
    status: Literal["ready", "empty", "failed"]
    candidates: list[Candidate] = Field(default_factory=list, max_length=16)
    reason_codes: list[str] = Field(default_factory=list, max_length=8)


class SaveDailyPlan(Contract):
    kind: Literal["save_daily_plan"] = "save_daily_plan"
    candidate_ids: list[Identifier] = Field(min_length=1, max_length=16)


class AddRoutine(Contract):
    kind: Literal["add_routine"] = "add_routine"
    candidate_id: Identifier
    title: str | None = Field(default=None, min_length=1, max_length=200)
    weekdays: list[Annotated[int, Field(strict=True, ge=0, le=6)]] = Field(
        default_factory=lambda: list(range(7)), min_length=1, max_length=7
    )


class CreateStoryDraft(Contract):
    kind: Literal["create_story_draft"] = "create_story_draft"
    candidate_id: Identifier


class CreateDiscoveryDraft(Contract):
    kind: Literal["create_discovery_draft"] = "create_discovery_draft"
    candidate_id: Identifier


ProposedEffect = Annotated[
    SaveDailyPlan | AddRoutine | CreateStoryDraft | CreateDiscoveryDraft, Field(discriminator="kind")
]
