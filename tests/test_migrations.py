"""Exercise actual migration history on a fresh disposable PostgreSQL database."""

from alembic import command
from alembic.config import Config
from curious_relay.models.base import Base
from sqlalchemy import create_engine, inspect


def test_empty_database_migrations_match_canonical_schema(settings, monkeypatch):
    monkeypatch.setenv("RELAY_DATABASE_URL", settings.database_url)
    monkeypatch.setenv("RELAY_SECRET_KEY", settings.secret_key)
    monkeypatch.setenv("RELAY_DEMO", "true")
    config = Config("alembic.ini")
    command.upgrade(config, "head")
    from curious_relay.jobs import initialize_queue

    initialize_queue(settings)
    engine = create_engine(settings.database_url, hide_parameters=True)
    try:
        tables = set(inspect(engine).get_table_names())
        assert set(Base.metadata.tables).issubset(tables)
        command.check(config)
        command.downgrade(config, "base")
        remaining = set(inspect(engine).get_table_names())
        assert "procrastinate_jobs" in remaining
        assert not (set(Base.metadata.tables) & remaining)
    finally:
        engine.dispose()
