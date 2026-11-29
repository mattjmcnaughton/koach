"""Program DTOs (T48, TDD R2 5.5 and 5.7, D29, PROP-1, PROP-2).

A program is a sequence of workout templates by week and weekday (1 = Monday),
sent whole: an edit's `slots` replaces the list, and a day's slots keep the
order given. Starting one and "this and later weeks" are a preview, then a
confirm that sends the preview's `basis` back; a different list is
`409 changed_since_listed` and nothing changes.
"""

from datetime import date, datetime
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from koach.domain.programs import MAX_SLOTS, MAX_WEEKS, LeftOut
from koach.dtos.plans import PlanItemOut
from koach.dtos.templates import WorkoutExerciseIn


class SlotIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    week: int = Field(ge=1, le=MAX_WEEKS)
    weekday: int = Field(ge=1, le=7)
    template_id: UUID


class ProgramIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    name: str = Field(min_length=1, max_length=80)
    weeks: int = Field(ge=1, le=MAX_WEEKS)
    system_id: UUID | None = None
    slots: list[SlotIn] = Field(min_length=1, max_length=MAX_SLOTS)


class ProgramEdit(BaseModel):
    """The fields to set; left out keeps; `slots` replaces the whole list."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=80)
    system_id: UUID | None = None
    weeks: int | None = Field(default=None, ge=1, le=MAX_WEEKS)
    slots: list[SlotIn] | None = Field(default=None, max_length=MAX_SLOTS)

    @model_validator(mode="after")
    def _never_null(self) -> Self:
        for name in ("name", "weeks", "slots"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} can't be null")
        return self


class SlotOut(BaseModel):
    id: UUID
    week: int
    weekday: int
    position: int
    template_id: UUID
    template_name: str
    # The template was removed since: a start leaves this slot out.
    template_removed: bool


class ProgramOut(BaseModel):
    id: UUID
    name: str
    system_id: UUID | None
    weeks: int
    created_at: datetime
    slots: list[SlotOut]


class ProgramsOut(BaseModel):
    programs: list[ProgramOut]


class LeftOutOut(BaseModel):
    """A slot the start leaves out, and why: before the start, or an off day."""

    on_date: date
    week: int
    template_name: str
    reason: LeftOut


class StartPreviewOut(BaseModel):
    """What starting the program on `starts_on` would plan (5.7).

    One line per workout; `basis` holds their slot IDs, to send back as
    `slots`. `left_out` lists the slots it would not plan.
    """

    program_id: UUID
    starts_on: date
    lines: list[str]
    count: int
    basis: list[UUID]
    left_out: list[LeftOutOut]


class ProgramRunIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    program_id: UUID
    starts_on: date
    slots: list[UUID] = Field(max_length=MAX_SLOTS)


class ProgramRunOut(BaseModel):
    id: UUID
    program_id: UUID
    starts_on: date
    planned: list[PlanItemOut]


class LaterWeeksOut(BaseModel):
    """The run's unrecorded workouts of one template from this week on, it first."""

    plan_item_id: UUID
    lines: list[str]
    count: int
    basis: list[UUID]


class LaterWeeksIn(BaseModel):
    """Replace each listed workout's whole list; name what the preview listed."""

    model_config = ConfigDict(extra="forbid")

    exercises: list[WorkoutExerciseIn] = Field(max_length=50)
    planned_workout_ids: list[UUID] = Field(min_length=1, max_length=MAX_SLOTS)


class LaterWeeksEditedOut(BaseModel):
    plan_items: list[PlanItemOut]
