"""Strict social content and child-private card inputs."""

from typing import Annotated, Literal

from pydantic import Field, StringConstraints, field_validator, model_validator
from sqlalchemy import select

from ..coaches.schemas import StrictModel
from ..models.application import ContentVersion, Media, now

Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Paragraph = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=3000)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
Phrase = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=700)]
ChoiceID = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]{1,80}$")]
StarterIllustration = Literal["join-activity", "ask-break", "clarify-words", "changed-plan"]
StoryStatus = Literal["in_progress", "paused", "completed", "skipped"]
CardIcon = Literal["hand", "pause", "message", "lightbulb", "help", "heart", "ear", "clock"]
IllustrationRights = Literal["original", "owned", "licensed", "public_domain", "permission_granted"]


class StoryChoice(StrictModel):
    id: ChoiceID
    label: Label
    response: Paragraph


class SocialStoryPayload(StrictModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    situation: Paragraph
    illustration_asset_id: str | None = Field(default=None, max_length=36)
    illustration_alt: ShortText | None = None
    starter_illustration: StarterIllustration | None = None
    starter_illustration_alt: ShortText | None = None
    source_story_version_id: str | None = Field(default=None, min_length=1, max_length=36)
    source_story_payload_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    example: Paragraph
    choices: list[StoryChoice] = Field(min_length=2, max_length=4)

    @model_validator(mode="after")
    def distinct_choices_and_accessible_illustrations(self):
        if len({choice.id for choice in self.choices}) != len(self.choices) or len(
            {choice.label.casefold() for choice in self.choices}
        ) != len(self.choices):
            raise ValueError("Choose distinct responses and choice IDs.")
        if self.illustration_asset_id and self.starter_illustration:
            raise ValueError("Choose one illustration.")
        if bool(self.illustration_asset_id) != bool(self.illustration_alt):
            raise ValueError("Private illustrations need alternate text.")
        if bool(self.starter_illustration) != bool(self.starter_illustration_alt):
            raise ValueError("Starter illustrations need alternate text.")
        if (self.source_story_version_id is None) != (self.source_story_payload_hash is None):
            raise ValueError("A copied story needs its exact source version and payload hash.")
        return self


def validate_story_illustration(payload, db, household_id, child_id=None):
    asset_id = payload.get("illustration_asset_id")
    if not asset_id:
        return
    media = db.scalar(
        select(Media).where(
            Media.id == asset_id,
            Media.household_id == household_id,
            Media.purpose == "story_illustration",
            Media.deleted_at.is_(None),
        )
    )
    if (
        media is None
        or media.child_id not in {None, child_id}
        or (media.expires_at and media.expires_at <= now())
    ):
        raise ValueError("Choose an available authorized illustration from this household.")


def validate_story_lineage(payload, db, household_id, child_id=None, *, require_current=False):
    """A copied story remains bound to each reviewed source that supplied its contents."""
    from ..api_common import payload_hash
    from ..lifecycle import is_erased

    visited = set()
    while source_id := payload.get("source_story_version_id"):
        if source_id in visited:
            raise ValueError("Story source references form a cycle.")
        visited.add(source_id)
        source = db.scalar(
            select(ContentVersion).where(
                ContentVersion.id == source_id,
                ContentVersion.household_id == household_id,
                ContentVersion.kind == "social_story",
            )
        )
        expected = payload.get("source_story_payload_hash")
        if (
            source is None
            or source.child_id not in {None, child_id}
            or not (
                source.status == "approved"
                or (
                    not require_current
                    and source.status == "retired"
                    and source.retirement_reason == "superseded"
                )
            )
            or source.payload_hash != expected
            or payload_hash(source.payload) != expected
            or is_erased(db, household_id, child_id=source.child_id, content_id=source.id)
        ):
            raise ValueError("The exact source of this copied story is no longer available for this action.")
        payload = source.payload


class StoryAction(StrictModel):
    revision: int = Field(ge=1)
    action: Literal["choose", "pause", "resume", "finish", "skip", "restart"]
    choice_id: ChoiceID | None = None

    @model_validator(mode="after")
    def choice_only_when_choosing(self):
        if (self.action == "choose") != (self.choice_id is not None):
            raise ValueError("Supply a choice ID when choosing a response.")
        return self


def distinct_labels(values):
    if len({value.casefold() for value in values}) != len(values):
        raise ValueError("Use distinct labels.")
    return values


class SupportCardPayload(StrictModel):
    label: Label
    icon: CardIcon = "help"
    order: int = Field(default=0, ge=0, le=1000)
    contexts: list[Label] = Field(default_factory=list, max_length=10)
    child_wording: Phrase
    adult_wording: Phrase

    @field_validator("contexts")
    @classmethod
    def unique_contexts(cls, values):
        return distinct_labels(values)


class RelationshipCardPayload(StrictModel):
    label: Label
    relationship_label: Label | None = None
    interests: list[Label] = Field(default_factory=list, max_length=12)

    @field_validator("interests")
    @classmethod
    def unique_interests(cls, values):
        return distinct_labels(values)


class SupportCardInput(SupportCardPayload):
    child_id: str = Field(min_length=1, max_length=36)


class RelationshipCardInput(RelationshipCardPayload):
    child_id: str = Field(min_length=1, max_length=36)


class ComposeHelpInput(StrictModel):
    support_card_id: str = Field(min_length=1, max_length=36)
    audience: Literal["child", "adult"]
    context: Label | None = None
    trusted_adult_id: str | None = Field(default=None, max_length=64)


class CardApproval(StrictModel):
    payload_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
