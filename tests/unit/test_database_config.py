"""Production refuses a database URL that skips Neon's certificate (ADR 0002)."""

from typing import Literal

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from koach.config import Settings

BASE = "postgresql+asyncpg://koach_app:synthetic-password@db.example.test/koach"


def settings(
    environment: Literal["development", "test", "production"], database_url: str
) -> Settings:
    # Production also refuses the stub model and development sign-in values.
    return Settings(  # type: ignore[call-arg]
        _env_file=None,
        environment=environment,
        database_url=database_url,
        model_built_in_agent="openai/gpt-6-luna",
        public_origin="https://koach.example.test",
        oidc_issuer="https://id.example.test/",
        oidc_client_id="synthetic-client",
        oidc_client_secret="synthetic-secret",
        sign_up_allowlist="ada@example.test",
        model_key_encryption_key=Fernet.generate_key().decode(),
    )


@pytest.mark.parametrize(
    "query",
    [
        "",
        "?ssl=require",
        "?sslmode=verify-full",
        "?ssl=verify-ca",
        "?ssl=verify-full-ish",
    ],
)
def test_production_refuses_url_without_verify_full(query):
    with pytest.raises(ValidationError) as error:
        settings("production", BASE + query)
    assert "ssl=verify-full" in str(error.value)
    assert "synthetic-password" not in str(error.value)


def test_production_accepts_verify_full():
    url = BASE + "?ssl=verify-full"
    assert settings("production", url).database_url == url


def test_development_accepts_local_url_without_ssl():
    assert settings("development", BASE).environment == "development"
