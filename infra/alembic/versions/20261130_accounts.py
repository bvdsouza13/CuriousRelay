"""Scoped outbox, account challenges and household row-level security."""

import sqlalchemy as sa
from alembic import op
from curious_relay.models.identity import AccountChallenge, MailDelivery

revision = "20261130_accounts"
down_revision = "fd43aa200a2c"
branch_labels = None
depends_on = None


def upgrade():
    db = op.get_bind()
    op.add_column(
        "households", sa.Column("onboarding", sa.JSON(), nullable=False, server_default='{"completed":true}')
    )
    AccountChallenge.__table__.create(db)
    MailDelivery.__table__.create(db)
    op.add_column("outbox", sa.Column("household_id", sa.String(36), sa.ForeignKey("households.id")))
    for source, kinds in [
        ("operations", "'operation','catalog_work','catalog_operation'"),
        ("content_versions", "'catalog_index','content_changed','remove_index'"),
        ("reminders", "'reminder'"),
        ("children", "'learning_projection'"),
    ]:
        op.execute(
            f"UPDATE outbox o SET household_id=s.household_id FROM {source} s "
            f"WHERE o.resource_id=s.id AND o.kind IN ({kinds})"
        )
    if db.scalar(sa.text("SELECT EXISTS (SELECT FROM outbox WHERE household_id IS NULL)")):
        raise RuntimeError(
            "Resolve orphaned legacy outbox records using their original tenant before upgrading"
        )
    op.alter_column("outbox", "household_id", nullable=False)
    op.create_index("ix_outbox_household_id", "outbox", ["household_id"])
    op.create_unique_constraint("uq_children_household_id", "children", ["household_id", "id"])
    # Legacy wildcard owners keep their household rights. Platform authority
    # remains an independent account attribute and is never inferred here.
    op.execute("""UPDATE memberships SET permissions = (
      SELECT COALESCE(json_agg(DISTINCT grant_name),'[]'::json) FROM (
        SELECT json_array_elements_text(permissions) AS grant_name
        UNION ALL
        SELECT unnest(ARRAY['child_mode:enter','profiles:manage','settings:manage','caregivers:manage',
          'journals:read','content:approve','rewards:approve','data:export','data:delete','finance:manage',
          'manage_settings','view_journals','approve_content','approve_rewards','confirm_practice',
          'export_data','delete_data']) WHERE permissions::jsonb ? '*'
      ) grants WHERE grant_name NOT IN ('*','evaluation:run','catalog:publish_shared')
    ) WHERE permissions::jsonb ?| ARRAY['*','evaluation:run','catalog:publish_shared']""")
    inspector = sa.inspect(db)
    for name in inspector.get_table_names():
        columns = {col["name"] for col in inspector.get_columns(name)}
        if name == "households" or "household_id" in columns:
            column = "id" if name == "households" else "household_id"
            condition = f"{column} = nullif(current_setting('relay.household_id', true), '')"
            op.execute(f'ALTER TABLE "{name}" ENABLE ROW LEVEL SECURITY')
            op.execute(
                f'CREATE POLICY relay_household ON "{name}" USING ({condition}) WITH CHECK ({condition})'
            )
            if "child_id" in columns:
                op.create_foreign_key(
                    f"fk_{name}_tenant_child",
                    name,
                    "children",
                    ["household_id", "child_id"],
                    ["household_id", "id"],
                )
    op.execute("""CREATE FUNCTION relay_protect_operator() RETURNS trigger LANGUAGE plpgsql
        SET search_path = pg_catalog AS $$
        BEGIN
          IF (TG_OP='INSERT' AND NEW.is_superuser OR TG_OP='UPDATE' AND
              OLD.is_superuser IS DISTINCT FROM NEW.is_superuser) AND NOT pg_has_role(
              current_user,(SELECT relowner FROM pg_class WHERE oid=TG_RELID),'MEMBER') THEN
            RAISE EXCEPTION 'Only local administrative provisioning can change platform operator access';
          END IF;
          RETURN NEW;
        END $$""")
    op.execute("""CREATE TRIGGER relay_protect_operator BEFORE INSERT OR UPDATE OF is_superuser
        ON caregivers FOR EACH ROW EXECUTE FUNCTION relay_protect_operator()""")
    op.execute("ALTER TABLE caregivers ENABLE ROW LEVEL SECURITY")
    op.execute("""CREATE POLICY relay_family_adults ON caregivers FOR SELECT USING (
        EXISTS (SELECT FROM memberships m WHERE m.caregiver_id=caregivers.id AND m.active
                AND m.household_id=current_setting('relay.household_id',true)))""")


def downgrade():
    db = op.get_bind()
    inspector = sa.inspect(db)
    for name in inspector.get_table_names():
        columns = {col["name"] for col in inspector.get_columns(name)}
        if name == "households" or "household_id" in columns:
            if "child_id" in columns:
                op.drop_constraint(f"fk_{name}_tenant_child", name)
            op.execute(f'DROP POLICY relay_household ON "{name}"')
            op.execute(f'ALTER TABLE "{name}" DISABLE ROW LEVEL SECURITY')
    op.execute("DROP TRIGGER relay_protect_operator ON caregivers")
    op.execute("DROP FUNCTION relay_protect_operator()")
    op.execute("DROP POLICY relay_family_adults ON caregivers")
    op.execute("ALTER TABLE caregivers DISABLE ROW LEVEL SECURITY")
    op.drop_constraint("uq_children_household_id", "children")
    op.drop_column("outbox", "household_id")
    op.drop_table("mail_deliveries")
    op.drop_table("account_challenges")
    op.drop_column("households", "onboarding")
