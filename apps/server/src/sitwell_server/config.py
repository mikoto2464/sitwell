"""Runtime configuration (environment variables prefixed with ``SITWELL_``)."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_JWT_SECRET = "dev-insecure-jwt-secret-do-not-use-in-production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SITWELL_", env_file=".env", extra="ignore")

    #: ``dev`` relaxes safety checks (default JWT secret allowed). Anything else is production.
    env: Literal["dev", "prod"] = "prod"
    #: SQLAlchemy URL. ``postgresql://`` is rewritten to the psycopg 3 driver.
    database_url: str = "sqlite:///./sitwell-server.db"
    jwt_secret: str = DEFAULT_JWT_SECRET
    access_token_minutes: int = Field(default=30, ge=1)
    refresh_token_days: int = Field(default=60, ge=1)
    #: Base URL phones use to reach this server, embedded in link-code QR URIs.
    #: Falls back to the request's base URL when unset.
    public_base_url: str | None = None
    #: Requests with larger bodies are rejected with 413.
    max_body_bytes: int = Field(default=2 * 1024 * 1024, ge=1024)
    #: Unacknowledged test notifications older than this are no longer delivered.
    notification_ttl_seconds: int = Field(default=600, ge=10)

    # In-memory rate limits (per process): attempts per window.
    rate_limit_window_seconds: int = Field(default=300, ge=1)
    login_attempts_per_ip_email: int = Field(default=10, ge=1)
    login_attempts_per_ip: int = Field(default=50, ge=1)
    link_attempts_per_ip: int = Field(default=10, ge=1)
    register_attempts_per_ip: int = Field(default=10, ge=1)

    @field_validator("database_url")
    @classmethod
    def _psycopg_driver(cls, value: str) -> str:
        for prefix in ("postgresql://", "postgres://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value[len(prefix) :]
        return value

    @field_validator("public_base_url")
    @classmethod
    def _strip_slash(cls, value: str | None) -> str | None:
        return value.rstrip("/") if value else None

    def check_production_safety(self) -> None:
        """Refuse insecure configuration outside ``SITWELL_ENV=dev``."""
        if self.env == "dev":
            return
        if self.jwt_secret == DEFAULT_JWT_SECRET or len(self.jwt_secret) < 32:
            raise RuntimeError(
                "SITWELL_JWT_SECRET must be set to a random string of at least 32 characters "
                "(or set SITWELL_ENV=dev for local development)."
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()
