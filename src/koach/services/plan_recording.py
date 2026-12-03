"""Record a session from its plan: "Did it as planned" and "as planned, except…" (T73).

`record_session_from_plan` records a training session that fulfils one
unrecorded planned workout, in one transaction:

1. the plan item is locked and refused if it already has an outcome;
2. its set targets expand into sets (domain/plan_recording.py), each naming
   the target it answers; a percentage resolves for the workout's date, the
   training max in force that day;
3. only the named changes are made: a set of an exercise changed or removed,
   or a set added;
4. the session is recorded with those sets through the training service, its
   outcome the one given or the suggested one, and it links its plan's goals
   and the achievements it can move (T72).

A run records its segments the same way; the session's distance and time are
the segments' sums when every segment's is known, unless given, and else its
splits' sums. Its splits are recorded as given; a steady run's splits judge
its one rep's pace (domain/plan_recording.py). What the plan
doesn't fix stays unknown: a reps range, a run's time (constitution 1.1). The
reply says which values came from the plan, which changed, and which are
unknown, so the agent asks once and never guesses (§4).

`"auto"` finds the one unrecorded planned workout of an activity on a date.
None or several is a named error listing the choices.

Repeat-safe: the entry ID is the client's (agents derive it from the Turn), and
repeating it returns the session as recorded, whatever the plan says now.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, time
from decimal import Decimal
from typing import Literal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.plan_recording import (
    ChangeError,
    PlannedExercise,
    PlannedSet,
    RecordedFromPlan,
    SetChange,
    SuggestedOutcome,
    Suggestion,
    apply,
    describe,
    expand,
    suggest,
)
from koach.domain.training import (
    ActivityType,
    DistanceUnit,
    LoadUnit,
    SetType,
    SetValues,
    Split,
)
from koach.errors import AppError, InvalidFieldError, NotFoundError
from koach.models.training import RecordedSet, RunSplit
from koach.repositories.entries import EntryRepository
from koach.repositories.plans import OutcomeRepository, PlanItemRepository
from koach.repositories.training import ExerciseRepository
from koach.services import outcomes, training
from koach.services.plans import NotAPlannedWorkoutError, Plan, read_plans
from koach.services.templates import _target
from koach.services.unit_of_work import Actor, unit_of_work


class NoSinglePlanError(AppError):
    status_code = 409
    code = "plan_item_not_found"

    def __init__(self, choices: Sequence[UUID]) -> None:
        if choices:
            listed = ", ".join(str(c) for c in choices)
            message = (
                f"{len(choices)} unrecorded planned workouts match: {listed}."
                " Name one as plan_item_id."
            )
        else:
            message = "No unrecorded planned workout of that activity on that date."
        super().__init__(message)
        self.choices = list(choices)

    def refs(self) -> dict[str, list[str]]:
        """The plan item IDs to choose from, for the agent's reply."""
        return {"choices": [str(c) for c in self.choices]}


@dataclass(frozen=True)
class PlanRecording:
    """The session recorded from a plan, the plan as it reads now, each set's
    account against its plan, in the session's order, and the suggestion."""

    recorded: training.RecordedSession
    plan: Plan
    sets: list[RecordedFromPlan]
    suggestion: Suggestion


def change_in(
    exercise_id: UUID,
    *,
    number: int | None = None,
    remove: bool = False,
    set_type: SetType = "working",
    reps: int | None = None,
    duration_seconds: int | None = None,
    distance: tuple[Decimal, DistanceUnit] | None = None,
    load: tuple[Decimal, LoadUnit] | None = None,
) -> SetChange:
    """A change as typed, with its units, in metric (D9); the API and tools."""
    given = training.set_in(
        exercise_id,
        reps=reps,
        duration_seconds=duration_seconds,
        distance=distance,
        load=load,
    ).values
    return SetChange(
        exercise_id,
        number,
        remove,
        set_type,
        given.reps,
        given.duration_seconds,
        given.distance_m,
        given.load_kg,
    )


def planned_sets(plan: Plan, library: dict) -> list[PlannedSet]:
    return expand(
        [
            PlannedExercise(
                e.row.exercise_id,
                library[e.row.exercise_id].measured_by,
                [(s.id, _target(s)) for s in e.sets],
            )
            for e in plan.exercises
            if e.row.exercise_id in library
        ],
        {tid: found.load_kg for tid, found in plan.loads.items()},
    )


def account(
    planned: Sequence[PlannedSet],
    rows: Sequence[RecordedSet],
    splits: Sequence[RunSplit] = (),
) -> tuple[list[RecordedFromPlan], Suggestion]:
    by_target = {p.set_target_id: p for p in planned}
    values = {
        row.id: SetValues(
            set_type=row.set_type,
            reps=row.reps,
            duration_seconds=row.duration_seconds,
            distance_m=row.distance_m,
            load_kg=row.load_kg,
            effort=row.effort,
        )
        for row in rows
    }
    sets = [describe(by_target.get(row.set_target_id), values[row.id]) for row in rows]
    answered = {
        row.set_target_id: values[row.id]
        for row in rows
        if row.set_target_id is not None
    }
    # An added segment (a warm-up mile) would be judged as the steady rep.
    judged = all(row.set_target_id is not None for row in rows)
    return sets, suggest(
        planned,
        answered,
        [Split(s.duration_seconds, s.distance_m) for s in splits] if judged else [],
    )


def _sum(values: Sequence[int | Decimal | None]):
    if not values or any(v is None for v in values):
        return None
    return sum(values)  # ty: ignore[no-matching-overload]


async def choose(
    session: AsyncSession,
    actor: Actor,
    plan_item: UUID | Literal["auto"],
    local_date: date | None,
    activity_type: ActivityType | None,
) -> UUID:
    if plan_item != "auto":
        return plan_item
    if local_date is None or activity_type is None:
        raise InvalidFieldError(
            "plan_item_id", "auto needs the date and activity type to match"
        )
    found = await PlanItemRepository(session, actor.user_id).unrecorded_workouts(
        local_date, activity_type
    )
    if len(found) != 1:
        raise NoSinglePlanError(found)
    return found[0]


async def record_session_from_plan(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    plan_item: UUID | Literal["auto"],
    *,
    entry_id: UUID,
    changes: Sequence[SetChange] = (),
    outcome: SuggestedOutcome | None = None,
    local_date: date | None = None,
    activity_type: ActivityType | None = None,
    local_time: time | None = None,
    duration_seconds: int | None = None,
    distance_m: Decimal | None = None,
    effort: int | None = None,
    note: str | None = None,
    splits: Sequence[Split] = (),
) -> PlanRecording:
    """Record the plan's sets with only `changes` made (see the module).

    `local_date` is the day it was done, the plan's date when left out; with
    `"auto"` it is also the day to match, with `activity_type`. `outcome`
    left out records the suggested one.
    """
    async with unit_of_work(actor, sessions) as session:
        user_id = actor.user_id
        library = {
            e.id: e for e in await ExerciseRepository(session, user_id).library()
        }
        if await EntryRepository(session, user_id).recorded(entry_id):
            # A retry: the session and its plan as they are, nothing written.
            item_id = await OutcomeRepository(session, user_id).plan_item_of(entry_id)
            recorded = await training.read_in(session, user_id, entry_id)
            if item_id is None:
                raise NotFoundError()
            item = await PlanItemRepository(session, user_id).get(item_id)
            assert item is not None
            plan = (await read_plans(session, user_id, [item]))[0]
            sets, suggestion = account(
                planned_sets(plan, library), recorded.sets, recorded.splits
            )
            return PlanRecording(recorded, plan, sets, suggestion)

        item_id = await choose(session, actor, plan_item, local_date, activity_type)
        item = await outcomes.unrecorded(session, user_id, item_id)
        plan = (await read_plans(session, user_id, [item]))[0]
        if plan.workout is None:
            raise NotAPlannedWorkoutError()
        planned = planned_sets(plan, library)
        try:
            made = apply(planned, changes)
        except ChangeError as error:
            raise InvalidFieldError(f"changes.{error.index}", error.problem) from error
        segments = [
            values
            for exercise_id, values, _ in made
            if exercise_id in library and library[exercise_id].measured_by == "distance"
        ]
        if plan.workout.activity_type != "strength" and segments:
            if distance_m is None:
                distance_m = _sum([v.distance_m for v in segments])
            if duration_seconds is None:
                duration_seconds = _sum([v.duration_seconds for v in segments])
        answered = {target: values for _, values, target in made if target is not None}
        judged = all(target is not None for _, _, target in made)
        chosen = outcome or suggest(planned, answered, splits if judged else ()).outcome
        recorded = await training.record_in(
            session,
            actor,
            entry_id=entry_id,
            local_date=local_date or item.local_date,
            local_time=local_time,
            activity_type=plan.workout.activity_type,
            duration_seconds=duration_seconds,
            distance_m=distance_m,
            effort=effort,
            note=note,
            sets=[
                training.SetIn(exercise_id, values, target)
                for exercise_id, values, target in made
            ],
            splits=splits,
            fulfils=item_id,
            fulfils_outcome=chosen,
        )
        plan = (await read_plans(session, user_id, [item]))[0]
        sets, suggestion = account(planned, recorded.sets, recorded.splits)
    return PlanRecording(recorded, plan, sets, suggestion)
