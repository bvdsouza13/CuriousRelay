"""Extend hosted checkpoint ownership to caregiver experience workflows."""

import sqlalchemy as sa
from alembic import op

revision = "20261201_workflows"
down_revision = "20261201_social"
branch_labels = None
depends_on = None


def update_policy(include_experience: bool):
    bind = op.get_bind()
    kinds = "'coach_workflow','publication_workflow'"
    if include_experience:
        kinds += ",'experience_workflow'"
    for table in ("checkpoints", "checkpoint_writes", "checkpoint_blobs"):
        exists = bind.scalar(
            sa.text("""
                SELECT EXISTS (
                    SELECT FROM pg_policies WHERE schemaname='relay_workflows'
                    AND tablename=:name AND policyname='relay_workflow'
                )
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
    update_policy(include_experience=True)


def downgrade():
    update_policy(include_experience=False)
