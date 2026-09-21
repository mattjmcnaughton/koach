"""Application configuration via environment variables."""

from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import (
    AnyHttpUrl,
    TypeAdapter,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings

DEV_OIDC_ISSUER = "http://127.0.0.1:18081/realms/koach"
DEV_OIDC_CLIENT_ID = "koach"
DEV_OIDC_CLIENT_SECRET = "koach-dev-secret"
DEV_OWNER_OIDC_SUBJECT = "11111111-1111-1111-1111-111111111111"
DEV_SESSION_SECRET_KEY = "koach-development-session-secret-change-me"
DEV_OIDC_CALLBACK_URL = "http://127.0.0.1:8000/auth/callback"
DEVELOPMENT_AUTH_DEFAULTS = {
    "oidc_issuer": DEV_OIDC_ISSUER,
    "oidc_client_id": DEV_OIDC_CLIENT_ID,
    "oidc_client_secret": DEV_OIDC_CLIENT_SECRET,
    "oidc_callback_url": DEV_OIDC_CALLBACK_URL,
    "owner_oidc_issuer": DEV_OIDC_ISSUER,
    "owner_oidc_subject": DEV_OWNER_OIDC_SUBJECT,
    "session_secret_key": DEV_SESSION_SECRET_KEY,
}
HTTPS_URL = TypeAdapter(AnyHttpUrl)


def _is_https_url_with_host(value: str) -> bool:
    try:
        parsed = urlsplit(value)
        validated = HTTPS_URL.validate_python(value)
    except (ValidationError, ValueError):
        return False
    return parsed.hostname is not None and validated.scheme == "https"


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    log_level: str = "INFO"
    log_format: str = "json"
    host: str = "0.0.0.0"
    port: int = 8000

    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/koach"

    env: Literal["development", "test", "production"] = "development"
    oidc_provider: str = "keycloak"
    oidc_issuer: str = DEV_OIDC_ISSUER
    oidc_client_id: str = DEV_OIDC_CLIENT_ID
    oidc_client_secret: str = DEV_OIDC_CLIENT_SECRET
    oidc_scopes: str = "openid profile email"
    oidc_metadata_url: str = ""
    oidc_callback_url: str = DEV_OIDC_CALLBACK_URL
    owner_oidc_issuer: str = DEV_OIDC_ISSUER
    owner_oidc_subject: str = DEV_OWNER_OIDC_SUBJECT
    session_secret_key: str = DEV_SESSION_SECRET_KEY
    session_cookie_secure: bool = False

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    @field_validator("oidc_scopes")
    @classmethod
    def normalize_oidc_scopes(cls, value: str) -> str:
        scopes = value.split()
        if "openid" not in scopes:
            raise ValueError("OIDC scopes must include openid")
        return " ".join(scopes)

    @model_validator(mode="after")
    def enforce_production_auth(self) -> Self:
        """Reject checked-in development auth values in production."""
        if self.env != "production":
            return self

        invalid = [
            name
            for name, development_value in DEVELOPMENT_AUTH_DEFAULTS.items()
            if not getattr(self, name).strip()
            or getattr(self, name) == development_value
        ]
        auth_urls = {
            "oidc_issuer": self.oidc_issuer,
            "oidc_callback_url": self.oidc_callback_url,
            "owner_oidc_issuer": self.owner_oidc_issuer,
        }
        if self.oidc_metadata_url:
            auth_urls["oidc_metadata_url"] = self.oidc_metadata_url
        invalid.extend(
            name
            for name, value in auth_urls.items()
            if not _is_https_url_with_host(value) and name not in invalid
        )
        if invalid:
            raise ValueError(
                "Production auth configuration requires non-development values for: "
                + ", ".join(invalid)
            )
        self.session_cookie_secure = True
        return self


settings = Settings()
