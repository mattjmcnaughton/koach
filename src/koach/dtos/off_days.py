"""Off day DTOs (T42, PLAN-8 to PLAN-10, TDD R2 5.2 and 5.7).

An off day is a local date. Setting one on a date with unrecorded plan items
takes the preview's `basis` back as `remove_plan_item_ids`, so it removes only
what the person was shown; a different list is `409 changed_since_listed`.
"""

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class OffDayIn(BaseModel):
    """Set an off day; name the plan items its preview listed, or none."""

    model_config = ConfigDict(extra="forbid")

    remove_plan_item_ids: list[UUID] = Field(default_factory=list, max_length=200)


class OffDayOut(BaseModel):
    on_date: date
    set_at: datetime


class OffDaysOut(BaseModel):
    off_days: list[OffDayOut]


class OffDayPreviewOut(BaseModel):
    """What making `on_date` an off day would remove (5.7).

    One line per unrecorded plan item, planned rest included; `basis` holds
    their IDs, to send back as `remove_plan_item_ids`. Plan items with outcomes
    stay, so they are not listed. `off_day` is set when the date already is one.
    """

    on_date: date
    off_day: OffDayOut | None
    lines: list[str]
    count: int
    basis: list[UUID]
