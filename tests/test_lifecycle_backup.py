"""Restore synthetic PostgreSQL plus media to isolated destinations and verify every byte.

This is a local restore harness, not evidence of production backup encryption/retention.
"""

import hashlib
import json
import os
import subprocess
from pathlib import Path
from uuid import uuid4

import embedded_postgres
import psycopg
from curious_relay.models.application import Item, Media
from curious_relay.models.identity import AccessToken, Household
from curious_relay.storage import LocalMediaStore
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session


def test_restore_database_and_verified_original_and_derivative_media_to_isolated_destinations(
    authenticated, settings, owner, db, tmp_path
):
    client, _ = authenticated
    store = LocalMediaStore(settings.media_root)
    media_ids = []
    for purpose, data in [("lesson_original", b"synthetic original"), ("lesson", b"synthetic derivative")]:
        media = Media(
            household_id=owner["household_id"],
            key=store.put(data),
            content_type="video/mp4",
            purpose=purpose,
            size=len(data),
            sha256=hashlib.sha256(data).hexdigest(),
        )
        db.add(media)
        db.flush()
        media_ids.append(media.id)
    db.add(
        Item(
            household_id=owner["household_id"],
            kind="media_derivation",
            title="Synthetic relation",
            payload={"original_media_id": media_ids[0], "derivative_media_id": media_ids[1]},
        )
    )
    db.commit()
    binary = Path(embedded_postgres.__file__).parent / "pginstall" / "bin"
    source = make_url(settings.database_url)
    restored = "relay_test_restore_" + uuid4().hex
    archive = tmp_path / "private-backup"
    archive.mkdir(mode=0o700)
    media_backup = archive / "media"
    media_backup.mkdir(mode=0o700)
    manifest = []
    for record in db.scalars(select(Media)):
        data = store.read(record.key)
        destination = media_backup / record.key
        destination.write_bytes(data)
        destination.chmod(0o600)
        manifest.append({"key": record.key, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()})
    (archive / "manifest.json").write_text(json.dumps(manifest))
    (archive / "manifest.json").chmod(0o600)
    dump = archive / "database.dump"
    dump.touch(mode=0o600)
    env = {
        **os.environ,
        "PGDATABASE": source.database,
        "PGHOST": source.query.get("host") or source.host or "localhost",
        "PGPORT": str(source.query.get("port") or source.port or 5432),
        "PGUSER": source.username or os.environ["USER"],
    }
    if source.password:
        env["PGPASSWORD"] = source.password
    subprocess.run(
        [str(binary / "pg_dump"), "--format=custom", "--no-owner", "--file", str(dump)],
        env=env,
        check=True,
        capture_output=True,
    )
    admin = source.set(drivername="postgresql", database="postgres").render_as_string(hide_password=False)
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(psycopg.sql.SQL("CREATE DATABASE {}").format(psycopg.sql.Identifier(restored)))
    engine = None
    try:
        subprocess.run(
            [str(binary / "pg_restore"), "--no-owner", "--dbname", restored, str(dump)],
            env={**env, "PGDATABASE": restored},
            check=True,
            capture_output=True,
        )
        restored_store = LocalMediaStore(tmp_path / "restored-private-media")
        for entry in json.loads((archive / "manifest.json").read_text()):
            data = (media_backup / entry["key"]).read_bytes()
            assert len(data) == entry["size"]
            assert hashlib.sha256(data).hexdigest() == entry["sha256"]
            restored_store.path(entry["key"]).write_bytes(data)
            restored_store.path(entry["key"]).chmod(0o600)
        engine = create_engine(source.set(database=restored), hide_parameters=True)
        with Session(engine) as restored_db:
            assert restored_db.get(Household, owner["household_id"]).display_name == "Synthetic household"
            for identifier in media_ids:
                media = restored_db.get(Media, identifier)
                data = restored_store.read(media.key)
                assert len(data) == media.size
                assert hashlib.sha256(data).hexdigest() == media.sha256
            # Restores never retain authenticated sessions or resume provider work automatically.
            restored_db.execute(text("DELETE FROM access_tokens"))
            restored_db.execute(
                text("UPDATE operations SET status='canceled', result='{}', lease_until=NULL")
            )
            restored_db.commit()
            assert restored_db.scalar(select(AccessToken)) is None
        assert client.get("/api/me").status_code == 200
        assert settings.media_root.resolve() != restored_store.root
    finally:
        if engine:
            engine.dispose()
        with psycopg.connect(admin, autocommit=True) as conn:
            conn.execute(
                psycopg.sql.SQL("DROP DATABASE {} WITH (FORCE)").format(psycopg.sql.Identifier(restored))
            )
