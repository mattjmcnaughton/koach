"""Request access DTO."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        max_length=320,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
    ),
]


class AccessRequestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Email
    # Hidden from people; a bot that fills it in is answered but not stored.
    # Any length, so a bot can't learn from a 422 that the field is checked.
    website: str = ""


class AccessRequested(BaseModel):
    """The same answer whatever happened, so it reveals nothing."""

    requested: bool = True
