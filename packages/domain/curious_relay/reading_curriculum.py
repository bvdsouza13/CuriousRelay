"""Grade classification and exact-version reading strategy and IXL records."""

from datetime import date
from typing import Annotated, Literal, get_args
from urllib.parse import urlsplit

from pydantic import Field, StringConstraints, field_validator, model_validator
from sqlalchemy import select

from .coaches.schemas import GradeCode, ReadingSkill, StrictModel, grade_order
from .lifecycle import is_erased
from .models.application import ContentVersion

GRADE_CODES = get_args(GradeCode)
READING_SKILLS = get_args(ReadingSkill)
StrategyStage = Literal["before", "during", "after"]
OrganizerType = Literal[
    "prediction", "sequence", "story_map", "problem_solution", "main_idea_evidence", "kwl"
]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
OrganizerPrompt = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
UsageBasis = Literal["original", "owned", "licensed", "public_domain", "permission_granted"]


def matches_grade(grade: GradeCode, minimum: GradeCode | None, maximum: GradeCode | None) -> bool:
    return (
        minimum is not None
        and maximum is not None
        and grade_order(minimum) <= grade_order(grade) <= grade_order(maximum)
    )


class ReadingStrategyPayload(StrictModel):
    domain: Literal["reading"] = "reading"
    title: Title
    stage: StrategyStage
    guidance: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=12000)]
    skills: list[ReadingSkill] = Field(min_length=1, max_length=len(READING_SKILLS))
    usage_basis: UsageBasis
    source_url: str | None = Field(default=None, max_length=2000)
    organizer_type: OrganizerType | None = None
    organizer_prompts: list[OrganizerPrompt] = Field(default_factory=list, max_length=12)

    @model_validator(mode="after")
    def coherent_strategy(self):
        if len(set(self.skills)) != len(self.skills):
            raise ValueError("Strategy skills must be distinct.")
        if self.organizer_prompts and self.organizer_type is None:
            raise ValueError("Choose an organizer type for the organizer prompts.")
        if self.organizer_type and not self.organizer_prompts:
            raise ValueError("An organizer needs at least one prompt.")
        if self.source_url:
            source = urlsplit(self.source_url)
            if source.scheme != "https" or not source.hostname or source.username is not None:
                raise ValueError("Supply an HTTPS strategy source URL.")
        return self


class ExternalResourcePayload(StrictModel):
    provider: Literal["ixl"] = "ixl"
    title: Title
    url: str = Field(min_length=1, max_length=2000)
    grade_min: GradeCode
    grade_max: GradeCode
    skills: list[ReadingSkill] = Field(default_factory=list, max_length=len(READING_SKILLS))
    access_note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    reviewed_date: date | None = None
    review_status: Literal["pending_review", "reviewed", "rejected"] = "pending_review"

    @field_validator("url")
    @classmethod
    def validate_ixl_url(cls, value):
        url = urlsplit(value)
        if (
            url.scheme != "https"
            or url.netloc.lower() not in {"ixl.com", "www.ixl.com"}
            or any(ch.isspace() or ord(ch) < 32 for ch in value)
            or "\\" in value
        ):
            raise ValueError("Use an HTTPS link on ixl.com.")
        return value

    @model_validator(mode="after")
    def coherent_link(self):
        if grade_order(self.grade_min) > grade_order(self.grade_max):
            raise ValueError("grade suitability range is reversed")
        if len(set(self.skills)) != len(self.skills):
            raise ValueError("External resource skills must be distinct.")
        if self.review_status == "reviewed" and self.reviewed_date is None:
            raise ValueError("Reviewed links need the date the destination was checked.")
        return self

    def require_reviewed(self):
        if self.review_status != "reviewed" or self.reviewed_date is None:
            raise ValueError("Check and record the IXL link before publishing it.")


def validate_strategy_associations(payload, db, household_id, *, require_approved=False, child_id=None):
    """Only this household's compatible, exact strategy versions can support the passage."""
    versions = set(payload.get("strategy_version_ids", []))
    if not versions:
        return
    statuses = ["approved"] if require_approved else ["draft", "pending_review", "approved"]
    rows = db.scalars(
        select(ContentVersion).where(
            ContentVersion.household_id == household_id,
            (ContentVersion.child_id.is_(None) | (ContentVersion.child_id == child_id)),
            ContentVersion.kind == "reading_strategy",
            ContentVersion.version.in_(versions),
            ContentVersion.status.in_(statuses),
        )
    )
    passage_skills = {question["skill"] for question in payload.get("questions", [])}
    matched = set()
    for row in rows:
        if is_erased(db, household_id, content_id=row.id):
            continue
        strategy = ReadingStrategyPayload.model_validate(row.payload)
        if passage_skills.isdisjoint(strategy.skills):
            raise ValueError("Each strategy must support at least one skill in the passage.")
        matched.add(row.version)
    if matched != versions:
        raise ValueError("Choose available exact versions of reading strategies from this household.")
