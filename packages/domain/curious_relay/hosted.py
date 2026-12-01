"""Deployment checks for public registration. Do not emit credentials or connection strings."""

import smtplib
import ssl

from sqlalchemy import create_engine, text

from .models.base import Base


def check_database_roles(runtime_engine, identity_engine, worker_engine):
    tables = [
        table.name
        for table in Base.metadata.tables.values()
        if "household_id" in table.c or table.name == "households"
    ]
    observed = []
    for engine in [runtime_engine, identity_engine, worker_engine]:
        with engine.connect() as db:
            role = db.execute(
                text("""SELECT current_database(), current_user, rolsuper OR rolbypassrls
                OR rolcreaterole FROM pg_roles WHERE rolname=current_user""")
            ).one()
            if role[2] or db.scalar(
                text("""SELECT EXISTS (SELECT FROM pg_class c JOIN pg_namespace n
                ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind='r'
                AND pg_has_role(current_user,c.relowner,'MEMBER'))""")
            ):
                raise ValueError("Hosted services require non-owner, non-administrative database roles")
            observed.append(role[:2])
    if len({database for database, _ in observed}) != 1 or len({role for _, role in observed}) != 3:
        raise ValueError("Configure three distinct service roles for the same database")
    with runtime_engine.connect() as db:
        for name in tables:
            scoped = db.scalar(text("SELECT row_security_active(to_regclass(:name))"), {"name": name})
            if not scoped:
                raise ValueError(f"Missing runtime row security on {name}")
        for name in ("checkpoints", "checkpoint_blobs", "checkpoint_writes"):
            if not db.scalar(
                text("SELECT row_security_active(to_regclass(:name))"), {"name": f"relay_workflows.{name}"}
            ):
                raise ValueError("Workflow database security is incomplete")
        if db.scalar(
            text("""SELECT has_table_privilege(current_user,'account_challenges','SELECT')
                          OR has_table_privilege(current_user,'mail_deliveries','SELECT')
                          OR has_table_privilege(current_user,'caregivers','UPDATE')
                          OR has_table_privilege(current_user,'memberships','INSERT')
                          OR has_table_privilege(current_user,'memberships','UPDATE')
                          OR pg_has_role(current_user,:identity,'MEMBER')
                          OR pg_has_role(current_user,:worker,'MEMBER')"""),
            {"identity": observed[1][1], "worker": observed[2][1]},
        ):
            raise ValueError("Runtime role has identity or worker privileges")
        for name in tables:
            if name != "account_challenges" and db.scalar(text(f'SELECT EXISTS (SELECT FROM "{name}")')):
                raise ValueError("Runtime role can read family data without a household")
    with worker_engine.connect() as db:
        for name in tables:
            if name == "account_challenges":
                continue
            if not db.scalar(text("SELECT row_security_active(to_regclass(:name))"), {"name": name}):
                raise ValueError("Worker payload tables require tenant policies")
            if db.scalar(text(f'SELECT EXISTS (SELECT FROM "{name}")')):
                raise ValueError("Unscoped worker role can read family payloads")
        if not db.scalar(
            text("""SELECT has_function_privilege(current_user,
            'public.relay_job_household(text,text)', 'EXECUTE')""")
        ):
            raise ValueError("Worker identifier lookup is unavailable")
    # Reject extra applicable policies even on an empty hosted installation.
    for engine in (runtime_engine, worker_engine):
        with engine.connect() as db:
            for name in tables:
                policies = db.execute(
                    text("""SELECT p.polname,pg_get_expr(p.polqual,p.polrelid),
                    pg_get_expr(p.polwithcheck,p.polrelid) FROM pg_policy p
                    WHERE p.polrelid=to_regclass(:name)
                    AND (0=ANY(p.polroles) OR EXISTS(SELECT FROM unnest(p.polroles) r
                    WHERE r<>0 AND pg_has_role(current_user,r,'MEMBER')))"""),
                    {"name": name},
                ).all()
                if not policies or any(
                    policy not in {"relay_household", "agent_household"}
                    or "relay.household_id" not in (using or "")
                    or "relay.household_id" not in (check or "")
                    for policy, using, check in policies
                ):
                    raise ValueError(f"Unexpected tenant policies on {name}")
    with identity_engine.connect() as db:
        if db.scalar(
            text("""SELECT has_table_privilege(current_user,'journal_entries','SELECT')
            OR has_table_privilege(current_user,'items','SELECT')""")
        ):
            raise ValueError("Identity role has unnecessary access to family content")


def check_hosted(app, settings):
    worker_engine = create_engine(settings.worker_database_url, hide_parameters=True)
    try:
        check_database_roles(app.state.engine, app.state.mail_engine, worker_engine)
    finally:
        worker_engine.dispose()
    from .storage import media_store

    store = media_store(settings)
    config = store.client.get_public_access_block(Bucket=store.bucket)["PublicAccessBlockConfiguration"]
    if not all(
        config.get(key)
        for key in ["BlockPublicAcls", "IgnorePublicAcls", "BlockPublicPolicy", "RestrictPublicBuckets"]
    ):
        raise ValueError("Hosted signup requires private object storage")
    with smtplib.SMTP_SSL(
        settings.smtp_host, settings.smtp_port, timeout=10, context=ssl.create_default_context()
    ) as smtp:
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password)
        if smtp.noop()[0] != 250:
            raise ValueError("Hosted mail transport did not respond")
