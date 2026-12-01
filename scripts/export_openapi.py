"""Export the API contract without connecting to a database or loading household secrets."""

import json
import secrets
from pathlib import Path

from curious_relay.config import Settings

from services.api.main import create_app

if __name__ == "__main__":
    settings = Settings(
        database_url="postgresql+psycopg://localhost/curious_relay_demo",
        secret_key=secrets.token_urlsafe(48),
        demo=True,
        allowed_origins=["http://localhost:3000"],
        secure_cookies=False,
        external_processing_enabled=False,
        storage_backend="local",
    )
    Path("docs/openapi.json").write_text(json.dumps(create_app(settings).openapi(), indent=2) + "\n")
    print("Exported FastAPI OpenAPI contract without a database connection.")
