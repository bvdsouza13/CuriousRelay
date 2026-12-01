"""Add household-scoped, expiring specialist proposals."""

import sqlalchemy as sa
from alembic import op

revision = "20261130_agents"
down_revision = "20261130_accounts"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "agent_proposals",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("household_id", sa.String(36), sa.ForeignKey("households.id"), nullable=False),
        sa.Column("child_id", sa.String(36), sa.ForeignKey("children.id")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("request_key", sa.String(100), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("details", sa.JSON, nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("household_id", "request_key"),
        sa.ForeignKeyConstraint(
            ["household_id", "child_id"],
            ["children.household_id", "children.id"],
            name="fk_agent_proposals_tenant_child",
        ),
    )
    for column in ("household_id", "child_id"):
        op.create_index("ix_agent_proposals_" + column, "agent_proposals", [column])
    op.execute("ALTER TABLE agent_proposals ENABLE ROW LEVEL SECURITY")
    predicate = "household_id = current_setting('relay.household_id', true)"
    op.execute(
        f"CREATE POLICY agent_household ON agent_proposals USING ({predicate}) WITH CHECK ({predicate})"
    )


def downgrade():
    op.drop_table("agent_proposals")
