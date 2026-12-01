from datetime import datetime

from fastapi_users_db_sqlalchemy import SQLAlchemyBaseUserTable
from fastapi_users_db_sqlalchemy.access_token import SQLAlchemyBaseAccessTokenTable
from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, new_id, utcnow

DEFAULT_MODULES = {
    name: True
    for name in (
        "reading",
        "soccer",
        "journal",
        "routines",
        "projects",
        "discoveries",
        "games",
        "help",
        "rewards",
    )
}
OWNER_PERMISSIONS = [
    "child_mode:enter",
    "profiles:manage",
    "settings:manage",
    "caregivers:manage",
    "journals:read",
    "content:approve",
    "rewards:approve",
    "data:export",
    "data:delete",
    "finance:manage",
    "manage_settings",
    "view_journals",
    "approve_content",
    "approve_rewards",
    "confirm_practice",
    "export_data",
    "delete_data",
]


class Household(Base):
    __tablename__ = "households"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    display_name: Mapped[str] = mapped_column(String(100), default="Curious Relay")
    timezone: Mapped[str] = mapped_column(String(64), default="America/New_York")
    region: Mapped[str] = mapped_column(String(32), default="US")
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    language: Mapped[str] = mapped_column(String(16), default="en")
    modules: Mapped[dict] = mapped_column(JSON, default=lambda: dict(DEFAULT_MODULES))
    onboarding: Mapped[dict] = mapped_column(JSON, default=dict)
    demo: Mapped[bool] = mapped_column(Boolean, default=True)


class Caregiver(SQLAlchemyBaseUserTable[str], Base):
    __tablename__ = "caregivers"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    display_name: Mapped[str] = mapped_column(String(100), default="Caregiver")


class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("household_id", "caregiver_id"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    household_id: Mapped[str] = mapped_column(ForeignKey("households.id"), index=True)
    caregiver_id: Mapped[str] = mapped_column(ForeignKey("caregivers.id"), index=True)
    permissions: Mapped[list] = mapped_column(JSON, default=list)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class ChildProfile(Base):
    __tablename__ = "children"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    household_id: Mapped[str] = mapped_column(ForeignKey("households.id"), index=True)
    display_name: Mapped[str] = mapped_column(String(100))
    age_range: Mapped[str] = mapped_column(String(32), default="not specified")
    reading_level: Mapped[str] = mapped_column(String(100), default="caregiver to configure")
    interests: Mapped[list] = mapped_column(JSON, default=list)
    preferences: Mapped[dict] = mapped_column(JSON, default=dict)
    modules: Mapped[dict] = mapped_column(JSON, default=lambda: dict(DEFAULT_MODULES))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class AccessToken(SQLAlchemyBaseAccessTokenTable[str], Base):
    __tablename__ = "access_tokens"
    id: Mapped[str] = mapped_column(String(36), default=new_id, unique=True, nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("caregivers.id", ondelete="CASCADE"), index=True)
    household_id: Mapped[str | None] = mapped_column(ForeignKey("households.id"), nullable=True)
    role: Mapped[str] = mapped_column(String(16), default="caregiver")
    child_id: Mapped[str | None] = mapped_column(ForeignKey("children.id"), nullable=True)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    reauthenticated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class LoginThrottle(Base):
    __tablename__ = "login_throttles"
    key: Mapped[str] = mapped_column(String(400), primary_key=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    window_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AccountChallenge(Base):
    __tablename__ = "account_challenges"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    digest: Mapped[str] = mapped_column(String(64), unique=True)
    purpose: Mapped[str] = mapped_column(String(20))
    email: Mapped[str] = mapped_column(String(320), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[str | None] = mapped_column(String(20))
    used: Mapped[bool] = mapped_column(Boolean, default=False)
    household_id: Mapped[str | None] = mapped_column(ForeignKey("households.id"))
    inviter_id: Mapped[str | None] = mapped_column(ForeignKey("caregivers.id"))
    permissions: Mapped[list] = mapped_column(JSON, default=list)


class MailDelivery(Base):
    __tablename__ = "mail_deliveries"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    challenge_id: Mapped[str] = mapped_column(ForeignKey("account_challenges.id"), unique=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
