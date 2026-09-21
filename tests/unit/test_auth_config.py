import pytest
from pydantic import ValidationError

from koach.config import (
    DEV_OIDC_CLIENT_SECRET,
    DEV_OWNER_OIDC_SUBJECT,
    DEV_SESSION_SECRET_KEY,
    Settings,
)


def production_settings(**overrides: object) -> dict[str, object]:
    return {
        "env": "production",
        "oidc_issuer": "https://issuer.example",
        "oidc_client_id": "koach-production",
        "oidc_client_secret": "production-client-secret",
        "owner_oidc_issuer": "https://issuer.example",
        "owner_oidc_subject": "production-owner-subject",
        "session_secret_key": "production-session-secret",
        "oidc_callback_url": "https://koach.example/auth/callback",
    } | overrides


def settings_for_env(env: str, **overrides: object) -> dict[str, object]:
    if env == "production":
        return production_settings(**overrides)
    return {"env": env} | overrides


def test_env_is_closed() -> None:
    with pytest.raises(ValidationError):
        Settings.model_validate({"env": "prod"})


@pytest.mark.parametrize("env", ["development", "test", "production"])
def test_oidc_scopes_normalize_whitespace_in_every_env(env: str) -> None:
    configured = Settings.model_validate(
        settings_for_env(env, oidc_scopes="  openid\nprofile\t email  ")
    )
    assert configured.oidc_scopes == "openid profile email"


@pytest.mark.parametrize("env", ["development", "test", "production"])
@pytest.mark.parametrize("scopes", ["", "profile email", "notopenid profile"])
def test_oidc_scopes_require_exact_openid_membership(env: str, scopes: str) -> None:
    with pytest.raises(ValidationError, match="openid"):
        Settings.model_validate(settings_for_env(env, oidc_scopes=scopes))


def test_production_rejects_checked_in_auth_defaults() -> None:
    with pytest.raises(ValidationError, match="Production.*auth configuration"):
        Settings(_env_file=None, env="production")


def test_production_requires_every_auth_value() -> None:
    for name in (
        "oidc_issuer",
        "oidc_client_id",
        "oidc_client_secret",
        "owner_oidc_issuer",
        "owner_oidc_subject",
        "session_secret_key",
        "oidc_callback_url",
    ):
        with pytest.raises(ValidationError, match=name):
            Settings.model_validate(production_settings(**{name: ""}))


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("oidc_issuer", "http://issuer.example"),
        ("oidc_callback_url", "http://koach.example/auth/callback"),
        ("owner_oidc_issuer", "http://issuer.example"),
        (
            "oidc_metadata_url",
            "http://metadata.example/.well-known/openid-configuration",
        ),
        ("oidc_issuer", "https:///missing-host"),
    ],
)
def test_production_requires_https_auth_urls_with_hosts(name: str, value: str) -> None:
    with pytest.raises(ValidationError, match=name):
        Settings.model_validate(production_settings(**{name: value}))


def test_production_accepts_https_metadata_override() -> None:
    configured = Settings.model_validate(
        production_settings(
            oidc_metadata_url="https://metadata.example/.well-known/openid-configuration"
        )
    )
    assert configured.oidc_metadata_url.startswith("https://metadata.example/")


def test_production_forces_secure_cookie() -> None:
    configured = Settings.model_validate(
        production_settings(session_cookie_secure=False)
    )
    assert configured.session_cookie_secure is True


def test_development_defaults_are_explicitly_synthetic() -> None:
    configured = Settings(_env_file=None)
    assert configured.oidc_client_secret == DEV_OIDC_CLIENT_SECRET
    assert configured.owner_oidc_subject == DEV_OWNER_OIDC_SUBJECT
    assert configured.session_secret_key == DEV_SESSION_SECRET_KEY
    assert configured.session_cookie_secure is False
