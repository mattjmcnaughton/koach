"""Programs and "this and later weeks" (T48, TDD R2 5.5 and 5.7, D29, PROP-1, PROP-2).

A program is a sequence of workout templates by week and weekday, and may run
in a system (SEA-2a). There is no program editor by hand (PRD section 2):
programs arrive as offers, and the person reads and starts them.

Every write is one transaction through `unit_of_work`, so it and its audit rows
commit together (ADR 0005). Repeat-safe (constitution 3.4):
- creating takes a client-chosen ID; the same ID with the same input returns
  the original, and with other input is a conflict;
- an edit replaces what it gives; `slots` replaces the whole slot list (D3),
  and the same list again changes nothing. An edit locks the program, so two
  edits run one after the other;
- removing soft-deletes the program and its slots and takes it out of the
  list; the workouts it planned stay, still marked with it (Q17 default);
- starting takes a client-chosen run ID, and each workout's ID is derived
  from the run and its slot, so a repeat plans nothing new.

Editing a program never touches workouts already planned from it (1.7).

**Starting** (5.7) is a preview, then a confirm. The preview lists each slot
on its date, week 1 being the start date's Monday-to-Sunday week: a slot
before the start date (Q10 default) or on an off day (Q11 default) is left out
and listed as such. Its `basis` is the slot IDs it would plan. The confirm
sends them back; in its transaction it takes each date's off-day lock, works
the preview out again, and refuses `409 changed_since_listed` when they
differ. Slot IDs come from the program and how many slots it has ever had,
so an edit since the preview always changes them.

**This and later weeks** (PROP-2) lists the unrecorded workouts of a run and
template from a planned workout's week on, that workout first, and replaces
each one's whole list in one transaction, after locking them and checking the
list again. One that gained an outcome since changes the list, so nothing
changes (constitution 1.2).

Agents do all of this as the person can, through the tool catalog
(services/tools/programs.py, ADR 0008); the agent mode applies there.
"""

import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.programs import (
    LeftOut,
    Placed,
    Slot,
    place,
    planned_id,
    slot_date,
)
from koach.errors import AppError, InvalidFieldError, NotFoundError
from koach.models.plans import PlanItem
from koach.models.programs import Program, ProgramRun, ProgramSlot
from koach.repositories.base import ConflictError
from koach.repositories.off_days import OffDayRepository
from koach.repositories.plans import (
    OutcomeRepository,
    PlanItemRepository,
    PlannedWorkoutRepository,
)
from koach.repositories.programs import (
    ProgramRepository,
    ProgramRunRepository,
    ProgramSlotRepository,
)
from koach.repositories.seasons import SystemRepository
from koach.repositories.templates import TemplateRepository
from koach.repositories.training import ExerciseRepository
from koach.services.confirmations import Preview, confirm
from koach.services.entries import KEEP, _Keep
from koach.services.plans import (
    NotAPlannedWorkoutError,
    Plan,
    plan_from_template,
    read_plans,
    replace_list,
)
from koach.services.templates import (
    ExerciseTargets,
    check_list,
)
from koach.services.unit_of_work import Actor, unit_of_work


@dataclass(frozen=True)
class SlotIn:
    """A slot as given; a day's slots are ordered as given."""

    week: int
    weekday: int
    template_id: UUID


@dataclass(frozen=True)
class SlotView:
    row: ProgramSlot
    template_name: str
    template_live: bool


@dataclass(frozen=True)
class ProgramView:
    program: Program
    slots: list[SlotView]


class NotInProgramError(AppError):
    status_code = 409
    code = "not_in_program"

    def __init__(self) -> None:
        super().__init__(
            "This workout wasn't planned by a program, so it has no later weeks."
        )


# --- reading ------------------------------------------------------------------


async def _views(
    session: AsyncSession, user_id: UUID, programs: Sequence[Program]
) -> list[ProgramView]:
    slots_repo = ProgramSlotRepository(session, user_id)
    slots = await slots_repo.for_programs([p.id for p in programs])
    names = await TemplateRepository(session, user_id).names(
        list({s.template_id for found in slots.values() for s in found})
    )
    return [
        ProgramView(p, [SlotView(s, *names[s.template_id]) for s in slots[p.id]])
        for p in programs
    ]


async def _view(session: AsyncSession, user_id: UUID, program_id: UUID) -> ProgramView:
    program = await ProgramRepository(session, user_id).get(program_id)
    if program is None:
        raise NotFoundError()
    return (await _views(session, user_id, [program]))[0]


async def list_programs(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID
) -> list[ProgramView]:
    """The User's live programs by name, each with its slots."""
    async with sessions() as session:
        programs = await ProgramRepository(session, user_id).all()
        return await _views(session, user_id, programs)


async def get_program(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, program_id: UUID
) -> ProgramView:
    async with sessions() as session:
        return await _view(session, user_id, program_id)


# --- writing a program --------------------------------------------------------


def _same_slots(saved: Sequence[ProgramSlot], given: Sequence[SlotIn]) -> bool:
    """Whether the saved list is the given one, a day's order included."""

    def keyed(rows):
        return [(r.week, r.weekday, r.template_id) for r in rows]

    ordered = sorted(enumerate(given), key=lambda p: (p[1].week, p[1].weekday, p[0]))
    return keyed(saved) == keyed(s for _, s in ordered)


async def _check(
    session: AsyncSession,
    user_id: UUID,
    *,
    weeks: int,
    system_id: UUID | None,
    slots: Sequence[SlotIn],
) -> None:
    if (
        system_id is not None
        and await SystemRepository(session, user_id).get(system_id) is None
    ):
        raise InvalidFieldError("system_id", "not a system of yours")
    templates = {t.id for t in await TemplateRepository(session, user_id).all()}
    for i, slot in enumerate(slots):
        if not 1 <= slot.week <= weeks:
            raise InvalidFieldError(f"slots.{i}.week", f"from 1 to {weeks}")
        if slot.template_id not in templates:
            raise InvalidFieldError(f"slots.{i}.template_id", "not a template of yours")


async def _write_slots(
    session: AsyncSession, user_id: UUID, program_id: UUID, given: Sequence[SlotIn]
) -> None:
    """Insert the whole slot list; IDs from the program and its slot count."""
    repo = ProgramSlotRepository(session, user_id)
    made = await repo.ever(program_id)
    positions: dict[tuple[int, int], int] = {}
    for offset, slot in enumerate(given):
        key = (slot.week, slot.weekday)
        positions[key] = positions.get(key, -1) + 1
        session.add(
            ProgramSlot(
                id=uuid.uuid5(program_id, f"slot/{made + offset}"),
                user_id=user_id,
                program_id=program_id,
                week=slot.week,
                weekday=slot.weekday,
                position=positions[key],
                template_id=slot.template_id,
            )
        )
    await session.flush()


def _name(name: str) -> str:
    if not name.strip():
        raise InvalidFieldError("name", "name the program")
    return name.strip()


async def create_program(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    *,
    program_id: UUID,
    name: str,
    weeks: int,
    slots: Sequence[SlotIn],
    system_id: UUID | None = None,
) -> ProgramView:
    """Create a program with its whole slot list (PROP-1)."""
    async with unit_of_work(actor, sessions) as session:
        programs = ProgramRepository(session, actor.user_id)
        if await programs.get(program_id) is None:  # a repeat isn't checked again
            await _check(
                session, actor.user_id, weeks=weeks, system_id=system_id, slots=slots
            )
        # A concurrent create of the same ID waits here for the original, so
        # its slots, already written, make this a repeat.
        await programs.create(
            program_id, name=_name(name), system_id=system_id, weeks=weeks
        )
        if not await ProgramSlotRepository(session, actor.user_id).ever(program_id):
            await _write_slots(session, actor.user_id, program_id, slots)
        else:
            found = await ProgramSlotRepository(session, actor.user_id).for_programs(
                [program_id]
            )
            if not _same_slots(found[program_id], slots):
                raise ConflictError(f"{program_id} already exists with other slots")
        return await _view(session, actor.user_id, program_id)


async def edit_program(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    program_id: UUID,
    *,
    name: str | None = None,
    system_id: UUID | None | _Keep = KEEP,
    weeks: int | None = None,
    slots: Sequence[SlotIn] | None = None,
) -> ProgramView:
    """Set what is given; `slots` replaces the whole list.

    Workouts already planned from the program keep what they were (1.7).
    """
    async with unit_of_work(actor, sessions) as session:
        programs = ProgramRepository(session, actor.user_id)
        program = await programs.locked(program_id)
        if program is None:
            raise NotFoundError()
        slot_repo = ProgramSlotRepository(session, actor.user_id)
        current = (await slot_repo.for_programs([program_id]))[program_id]
        new_weeks = program.weeks if weeks is None else weeks
        new_system = program.system_id if isinstance(system_id, _Keep) else system_id
        given = slots
        if given is None:
            given = [SlotIn(s.week, s.weekday, s.template_id) for s in current]
            # The kept slots' templates may be removed since; only the weeks
            # and the system are checked against them.
            for s in current:
                if s.week > new_weeks:
                    raise InvalidFieldError("weeks", "a slot falls in a later week")
            await _check(
                session, actor.user_id, weeks=new_weeks, system_id=new_system, slots=()
            )
        else:
            await _check(
                session,
                actor.user_id,
                weeks=new_weeks,
                system_id=new_system,
                slots=given,
            )
            if not _same_slots(current, given):
                await slot_repo.soft_delete_for(program_id)
                await _write_slots(session, actor.user_id, program_id, given)
        changes: dict[str, object] = {}
        if name is not None and _name(name) != program.name:
            changes["name"] = _name(name)
        if new_system != program.system_id:
            changes["system_id"] = new_system
        if new_weeks != program.weeks:
            changes["weeks"] = new_weeks
        if changes:
            await programs.update(program_id, **changes)
        return await _view(session, actor.user_id, program_id)


async def remove_program(
    sessions: async_sessionmaker[AsyncSession], actor: Actor, program_id: UUID
) -> None:
    """Take a program out of the list; its workouts stay (Q17). Repeat-safe."""
    async with unit_of_work(actor, sessions) as session:
        programs = ProgramRepository(session, actor.user_id)
        if await programs.locked(program_id) is not None:
            await ProgramSlotRepository(session, actor.user_id).soft_delete_for(
                program_id
            )
            await programs.soft_delete(program_id)


# --- starting -----------------------------------------------------------------


@dataclass(frozen=True)
class StartPreview:
    """What starting on `starts_on` would plan, and the slots it leaves out."""

    program: Program
    starts_on: date
    placed: list[Placed]
    template_names: dict[UUID, str]
    plans: Preview

    @property
    def left_out(self) -> list[tuple[Placed, LeftOut]]:
        return [(p, p.left_out) for p in self.placed if p.left_out is not None]


def _day(on: date) -> str:
    return f"{on:%a} {on.day} {on:%b}"


async def _start_preview(
    session: AsyncSession, user_id: UUID, program: Program, starts_on: date
) -> StartPreview:
    rows = (await ProgramSlotRepository(session, user_id).for_programs([program.id]))[
        program.id
    ]
    names = await TemplateRepository(session, user_id).names(
        list({r.template_id for r in rows})
    )
    slots = [Slot(r.id, r.week, r.weekday, r.position, r.template_id) for r in rows]
    try:
        dates = [slot_date(starts_on, s.week, s.weekday) for s in slots]
    except OverflowError:
        raise InvalidFieldError("starts_on", "too far in the future") from None
    off = (
        await OffDayRepository(session, user_id).dates_between(min(dates), max(dates))
        if dates
        else frozenset()
    )
    live = {i for i, (_, alive) in names.items() if alive}
    placed = place(slots, starts_on, off, live)
    planned = [p for p in placed if p.left_out is None]
    shown = {i: n for i, (n, _) in names.items()}
    return StartPreview(
        program,
        starts_on,
        placed,
        shown,
        Preview(
            [
                f"{_day(p.on)} · {shown[p.slot.template_id]} · week {p.slot.week}"
                for p in planned
            ],
            [p.slot.id for p in planned],
        ),
    )


async def preview_start(
    sessions: async_sessionmaker[AsyncSession],
    user_id: UUID,
    program_id: UUID,
    starts_on: date,
) -> StartPreview:
    """What starting the program on `starts_on` would plan (5.7)."""
    async with sessions() as session:
        program = await ProgramRepository(session, user_id).get(program_id)
        if program is None:
            raise NotFoundError()
        return await _start_preview(session, user_id, program, starts_on)


@dataclass(frozen=True)
class Started:
    run: ProgramRun
    plans: list[Plan]


async def _started(session: AsyncSession, user_id: UUID, run: ProgramRun) -> Started:
    ids = await PlannedWorkoutRepository(session, user_id).of_run(run.id)
    items = await PlanItemRepository(session, user_id).listed(ids)
    return Started(run, await read_plans(session, user_id, items))


async def start_program(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    *,
    run_id: UUID,
    program_id: UUID,
    starts_on: date,
    slots: Collection[UUID],
) -> Started:
    """Start a program: plan each slot its preview listed, all or none (5.7).

    `slots` is the preview's basis. A repeat with the same run ID returns the
    run and plans nothing new.
    """
    async with unit_of_work(actor, sessions) as session:
        runs = ProgramRunRepository(session, actor.user_id)

        async def repeated() -> Started | None:
            existing = await runs.ever(run_id)
            if existing is None:
                return None
            if (
                existing.deleted_at is not None
                or existing.program_id != program_id
                or existing.starts_on != starts_on
            ):
                raise ConflictError(f"{run_id} already exists with other input")
            return await _started(session, actor.user_id, existing)

        if (found := await repeated()) is not None:
            return found
        program = await ProgramRepository(session, actor.user_id).locked(
            program_id, share=True
        )
        if program is None:
            raise NotFoundError()
        # Each date's off-day lock, in date order (D26), and each template
        # share-locked, so neither an off day nor a removal can land between
        # the check below and the planning.
        rows = (
            await ProgramSlotRepository(session, actor.user_id).for_programs(
                [program_id]
            )
        )[program_id]
        try:
            dates = {slot_date(starts_on, r.week, r.weekday) for r in rows}
        except OverflowError:
            raise InvalidFieldError("starts_on", "too far in the future") from None
        off_days = OffDayRepository(session, actor.user_id)
        for on in sorted(d for d in dates if d >= starts_on):
            await off_days.lock_date(on)
        templates = await TemplateRepository(session, actor.user_id).live_locked(
            sorted({r.template_id for r in rows})
        )
        # The same run committed while this waited on its locks: a repeat.
        if (found := await repeated()) is not None:
            return found
        current = await _start_preview(session, actor.user_id, program, starts_on)
        confirm(slots, current.plans)
        run = await runs.create(run_id, program_id=program_id, starts_on=starts_on)
        for p in current.placed:
            if p.left_out is not None:
                continue
            await plan_from_template(
                session,
                actor.user_id,
                plan_item_id=planned_id(run_id, p.slot),
                local_date=p.on,
                template=templates[p.slot.template_id],
                program_run_id=run_id,
                program_week=p.slot.week,
            )
        return await _started(session, actor.user_id, run)


# --- this and later weeks -----------------------------------------------------


@dataclass(frozen=True)
class LaterWeeks:
    plan_item_id: UUID
    plans: Preview


async def _later(
    session: AsyncSession, user_id: UUID, plan_item_id: UUID, *, lock: bool
) -> tuple[Preview, list[PlanItem]]:
    """The listed workouts, `plan_item_id` first, and their plan items."""
    item = await PlanItemRepository(session, user_id).get(plan_item_id)
    if item is None:
        raise NotFoundError()
    if item.kind != "workout":
        raise NotAPlannedWorkoutError()
    workout = await PlannedWorkoutRepository(session, user_id).get(plan_item_id)
    if (
        workout is None
        or workout.program_run_id is None
        or workout.program_week is None
        or workout.template_id is None
    ):
        raise NotInProgramError()
    found = await PlannedWorkoutRepository(session, user_id).later_weeks(
        workout.program_run_id, workout.template_id, workout.program_week
    )
    if lock:
        # Held until the transaction ends: an outcome write takes the plan
        # item's lock first, so none can be recorded once these are read.
        # One removed meanwhile is not returned, so it leaves the list.
        held = {
            i.id
            for i in await PlanItemRepository(session, user_id).locked_many(
                [i.id for i, _ in found]
            )
        }
        found = [(i, w) for i, w in found if i.id in held]
    recorded = await OutcomeRepository(session, user_id).for_items(
        [i.id for i, _ in found]
    )
    open_ = [(i, w) for i, w in found if i.id not in recorded]
    anchor = [(i, w) for i, w in open_ if i.id == plan_item_id]
    listed = anchor + [(i, w) for i, w in open_ if i.id != plan_item_id]
    return (
        Preview(
            [
                f"{_day(i.local_date)} · {w.name} · week {w.program_week}"
                for i, w in listed
            ],
            [i.id for i, _ in listed],
        ),
        [i for i, _ in listed],
    )


async def preview_later_weeks(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, plan_item_id: UUID
) -> LaterWeeks:
    """The unrecorded workouts of the run and template from this week on (PROP-2)."""
    async with sessions() as session:
        listed, _ = await _later(session, user_id, plan_item_id, lock=False)
        return LaterWeeks(plan_item_id, listed)


async def edit_later_weeks(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    plan_item_id: UUID,
    *,
    exercises: Sequence[ExerciseTargets],
    planned_workout_ids: Collection[UUID],
) -> list[Plan]:
    """Replace each listed workout's whole list, all or none (5.7, D3).

    `planned_workout_ids` is the preview's basis; returns the workouts in the
    order listed.
    """
    async with unit_of_work(actor, sessions) as session:
        current, items = await _later(session, actor.user_id, plan_item_id, lock=True)
        confirm(planned_workout_ids, current)
        await check_list(ExerciseRepository(session, actor.user_id), exercises)
        for item in items:
            await replace_list(session, actor.user_id, item.id, exercises)
        return await read_plans(session, actor.user_id, items)
