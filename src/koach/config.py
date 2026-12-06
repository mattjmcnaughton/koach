"""Application configuration via environment variables."""

from typing import Literal, Self, get_args
from urllib.parse import parse_qs, urlsplit

from cryptography.fernet import Fernet
from pydantic import AliasChoices, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings

from koach.domain.push import load_private_key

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

# The development Keycloak client's secret (tests/keycloak/koach-realm.json).
_DEV_CLIENT_SECRET = "koach-development-secret"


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
    # Model keys (ADR 0007). The Fernet key each User's OpenRouter key is
    # encrypted under; production refuses to start without a valid one.
    model_key_encryption_key: SecretStr = SecretStr("")
    # OpenRouter's management key, which provisions and revokes Users' keys.
    # Without it Koach provisions nothing, and Users paste their own.
    openrouter_management_key: SecretStr = SecretStr("")

    # Sign-in (ADR 0001). The defaults are the development Keycloak realm in
    # tests/keycloak/koach-realm.json, which production refuses.
    # Koach's own origin, for the callback URL and the Origin check. On the Box,
    # Amp sets AMP_DEPLOYMENT_URL to it.
    public_origin: str = Field(
        # The Vite dev server, which proxies /api to the backend (`just dev`).
        "http://localhost:5173",
        validation_alias=AliasChoices("public_origin", "amp_deployment_url"),
    )
    oidc_issuer: str = "http://localhost:8180/realms/koach"
    oidc_client_id: str = "koach"
    oidc_client_secret: SecretStr = SecretStr(_DEV_CLIENT_SECRET)
    # Comma-separated addresses that may become Users, compared
    # case-insensitively, such as "ada@example.test, grace@example.test" (C2).
    sign_up_allowlist: str = ""
    # At most this many new Request access emails an hour, from everyone.
    access_requests_per_hour: int = 100
    # Lets an OAuth client's metadata document be fetched over http from a
    # loopback address, for R3's end-to-end test only (T62); production
    # refuses to start with it (R3 TDD 5.3, constitution 5.5).
    oauth_allow_loopback_metadata: bool = False
    # Reminders over Web Push (T79): the VAPID private key, a P-256 scalar in
    # base64url. Without it Koach sends no push and You › Reminders says so.
    vapid_private_key: SecretStr = SecretStr("")
    # Report (issue #34, ADR 0021): a GitHub token that may only create issues
    # in this repository. Without it Report answers 503 reports_not_set_up.
    github_report_token: SecretStr = SecretStr("")
    github_report_repository: str = "mattjmcnaughton/koach"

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
    def _check_model_key_encryption(self) -> Self:
        """Refuse an encryption key Fernet can't use, and none in production."""
        key = self.model_key_encryption_key.get_secret_value()
        if key:
            try:
                Fernet(key)
            except ValueError:
                raise ValueError(
                    "MODEL_KEY_ENCRYPTION_KEY is not a Fernet key"
                ) from None
        elif self.environment == "production":
            raise ValueError("production MODEL_KEY_ENCRYPTION_KEY is not set")
        return self

    @model_validator(mode="after")
    def _check_vapid_key(self) -> Self:
        """Refuse a VAPID key that isn't one, rather than fail at the first send."""
        if key := self.vapid_private_key.get_secret_value():
            try:
                load_private_key(key)
            except ValueError:
                raise ValueError("VAPID_PRIVATE_KEY is not a P-256 key") from None
        return self

    @model_validator(mode="after")
    def _refuse_unsafe_production(self) -> Self:
        if self.environment != "production":
            return self
        # ADR 0002: the client must check Neon's certificate and host name.
        ssl = parse_qs(urlsplit(self.database_url).query).get("ssl")
        if ssl != ["verify-full"]:
            raise ValueError("production DATABASE_URL must use ssl=verify-full")
        # ADR 0001, constitution 5.2: no development sign-in values in production.
        defaults = type(self).model_fields
        for name in ("public_origin", "oidc_issuer"):
            if not getattr(self, name).startswith("https://"):
                raise ValueError(f"production {name.upper()} must be an https URL")
        if self.oidc_client_id in ("", defaults["oidc_client_id"].default):
            raise ValueError("production OIDC_CLIENT_ID is a development value")
        if self.oidc_client_secret.get_secret_value() in ("", _DEV_CLIENT_SECRET):
            raise ValueError("production OIDC_CLIENT_SECRET is a development value")
        if not self.allowed_emails():
            raise ValueError("production SIGN_UP_ALLOWLIST is empty")
        if self.oauth_allow_loopback_metadata:
            raise ValueError("production OAUTH_ALLOW_LOOPBACK_METADATA is test-only")
        return self

    def allowed_emails(self) -> frozenset[str]:
        """The sign-up allowlist, lowercased (C2)."""
        return frozenset(
            e.strip().lower() for e in self.sign_up_allowlist.split(",") if e.strip()
        )


settings = Settings()
