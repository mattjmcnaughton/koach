"""Profile DTOs: in R1 only the time zone and units (ACC-3 in part, D8).

`ProfileOut` is the one in `dtos/auth.py`, which `/api/auth/me` also returns.
"""

from pydantic import BaseModel, ConfigDict, field_validator

from koach.domain.dates import time_zones
from koach.models.profiles import Units


class ProfileIn(BaseModel):
    """The fields to change; a field left out, or null, keeps its value."""

    model_config = ConfigDict(extra="forbid")

    time_zone: str | None = None
    units: Units | None = None

    @field_validator("time_zone")
    @classmethod
    def _known_zone(cls, value: str | None) -> str | None:
        # A wrong zone misdates every entry, so there is no fallback (TDD 5.1).
        if value is not None and value not in time_zones():
            raise ValueError("not a time zone Koach knows")
        return value
