"""Sign-in configuration and the profile's units from the browser (T04)."""

from pathlib import Path

import pytest
import yaml
from cryptography.fernet import Fernet
from pydantic import ValidationError

from koach.config import Settings
from koach.services.auth import units_for

PRODUCTION = {
    "environment": "production",
    "database_url": "postgresql+asyncpg://u:p@db.example.test/koach?ssl=verify-full",
    "model_built_in_agent": "openai/gpt-6-luna",
    "public_origin": "https://koach.example.test",
    "oidc_issuer": "https://id.example.test/",
    "oidc_client_id": "synthetic-client",
    "oidc_client_secret": "synthetic-secret",
    "sign_up_allowlist": "ada@example.test",
    "model_key_encryption_key": Fernet.generate_key().decode(),
}


@pytest.fixture(autouse=True)
def _no_sign_in_environment(monkeypatch):
    for name in (
        "PUBLIC_ORIGIN",
        "AMP_DEPLOYMENT_URL",
        "OIDC_ISSUER",
        "OIDC_CLIENT_ID",
        "OIDC_CLIENT_SECRET",
        "SIGN_UP_ALLOWLIST",
    ):
        monkeypatch.delenv(name, raising=False)


def _settings(**values) -> Settings:
    return Settings(_env_file=None, **{**PRODUCTION, **values})  # ty: ignore[invalid-argument-type]


def test_production_accepts_real_sign_in_values():
    assert _settings().oidc_client_id == "synthetic-client"


@pytest.mark.parametrize(
    ("name", "value", "problem"),
    [
        ("public_origin", "http://localhost:8000", "PUBLIC_ORIGIN"),
        ("oidc_issuer", "http://localhost:8180/realms/koach", "OIDC_ISSUER"),
        ("oidc_client_id", "koach", "OIDC_CLIENT_ID"),
        ("oidc_client_id", "", "OIDC_CLIENT_ID"),
        ("oidc_client_secret", "koach-development-secret", "OIDC_CLIENT_SECRET"),
        ("oidc_client_secret", "", "OIDC_CLIENT_SECRET"),
        ("sign_up_allowlist", " , ", "SIGN_UP_ALLOWLIST"),
        # Loopback metadata documents are for the R3 end-to-end test only.
        ("oauth_allow_loopback_metadata", True, "OAUTH_ALLOW_LOOPBACK_METADATA"),
    ],
)
def test_production_refuses_development_sign_in_values(name, value, problem):
    with pytest.raises(ValidationError, match=problem) as refused:
        _settings(**{name: value})
    # A refusal never echoes the secret it refused.
    assert "koach-development-secret" not in str(refused.value)


def test_production_needs_a_model_key_encryption_key():
    with pytest.raises(ValidationError, match="MODEL_KEY_ENCRYPTION_KEY is not set"):
        _settings(model_key_encryption_key="")


@pytest.mark.parametrize("environment", ["development", "production"])
def test_a_model_key_encryption_key_fernet_cant_use_is_refused(environment):
    with pytest.raises(ValidationError, match="not a Fernet key") as refused:
        _settings(
            environment=environment, model_key_encryption_key="synthetic-not-fernet"
        )
    assert "synthetic-not-fernet" not in str(refused.value)


def test_development_runs_with_the_keycloak_defaults():
    development = Settings(_env_file=None)
    assert development.oidc_issuer == "http://localhost:8180/realms/koach"
    assert development.allowed_emails() == frozenset()


def test_the_allowlist_is_comma_separated_and_ignores_case(monkeypatch):
    # As stored in the Box secret: one address, or several with commas.
    monkeypatch.setenv("SIGN_UP_ALLOWLIST", "Ada@Example.test")
    assert _settings_from_env().allowed_emails() == {"ada@example.test"}
    monkeypatch.setenv("SIGN_UP_ALLOWLIST", " ada@example.test,GRACE@example.test ,")
    assert _settings_from_env().allowed_emails() == {
        "ada@example.test",
        "grace@example.test",
    }


def test_the_origin_falls_back_to_the_box_deployment_url(monkeypatch):
    monkeypatch.setenv("AMP_DEPLOYMENT_URL", "https://koach.example.test")
    assert _settings_from_env().public_origin == "https://koach.example.test"
    monkeypatch.setenv("PUBLIC_ORIGIN", "https://other.example.test")
    assert _settings_from_env().public_origin == "https://other.example.test"


def _settings_from_env() -> Settings:
    values = {k: v for k, v in PRODUCTION.items() if k == "database_url"}
    return Settings(_env_file=None, **values)  # ty: ignore[invalid-argument-type]


@pytest.mark.parametrize(
    ("language", "units"),
    [
        ("en-US", "us"),
        ("en-us", "us"),
        ("es-US", "us"),
        ("en-Latn-US", "us"),
        ("en", "metric"),
        ("en-GB", "metric"),
        ("en-CA", "metric"),
        ("", "metric"),
        # Only the region subtag counts, not a two-letter variant later on.
        ("en-GB-us", "metric"),
    ],
)
def test_units_follow_the_languages_region(language, units):
    assert units_for(language) == units


def test_the_box_signs_in_with_auth0_at_its_own_origin():
    box = Path(__file__).resolve().parents[2] / ".amp" / "box.yaml"
    env = yaml.safe_load(box.read_text())["services"]["web"]["env"]
    # The issuer exactly as Auth0's discovery reports it, trailing slash included.
    assert env["OIDC_ISSUER"] == "https://dev-evqkptxpc4td3ce4.us.auth0.com/"
    assert env["PUBLIC_ORIGIN"] == "https://koach.mattjmcnaughton.com"
    assert (
        _settings(
            oidc_issuer=env["OIDC_ISSUER"], public_origin=env["PUBLIC_ORIGIN"]
        ).public_origin
        == env["PUBLIC_ORIGIN"]
    )
