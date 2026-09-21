import pytest
from pydantic import ValidationError

from koach.auth import fetch_identity
from koach.dtos.auth import AccountUpdate


def test_fetch_identity_uses_verified_userinfo_claims() -> None:
    identity = fetch_identity(
        {
            "userinfo": {
                "iss": "https://issuer.example",
                "sub": "owner-subject",
                "email": "ignored@example.com",
            },
            "id_token": "raw.jwt.must.not.be.decoded",
        }
    )
    assert identity.issuer == "https://issuer.example"
    assert identity.subject == "owner-subject"


@pytest.mark.parametrize(
    "token",
    [
        {},
        {"id_token": "raw.jwt.must.not.be.decoded"},
        {"userinfo": {"iss": "", "sub": "owner"}},
        {"userinfo": {"iss": "https://issuer.example", "sub": ""}},
    ],
)
def test_fetch_identity_rejects_missing_verified_claims(
    token: dict[str, object],
) -> None:
    with pytest.raises(ValueError, match="required identity claims"):
        fetch_identity(token)


def test_account_update_accepts_iana_zone() -> None:
    assert AccountUpdate(time_zone="America/New_York").time_zone == "America/New_York"
    assert AccountUpdate(time_zone="UTC").time_zone == "UTC"


@pytest.mark.parametrize(
    "time_zone",
    [
        "Not/A_Real_Zone",
        "localtime",
        "Factory",
        "posixrules",
        "posix/UTC",
        "right/UTC",
    ],
)
def test_account_update_rejects_invalid_or_nonportable_zone(time_zone: str) -> None:
    with pytest.raises(ValidationError, match="valid IANA time zone"):
        AccountUpdate(time_zone=time_zone)
