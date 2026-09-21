"""Verified OIDC identity boundary."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from authlib.integrations.starlette_client import OAuth

if TYPE_CHECKING:
    from koach.config import Settings

oauth = OAuth()


@dataclass(frozen=True)
class AuthIdentity:
    """Stable OIDC identity from Authlib-verified userinfo claims."""

    issuer: str
    subject: str


def register_provider(config: Settings) -> None:
    """Register the configured provider through OIDC discovery."""
    metadata_url = config.oidc_metadata_url or (
        f"{config.oidc_issuer.rstrip('/')}/.well-known/openid-configuration"
    )
    oauth.register(
        name=config.oidc_provider,
        server_metadata_url=metadata_url,
        client_id=config.oidc_client_id,
        client_secret=config.oidc_client_secret,
        client_kwargs={"scope": config.oidc_scopes},
    )


def fetch_identity(token: dict[str, Any]) -> AuthIdentity:
    """Extract identity only from Authlib's verified userinfo mapping."""
    claims = token.get("userinfo")
    if not isinstance(claims, dict):
        raise ValueError("OIDC token is missing required identity claims")
    issuer = claims.get("iss")
    subject = claims.get("sub")
    if (
        not isinstance(issuer, str)
        or not issuer
        or not isinstance(subject, str)
        or not subject
    ):
        raise ValueError("OIDC token is missing required identity claims")
    return AuthIdentity(issuer=issuer, subject=subject)
