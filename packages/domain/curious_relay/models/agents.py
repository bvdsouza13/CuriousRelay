from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKeyConstraint, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .application import Owned
from .base import Base


class ProposalRecord(Owned, Base):
    __tablename__ = "agent_proposals"
    __table_args__ = (
        UniqueConstraint("household_id", "request_key"),
        ForeignKeyConstraint(
            ["household_id", "child_id"],
            ["children.household_id", "children.id"],
            name="fk_agent_proposals_tenant_child",
        ),
    )
    request_key: Mapped[str] = mapped_column(String(100))
    request_hash: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20))
    details: Mapped[dict] = mapped_column(JSON)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
