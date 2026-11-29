"""Where a program's slots fall when it starts (TDD R2 5.5, PROP-1, D29).

A program is a sequence of workout templates by week and weekday. Starting it
on a date puts week 1 in that date's Monday-to-Sunday week, so a slot's date is
that Monday plus `(week - 1) * 7 + (weekday - 1)` days. A slot dated before the
start is left out (Q10 default, awaiting Matt), and so is one on an off day
(Q11 default, awaiting Matt); both are listed, so the confirmation shows them.
Pure: the service reads the slots and off days and passes them in.
"""

import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal
from uuid import UUID

LeftOut = Literal["before_start", "off_day", "template_removed"]

MAX_WEEKS = 52
MAX_SLOTS = 7 * MAX_WEEKS


@dataclass(frozen=True)
class Slot:
    id: UUID
    week: int  # 1 to the program's weeks
    weekday: int  # 1 = Monday to 7 = Sunday
    position: int  # orders slots on one day, from 0
    template_id: UUID


@dataclass(frozen=True)
class Placed:
    """A slot on its date: planned, or left out with the reason."""

    slot: Slot
    on: date
    left_out: LeftOut | None = None


def week_one(starts_on: date) -> date:
    """The Monday of the start date's week."""
    return starts_on - timedelta(days=starts_on.weekday())


def slot_date(starts_on: date, week: int, weekday: int) -> date:
    return week_one(starts_on) + timedelta(days=(week - 1) * 7 + weekday - 1)


def place(
    slots: Sequence[Slot],
    starts_on: date,
    off_days: Collection[date] = (),
    live_templates: Collection[UUID] | None = None,
) -> list[Placed]:
    """Every slot on its date, by date then position, each planned or left out.

    `live_templates`, when given, are the templates that still exist; a slot
    naming another is left out, since there is nothing to copy.
    """
    placed = []
    for slot in slots:
        on = slot_date(starts_on, slot.week, slot.weekday)
        reason: LeftOut | None = None
        if on < starts_on:
            reason = "before_start"
        elif on in off_days:
            reason = "off_day"
        elif live_templates is not None and slot.template_id not in live_templates:
            reason = "template_removed"
        placed.append(Placed(slot, on, reason))
    return sorted(placed, key=lambda p: (p.on, p.slot.position))


def planned_id(run_id: UUID, slot: Slot) -> UUID:
    """The ID of the plan item a run makes from a slot, so a repeat makes none."""
    return uuid.uuid5(run_id, f"{slot.week}/{slot.weekday}/{slot.position}")
