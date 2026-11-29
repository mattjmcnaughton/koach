"""Progress tools: one per progress API operation (T17, ADR 0008, D22).

`read_progress` is a read, so the agent mode allows it in every mode. Its
reply is the API's response, which holds IDs, dates, numbers and states and
no free text; its tool call's `result` keeps only the season and the date.
"""

from datetime import date

from pydantic import BaseModel

from koach.dtos.progress import ProgressOut, progress_out
from koach.services import progress
from koach.services.tools import CatalogTool, ToolCallContext, ToolInput, ToolOutcome


class ReadProgressIn(ToolInput):
    # A day of the periods to read; today when left out.
    on: date | None = None


class ProgressReply(BaseModel):
    progress: ProgressOut


async def _read_progress(context: ToolCallContext, body: ReadProgressIn) -> ToolOutcome:
    view = await progress.read_progress(
        context.sessions, context.actor.user_id, body.on
    )
    return ToolOutcome(
        ProgressReply(progress=progress_out(view)),
        {
            "season_id": None if view.season_id is None else str(view.season_id),
            "on": view.on.isoformat(),
        },
    )


READ_PROGRESS = CatalogTool(
    name="read_progress",
    description=(
        "Each current-season habit's progress for the day or week holding `on`, "
        "with its recent record: the last 7 days or 4 weeks, one mark each. A "
        "null value is not recorded, never 0; incomplete means a matching entry "
        "lacks the value, and `gaps` says what. Read habits' titles with "
        "read_current_season."
    ),
    operation="GET /api/progress",
    input=ReadProgressIn,
    run=_read_progress,
    writes=False,
)

PROGRESS_TOOLS = (READ_PROGRESS,)
