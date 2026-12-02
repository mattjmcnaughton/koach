"""Reminder settings and push devices (T79)."""

from datetime import time
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class RemindersIn(BaseModel):
    """Both reminder times, local in the profile's time zone; null is off."""

    model_config = ConfigDict(extra="forbid")

    workout_at: time | None
    logging_at: time | None

    @field_validator("workout_at", "logging_at")
    @classmethod
    def _whole_minutes(cls, value: time | None) -> time | None:
        if value is not None and (value.second or value.microsecond or value.tzinfo):
            raise ValueError("a local time in whole minutes, such as 18:00")
        return value


class RemindersOut(BaseModel):
    workout_at: time | None
    logging_at: time | None
    # The application server key browsers subscribe with; null when this
    # server sends no push, and the Notifications controls are hidden.
    vapid_public_key: str | None


class PushKeys(BaseModel):
    model_config = ConfigDict(extra="ignore")

    p256dh: str = Field(max_length=200)
    auth: str = Field(max_length=100)


class PushDeviceIn(BaseModel):
    """A `PushSubscription.toJSON()`; `expirationTime` is ignored."""

    model_config = ConfigDict(extra="ignore")

    endpoint: str = Field(max_length=2048)
    keys: PushKeys


class PushDeviceOut(BaseModel):
    id: UUID
