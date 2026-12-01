"""Canonical application records; private content never enters derived indexes by default."""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


def uid():
    return str(uuid4())


def now():
    return datetime.now(timezone.utc)


class Owned:
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    household_id: Mapped[str] = mapped_column(ForeignKey("households.id"), index=True)
    child_id: Mapped[str | None] = mapped_column(ForeignKey("children.id"), index=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Item(Owned, Base):
    __tablename__ = "items"
    kind: Mapped[str] = mapped_column(String(40), index=True)
    title: Mapped[str] = mapped_column(String(200))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(30), default="approved")
    __table_args__ = (
        Index(
            "uq_supervisor_request_key",
            "household_id",
            text("(payload ->> 'request_key')"),
            unique=True,
            postgresql_where=text("kind = 'supervisor_workflow'"),
        ),
        Index(
            "uq_supervisor_step_identity",
            "household_id",
            text("(payload ->> 'run_id')"),
            text("(payload ->> 'revision')"),
            text("(payload ->> 'task_id')"),
            unique=True,
            postgresql_where=text("kind = 'supervisor_step'"),
        ),
    )


class ContentVersion(Owned, Base):
    __tablename__ = "content_versions"
    canonical_id: Mapped[str] = mapped_column(String(100), index=True)
    version: Mapped[str] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(200))
    payload: Mapped[dict] = mapped_column(JSON)
    payload_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(30), default="pending_review")
    approved_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    indexing_status: Mapped[str] = mapped_column(String(30), default="disabled")
    retirement_reason: Mapped[str | None] = mapped_column(String(20))
    __table_args__ = (
        UniqueConstraint("household_id", "canonical_id", "version"),
        UniqueConstraint("household_id", "id", name="uq_content_versions_tenant_id"),
        CheckConstraint(
            "retirement_reason IN ('superseded', 'withdrawn')", name="ck_content_versions_retirement_reason"
        ),
    )


class Media(Owned, Base):
    __tablename__ = "media"
    key: Mapped[str] = mapped_column(String(100), unique=True)
    content_type: Mapped[str] = mapped_column(String(100))
    purpose: Mapped[str] = mapped_column(String(30))
    size: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cleanup_status: Mapped[str] = mapped_column(String(30), default="retained")


class Draft(Owned, Base):
    __tablename__ = "journal_drafts"
    prompt_id: Mapped[str] = mapped_column(String(100))
    text: Mapped[str] = mapped_column(Text, default="")
    revision: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(30), default="editing")


class JournalEntry(Owned, Base):
    __tablename__ = "journal_entries"
    draft_id: Mapped[str] = mapped_column(ForeignKey("journal_drafts.id"), unique=True)
    prompt_id: Mapped[str] = mapped_column(String(100))
    text: Mapped[str] = mapped_column(Text)


class Job(Owned, Base):
    __tablename__ = "operations"
    kind: Mapped[str] = mapped_column(String(40))
    resource_id: Mapped[str] = mapped_column(String(100))
    media_id: Mapped[str | None] = mapped_column(ForeignKey("media.id"), nullable=True)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    generation: Mapped[str] = mapped_column(String(36), default=uid)
    status: Mapped[str] = mapped_column(String(30), default="queued")
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    auth_session_id: Mapped[str | None] = mapped_column(String(36), nullable=True)


class Outbox(Base):
    __tablename__ = "outbox"
    household_id: Mapped[str] = mapped_column(ForeignKey("households.id"), index=True)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    kind: Mapped[str] = mapped_column(String(40))
    resource_id: Mapped[str] = mapped_column(String(100))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Wallet(Owned, Base):
    __tablename__ = "wallets"
    balance: Mapped[int] = mapped_column(Integer, default=0)
    reserved: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (UniqueConstraint("child_id"),)


class Ledger(Owned, Base):
    __tablename__ = "points_ledger"
    amount: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(200))
    event_key: Mapped[str] = mapped_column(String(200))
    rule_version: Mapped[str] = mapped_column(String(100))
    __table_args__ = (UniqueConstraint("child_id", "event_key"),)


class RewardRequest(Owned, Base):
    __tablename__ = "reward_requests"
    reward_id: Mapped[str] = mapped_column(ForeignKey("items.id"))
    title: Mapped[str] = mapped_column(String(200))
    points: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(30), default="requested")
    request_key: Mapped[str] = mapped_column(String(100))
    __table_args__ = (UniqueConstraint("child_id", "request_key"),)


class Practice(Owned, Base):
    __tablename__ = "soccer_practices"
    drill_id: Mapped[str] = mapped_column(String(100))
    drill_version: Mapped[str] = mapped_column(String(100))
    snapshot: Mapped[dict] = mapped_column(JSON)
    duration_minutes: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(30), default="pending")
    confirmed_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    request_key: Mapped[str] = mapped_column(String(100))
    __table_args__ = (UniqueConstraint("child_id", "request_key"),)


class ReadingSession(Owned, Base):
    __tablename__ = "reading_sessions"
    passage_id: Mapped[str] = mapped_column(String(100))
    passage_version: Mapped[str] = mapped_column(String(100))
    snapshot: Mapped[dict] = mapped_column(JSON)
    mode: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(30), default="in_progress")
    responses: Mapped[dict] = mapped_column(JSON, default=dict)
    skipped: Mapped[list] = mapped_column(JSON, default=list)
    assistance: Mapped[dict] = mapped_column(JSON, default=dict)
    prior_exposure: Mapped[bool] = mapped_column(default=False)


class Lesson(Owned, Base):
    __tablename__ = "lessons"
    title: Mapped[str] = mapped_column(String(200))
    media_id: Mapped[str | None] = mapped_column(ForeignKey("media.id"), nullable=True)
    provider: Mapped[str | None] = mapped_column(String(30), nullable=True)
    provider_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    rights_basis: Mapped[str] = mapped_column(Text)
    duration_ms: Mapped[int] = mapped_column(Integer)
    transcript_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    instructions: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(30), default="pending_review")
    revision: Mapped[int] = mapped_column(Integer, default=1)
    permissions: Mapped[dict] = mapped_column(JSON, default=dict)


class FinancialImport(Owned, Base):
    __tablename__ = "financial_imports"
    media_id: Mapped[str] = mapped_column(ForeignKey("media.id"))
    content_hash: Mapped[str] = mapped_column(String(64))
    preview: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(30), default="preview")
    __table_args__ = (UniqueConstraint("household_id", "content_hash"),)


class RoutineCompletion(Owned, Base):
    __tablename__ = "routine_completions"
    routine_id: Mapped[str] = mapped_column(ForeignKey("items.id"))
    occurrence: Mapped[str] = mapped_column(String(100))
    __table_args__ = (UniqueConstraint("child_id", "routine_id", "occurrence"),)


class Reminder(Owned, Base):
    __tablename__ = "reminders"
    routine_id: Mapped[str] = mapped_column(ForeignKey("items.id"))
    occurrence: Mapped[str] = mapped_column(String(100))
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(30), default="queued")
    __table_args__ = (UniqueConstraint("child_id", "routine_id", "occurrence"),)
