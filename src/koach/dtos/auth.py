"""Authentication and owner-account API shapes."""

from __future__ import annotations

import uuid  # noqa: TC003 - Pydantic resolves the annotation at runtime.
from zoneinfo import available_timezones

from pydantic import BaseModel, ConfigDict, field_validator

PORTABLE_IANA_TIME_ZONES = available_timezones() - {
    "Factory",
    "localtime",
    "posixrules",
}


class AccountDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    time_zone: str


class SessionDTO(BaseModel):
    authenticated: bool
    account: AccountDTO | None = None


class AccountUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    time_zone: str

    @field_validator("time_zone")
    @classmethod
    def valid_iana_zone(cls, value: str) -> str:
        if (
            value not in PORTABLE_IANA_TIME_ZONES
            or value.startswith("posix/")
            or value.startswith("right/")
        ):
            raise ValueError("time_zone must be a valid IANA time zone")
        return value
