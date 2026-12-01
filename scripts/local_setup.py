"""Create an isolated local demo runtime. Does not create caregiver credentials."""

import os
import secrets
from pathlib import Path

import embedded_postgres
import psycopg
from sqlalchemy.engine import make_url


def main():
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    local = root / ".local"
    local.mkdir(mode=0o700, exist_ok=True)
    server = embedded_postgres.get_server(local / "postgres", cleanup_mode=None)
    url = make_url(server.get_uri())
    with psycopg.connect(server.get_uri(), autocommit=True) as con:
        if not con.execute("SELECT 1 FROM pg_database WHERE datname=%s", ("curious_relay_demo",)).fetchone():
            con.execute("CREATE DATABASE curious_relay_demo")
    database = url.set(database="curious_relay_demo", drivername="postgresql+psycopg").render_as_string(
        hide_password=False
    )
    env_path = root / ".env"
    if env_path.exists():
        print("Existing .env preserved. Local PostgreSQL started.")
        return
    env_path.write_text(
        "\n".join(
            [
                f"RELAY_DATABASE_URL={database}",
                f"RELAY_SECRET_KEY={secrets.token_urlsafe(48)}",
                "RELAY_DEMO=true",
                "RELAY_REGISTRATION_MODE=local_first_run",
                "RELAY_MEDIA_ROOT=.local/media-demo",
                "RELAY_ALLOWED_ORIGIN=http://localhost:3000",
                "RELAY_SECURE_COOKIES=false",
                "RELAY_TRANSCRIPTION_ENABLED=false",
                "RELAY_EXTERNAL_PROCESSING_ENABLED=false",
                "LANGSMITH_TRACING=false",
                "LANGCHAIN_TRACING_V2=false",
                "",
            ]
        )
    )
    env_path.chmod(0o600)
    print("Created ignored .env for the isolated local demo. No caregiver account was created.")


if __name__ == "__main__":
    main()
