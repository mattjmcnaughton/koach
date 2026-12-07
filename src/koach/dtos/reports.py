"""Report DTOs (issue #34, ADR 0022).

The note is the only free text. The screen and route are checked against fixed
patterns, so they can carry a screen's name and a route template but no
numbers, IDs or query strings.
"""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

NOTE_LENGTH = 280


class ReportIn(BaseModel):
    # Any other field is a 422, never filed.
    model_config = ConfigDict(extra="forbid")

    # Client-chosen: filing again with it returns the original (3.4).
    id: UUID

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


class ReportOut(BaseModel):
    id: UUID
    note: str
    screen: str
    route: str
    created_at: datetime


class ReportsOut(BaseModel):
    """The person's latest 200 reports, newest first."""

    reports: list[ReportOut]
