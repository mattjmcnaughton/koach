"""Authentication and owner-account API shapes."""

from __future__ import annotations

import uuid  # noqa: TC003 - Pydantic resolves the annotation at runtime.
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, field_validator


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
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("time_zone must be a valid IANA time zone") from exc
        return value
