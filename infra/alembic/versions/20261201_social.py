"""Keep private social sessions and explicit story retirement reasons."""

import sqlalchemy as sa
from alembic import op

revision = "20261201_social"
down_revision = "20261130_agents"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("content_versions", sa.Column("retirement_reason", sa.String(20), nullable=True))
    op.create_unique_constraint("uq_content_versions_tenant_id", "content_versions", ["household_id", "id"])
    op.create_check_constraint(
        "ck_content_versions_retirement_reason",
        "content_versions",
        "retirement_reason IN ('superseded', 'withdrawn')",
    )
    op.create_table(
        "story_sessions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("household_id", sa.String(36), sa.ForeignKey("households.id"), nullable=False),
        sa.Column("child_id", sa.String(36), sa.ForeignKey("children.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("story_version_id", sa.String(36), nullable=False),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.Column("selected_choice_id", sa.String(80)),
        sa.Column("status", sa.String(20), nullable=False),
        sa.ForeignKeyConstraint(
            ["household_id", "child_id"],
            ["children.household_id", "children.id"],
            name="fk_story_sessions_tenant_child",
        ),
        sa.ForeignKeyConstraint(
            ["household_id", "story_version_id"],
            ["content_versions.household_id", "content_versions.id"],
            name="fk_story_sessions_tenant_story",
        ),
        sa.UniqueConstraint(
            "household_id", "child_id", "story_version_id", name="uq_story_sessions_child_story"
        ),
        sa.CheckConstraint("revision >= 1", name="ck_story_sessions_revision"),
        sa.CheckConstraint(
            "status IN ('in_progress', 'paused', 'completed', 'skipped')", name="ck_story_sessions_status"
        ),
    )
    for column in ("household_id", "child_id", "story_version_id"):
        op.create_index(f"ix_story_sessions_{column}", "story_sessions", [column])
    op.execute("ALTER TABLE story_sessions ENABLE ROW LEVEL SECURITY")
    predicate = "household_id = current_setting('relay.household_id', true)"
    op.execute(
        f"CREATE POLICY relay_household ON story_sessions USING ({predicate}) WITH CHECK ({predicate})"
    )


def downgrade():
    op.drop_table("story_sessions")
    op.drop_constraint("ck_content_versions_retirement_reason", "content_versions", type_="check")
    op.drop_constraint("uq_content_versions_tenant_id", "content_versions", type_="unique")
    op.drop_column("content_versions", "retirement_reason")
