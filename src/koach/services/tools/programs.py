"""Catalog tools for programs and "this and later weeks" (T48, ADR 0008, TDD R2 5.5).

One tool per API operation, each calling the service that operation calls, so
an agent reads, creates, edits, removes and starts programs, and changes a
program's later weeks, as the person can. Starting and later weeks are a
preview, then a confirm that passes the preview's `basis` back (5.7), so an
agent cannot plan or change a workout it was not shown.

In an offer (Ask first, or `offer_changes`), `start_program` and
`edit_later_weeks` may leave out their basis: the program may be one the same
offer creates, so there is no preview to read yet. Drafting fills in what its
dry run's preview lists (`confirmations.basis_for`, D39), and Apply refuses
with `changed_since_listed` if that differs by then. Outside an offer a left
out basis is refused: preview first.

Writes go through `call_tool`, so the agent mode applies (Read only refuses
them) and the audit log names the agent. Names the person wrote reach the
model as `UntrustedText` (constitution 4.3). A tool call's `result` keeps
references only.
"""

from datetime import date
from uuid import UUID

from pydantic import BaseModel, Field

from koach.domain.programs import MAX_SLOTS, MAX_WEEKS, LeftOut
from koach.services import programs
from koach.services.confirmations import Preview, basis_for
from koach.services.programs import SlotIn
from koach.services.tools import (
    CatalogTool,
    ToolCallContext,
    ToolInput,
    ToolInputError,
    ToolOutcome,
    UntrustedText,
)
from koach.services.tools.plans import PlanItemReply, _plan
from koach.services.tools.templates import ExerciseTargetsArg, exercise_targets

# --- shared shapes ------------------------------------------------------------


class SlotArg(ToolInput):
    """A template on a weekday (1 = Monday) of a week; a day keeps its order."""

    week: int = Field(ge=1, le=MAX_WEEKS)
    weekday: int = Field(ge=1, le=7)
    template_id: UUID


class SlotReply(BaseModel):
    id: UUID
    week: int
    weekday: int
    position: int
    template_id: UUID
    template_name: UntrustedText
    template_removed: bool


class ProgramReply(BaseModel):
    id: UUID
    name: UntrustedText
    system_id: UUID | None
    weeks: int
    slots: list[SlotReply]


def program_reply(view: programs.ProgramView) -> ProgramReply:
    p = view.program
    return ProgramReply(
        id=p.id,
        name=p.name,
        system_id=p.system_id,
        weeks=p.weeks,
        slots=[
            SlotReply(
                id=s.row.id,
                week=s.row.week,
                weekday=s.row.weekday,
                position=s.row.position,
                template_id=s.row.template_id,
                template_name=s.template_name,
                template_removed=not s.template_live,
            )
            for s in view.slots
        ],
    )


def _slots(given: list[SlotArg]) -> list[SlotIn]:
    return [SlotIn(s.week, s.weekday, s.template_id) for s in given]


def _written(view: programs.ProgramView) -> ToolOutcome:
    return ToolOutcome(
        reply=program_reply(view), result={"program_id": str(view.program.id)}
    )


# --- reads --------------------------------------------------------------------


class ReadProgramsIn(ToolInput):
    pass


class ProgramsReply(BaseModel):
    programs: list[ProgramReply]


async def _read_programs(context: ToolCallContext, _: ReadProgramsIn) -> ToolOutcome:
    found = await programs.list_programs(context.sessions, context.actor.user_id)
    return ToolOutcome(
        reply=ProgramsReply(programs=[program_reply(v) for v in found]),
        result={"read": "programs"},
    )


class ProgramIn(ToolInput):
    program_id: UUID


async def _read_program(context: ToolCallContext, body: ProgramIn) -> ToolOutcome:
    found = await programs.get_program(
        context.sessions, context.actor.user_id, body.program_id
    )
    return ToolOutcome(
        reply=program_reply(found),
        result={"read": "program", "program_id": str(body.program_id)},
    )


# --- writing a program --------------------------------------------------------


class CreateProgramIn(ToolInput):
    name: str = Field(min_length=1, max_length=80)
    weeks: int = Field(ge=1, le=MAX_WEEKS)
    system_id: UUID | None = None
    slots: list[SlotArg] = Field(min_length=1, max_length=MAX_SLOTS)


async def _create_program(
    context: ToolCallContext, body: CreateProgramIn
) -> ToolOutcome:
    return _written(
        await programs.create_program(
            context.sessions,
            context.actor,
            program_id=context.derived_id(),
            name=body.name,
            weeks=body.weeks,
            system_id=body.system_id,
            slots=_slots(body.slots),
        )
    )


class EditProgramIn(ToolInput):
    """Set what is given; `slots`, when given, replaces the whole list."""

    program_id: UUID
    name: str | None = Field(default=None, min_length=1, max_length=80)
    system_id: UUID | None = None
    weeks: int | None = Field(default=None, ge=1, le=MAX_WEEKS)
    slots: list[SlotArg] | None = Field(default=None, max_length=MAX_SLOTS)


async def _edit_program(context: ToolCallContext, body: EditProgramIn) -> ToolOutcome:
    given = body.model_fields_set
    for name in ("name", "weeks", "slots"):
        if name in given and getattr(body, name) is None:
            raise ToolInputError(f"{name} can't be null.")
    return _written(
        await programs.edit_program(
            context.sessions,
            context.actor,
            body.program_id,
            name=body.name,
            system_id=body.system_id if "system_id" in given else programs.KEEP,
            weeks=body.weeks,
            slots=None if body.slots is None else _slots(body.slots),
        )
    )


class RemovedReply(BaseModel):
    program_id: UUID
    removed: bool


async def _remove_program(context: ToolCallContext, body: ProgramIn) -> ToolOutcome:
    await programs.remove_program(context.sessions, context.actor, body.program_id)
    return ToolOutcome(
        reply=RemovedReply(program_id=body.program_id, removed=True),
        result={"removed": str(body.program_id), "kind": "program"},
    )


# --- starting -----------------------------------------------------------------


class PreviewStartIn(ToolInput):
    program_id: UUID
    starts_on: date


class LeftOutReply(BaseModel):
    on_date: date
    week: int
    template_name: UntrustedText
    reason: LeftOut


class StartPreviewReply(BaseModel):
    program_id: UUID
    starts_on: date
    lines: list[UntrustedText]
    count: int
    basis: list[UUID]
    left_out: list[LeftOutReply]


def start_preview_reply(found: programs.StartPreview) -> StartPreviewReply:
    return StartPreviewReply(
        program_id=found.program.id,
        starts_on=found.starts_on,
        lines=list(found.plans.lines),
        count=found.plans.count,
        basis=list(found.plans.basis),
        left_out=[
            LeftOutReply(
                on_date=p.on,
                week=p.slot.week,
                template_name=found.template_names[p.slot.template_id],
                reason=reason,
            )
            for p, reason in found.left_out
        ],
    )


async def _preview_program_start(
    context: ToolCallContext, body: PreviewStartIn
) -> ToolOutcome:
    found = await programs.preview_start(
        context.sessions, context.actor.user_id, body.program_id, body.starts_on
    )
    return ToolOutcome(
        reply=start_preview_reply(found),
        result={
            "read": "program_start_preview",
            "program_id": str(body.program_id),
            "starts_on": body.starts_on.isoformat(),
        },
    )


class StartProgramIn(ToolInput):
    """`slots` is the `basis` preview_program_start returned; left out in an offer."""

    program_id: UUID
    starts_on: date
    slots: list[UUID] | None = Field(default=None, max_length=MAX_SLOTS)


class StartedReply(BaseModel):
    run_id: UUID
    program_id: UUID
    starts_on: date
    planned: list[PlanItemReply]


async def _start_program(context: ToolCallContext, body: StartProgramIn) -> ToolOutcome:
    async def preview() -> Preview:
        found = await programs.preview_start(
            context.sessions, context.actor.user_id, body.program_id, body.starts_on
        )
        return found.plans

    slots = await basis_for(body.slots, preview, drafting=context.drafting)
    if slots is None:
        raise ToolInputError(
            "slots is left out only in an offer; call preview_program_start and"
            " pass its basis."
        )
    started = await programs.start_program(
        context.sessions,
        context.actor,
        run_id=context.derived_id(),
        program_id=body.program_id,
        starts_on=body.starts_on,
        slots=slots,
    )
    return ToolOutcome(
        reply=StartedReply(
            run_id=started.run.id,
            program_id=started.run.program_id,
            starts_on=started.run.starts_on,
            planned=[_plan(p) for p in started.plans],
        ),
        result={
            "program_run_id": str(started.run.id),
            "slots": [str(s) for s in slots],
            "planned": len(started.plans),
        },
        resolved=None if body.slots is not None else {"slots": list(slots)},
    )


# --- this and later weeks -----------------------------------------------------


class LaterWeeksIn(ToolInput):
    plan_item_id: UUID


class LaterWeeksReply(BaseModel):
    plan_item_id: UUID
    lines: list[UntrustedText]
    count: int
    basis: list[UUID]


async def _preview_later_weeks(
    context: ToolCallContext, body: LaterWeeksIn
) -> ToolOutcome:
    found = await programs.preview_later_weeks(
        context.sessions, context.actor.user_id, body.plan_item_id
    )
    return ToolOutcome(
        reply=LaterWeeksReply(
            plan_item_id=found.plan_item_id,
            lines=list(found.plans.lines),
            count=found.plans.count,
            basis=list(found.plans.basis),
        ),
        result={"read": "later_weeks", "plan_item_id": str(body.plan_item_id)},
    )


class EditLaterWeeksIn(ToolInput):
    """`planned_workout_ids` is the `basis` preview_later_weeks returned; left out
    in an offer."""

    plan_item_id: UUID
    exercises: list[ExerciseTargetsArg] = Field(max_length=50)
    planned_workout_ids: list[UUID] | None = Field(
        default=None, min_length=1, max_length=MAX_SLOTS
    )


class EditedLaterWeeksReply(BaseModel):
    plan_items: list[PlanItemReply]


async def _edit_later_weeks(
    context: ToolCallContext, body: EditLaterWeeksIn
) -> ToolOutcome:
    async def preview() -> Preview:
        found = await programs.preview_later_weeks(
            context.sessions, context.actor.user_id, body.plan_item_id
        )
        return found.plans

    listed = await basis_for(
        body.planned_workout_ids, preview, drafting=context.drafting
    )
    if listed is None:
        raise ToolInputError(
            "planned_workout_ids is left out only in an offer; call"
            " preview_later_weeks and pass its basis."
        )
    if not listed:
        # Left out, and the preview lists none: nothing to offer, and an empty
        # list would never pass this input's own check at Apply.
        raise ToolInputError("preview_later_weeks lists no workouts to change.")
    changed = await programs.edit_later_weeks(
        context.sessions,
        context.actor,
        body.plan_item_id,
        exercises=exercise_targets(body.exercises),
        planned_workout_ids=listed,
    )
    return ToolOutcome(
        reply=EditedLaterWeeksReply(plan_items=[_plan(p) for p in changed]),
        result={"changed": [str(p.item.id) for p in changed]},
        resolved=(
            None
            if body.planned_workout_ids is not None
            else {"planned_workout_ids": list(listed)}
        ),
    )


PROGRAM_TOOLS: tuple[CatalogTool, ...] = (
    CatalogTool(
        name="read_programs",
        description=(
            "The person's programs: each a sequence of workout templates by week "
            "and weekday (1 = Monday), with its slots in order."
        ),
        operation="GET /api/programs",
        input=ReadProgramsIn,
        run=_read_programs,
        writes=False,
    ),
    CatalogTool(
        name="read_program",
        description="One program with its slots.",
        operation="GET /api/programs/{program_id}",
        input=ProgramIn,
        run=_read_program,
        writes=False,
    ),
    CatalogTool(
        name="create_program",
        description=(
            "Create a program: a name, its weeks (1 to 52), optionally the "
            "system it runs in, and its slots, each a template on a weekday "
            "(1 = Monday) of a week. Use template IDs from list_templates, or "
            "created_id of a create_template in the same offer. Creating it "
            "plans nothing: start it with start_program."
        ),
        operation="POST /api/programs",
        input=CreateProgramIn,
        run=_create_program,
        writes=True,
        creates=True,
    ),
    CatalogTool(
        name="edit_program",
        description=(
            "Change a program as the person asked. `slots` replaces the whole "
            "slot list. Workouts already planned from it don't change; to change "
            "those, use edit_later_weeks or revise_planned_workout."
        ),
        operation="PATCH /api/programs/{program_id}",
        input=EditProgramIn,
        run=_edit_program,
        writes=True,
    ),
    CatalogTool(
        name="remove_program",
        description=(
            "Remove a program the person asked you to remove. The workouts it "
            "planned stay, still marked with the program and week."
        ),
        operation="DELETE /api/programs/{program_id}",
        input=ProgramIn,
        run=_remove_program,
        writes=True,
        deletes=True,
    ),
    CatalogTool(
        name="preview_program_start",
        description=(
            "What starting a program on a date would plan: one line per "
            "workout, their slot IDs as `basis`, and the slots left out: week 1 "
            "is the start date's Monday-to-Sunday week, so its slots before the "
            "start are left out, and so are slots on an off day. Tell the person "
            "what it lists before start_program."
        ),
        operation="GET /api/programs/{program_id}/start-preview",
        input=PreviewStartIn,
        run=_preview_program_start,
        writes=False,
    ),
    CatalogTool(
        name="start_program",
        description=(
            "Start a program on a date, planning each workout its preview "
            "listed: pass preview_program_start's `basis` as slots. In an offer, "
            "such as a first program whose templates and program the same offer "
            "creates, leave out slots: Koach fills in what the preview lists then. "
            "If the list changed since, it is refused with changed_since_listed: "
            "preview again."
        ),
        operation="POST /api/program-runs",
        input=StartProgramIn,
        run=_start_program,
        writes=True,
        creates=True,
    ),
    CatalogTool(
        name="preview_later_weeks",
        description=(
            "For a planned workout a program run made: the run's workouts of the "
            "same template from its week on that have no outcome, that workout "
            "first, with their IDs as `basis`. Not in a program is "
            "not_in_program."
        ),
        operation="GET /api/planned-workouts/{plan_item_id}/later-weeks",
        input=LaterWeeksIn,
        run=_preview_later_weeks,
        writes=False,
    ),
    CatalogTool(
        name="edit_later_weeks",
        description=(
            'Change a program workout for "this and later weeks": `exercises` '
            "replaces the whole exercise and set list of each workout "
            "preview_later_weeks listed; pass its `basis` as "
            "planned_workout_ids, or leave it out in an offer. If one gained an "
            "outcome since, nothing changes and it is refused with "
            "changed_since_listed."
        ),
        operation="PUT /api/planned-workouts/{plan_item_id}/later-weeks",
        input=EditLaterWeeksIn,
        run=_edit_later_weeks,
        writes=True,
    ),
)
