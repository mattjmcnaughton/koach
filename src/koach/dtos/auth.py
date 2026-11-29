"""Sign-in DTOs (T04)."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from koach.models.profiles import AgentMode


class ProfileOut(BaseModel):
    time_zone: str
    units: Literal["metric", "us"]
    # How far agents may write (D20); changed only through /api/agent-mode.
    agent_mode: AgentMode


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


class SignInStartOut(BaseModel):
    """The provider's sign-in page."""

    url: str
