"""Application configuration via environment variables."""

from typing import Literal, Self, get_args
from urllib.parse import parse_qs, urlsplit

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings

# The model value that resolves to the deterministic stub (ADR 0003).
STUB_MODEL = "stub"

# The roles a model is configured for (constitution 4.4).
ModelRole = Literal["built_in_agent"]
MODEL_ROLES: tuple[ModelRole, ...] = get_args(ModelRole)

# OpenRouter model IDs a role may be set to. Reviewed in code, not configuration.
MODEL_ALLOWLIST = frozenset(
    {
        "openai/gpt-6-luna",
        "openai/gpt-6.2-sol",
        "anthropic/claude-haiku-5.5",
        "anthropic/claude-sonnet-5.5",
        "anthropic/claude-opus-5.5",
    }
)


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # A closed set, so a typo such as ENVIRONMENT=prod fails instead of skipping
    # the production refusals.
    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    log_format: str = "json"
    host: str = "0.0.0.0"
    port: int = 8000

    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/koach"
    # Telemetry is exported to Logfire only when a write token is set (U12).
    logfire_token: SecretStr | None = None

    model_built_in_agent: str = STUB_MODEL

    # Refusals must not echo secrets such as the database password.
    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "hide_input_in_errors": True,
    }

    def model_for(self, role: ModelRole) -> str:
        """The model configured for `role`."""
        return {"built_in_agent": self.model_built_in_agent}[role]

    @model_validator(mode="after")
    def _check_models(self) -> Self:
        """Refuse a role outside the allowlist, and the stub in production."""
        for role in MODEL_ROLES:
            model = self.model_for(role)
            if model == STUB_MODEL:
                if self.environment == "production":
                    raise ValueError(
                        f"MODEL_{role.upper()} is the stub, which production refuses"
                    )
            elif model not in MODEL_ALLOWLIST:
                raise ValueError(
                    f"MODEL_{role.upper()} is {model!r}, which is not on the "
                    f"allowlist: {', '.join(sorted(MODEL_ALLOWLIST))}"
                )
        return self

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
