"""Report DTOs (issue #34, ADR 0021).

The note is the only free text. The screen and route are checked against fixed
patterns, so they can carry a screen's name and a route template but no
numbers, IDs or query strings.
"""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

NOTE_LENGTH = 280


class ReportIn(BaseModel):
    # Any other field is a 422, never filed.
    model_config = ConfigDict(extra="forbid")

    # One line: a line break is refused, not filed.
    note: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=1,
            max_length=NOTE_LENGTH,
            pattern=r"^[^\r\n]*$",
        ),
    ]
    # The screen's name, such as "Today" or "You › Reminders".
    screen: Annotated[str, StringConstraints(pattern=r"^[A-Z][A-Za-z ›-]{0,39}$")]
    # The route template, such as "/week/log": letters, hyphens and $params.
    route: Annotated[
        str,
        StringConstraints(pattern=r"^/$|^(/\$?[A-Za-z][A-Za-z-]{0,39}){1,4}$"),
    ]


class ReportFiled(BaseModel):
    """The public GitHub issue the report became."""

    number: int
    url: str
