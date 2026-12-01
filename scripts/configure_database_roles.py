"""Apply grants to existing dedicated login roles on a migrated Curious Relay database."""

import argparse
import os

from curious_relay.models.base import Base
from sqlalchemy import create_engine, inspect, text


def grant_service_roles(connection, runtime, identity, worker):
    if len({runtime, identity, worker}) != 3:
        raise ValueError("Provide three distinct roles")
    quote = connection.dialect.identifier_preparer.quote
    for role in (runtime, identity, worker):
        eligible = connection.scalar(
            text(
                "SELECT rolcanlogin AND NOT (rolsuper OR rolcreaterole OR rolbypassrls) "
                "FROM pg_roles WHERE rolname=:name"
            ),
            {"name": role},
        )
        if not eligible:
            raise ValueError("Create dedicated non-owner service login roles first")
    runtime, identity, worker = map(quote, (runtime, identity, worker))
    for table in Base.metadata.tables.values():
        name = table.name
        if name == "households" or "household_id" in table.c or name == "caregivers":
            if name != "account_challenges":
                privilege = {
                    "memberships": "SELECT",
                    "caregivers": "SELECT",
                    "access_tokens": "SELECT, DELETE",
                    "households": "SELECT, UPDATE",
                }.get(name, "SELECT, INSERT, UPDATE, DELETE")
                connection.exec_driver_sql(f'GRANT {privilege} ON "{name}" TO {runtime}')
            if name in {
                "households",
                "account_challenges",
                "memberships",
                "access_tokens",
                "caregivers",
                "children",
                "erasure_tombstones",
            }:
                privilege = (
                    "SELECT"
                    if name in {"children", "erasure_tombstones"}
                    else "SELECT, INSERT, UPDATE, DELETE"
                )
                connection.exec_driver_sql(f'GRANT {privilege} ON "{name}" TO {identity}')
                connection.exec_driver_sql(f'DROP POLICY IF EXISTS relay_identity ON "{name}"')
                connection.exec_driver_sql(
                    f'CREATE POLICY relay_identity ON "{name}" TO {identity} USING(true) WITH CHECK(true)'
                )
            if name not in {"account_challenges"}:
                privilege = (
                    "SELECT"
                    if name in {"memberships", "caregivers", "access_tokens"}
                    else "SELECT, INSERT, UPDATE, DELETE"
                )
                connection.exec_driver_sql(f'GRANT {privilege} ON "{name}" TO {worker}')
                connection.exec_driver_sql(f'DROP POLICY IF EXISTS relay_worker ON "{name}"')
    connection.exec_driver_sql(
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON mail_deliveries, login_throttles TO {identity}"
    )
    connection.exec_driver_sql(f"GRANT USAGE ON SCHEMA relay_workflows TO {runtime}, {worker}")
    for name in ("checkpoints", "checkpoint_writes", "checkpoint_blobs"):
        table = f'relay_workflows."{name}"'
        connection.exec_driver_sql(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        connection.exec_driver_sql(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO {runtime}, {worker}")
        # Each checkpoint thread has a canonical workflow Item. Its policy
        # checks the authenticated household even for a guessed thread ID.
        condition = """EXISTS (SELECT FROM public.items i WHERE i.id=thread_id AND
                      i.household_id=current_setting('relay.household_id',true)
                      AND i.kind IN ('coach_workflow','publication_workflow',
                                     'experience_workflow','supervisor_workflow'))"""
        connection.exec_driver_sql(f"DROP POLICY IF EXISTS relay_workflow ON {table}")
        connection.exec_driver_sql(
            f"CREATE POLICY relay_workflow ON {table} TO {runtime}, {worker} "
            f"USING ({condition}) WITH CHECK ({condition})"
        )
        connection.exec_driver_sql(f"DROP POLICY IF EXISTS relay_worker ON {table}")

    # These functions return identifiers or a boolean. They never accept
    # arbitrary SQL or expose household content, credentials or account details.
    lookups = [
        (
            "relay_lock_job_actor(text)",
            """public.relay_lock_job_actor(identifier text)
          RETURNS boolean LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path=pg_catalog AS $$
          SELECT true FROM public.access_tokens t JOIN public.memberships m
             ON t.household_id=m.household_id AND t.user_id=m.caregiver_id
          WHERE t.id=identifier AND t.household_id=current_setting('relay.household_id',true)
            AND m.active FOR SHARE OF t,m $$""",
        ),
        (
            "relay_job_household(text,text)",
            """public.relay_job_household(kind text, identifier text)
          RETURNS text LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $$
          SELECT CASE kind WHEN 'operations' THEN
              (SELECT household_id FROM public.operations WHERE id=identifier)
          WHEN 'lifecycle' THEN (SELECT household_id FROM public.lifecycle_operations WHERE id=identifier)
          WHEN 'reminders' THEN (SELECT household_id FROM public.reminders WHERE id=identifier) END $$""",
        ),
        (
            "relay_scheduled_households(boolean)",
            """public.relay_scheduled_households(is_demo boolean)
          RETURNS text[] LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $$
          SELECT ARRAY(SELECT id::text FROM public.households WHERE demo=is_demo ORDER BY id) $$""",
        ),
        (
            "relay_object_referenced(text)",
            """public.relay_object_referenced(object_key text)
          RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $$
          SELECT EXISTS(SELECT FROM public.media WHERE key=object_key)
          OR EXISTS(SELECT FROM public.lifecycle_operations WHERE package_key=object_key) $$""",
        ),
    ]
    for signature, body in lookups:
        connection.exec_driver_sql("CREATE OR REPLACE FUNCTION " + body)
        connection.exec_driver_sql("REVOKE ALL ON FUNCTION public." + signature + " FROM PUBLIC")
        connection.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION public.{signature} TO {worker}")
    for name in inspect(connection).get_table_names():
        if name.startswith("procrastinate_"):
            connection.exec_driver_sql(f'GRANT SELECT, INSERT, UPDATE, DELETE ON "{name}" TO {worker}')
    for name in inspect(connection).get_sequence_names():
        if name.startswith("procrastinate_"):
            connection.exec_driver_sql(f'GRANT USAGE, SELECT ON SEQUENCE "{name}" TO {worker}')


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for role in ("runtime", "identity", "worker"):
        parser.add_argument("--" + role, required=True)
    args = parser.parse_args()
    engine = create_engine(os.environ["RELAY_DATABASE_URL"], hide_parameters=True)
    from types import SimpleNamespace

    from curious_relay.integrations.workflows import open_postgres_checkpointer
    from curious_relay.jobs import initialize_queue

    initialize_queue(SimpleNamespace(database_url=engine.url))

    with open_postgres_checkpointer(
        engine.url.set(drivername="postgresql").render_as_string(hide_password=False), migrate=True
    ):
        pass
    with engine.begin() as db:
        grant_service_roles(db, args.runtime, args.identity, args.worker)
