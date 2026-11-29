"""Reflection tools: one per reflections API operation (T45, ADR 0008).

An agent can record and edit any reflection, the person's too, as the agent
mode allows: each write runs through the catalog's write wrapper, so Read only
refuses it and Ask first drafts it. Reading, listing and deleting one are the
entry tools `read_entry`, `list_entries` and `delete_entry`. A reflection an
agent records has the agent as its source; an edit keeps the entry's source,
and the audit log names the agent (constitution 1.4).

An agent marks the ratings it estimated from the person's words, and its
write never clears a mark (1.5, D10). The note is the person's words, returned
as untrusted data (4.3).
"""

from datetime import date, time
from uuid import UUID

from pydantic import Field

from koach.dtos.reflections import ReflectionEdit, ReflectionValues
from koach.models.reflections import Rating
from koach.services import reflections
from koach.services.tools import CatalogTool, ToolCallContext, ToolInput, ToolOutcome
from koach.services.tools.entries import entry_outcome


class RecordReflectionIn(ToolInput, ReflectionValues):
    """Only `local_date` is needed; leave out what the person didn't say."""

    local_date: date
    local_time: time | None = None
    # The ratings you worked out from their words rather than were told.
    estimated: list[Rating] = Field(default_factory=list)


async def _record(context: ToolCallContext, body: RecordReflectionIn) -> ToolOutcome:
    recorded = await reflections.record_reflection(
        context.sessions,
        context.actor,
        # The same Turn and position always record the same entry (5.7).
        entry_id=context.derived_id(),
        local_date=body.local_date,
        local_time=body.local_time,
        values=body.values(),
        estimated=body.estimated,
    )
    return entry_outcome(recorded)


class EditReflectionIn(ToolInput, ReflectionEdit):
    """Set the fields given; one left out keeps its value, `null` clears it."""

    entry_id: UUID
    estimated: list[Rating] = Field(default_factory=list)


async def _edit(context: ToolCallContext, body: EditReflectionIn) -> ToolOutcome:
    recorded = await reflections.edit_reflection(
        context.sessions,
        context.actor,
        body.entry_id,
        changes=body.changes(),
        estimated=body.estimated,
    )
    return entry_outcome(recorded)


REFLECTION_TOOLS: tuple[CatalogTool, ...] = (
    CatalogTool(
        name="record_reflection",
        description=(
            "Record a reflection on the person's day when they ask: energy, mood, "
            "soreness, stress and sleep quality, each 1 (low) to 5 (high), and a "
            "note in their words. Only the date is needed: leave out every rating "
            "they didn't give, never a middling guess. A day may hold several."
        ),
        operation="POST /api/reflections",
        input=RecordReflectionIn,
        run=_record,
        writes=True,
        creates=True,
    ),
    CatalogTool(
        name="edit_reflection",
        description=(
            "Change a reflection's date, time, ratings or note as the person "
            "asked, whoever recorded it. `null` makes a rating unknown. An "
            "estimate mark stays: only the person clears one."
        ),
        operation="PATCH /api/reflections/{entry_id}",
        input=EditReflectionIn,
        run=_edit,
        writes=True,
    ),
)
