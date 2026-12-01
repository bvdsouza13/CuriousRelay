"""Add durable supervisor idempotency and checkpoint ownership."""

import sqlalchemy as sa
from alembic import op

revision = "20261201_supervisor"
down_revision = "20261201_workflows"
branch_labels = None
depends_on = None


def update_policy(include_supervisor):
    bind = op.get_bind()
    kinds = "'coach_workflow','publication_workflow','experience_workflow'"
    if include_supervisor:
        kinds += ",'supervisor_workflow'"
    for table in ("checkpoints", "checkpoint_writes", "checkpoint_blobs"):
        exists = bind.scalar(
            sa.text("""
            SELECT EXISTS (SELECT FROM pg_policies WHERE schemaname='relay_workflows'
                           AND tablename=:name AND policyname='relay_workflow')
        """),
            {"name": table},
        )
        if exists:
            predicate = f"""EXISTS (SELECT FROM public.items i WHERE i.id=thread_id
                AND i.household_id=current_setting('relay.household_id',true)
                AND i.kind IN ({kinds}))"""
            op.execute(
                f'ALTER POLICY relay_workflow ON relay_workflows."{table}" '
                f"USING ({predicate}) WITH CHECK ({predicate})"
            )


def upgrade():
    op.create_index(
        "uq_supervisor_request_key",
        "items",
        ["household_id", sa.text("(payload ->> 'request_key')")],
        unique=True,
        postgresql_where=sa.text("kind = 'supervisor_workflow'"),
    )
    op.create_index(
        "uq_supervisor_step_identity",
        "items",
        [
            "household_id",
            sa.text("(payload ->> 'run_id')"),
            sa.text("(payload ->> 'revision')"),
            sa.text("(payload ->> 'task_id')"),
        ],
        unique=True,
        postgresql_where=sa.text("kind = 'supervisor_step'"),
    )
    update_policy(True)


def downgrade():
    update_policy(False)
    op.drop_index("uq_supervisor_step_identity", table_name="items")
    op.drop_index("uq_supervisor_request_key", table_name="items")
