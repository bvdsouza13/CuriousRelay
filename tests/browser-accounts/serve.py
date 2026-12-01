"""Isolated account journey fixture. Captures mail instead of sending it.

This file is never imported by production. The private fixture endpoint requires
an ephemeral test secret. Deployment checks remain enabled in production.
"""

import os
import secrets
import tempfile
from pathlib import Path

import psycopg
import uvicorn
from curious_relay.config import Settings
from curious_relay.models.base import Base
from embedded_postgres import PostgresServer
from fastapi import Header, HTTPException
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from services.api.main import create_app


def main():
    with tempfile.TemporaryDirectory(prefix="relay-accounts-") as directory:
        root = Path(directory)
        with PostgresServer(root / "postgres") as server:
            mode = os.environ.get("RELAY_ACCOUNT_FIXTURE_MODE", "hosted")
            local_signup = mode == "local_signup"
            database = "relay_test_local_signup" if local_signup else "postgres"
            if local_signup:
                with psycopg.connect(server.get_uri(), autocommit=True) as connection:
                    connection.execute("CREATE DATABASE relay_test_local_signup")
            settings = Settings(
                database_url=make_url(server.get_uri())
                .set(database=database, drivername="postgresql+psycopg")
                .render_as_string(hide_password=False),
                demo=local_signup,
                media_root=root / "private-media",
                secret_key=secrets.token_urlsafe(48),
                allowed_origins=["http://127.0.0.1:3101"],
                secure_cookies=False,
                registration_mode="local_signup" if local_signup else "closed",
            )
            engine = create_engine(settings.database_url)
            Base.metadata.create_all(engine)
            engine.dispose()
            app = create_app(settings)
            # Fixture-only captured mail under HTTP; no public server can enable this through configuration.
            if not local_signup:
                app.state.settings = settings.model_copy(
                    update={
                        "registration_mode": mode,
                        "canonical_origin": "http://127.0.0.1:3101",
                    }
                )
            mailbox = {}

            def capture(recipient, action, url):
                mailbox[(recipient.lower(), action)] = url

            app.state.capture_mail = capture

            @app.get("/__test/mail")
            def read_mail(email: str, action: str, authorization: str = Header(default="")):
                if authorization != "Bearer " + os.environ["RELAY_MAIL_FIXTURE_KEY"]:
                    raise HTTPException(403)
                value = mailbox.get((email.lower(), action))
                if not value:
                    raise HTTPException(404, "No matching captured test mail")
                return {"url": value}

            uvicorn.run(app, host="127.0.0.1", port=8101, log_level="warning", proxy_headers=False)


if __name__ == "__main__":
    main()
