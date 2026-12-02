"""The weekly review tool: one per API operation (T77, ADR 0008).

`read_weekly_review` is a read, so every agent mode allows it. Its reply is
the API's response, which holds IDs, dates, names, numbers and states; its
tool call's `result` keeps only the week.
"""

from datetime import date

from pydantic import BaseModel

from koach.dtos.weekly_review import WeeklyReviewOut, weekly_review_out
from koach.services import weekly_review
from koach.services.tools import CatalogTool, ToolCallContext, ToolInput, ToolOutcome


class ReadWeeklyReviewIn(ToolInput):
    # A day of the week to review; this week when left out.
    week: date | None = None


class WeeklyReviewReply(BaseModel):
    review: WeeklyReviewOut


async def _read(context: ToolCallContext, body: ReadWeeklyReviewIn) -> ToolOutcome:
    review = await weekly_review.read_weekly_review(
        context.sessions, context.actor.user_id, body.week
    )
    return ToolOutcome(
        WeeklyReviewReply(review=weekly_review_out(review)),
        {"start": review.start.isoformat(), "end": review.end.isoformat()},
    )


READ_WEEKLY_REVIEW = CatalogTool(
    name="read_weekly_review",
    description=(
        "The Monday-to-Sunday week holding `week` (this week by default): each "
        "day's plan items with their state (an outcome, or unrecorded once "
        "past, never skipped) and the working sets a fulfilling session missed; "
        "each finished session with its goals; the goals each session served "
        "and those nothing served; each habit's hits by the streak rule (off "
        "days and the period in progress aren't judged); and sessions whose "
        "goals are undecided or No goal. Read only: change things with the "
        "usual tools."
    ),
    operation="GET /api/weekly-review",
    input=ReadWeeklyReviewIn,
    run=_read,
    writes=False,
)

WEEKLY_REVIEW_TOOLS = (READ_WEEKLY_REVIEW,)
