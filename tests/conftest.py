"""Isolated PostgreSQL integration fixtures; never substitutes SQLite."""

import os
import secrets
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session


@pytest.fixture(scope="session")
def postgres_admin_url(tmp_path_factory):
    configured = os.getenv("RELAY_TEST_DATABASE_URL")
    if configured:
        yield configured
        return
    from embedded_postgres import PostgresServer

    with PostgresServer(tmp_path_factory.mktemp("postgres") / "data") as server:
        yield server.get_uri()


@pytest.fixture
def database_url(postgres_admin_url):
    url = make_url(postgres_admin_url).set(drivername="postgresql+psycopg")
    name = "relay_test_" + uuid4().hex
    admin = url.set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(admin, autocommit=True) as connection:
        connection.execute(psycopg.sql.SQL("CREATE DATABASE {}").format(psycopg.sql.Identifier(name)))
    yield url.set(database=name).render_as_string(hide_password=False)
    with psycopg.connect(admin, autocommit=True) as connection:
        connection.execute(
            psycopg.sql.SQL("DROP DATABASE {} WITH (FORCE)").format(psycopg.sql.Identifier(name))
        )


@pytest.fixture
def settings(database_url, tmp_path):
    try:
        from curious_relay.config import Settings
    except ImportError:
        pytest.fail("Identity configuration is not implemented yet")
    return Settings(
        database_url=database_url,
        storage_root=tmp_path / "demo",
        mode="demo",
        session_secret=secrets.token_urlsafe(48),
        allowed_origins=["http://testserver"],
        cookie_secure=False,
    )


@pytest.fixture
def db(settings):
    from curious_relay.models import (
        application,  # noqa: F401
        identity,  # noqa: F401
    )
    from curious_relay.models.base import Base

    engine = create_engine(settings.database_url)
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as session:
        yield session
    engine.dispose()


@pytest.fixture
def credentials():
    return {"email": "owner@example.com", "password": secrets.token_urlsafe(24)}


@pytest.fixture
def owner(settings, db, credentials):
    import asyncio

    from curious_relay.cli import bootstrap_caregiver

    return asyncio.run(bootstrap_caregiver(settings, household_name="Synthetic household", **credentials))


@pytest.fixture
def app(settings, owner):
    from services.api.main import create_app

    return create_app(settings)


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client


def csrf_headers(client):
    response = client.get("/api/auth/csrf")
    assert response.status_code == 200
    token = response.json()["csrf_token"]
    return {"x-csrftoken": token, "Origin": "http://testserver"}


@pytest.fixture
def authenticated(client, credentials):
    headers = csrf_headers(client)
    result = client.post("/api/auth/login", json=credentials, headers=headers)
    assert result.status_code == 200, result.text
    return client, headers


@pytest.fixture
def hosted(settings, db):
    from services.api.main import create_app

    app = create_app(settings)
    app.state.settings = settings.model_copy(update={"registration_mode": "hosted", "canonical_origin": "https://family.example"})
    messages = []
    app.state.capture_mail = lambda email, action, url: messages.append((email, action, url))
    with TestClient(app) as client:
        yield client, csrf_headers(client), messages
