import pytest
from pydantic import ValidationError

from koach.config import (
    DEV_OIDC_CLIENT_SECRET,
    DEV_OWNER_OIDC_SUBJECT,
    DEV_SESSION_SECRET_KEY,
    Settings,
)


def test_env_is_closed() -> None:
    with pytest.raises(ValidationError):
        Settings.model_validate({"env": "prod"})


def test_production_rejects_checked_in_auth_defaults() -> None:
    with pytest.raises(ValidationError, match="Production.*auth configuration"):
        Settings(_env_file=None, env="production")


def test_production_requires_every_auth_value() -> None:
    base = {
        "env": "production",
        "oidc_issuer": "https://issuer.example",
        "oidc_client_id": "koach-production",
        "oidc_client_secret": "production-client-secret",
        "owner_oidc_issuer": "https://issuer.example",
        "owner_oidc_subject": "production-owner-subject",
        "session_secret_key": "production-session-secret",
        "oidc_callback_url": "https://koach.example/auth/callback",
    }
    for name in (
        "oidc_issuer",
        "oidc_client_id",
        "oidc_client_secret",
        "owner_oidc_issuer",
        "owner_oidc_subject",
        "session_secret_key",
        "oidc_callback_url",
    ):
        values = base | {name: ""}
        with pytest.raises(ValidationError, match=name):
            Settings.model_validate(values)


def test_production_forces_secure_cookie() -> None:
    configured = Settings(
        _env_file=None,
        env="production",
        oidc_issuer="https://issuer.example",
        oidc_client_id="koach-production",
        oidc_client_secret="production-client-secret",
        owner_oidc_issuer="https://issuer.example",
        owner_oidc_subject="production-owner-subject",
        session_secret_key="production-session-secret",
        oidc_callback_url="https://koach.example/auth/callback",
        session_cookie_secure=False,
    )
    assert configured.session_cookie_secure is True


def test_development_defaults_are_explicitly_synthetic() -> None:
    configured = Settings(_env_file=None)
    assert configured.oidc_client_secret == DEV_OIDC_CLIENT_SECRET
    assert configured.owner_oidc_subject == DEV_OWNER_OIDC_SUBJECT
    assert configured.session_secret_key == DEV_SESSION_SECRET_KEY
    assert configured.session_cookie_secure is False
