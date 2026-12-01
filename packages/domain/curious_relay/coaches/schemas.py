"""Versioned coach content. Private Question models must never be API response models."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ReviewStatus = Literal["draft", "pending_review", "approved", "rejected", "retired"]
SoccerSkill = Literal[
    "close_control",
    "turning",
    "passing",
    "receiving",
    "shooting",
    "shielding",
    "defending",
    "spatial_awareness",
]
ReadingSkill = Literal[
    "recall",
    "sequencing",
    "main_idea",
    "inference",
    "cause_effect",
    "summarizing",
    "vocabulary_context",
    "compare_contrast",
    "text_structure",
    "author_purpose",
    "perspective",
    "theme",
    "argument_evidence",
]
GradeCode = Literal["PK", "K", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12"]


def grade_order(code: GradeCode) -> int:
    if code == "PK":
        return -1
    if code == "K":
        return 0
    return int(code)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class VersionedContent(StrictModel):
    id: str
    version_id: str
    version: int = Field(ge=1)
    origin: str
    review_status: ReviewStatus
    synthetic: bool = True


class Drill(VersionedContent):
    title: str
    description: str
    skills: list[SoccerSkill]
    duration_minutes: int | None = Field(default=None, ge=1)
    min_participants: int | None = Field(default=None, ge=1)
    max_participants: int | None = Field(default=None, ge=1)
    required_equipment: list[str] | None = None
    equipment_counts: dict[str, int] = Field(default_factory=dict)
    space_m2: float | None = Field(default=None, gt=0)
    allowed_locations: list[str] | None = None
    age_min: int | None = Field(default=None, ge=0)
    age_max: int | None = Field(default=None, ge=0)
    difficulty: int | None = Field(default=None, ge=1, le=5)
    setup: str
    steps: list[str]
    coaching_cues: list[str]
    safety_notes: list[str]
    source_ids: list[str] = Field(default_factory=list)
    visual_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def ordered_ranges(self):
        if (
            self.min_participants is not None
            and self.max_participants is not None
            and self.min_participants > self.max_participants
        ):
            raise ValueError("participant range is reversed")
        if self.age_min is not None and self.age_max is not None and self.age_min > self.age_max:
            raise ValueError("age range is reversed")
        if any(count < 1 for count in self.equipment_counts.values()):
            raise ValueError("equipment counts must be positive")
        return self


class SoccerConstraints(StrictModel):
    target_skill: SoccerSkill
    minutes: int | None = Field(default=None, ge=1)
    participants: int | None = Field(default=None, ge=1)
    equipment: set[str] | None = None
    location: Literal["indoor", "outdoor"] | None = None
    space_m2: float | None = Field(default=None, gt=0)
    age: int | None = Field(default=None, ge=0, le=120)
    difficulty: int | None = Field(default=None, ge=0, le=5)


class Exclusion(StrictModel):
    drill_id: str
    reasons: list[str]


class SelectionResult(StrictModel):
    eligible: list[Drill]
    excluded: list[Exclusion]
    explanations: dict[str, str] = Field(default_factory=dict)


class Passage(VersionedContent):
    title: str
    text: str
    word_count: int = Field(ge=1)
    estimated_level: str
    accessibility_estimate: str
    age_min: int = Field(ge=0)
    age_max: int = Field(ge=0)
    grade_min: GradeCode | None = None
    grade_max: GradeCode | None = None
    challenge: int = Field(ge=1, le=5)
    interests: list[str]
    pack: Literal["starter", "upper_elementary", "middle_school"]
    question_ids: list[str]
    visual_ids: list[str] = Field(default_factory=list)
    strategy_version_ids: list[str] = Field(default_factory=list, max_length=30)

    @model_validator(mode="after")
    def correct_word_count(self):
        if self.word_count != len(self.text.split()):
            raise ValueError("word_count must match whitespace-separated words")
        if self.age_min > self.age_max:
            raise ValueError("age suitability range is reversed")
        if (self.grade_min is None) != (self.grade_max is None):
            raise ValueError("Supply both grade bounds or leave both unclassified.")
        if self.grade_min is not None and self.grade_max is not None:
            if grade_order(self.grade_min) > grade_order(self.grade_max):
                raise ValueError("grade suitability range is reversed")
        if len(set(self.strategy_version_ids)) != len(self.strategy_version_ids):
            raise ValueError("Use distinct strategy versions.")
        return self


class Question(VersionedContent):
    passage_id: str
    passage_version_id: str
    skill: ReadingSkill
    prompt: str
    type: Literal["choice", "sequence", "free_text"]
    options: list[str] = Field(default_factory=list)
    acceptable_answers: list[str | list[str]]
    rubric: str
    evidence_locations: list[tuple[int, int]]
    hints: list[str]
    permitted_visual_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def coherent_response_structure(self):
        if not self.prompt.strip() or not self.rubric.strip():
            raise ValueError("A question needs a prompt and review rubric.")
        if self.type in {"choice", "sequence"}:
            if (
                len(self.options) < 2
                or len(set(self.options)) != len(self.options)
                or any(not option.strip() for option in self.options)
            ):
                raise ValueError("Closed questions need at least two unique, nonempty options.")
            if not self.acceptable_answers:
                raise ValueError("Closed questions need an answer key.")
            for answer in self.acceptable_answers:
                if self.type == "choice" and (not isinstance(answer, str) or answer not in self.options):
                    raise ValueError("Choice answers must be supplied options.")
                if self.type == "sequence" and (
                    not isinstance(answer, list)
                    or len(answer) != len(self.options)
                    or set(answer) != set(self.options)
                ):
                    raise ValueError("Sequence keys must contain each supplied option exactly once.")
        return self


class ScoreResult(StrictModel):
    status: Literal["scored", "unresolved", "invalid"]
    score: int | None = Field(default=None, ge=0, le=1)
    method: Literal["deterministic", "unscored"]
    explanation: str


class AssistanceEvent(StrictModel):
    question_version_id: str
    kind: Literal["hint", "example", "media", "read_aloud", "answer_revealing_visual", "reading_strategy"]
    stage: int = Field(default=0, ge=0)
    introduced_at: datetime
    asset_version_id: str | None = None


class ExposureRecord(StrictModel):
    content_version_id: str
    kind: Literal["passage", "question", "worked_answer", "answer_revealing_aid"]
    exposed_at: datetime
    session_id: str


class CompletionResult(StrictModel):
    status: Literal["in_progress", "completed", "skipped", "paused", "abandoned"]
    eligible: bool
    reason: str


class VisualElement(StrictModel):
    kind: Literal["player", "ball", "cone", "arrow", "box", "text"]
    x: float = Field(ge=0)
    y: float = Field(ge=0)
    x2: float | None = Field(default=None, ge=0)
    y2: float | None = Field(default=None, ge=0)
    label: str


class VisualAsset(VersionedContent):
    domain: Literal["soccer", "reading"]
    explained_skills: list[SoccerSkill | ReadingSkill] = Field(default_factory=list, max_length=8)
    activity_id: str
    activity_version_id: str
    question_ids: list[str] = Field(default_factory=list)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    alt_text: str
    answer_revealing: bool
    elements: list[VisualElement]

    @model_validator(mode="after")
    def coordinates_within_canvas(self):
        from typing import get_args

        allowed = set(get_args(SoccerSkill if self.domain == "soccer" else ReadingSkill))
        if set(self.explained_skills) - allowed or len(set(self.explained_skills)) != len(
            self.explained_skills
        ):
            raise ValueError("Explained skills must be distinct skills in this visual's coach domain.")
        for element in self.elements:
            if element.x > self.width or element.y > self.height:
                raise ValueError("visual coordinates exceed canvas")
            if element.x2 is not None and element.x2 > self.width:
                raise ValueError("visual endpoint exceeds canvas width")
            if element.y2 is not None and element.y2 > self.height:
                raise ValueError("visual endpoint exceeds canvas height")
            if element.kind in {"arrow", "box"} and (element.x2 is None or element.y2 is None):
                raise ValueError("arrows and boxes need endpoints")
        return self


class VideoSlot(VersionedContent):
    domain: Literal["soccer", "reading"]
    title: str
    intended_skill: str
    provider: str | None = None
    url: str | None = None
    segment_start_ms: int | None = None
    segment_end_ms: int | None = None
    availability: Literal["unavailable", "available"]
    transcript_status: str
    note: str


class DemoCatalog(StrictModel):
    catalog_version: str
    label: str
    interests: list[str]
    equipment: list[str]
    learner: dict
    drills: list[Drill]
    passages: list[Passage]
    questions: list[Question]
    visuals: list[VisualAsset]
    video_slots: list[VideoSlot]
