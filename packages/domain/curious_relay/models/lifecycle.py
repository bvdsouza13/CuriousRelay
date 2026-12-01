"""Durable private export/deletion intents and permanent canonical erasure barriers."""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .application import now, uid
from .base import Base


class LifecycleOperation(Base):
    __tablename__ = "lifecycle_operations"
    __table_args__ = (UniqueConstraint("household_id", "request_key"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    household_id: Mapped[str] = mapped_column(ForeignKey("households.id"), index=True)
    actor_id: Mapped[str] = mapped_column(String(36))
    request_key: Mapped[str] = mapped_column(String(100))
    action: Mapped[str] = mapped_column(String(16))
    scope: Mapped[dict] = mapped_column(JSON)
    preview_hash: Mapped[str] = mapped_column(String(64))
    selection: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(30), default="preview")
    generation: Mapped[str] = mapped_column(String(36), default=uid)
    cleanup: Mapped[dict] = mapped_column(JSON, default=dict)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    package_key: Mapped[str | None] = mapped_column(String(100), nullable=True)
    package_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ErasureTombstone(Base):
    __tablename__ = "erasure_tombstones"
    __table_args__ = (UniqueConstraint("household_id", "scope_type", "resource_id"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    household_id: Mapped[str] = mapped_column(ForeignKey("households.id"), index=True)
    scope_type: Mapped[str] = mapped_column(String(16))
    resource_id: Mapped[str] = mapped_column(String(100))
    operation_id: Mapped[str] = mapped_column(ForeignKey("lifecycle_operations.id"))
    generation: Mapped[str] = mapped_column(String(36), default=uid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
