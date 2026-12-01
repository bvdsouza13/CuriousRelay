"""Runtime configuration; demo storage is explicitly separated from real data."""

from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="RELAY_", extra="ignore")

    database_url: str
    secret_key: str = Field(min_length=32, repr=False)
    media_root: Path = Path(".local/media-demo")
    demo: bool = True
    allowed_origin: str = "http://localhost:3000"
    allowed_origins: list[str] = Field(default_factory=list)
    secure_cookies: bool = False
    session_lifetime_seconds: int = Field(default=43200, ge=60)
    caregiver_idle_seconds: int = Field(default=1800, ge=30)
    child_idle_seconds: int = Field(default=7200, ge=30)
    recent_auth_seconds: int = Field(default=900, ge=30)
    login_max_attempts: int = Field(default=5, ge=1)
    login_lock_seconds: int = Field(default=900, ge=1)
    registration_mode: Literal["closed", "local_first_run", "local_signup", "hosted"] = "closed"
    worker_database_url: str | None = Field(default=None, repr=False)
    identity_database_url: str | None = Field(default=None, repr=False)
    canonical_origin: str | None = None
    mail_sender: str | None = None
    smtp_host: str | None = None
    smtp_port: int = 465
    smtp_username: str | None = None
    smtp_password: str | None = Field(default=None, repr=False)
    transcription_enabled: bool = False
    whisper_model_path: str | None = None
    external_processing_enabled: bool = False
    starter_setup_enabled: bool = True
    video_library_enabled: bool = True
    guided_journal_enabled: bool = True
    social_practice_enabled: bool = True
    supervisor_enabled: bool = False
    supervisor_gguf: str | None = None
    supervisor_evaluated_sha256: str | None = None
    supervisor_python: str | None = None
    storage_backend: Literal["local", "s3"] = "local"
    s3_bucket: str | None = None
    s3_endpoint_url: str | None = None

    @model_validator(mode="before")
    @classmethod
    def normalize_names(cls, data: Any):
        if isinstance(data, dict):
            data = dict(data)
            for old, new in (
                ("storage_root", "media_root"),
                ("session_secret", "secret_key"),
                ("cookie_secure", "secure_cookies"),
            ):
                if old in data and new not in data:
                    data[new] = data.pop(old)
            if "mode" in data:
                if data["mode"] not in {"demo", "real"}:
                    raise ValueError("mode must be demo or real")
                data["demo"] = data.pop("mode") == "demo"
        return data

    @model_validator(mode="after")
    def validate_boundaries(self):
        if self.storage_backend == "s3" and not self.s3_bucket:
            raise ValueError("S3 storage requires an explicitly configured private bucket.")
        url = make_url(self.database_url)
        if url.get_backend_name() != "postgresql":
            raise ValueError("PostgreSQL is required")
        self.database_url = url.set(drivername="postgresql+psycopg").render_as_string(hide_password=False)
        synthetic_name = "demo" in (url.database or "") or (url.database or "").startswith("relay_test_")
        if self.demo != synthetic_name:
            raise ValueError(
                "Demo databases must use a demo/test name; real databases must use a separate name"
            )
        if not self.demo and "demo" in str(self.media_root).lower():
            raise ValueError("Real data requires a separate media root")
        if not self.allowed_origins:
            self.allowed_origins = [self.allowed_origin]
        for origin in self.allowed_origins:
            parsed = urlparse(origin)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.path not in {"", "/"}:
                raise ValueError("Configure exact HTTP(S) origins without a path")
            if parsed.username or parsed.password or parsed.query or parsed.fragment:
                raise ValueError("Origins cannot contain credentials, queries or fragments")
            if not self.secure_cookies and parsed.hostname not in {
                "localhost",
                "127.0.0.1",
                "::1",
                "testserver",
            }:
                raise ValueError("Non-loopback deployments require secure cookies and HTTPS")
            if self.secure_cookies and parsed.scheme != "https":
                raise ValueError("Secure cookies require HTTPS origins")
        for field in ("identity_database_url", "worker_database_url"):
            if value := getattr(self, field):
                parsed_url = make_url(value)
                if parsed_url.get_backend_name() != "postgresql":
                    raise ValueError("Service roles require PostgreSQL")
                setattr(
                    self,
                    field,
                    parsed_url.set(drivername="postgresql+psycopg").render_as_string(hide_password=False),
                )
        if self.registration_mode == "local_signup":
            if not self.demo or any(
                urlparse(origin).hostname not in {"localhost", "127.0.0.1", "::1"}
                for origin in self.allowed_origins
            ):
                raise ValueError("Local signup requires a synthetic database and loopback origins")
        if self.registration_mode == "hosted":
            if self.demo or not self.secure_cookies or self.storage_backend != "s3":
                raise ValueError("Hosted signup requires real data, HTTPS and private S3 storage")
            if (
                self.canonical_origin not in self.allowed_origins
                or not self.identity_database_url
                or not self.worker_database_url
            ):
                raise ValueError(
                    "Hosted signup requires a canonical HTTPS origin and dedicated identity role"
                )
            if not self.smtp_host or not self.mail_sender:
                raise ValueError("Hosted signup requires configured mail delivery")
        if self.external_processing_enabled:
            raise ValueError("External child-data processing is not enabled in this release")
        return self

    @property
    def storage_root(self) -> Path:
        return self.media_root

    @property
    def mode(self) -> str:
        return "demo" if self.demo else "real"

    @property
    def cookie_secure(self) -> bool:
        return self.secure_cookies

    @property
    def session_secret(self) -> str:
        return self.secret_key
