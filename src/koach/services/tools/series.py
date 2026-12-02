"""The chart series tool: one per API operation (T87, ADR 0008).

`read_series` is a read, so every agent mode allows it. Its reply is the
API's response: dates, numbers and IDs, worked out from the log. Its tool
call's `result` keeps only the query.

`show_chart` (T86) is the same read, shown: its tool call keeps the whole
series as its reply, which the chat draws as a chart card, so a replayed
Turn shows the chart as it was that day. It takes a query, never values, so
the agent can't draw a number the log doesn't hold (plan 4.6). Over MCP it
returns the series, for an outside agent to draw.
"""

from pydantic import BaseModel

from koach.dtos.series import SeriesOut, SeriesQueryIn, series_out
from koach.services import series
from koach.services.tools import CatalogTool, ToolCallContext, ToolInput, ToolOutcome


class ReadSeriesIn(SeriesQueryIn, ToolInput):
    pass


class SeriesReply(BaseModel):
    series: SeriesOut


async def _read(context: ToolCallContext, body: ReadSeriesIn) -> ToolOutcome:
    found = await series.read_series(
        context.sessions, context.actor.user_id, body.query()
    )
    return ToolOutcome(
        SeriesReply(series=series_out(found)),
        {
            "kind": found.kind,
            "start": found.start.isoformat(),
            "end": found.end.isoformat(),
        },
    )


READ_SERIES = CatalogTool(
    name="read_series",
    description=(
        "A time series worked out from the log, as the app's charts draw it: "
        "a goal's reading (from its start date, with its threshold; a best "
        "time as its pace), an exercise's best set or estimated one-rep max, "
        "run pace over a distance, body weight, a nutrient a day, a habit's "
        "hits a week with its streak (off days skipped), or sessions a week. "
        "Values are metric in `unit`. A day with no reading has no point: it "
        "is unknown, never 0. Only finished sessions count."
    ),
    operation="GET /api/series",
    input=ReadSeriesIn,
    run=_read,
    writes=False,
)

SHOW_CHART = CatalogTool(
    name="show_chart",
    description=(
        "Show the person a chart under your reply, drawn from the log. Give "
        "what to chart, as for read_series, never values: the server reads "
        "the series and the chat draws it, kept as it was today. Returns the "
        "series, so you can say in words what it shows. Call it once per "
        "chart, only when a chart helps."
    ),
    # The same input and read as read_series: what to chart, never values.
    operation="GET /api/series",
    input=ReadSeriesIn,
    run=_read,
    writes=False,
)

SERIES_TOOLS = (READ_SERIES, SHOW_CHART)
