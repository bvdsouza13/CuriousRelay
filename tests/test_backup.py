"""Restore a synthetic PostgreSQL backup into a new disposable database, then revoke sessions."""

import os
import subprocess
from pathlib import Path
from uuid import uuid4

import embedded_postgres
import psycopg
from curious_relay.models.identity import AccessToken, Household
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session


def test_synthetic_backup_restores_to_separate_database_and_revokes_tokens(
    authenticated, settings, owner, tmp_path
):
    client, _ = authenticated
    assert client.get("/api/me").status_code == 200
    binary = Path(embedded_postgres.__file__).parent / "pginstall" / "bin"
    source = make_url(settings.database_url)
    restored = "relay_test_restore_" + uuid4().hex
    backup = tmp_path / "synthetic.backup"
    backup.touch(mode=0o600)
    env = {
        **os.environ,
        "PGDATABASE": source.database,
        "PGHOST": source.query.get("host") or source.host or "localhost",
        "PGPORT": str(source.query.get("port") or source.port or 5432),
        "PGUSER": source.username or os.environ["USER"],
    }
    if source.password:
        env["PGPASSWORD"] = source.password
    dump = subprocess.run(
        [str(binary / "pg_dump"), "--format=custom", "--no-owner", "--file", str(backup)],
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    assert dump.returncode == 0, dump.stderr
    admin = source.set(drivername="postgresql", database="postgres").render_as_string(hide_password=False)
    target = source.set(database=restored)
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(psycopg.sql.SQL("CREATE DATABASE {}").format(psycopg.sql.Identifier(restored)))
    engine = None
    try:
        env["PGDATABASE"] = restored
        subprocess.run(
            [str(binary / "pg_restore"), "--no-owner", "--dbname", env["PGDATABASE"], str(backup)],
            env=env,
            check=True,
            capture_output=True,
        )
        engine = create_engine(target, hide_parameters=True)
        with Session(engine) as db:
            assert db.get(Household, owner["household_id"]).display_name == "Synthetic household"
            assert db.scalar(select(AccessToken)) is not None
            db.execute(text("DELETE FROM access_tokens"))
            db.commit()
            assert db.scalar(select(AccessToken)) is None
        # The restore must not revoke sessions or mutate the original database.
        assert client.get("/api/me").status_code == 200
    finally:
        if engine:
            engine.dispose()
        with psycopg.connect(admin, autocommit=True) as conn:
            conn.execute(
                psycopg.sql.SQL("DROP DATABASE {} WITH (FORCE)").format(psycopg.sql.Identifier(restored))
            )
