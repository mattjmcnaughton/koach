"""Programs and "this and later weeks" (T48): the person's, from the browser.

Agents reach the same services through the tool catalog
(services/tools/programs.py). Starting a program and changing later weeks are
a preview, then a confirm with its basis (TDD R2 5.7).
"""

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Response

from koach.dependencies import CurrentUserDep, Sessions
from koach.dtos.programs import (
    LaterWeeksEditedOut,
    LaterWeeksIn,
    LaterWeeksOut,
    LeftOutOut,
    ProgramEdit,
    ProgramIn,
    ProgramOut,
    ProgramRunIn,
    ProgramRunOut,
    ProgramsOut,
    SlotOut,
    StartPreviewOut,
)
from koach.dtos.programs import SlotIn as SlotDto
from koach.middleware import request_id
from koach.routers.plans import plan_item_out
from koach.routers.templates import exercises_in
from koach.services import programs
from koach.services.auth import CurrentUser
from koach.services.programs import SlotIn
from koach.services.unit_of_work import Actor

router = APIRouter(prefix="/api", tags=["programs"])


def _person(user: CurrentUser) -> Actor:
    return Actor(
        user_id=user.user_id,
        source="person",
        interface="web",
        request_id=request_id.get(),
    )


def program_out(view: programs.ProgramView) -> ProgramOut:
    p = view.program
    return ProgramOut(
        id=p.id,
        name=p.name,
        system_id=p.system_id,
        weeks=p.weeks,
        created_at=p.created_at,
        slots=[
            SlotOut(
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


def _slots(given: list[SlotDto]) -> list[SlotIn]:
    return [SlotIn(s.week, s.weekday, s.template_id) for s in given]


@router.get("/programs")
async def read_programs(
    user: CurrentUserDep, sessions: Sessions, response: Response
) -> ProgramsOut:
    """The User's programs by name, each with its slots."""
    response.headers["Cache-Control"] = "no-store"
    found = await programs.list_programs(sessions, user.user_id)
    return ProgramsOut(programs=[program_out(v) for v in found])


@router.get("/programs/{program_id}")
async def read_program(
    program_id: UUID, user: CurrentUserDep, sessions: Sessions, response: Response
) -> ProgramOut:
    response.headers["Cache-Control"] = "no-store"
    return program_out(await programs.get_program(sessions, user.user_id, program_id))


@router.post("/programs")
async def create_program(
    body: ProgramIn, user: CurrentUserDep, sessions: Sessions
) -> ProgramOut:
    """Create a program with its whole slot list (PROP-1)."""
    return program_out(
        await programs.create_program(
            sessions,
            _person(user),
            program_id=body.id,
            name=body.name,
            weeks=body.weeks,
            system_id=body.system_id,
            slots=_slots(body.slots),
        )
    )


@router.patch("/programs/{program_id}")
async def edit_program(
    program_id: UUID, body: ProgramEdit, user: CurrentUserDep, sessions: Sessions
) -> ProgramOut:
    """Set what is given; `slots` replaces the list. Planned workouts stay (1.7)."""
    return program_out(
        await programs.edit_program(
            sessions,
            _person(user),
            program_id,
            name=body.name,
            system_id=body.system_id
            if "system_id" in body.model_fields_set
            else programs.KEEP,
            weeks=body.weeks,
            slots=None if body.slots is None else _slots(body.slots),
        )
    )


@router.delete("/programs/{program_id}", status_code=204)
async def remove_program(
    program_id: UUID, user: CurrentUserDep, sessions: Sessions
) -> None:
    """Take the program out of the list; the workouts it planned stay (Q17)."""
    await programs.remove_program(sessions, _person(user), program_id)


@router.get("/programs/{program_id}/start-preview")
async def preview_program_start(
    program_id: UUID,
    starts_on: date,
    user: CurrentUserDep,
    sessions: Sessions,
    response: Response,
) -> StartPreviewOut:
    """What starting the program on `starts_on` would plan, and what it leaves out."""
    response.headers["Cache-Control"] = "no-store"
    found = await programs.preview_start(sessions, user.user_id, program_id, starts_on)
    return StartPreviewOut(
        program_id=found.program.id,
        starts_on=found.starts_on,
        lines=list(found.plans.lines),
        count=found.plans.count,
        basis=list(found.plans.basis),
        left_out=[
            LeftOutOut(
                on_date=p.on,
                week=p.slot.week,
                template_name=found.template_names[p.slot.template_id],
                reason=reason,
            )
            for p, reason in found.left_out
        ],
    )


@router.post("/program-runs")
async def start_program(
    body: ProgramRunIn, user: CurrentUserDep, sessions: Sessions
) -> ProgramRunOut:
    """Start a program, planning each slot its preview listed; a repeat plans none."""
    started = await programs.start_program(
        sessions,
        _person(user),
        run_id=body.id,
        program_id=body.program_id,
        starts_on=body.starts_on,
        slots=body.slots,
    )
    return ProgramRunOut(
        id=started.run.id,
        program_id=started.run.program_id,
        starts_on=started.run.starts_on,
        planned=[plan_item_out(p) for p in started.plans],
    )


@router.get("/planned-workouts/{plan_item_id}/later-weeks")
async def preview_later_weeks(
    plan_item_id: UUID, user: CurrentUserDep, sessions: Sessions, response: Response
) -> LaterWeeksOut:
    """The run's unrecorded workouts of this template from this week on (PROP-2)."""
    response.headers["Cache-Control"] = "no-store"
    found = await programs.preview_later_weeks(sessions, user.user_id, plan_item_id)
    return LaterWeeksOut(
        plan_item_id=found.plan_item_id,
        lines=list(found.plans.lines),
        count=found.plans.count,
        basis=list(found.plans.basis),
    )


@router.put("/planned-workouts/{plan_item_id}/later-weeks")
async def edit_later_weeks(
    plan_item_id: UUID, body: LaterWeeksIn, user: CurrentUserDep, sessions: Sessions
) -> LaterWeeksEditedOut:
    """Replace each listed workout's whole list, all or none (D3, 1.2)."""
    changed = await programs.edit_later_weeks(
        sessions,
        _person(user),
        plan_item_id,
        exercises=exercises_in(body.exercises),
        planned_workout_ids=body.planned_workout_ids,
    )
    return LaterWeeksEditedOut(plan_items=[plan_item_out(p) for p in changed])
