"""Calorie target tools: read the calculation, and adopt it (T44, ADR 0008, AGT-12).

`read_calorie_target` returns each input and step, so the agent shows the
calculation as You does; `adopt_calorie_target` is `POST
/api/calorie-target/adopt`, for when the person asks, as the agent mode allows.
"""

from uuid import UUID

from koach.dtos.calorie_target import AdoptedOut, calorie_target_out
from koach.dtos.seasons import TargetOut
from koach.services.calorie_target import adopt_calorie_target, read_calorie_target
from koach.services.tools import CatalogTool, ToolCallContext, ToolInput, ToolOutcome


class ReadCalorieTargetIn(ToolInput):
    pass


async def _read(context: ToolCallContext, _: ReadCalorieTargetIn) -> ToolOutcome:
    view = await read_calorie_target(context.sessions, context.actor.user_id)
    return ToolOutcome(
        reply=calorie_target_out(view), result={"read": "calorie_target"}
    )


class AdoptCalorieTargetIn(ToolInput):
    habit_id: UUID


async def _adopt(context: ToolCallContext, body: AdoptCalorieTargetIn) -> ToolOutcome:
    written, view = await adopt_calorie_target(
        context.sessions, context.actor, body.habit_id
    )
    return ToolOutcome(
        reply=AdoptedOut(
            target=TargetOut.model_validate(written),
            calorie_target=calorie_target_out(view),
        ),
        result={
            "habit_id": str(body.habit_id),
            "effective_from": written.effective_from.isoformat(),
        },
    )


CALORIE_TARGET_TOOLS: tuple[CatalogTool, ...] = (
    CatalogTool(
        name="read_calorie_target",
        description=(
            "Today's maintenance calories and suggested calorie target, with "
            "every input (age, sex, height, latest weight, activity factor, "
            "calorie aim) and step, so you can show the calculation. When "
            "`missing` names an input, say its line and estimate nothing. Also "
            "lists the calorie habits the target can be adopted into."
        ),
        operation="GET /api/calorie-target",
        input=ReadCalorieTargetIn,
        run=_read,
        writes=False,
    ),
    CatalogTool(
        name="adopt_calorie_target",
        description=(
            "Only when the person asks: set a calorie habit's target from today "
            "to the suggested calorie target, worked out again by Koach. "
            "habit_id is one of read_calorie_target's habits; with several, ask "
            "which. Earlier days keep their target."
        ),
        operation="POST /api/calorie-target/adopt",
        input=AdoptCalorieTargetIn,
        run=_adopt,
        writes=True,
    ),
)
