"""Live workouts: a training session in progress, on the server (T74).

Core refactor plan 1.4. A workout started from Today, or from Tell Koach, is a
training session with `started_at` and no `finished_at`: **in progress**. It
lives on the server, so a reload or a second device resumes the same sets.

- **Start** (`start_workout`) records the session with no sets, from a planned
  workout (its activity type; the outcome waits for Finish) or unplanned. A
  person has at most one in progress: starting another is a named error that
  names it. Repeating a start with the same entry ID returns it.
- **Each tick saves** (`record_set`): a set is put under the client's own ID,
  so ticking twice records once, and ticking again with another value edits it
  in place. `remove_set` unticks. Both refuse a finished session.
- **Pre-filled values are never stored.** They are the plan's, read with the
  workout (domain/plan_recording.py), with what was done last time; only
  ticked sets are rows, so `recorded_sets` still means "happened".
- **Finish** (`finish_workout`) sets `finished_at`, the duration from the clock
  unless known, effort, the plan's outcome (the suggested one unless given),
  the goals it counts toward (the defaults unless given), and queues the
  progression suggestion, in one transaction. Finishing again returns it as
  finished.

Until Finish, **no reader of the log sees it**: habit counts, records, goal
readings, Today, Week and the agent's reads all skip a session in progress
(repositories/entries.py, progress.py, goal_values.py, training.py).
"""

from dataclasses import dataclass, field, replace
from datetime import date, time
from typing import Literal
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.plan_recording import RecordedFromPlan, SuggestedOutcome, Suggestion
from koach.domain.training import ActivityType
from koach.errors import AppError, InvalidFieldError, NotFoundError
from koach.models.entries import EntryGoal
from koach.models.training import RecordedSet, TrainingSession
from koach.repositories.base import ConflictError
from koach.repositories.entries import EntryRepository
from koach.repositories.plans import OutcomeRepository, PlanItemRepository
from koach.repositories.training import (
    ExerciseNoteRepository,
    ExerciseRepository,
    RecordedSetRepository,
    TrainingSessionRepository,
)
from koach.services import goal_links, outcomes, plan_recording, training
from koach.services.plans import NotAPlannedWorkoutError, Plan, read_plans
from koach.services.unit_of_work import Actor, unit_of_work


class WorkoutInProgressError(AppError):
    status_code = 409
    code = "workout_in_progress"

    def __init__(self, entry_id: UUID) -> None:
        super().__init__(
            f"Workout {entry_id} is still in progress. Finish it, or delete it,"
            " before starting another."
        )
        self.entry_id = entry_id

    def refs(self) -> dict[str, str]:
        """The workout in progress, for the agent's reply."""
        return {"entry_id": str(self.entry_id)}


class WorkoutFinishedError(AppError):
    status_code = 409
    code = "workout_finished"

    def __init__(self) -> None:
        super().__init__(
            "This workout is finished. Change it as a recorded session instead."
        )


@dataclass(frozen=True)
class FinishGoals:
    """Counts toward, as chosen in Finish: goals with a focus, or No goal."""

    goal_ids: tuple[UUID, ...] = ()
    focus_goal_id: UUID | None = None
    none: bool = False


@dataclass(frozen=True)
class LiveWorkout:
    """A live workout as read: the session and its ticked sets, its plan (as
    it reads now) with each set's account and the suggested outcome, and each
    exercise's sets last time with that session's date.

    While it is in progress, `recorded.goals` is the Counts toward it would
    link on Finish; once finished, the goals it linked. `fulfilled` is the plan
    item a finished one fulfils.
    """

    recorded: training.RecordedSession
    plan: Plan | None
    sets: list[RecordedFromPlan]
    suggestion: Suggestion | None
    last_time: dict[UUID, tuple[date, list[RecordedSet]]]
    fulfilled: UUID | None = None
    # This Finish queued the session's progression suggestion: the caller
    # starts it after the commit.
    suggestion_queued: bool = False
    # The person's note on each exercise in its last-time session.
    last_notes: dict[UUID, str] = field(default_factory=dict)


async def _one_at_a_time(session: AsyncSession, user_id: UUID) -> None:
    """Serialize starts of one User, so two at once make one in progress."""
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
        {"key": f"live_workout:{user_id}"},
    )


async def _read(session: AsyncSession, user_id: UUID, entry_id: UUID) -> LiveWorkout:
    recorded = await training.read_in(session, user_id, entry_id)
    row = recorded.session
    fulfilled = await OutcomeRepository(session, user_id).plan_item_of(entry_id)
    item_id = row.started_from_plan_item_id if row.finished_at is None else fulfilled
    plan: Plan | None = None
    sets: list[RecordedFromPlan] = []
    suggestion: Suggestion | None = None
    item = (
        None
        if item_id is None
        else await PlanItemRepository(session, user_id).get(item_id)
    )
    if item is not None:
        plan = (await read_plans(session, user_id, [item]))[0]
        library = {
            e.id: e for e in await ExerciseRepository(session, user_id).library()
        }
        sets, suggestion = plan_recording.account(
            plan_recording.planned_sets(plan, library), recorded.sets, recorded.splits
        )
    exercise_ids = list(
        dict.fromkeys(
            [
                *(e.row.exercise_id for e in (plan.exercises if plan else [])),
                *(s.exercise_id for s in recorded.sets),
            ]
        )
    )
    last = await RecordedSetRepository(session, user_id).last_time(
        exercise_ids, entry_id
    )
    found_notes = await ExerciseNoteRepository(session, user_id).for_sessions(
        list({rows[0].session_id for _, rows in last.values()})
    )
    last_notes = {
        exercise_id: note
        for exercise_id, (_, rows) in last.items()
        if (note := found_notes[rows[0].session_id].get(exercise_id))
    }
    if row.finished_at is None:
        chosen, focus = await goal_links.default_links(
            session,
            user_id,
            local_date=recorded.entry.local_date,
            activity_type=row.activity_type,
            duration_seconds=row.duration_seconds,
            distance_m=row.distance_m,
            sets=recorded.sets,
            plan_item_id=item_id if plan is not None else None,
        )
        preview = sorted(
            (
                EntryGoal(goal_id=goal, is_focus=goal == focus, source=source)
                for goal, source in chosen.items()
            ),
            key=lambda link: not link.is_focus,
        )
        recorded = replace(
            recorded,
            goals=goal_links.EntryGoals(
                entry_id, "linked" if preview else "undecided", preview
            ),
        )
    return LiveWorkout(
        recorded,
        plan,
        sets,
        suggestion,
        last,
        fulfilled=fulfilled,
        last_notes=last_notes,
    )


async def _live(
    session: AsyncSession, user_id: UUID, entry_id: UUID
) -> TrainingSession:
    """The session, locked, refused once finished."""
    found = await TrainingSessionRepository(session, user_id).locked(entry_id)
    if found is None:
        raise NotFoundError()
    if found.finished_at is not None:
        raise WorkoutFinishedError()
    return found


async def start_workout(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    *,
    entry_id: UUID,
    plan_item: UUID | Literal["auto"] | None = None,
    local_date: date | None = None,
    activity_type: ActivityType | None = None,
    local_time: time | None = None,
) -> LiveWorkout:
    """Start a live workout, from a planned workout or unplanned.

    From a plan, `local_date` is the day it is done (the plan's date when left
    out) and the plan gives its activity type; `"auto"` finds the one
    unrecorded planned workout of `activity_type` on `local_date`. Unplanned,
    both are needed.
    """
    async with unit_of_work(actor, sessions) as session:
        user_id = actor.user_id
        await _one_at_a_time(session, user_id)
        entries = EntryRepository(session, user_id)
        if await entries.recorded(entry_id):
            # A retry: the workout as it is now.
            return await _read(session, user_id, entry_id)
        item_id: UUID | None = None
        if plan_item is not None:
            item_id = await plan_recording.choose(
                session, actor, plan_item, local_date, activity_type
            )
            item = await outcomes.unrecorded(session, user_id, item_id)
            plan = (await read_plans(session, user_id, [item]))[0]
            if plan.workout is None:
                raise NotAPlannedWorkoutError()
            activity_type = plan.workout.activity_type
            local_date = local_date or item.local_date
        if local_date is None or activity_type is None:
            raise InvalidFieldError(
                "activity_type", "an unplanned workout needs its date and activity"
            )
        trainings = TrainingSessionRepository(session, user_id)
        current = await trainings.in_progress()
        if current is not None:
            raise WorkoutInProgressError(current.id)
        await entries.create(
            entry_id,
            kind="training_session",
            local_date=local_date,
            local_time=local_time,
            source=actor.source,
            agent_id=actor.agent_id,
        )
        await trainings.create(
            entry_id,
            local_date=local_date,
            activity_type=activity_type,
            started_at=func.now(),
            finished_at=None,
            started_from_plan_item_id=item_id,
        )
        return await _read(session, user_id, entry_id)


async def read_in_progress(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID
) -> LiveWorkout | None:
    """The User's workout in progress, to resume on any device; None without."""
    async with sessions() as session:
        current = await TrainingSessionRepository(session, user_id).in_progress()
        if current is None:
            return None
        return await _read(session, user_id, current.id)


async def record_set(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    entry_id: UUID,
    set_id: UUID,
    given: training.SetIn,
    *,
    position: int | None = None,
) -> RecordedSet:
    """Put one ticked set under its own ID; the same again changes nothing.

    `position` orders it among the session's sets (the screen's order); left
    out, or already another set's, it goes last. A set keeps its position, its
    exercise and the planned set it answers once ticked.
    """
    async with unit_of_work(actor, sessions) as session:
        user_id = actor.user_id
        await _live(session, user_id, entry_id)
        await training._checked_sets(ExerciseRepository(session, user_id), [given])
        v = given.values
        values = {
            "set_type": v.set_type,
            "reps": v.reps,
            "duration_seconds": v.duration_seconds,
            "distance_m": v.distance_m,
            "load_kg": v.load_kg,
            "effort": v.effort,
        }
        taken = set(
            (
                await session.scalars(
                    select(RecordedSet.position).where(
                        RecordedSet.user_id == user_id,
                        RecordedSet.session_id == entry_id,
                        RecordedSet.deleted_at.is_(None),
                        RecordedSet.id != set_id,
                    )
                )
            ).all()
        )
        existing = await session.scalar(
            select(RecordedSet).where(
                RecordedSet.id == set_id, RecordedSet.user_id == user_id
            )
        )
        if existing is not None:
            if (existing.session_id, existing.exercise_id, existing.set_target_id) != (
                entry_id,
                given.exercise_id,
                given.set_target_id,
            ):
                raise ConflictError(f"{set_id} is already another set")
            for name, value in values.items():
                setattr(existing, name, value)
            if existing.deleted_at is not None:
                # Ticked again after removal: its old place may be another set's.
                existing.deleted_at = None
                if existing.position in taken:
                    existing.position = max(taken) + 1
            await session.flush()
            return existing
        if position is None or position in taken:
            position = max(taken, default=-1) + 1
        row = RecordedSet(
            id=set_id,
            user_id=user_id,
            session_id=entry_id,
            position=position,
            exercise_id=given.exercise_id,
            set_target_id=given.set_target_id,
            **values,
        )
        session.add(row)
        await session.flush()
        return row


async def remove_set(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    entry_id: UUID,
    set_id: UUID,
) -> None:
    """Untick a set; removing it again changes nothing."""
    async with unit_of_work(actor, sessions) as session:
        await _live(session, actor.user_id, entry_id)
        row = await session.scalar(
            select(RecordedSet).where(
                RecordedSet.id == set_id,
                RecordedSet.user_id == actor.user_id,
                RecordedSet.session_id == entry_id,
                RecordedSet.deleted_at.is_(None),
            )
        )
        if row is not None:
            row.deleted_at = func.now()
            await session.flush()


async def finish_workout(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    entry_id: UUID,
    *,
    outcome: SuggestedOutcome | None = None,
    effort: int | None = None,
    note: str | None = None,
    goals: FinishGoals | None = None,
) -> LiveWorkout:
    """Finish a live workout (see the module); again returns it as finished."""
    async with unit_of_work(actor, sessions) as session:
        user_id = actor.user_id
        trainings = TrainingSessionRepository(session, user_id)
        row = await trainings.locked(entry_id)
        if row is None:
            raise NotFoundError()
        if row.finished_at is not None:
            return await _read(session, user_id, entry_id)
        # Read while still in progress: its plan and the suggested outcome.
        live = await _read(session, user_id, entry_id)
        now = await session.scalar(select(func.now()))
        assert now is not None and row.started_at is not None
        changes: dict[str, object] = {"finished_at": now}
        if row.duration_seconds is None:
            changes["duration_seconds"] = max(
                0, int((now - row.started_at).total_seconds())
            )
        if effort is not None:
            changes["effort"] = effort
        if note is not None:
            changes["note"] = note
        await trainings.update(entry_id, **changes)
        fulfilled: UUID | None = None
        item_id = row.started_from_plan_item_id
        if (
            item_id is not None
            and live.plan is not None
            and await OutcomeRepository(session, user_id).current(item_id) is None
        ):
            # Recorded meanwhile (Did it as planned elsewhere): it stays as it
            # is, and this session fulfils nothing.
            assert live.suggestion is not None
            chosen = outcome or live.suggestion.outcome
            await outcomes.fulfil(session, actor, item_id, entry_id, chosen)
            fulfilled = item_id
        recorded = live.recorded
        if goals is not None:
            await goal_links.set_in(
                session,
                actor,
                entry_id,
                goal_ids=goals.goal_ids,
                focus_goal_id=goals.focus_goal_id,
                none=goals.none,
            )
        else:
            await goal_links.link_by_default(
                session,
                user_id,
                entry_id,
                local_date=recorded.entry.local_date,
                activity_type=recorded.session.activity_type,
                duration_seconds=recorded.session.duration_seconds,
                distance_m=recorded.session.distance_m,
                sets=recorded.sets,
                plan_item_id=fulfilled,
            )
        queued = await training._follow(session, user_id, row, recorded.sets)
        done = await _read(session, user_id, entry_id)
    return replace(done, suggestion_queued=queued)
