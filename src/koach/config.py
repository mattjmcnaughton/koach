"""Application configuration via environment variables."""

from typing import Literal, Self
from urllib.parse import parse_qs, urlsplit

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    environment: Literal["development", "production"] = "development"
    log_level: str = "INFO"
    log_format: str = "json"
    host: str = "0.0.0.0"
    port: int = 8000

    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/koach"
    # Telemetry is exported to Logfire only when a write token is set (U12).
    logfire_token: SecretStr | None = None

    # Refusals must not echo secrets such as the database password.
    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "hide_input_in_errors": True,
    }

    @model_validator(mode="after")
    def _refuse_unsafe_production(self) -> Self:
        if self.environment != "production":
            return self
        # ADR 0002: the client must check Neon's certificate and host name.
        ssl = parse_qs(urlsplit(self.database_url).query).get("ssl")
        if ssl != ["verify-full"]:
            raise ValueError("production DATABASE_URL must use ssl=verify-full")
        return self


settings = Settings()
