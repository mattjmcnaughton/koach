"""Profile DTOs: the time zone and units (D8), the calorie inputs (ACC-3), and
the home city (R4 TDD 6.2).

`ProfileOut` is the one in `dtos/auth.py`, which `/api/auth/me` also returns;
`profile_out` builds it for every route and tool that returns the profile.
"""

from datetime import date
from decimal import Decimal
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from koach.domain.calories import ActivityLevel, Sex
from koach.domain.dates import time_zones
from koach.domain.units import Units, to_metric
from koach.dtos.auth import ProfileOut
from koach.dtos.weather import HomePlaceIn, place_out
from koach.models.profiles import Profile

# The calorie inputs: null in a change clears one.
CALORIE_INPUTS = ("birth_date", "sex", "height", "activity_level", "calorie_aim")


class HeightIn(BaseModel):
    """A height with its unit: `{"value": "71", "unit": "in"}` is 5 ft 11 in."""

    model_config = ConfigDict(extra="forbid")

    value: Annotated[
        Decimal, Field(gt=0, max_digits=12, decimal_places=6, allow_inf_nan=False)
    ]
    unit: Literal["cm", "in"]

    @model_validator(mode="after")
    def _below_300_cm(self) -> Self:
        if self.cm() >= 300:
            raise ValueError("a height is below 300 cm")
        return self

    def cm(self) -> Decimal:
        """Exactly, in cm: 71 in is 180.34 cm (U9)."""
        return to_metric(self.value, self.unit)


class ProfileIn(BaseModel):
    """The fields to change; a field left out keeps its value.

    Null keeps the time zone and the units, which are never absent; it clears
    a calorie input, such as the calorie aim, and the home place.
    """

    model_config = ConfigDict(extra="forbid")

    time_zone: str | None = None
    units: Units | None = None
    birth_date: date | None = None
    sex: Sex | None = None
    height: HeightIn | None = None
    activity_level: ActivityLevel | None = None
    # kcal a day, signed: -500 eats 500 under maintenance.
    calorie_aim: Annotated[int | None, Field(ge=-2000, le=2000)] = None
    # A place `GET /api/places` returned; never coordinates (D42).
    home_place: HomePlaceIn | None = None

    @field_validator("time_zone")
    @classmethod
    def _known_zone(cls, value: str | None) -> str | None:
        # A wrong zone misdates every entry, so there is no fallback (TDD 5.1).
        if value is not None and value not in time_zones():
            raise ValueError("not a time zone Koach knows")
        return value

    def calorie_changes(self) -> dict[str, Any]:
        """The calorie inputs given, by column; a null clears its column."""
        changes: dict[str, Any] = {
            name: getattr(self, name)
            for name in CALORIE_INPUTS
            if name in self.model_fields_set and name != "height"
        }
        if "height" in self.model_fields_set:
            changes["height_cm"] = None if self.height is None else self.height.cm()
        return changes

    def home_place_change(self) -> tuple[int, str] | None | Literal["keep"]:
        """The place to set as `(id, name)`, None to clear it, or "keep"."""
        if "home_place" not in self.model_fields_set:
            return "keep"
        if self.home_place is None:
            return None
        return self.home_place.id, self.home_place.name


def profile_out(profile: Profile) -> ProfileOut:
    return ProfileOut(
        time_zone=profile.time_zone,
        units=profile.units,
        agent_mode=profile.agent_mode,
        external_agent_mode=profile.external_agent_mode,
        birth_date=profile.birth_date,
        sex=profile.sex,
        height_cm=profile.height_cm,
        activity_level=profile.activity_level,
        calorie_aim=profile.calorie_aim,
        home_place=None if (place := profile.home_place) is None else place_out(place),
    )
