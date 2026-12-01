"""Scoped optimistic state for an exact story version."""

from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .application import Owned
from .base import Base


class StorySession(Owned, Base):
    __tablename__ = "story_sessions"
    child_id: Mapped[str] = mapped_column(ForeignKey("children.id"), index=True)
    story_version_id: Mapped[str] = mapped_column(String(36), index=True)
    revision: Mapped[int] = mapped_column(default=1)
    selected_choice_id: Mapped[str | None] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(20), default="in_progress")
    __table_args__ = (
        ForeignKeyConstraint(
            ["household_id", "story_version_id"],
            ["content_versions.household_id", "content_versions.id"],
            name="fk_story_sessions_tenant_story",
        ),
        UniqueConstraint(
            "household_id", "child_id", "story_version_id", name="uq_story_sessions_child_story"
        ),
        CheckConstraint("revision >= 1", name="ck_story_sessions_revision"),
        CheckConstraint(
            "status IN ('in_progress', 'paused', 'completed', 'skipped')", name="ck_story_sessions_status"
        ),
    )
