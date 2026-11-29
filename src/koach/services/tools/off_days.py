"""Catalog tools for off days (T42, ADR 0008, TDD R2 5.2 and 5.7).

One tool per API operation, each calling the service that operation calls, so
an agent reads, previews, sets and clears off days as the person can. To set
one on a date with plans, it first calls `preview_off_day` and passes the
`basis` it read as `remove_plan_item_ids`, so it cannot remove a plan item it
did not name: a different list is `409 changed_since_listed`. In an offer it
may leave the list out: drafting fills in what the preview lists then, on top
of the offer's earlier writes, and Apply checks it again (D39). Left out
anywhere else, it removes nothing.

Writes go through `call_tool`, so the agent mode applies (Read only refuses
them) and the audit log names the agent. A preview's lines are workout names
the person wrote, so they reach the model as `UntrustedText` (constitution
4.3). A tool call's `result` keeps references only.
"""

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field

from koach.models.off_days import OffDay
from koach.services import off_days
from koach.services.confirmations import Preview, basis_for
from koach.services.tools import (
    CatalogTool,
    ToolCallContext,
    ToolInput,
    ToolInputError,
    ToolOutcome,
    UntrustedText,
)
from koach.services.tools.entries import MAX_SPAN


class OffDayReply(BaseModel):
    on_date: date
    set_at: datetime


def _off_day(row: OffDay) -> OffDayReply:
    return OffDayReply(on_date=row.on_date, set_at=row.created_at)


class ReadOffDaysIn(ToolInput):
    """Off days dated `start` to `end` inclusive, at most a year apart."""

    start: date
    end: date


class OffDaysReply(BaseModel):
    off_days: list[OffDayReply]


async def _read_off_days(context: ToolCallContext, body: ReadOffDaysIn) -> ToolOutcome:
    if body.end < body.start or body.end - body.start > MAX_SPAN:
        raise ToolInputError("end is on or after start, at most a year later.")
    found = await off_days.read_off_days(
        context.sessions, context.actor.user_id, body.start, body.end
    )
    return ToolOutcome(
        reply=OffDaysReply(off_days=[_off_day(o) for o in found]),
        result={
            "read": "off_days",
            "from": body.start.isoformat(),
            "to": body.end.isoformat(),
        },
    )


class OffDayDateIn(ToolInput):
    on_date: date


class OffDayPreviewReply(BaseModel):
    on_date: date
    off_day: OffDayReply | None
    lines: list[UntrustedText]
    count: int
    basis: list[UUID]


async def _preview_off_day(context: ToolCallContext, body: OffDayDateIn) -> ToolOutcome:
    found = await off_days.preview_off_day(
        context.sessions, context.actor.user_id, body.on_date
    )
    return ToolOutcome(
        reply=OffDayPreviewReply(
            on_date=found.on_date,
            off_day=None if found.off_day is None else _off_day(found.off_day),
            lines=list(found.removes.lines),
            count=found.removes.count,
            basis=list(found.removes.basis),
        ),
        result={"read": "off_day_preview", "on_date": body.on_date.isoformat()},
    )


class SetOffDayIn(ToolInput):
    """`remove_plan_item_ids` is the `basis` preview_off_day returned."""

    on_date: date
    remove_plan_item_ids: list[UUID] | None = Field(default=None, max_length=200)


async def _set_off_day(context: ToolCallContext, body: SetOffDayIn) -> ToolOutcome:
    async def preview() -> Preview:
        found = await off_days.preview_off_day(
            context.sessions, context.actor.user_id, body.on_date
        )
        return found.removes

    listed = await basis_for(
        body.remove_plan_item_ids, preview, drafting=context.drafting
    )
    if listed is None:
        listed = []
    row, removed = await off_days.set_off_day(
        context.sessions, context.actor, body.on_date, remove_plan_item_ids=listed
    )
    return ToolOutcome(
        reply=_off_day(row),
        result={
            "off_day": row.on_date.isoformat(),
            "removed": [str(i) for i in removed],
        },
        resolved=(
            None
            if body.remove_plan_item_ids is not None
            else {"remove_plan_item_ids": list(listed)}
        ),
    )


class ClearedReply(BaseModel):
    on_date: date
    cleared: bool


async def _clear_off_day(context: ToolCallContext, body: OffDayDateIn) -> ToolOutcome:
    await off_days.clear_off_day(context.sessions, context.actor, body.on_date)
    return ToolOutcome(
        reply=ClearedReply(on_date=body.on_date, cleared=True),
        result={"cleared": body.on_date.isoformat(), "kind": "off_day"},
    )


OFF_DAY_TOOLS: tuple[CatalogTool, ...] = (
    CatalogTool(
        name="read_off_days",
        description=(
            "The person's off days dated start to end. On an off day day habits "
            "read off and aren't judged, and nothing can be planned; week habits "
            "count what is recorded, against an unchanged target."
        ),
        operation="GET /api/off-days",
        input=ReadOffDaysIn,
        run=_read_off_days,
        writes=False,
    ),
    CatalogTool(
        name="preview_off_day",
        description=(
            "What making a date an off day would remove: its plan items without "
            "an outcome, planned rest included, one line each, and their IDs as "
            "`basis`. Plan items with outcomes stay. Call it before set_off_day "
            "and tell the person what it lists."
        ),
        operation="GET /api/off-days/{on_date}/preview",
        input=OffDayDateIn,
        run=_preview_off_day,
        writes=False,
    ),
    CatalogTool(
        name="set_off_day",
        description=(
            "Make a date an off day when the person asks, passing the `basis` "
            "preview_off_day returned as remove_plan_item_ids; those plan items "
            "are removed. In an offer, leave it out to remove what the preview "
            "lists then. If the date's plans changed since, it is refused with "
            "changed_since_listed: preview again and tell the person. Setting a "
            "date already off changes nothing."
        ),
        operation="PUT /api/off-days/{on_date}",
        input=SetOffDayIn,
        run=_set_off_day,
        writes=True,
        # It removes the plan items it names.
        deletes=True,
    ),
    CatalogTool(
        name="clear_off_day",
        description=(
            "Make an off day an ordinary date again when the person asks. Plan "
            "items removed when it was set don't come back."
        ),
        operation="DELETE /api/off-days/{on_date}",
        input=OffDayDateIn,
        run=_clear_off_day,
        writes=True,
        deletes=True,
    ),
)
