"""Sign-in DTOs (T04)."""

from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from koach.domain.calories import ActivityLevel, Sex
from koach.dtos.weather import PlaceOut
from koach.models.profiles import AgentMode


class ProfileOut(BaseModel):
    time_zone: str
    units: Literal["metric", "us"]
    # How far agents may write (D20); changed only through /api/agent-mode.
    # `agent_mode` is the built-in agent's; `external_agent_mode` outside
    # agents' over MCP (T80).
    agent_mode: AgentMode
    external_agent_mode: AgentMode
    # The calorie inputs (ACC-3), each null until set.
    birth_date: date | None
    sex: Sex | None
    # Exact, in cm, whatever unit it was entered in.
    height_cm: Decimal | None
    activity_level: ActivityLevel | None
    calorie_aim: int | None
    # The home city forecasts are read for (R4 TDD 6.2), null until set.
    home_place: PlaceOut | None


class MeOut(BaseModel):
    """The signed-in User, without provider tokens."""

    user_id: UUID
    email: str
    profile: ProfileOut | None


class SignedOut(BaseModel):
    """Where the browser goes next to end the provider's session too.

    `null` when the provider offers no logout endpoint: go to the sign-in page.
    """

    logout_url: str | None


class SignInStartIn(BaseModel):
    """What the sign-in page knows about the browser, to seed the profile (D8)."""

    # Missing is refused like an unknown zone, with the same message.
    time_zone: str = Field(default="", max_length=64)
    language: str = Field(default="", max_length=35)
    switch: bool = False
    # An OAuth consent page, /connect/{uuid}, to land on after signing in;
    # anything else lands on Today (R3 TDD 5.4).
    return_to: str | None = Field(default=None, max_length=512)


class SignInStartOut(BaseModel):
    """The provider's sign-in page."""

    url: str
