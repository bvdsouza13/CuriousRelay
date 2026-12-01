"""Reviewed building projects with app-hosted illustrations."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

BuildingCategory = Literal["space", "robots", "landmarks", "sports", "open_build", "other"]
Instruction = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
LocalIllustration = Annotated[str, StringConstraints(pattern=r"^/building/[a-z0-9_-]+\.(png|jpe?g|webp)$")]


class BuildingProjectPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: BuildingCategory
    description: str = Field(default="", max_length=2000)
    materials: list[Instruction] = Field(min_length=1, max_length=30)
    steps: list[Instruction] = Field(min_length=1, max_length=30)
    illustration: LocalIllustration | None = None
    illustration_alt: str | None = Field(default=None, min_length=1, max_length=240)
    usage_basis: str = Field(default="Original", min_length=1, max_length=1000)

    @model_validator(mode="after")
    def describe_illustration(self):
        if self.illustration and not self.illustration_alt:
            raise ValueError("Describe the project illustration for readers who cannot see it.")
        return self


class BuildingProjectCard(BaseModel):
    id: str
    version_id: str
    title: str
    category: BuildingCategory
    description: str
    materials: list[str]
    steps: list[str]
    illustration: LocalIllustration | None = None
    illustration_alt: str | None = None


class BuildingProjectShelf(BaseModel):
    projects: list[BuildingProjectCard]
