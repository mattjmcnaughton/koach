"""The exercise library and training sessions (T13, D4, TRN-1 to TRN-8, TDD 5.6).

Every write is one transaction through `unit_of_work`, so it and its audit rows
commit together (ADR 0005), and takes its source from the actor (constitution
1.4). A session needs only its activity type and date; every other value is
optional, and absent means unknown, never zero (1.1, 1.8).

Repeat-safe (constitution 3.4):
- adding an exercise or recording a session takes a client-chosen ID, so
  repeating it returns the original, and the same ID with different input is
  a conflict;
- editing an exercise or a session sets what is given; a session's sets and
  its splits are each sent whole and replace the old list, so sending them
  again gives the same ones;
- deleting a session is deleting its entry (services/entries.py).

Rules the database can't check, because they read another row (TDD 5.6):
- a recorded set refuses a field its exercise is not measured by;
- `measured_by` cannot change once the exercise has a recorded set, a set
  target (T14) or a training max (T47), or a goal reads it. A write that
  relies on it share-locks the exercise and a change update-locks it, so the
  rule holds under concurrent writes.

Agents may record, edit and delete any of the person's sessions and edit the
library, as the person can, through the tool catalog (services/tools/training.py,
D22 and T13's proof; D22's line that agents may change what the person recorded
still awaits the owner). The agent mode still applies, in the
catalog, and every write keeps the agent as its source.
Estimated one-rep max and personal records are derived on read (1.6).
"""

from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from datetime import date, time, timedelta
from decimal import Decimal
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.estimates import marks_after
from koach.domain.personal_records import (
    METRIC_DISTANCES_M,
    DatedSet,
    PersonalRecords,
    personal_records,
)
from koach.domain.plan_recording import is_rep, paces_known, steady_target
from koach.domain.plans import FulfilOutcome
from koach.domain.training import (
    ActivityType,
    DistanceUnit,
    LoadConvention,
    LoadUnit,
    MeasuredBy,
    SetType,
    SetValues,
    Split,
    form_cues,
    metres,
    refused_fields,
    suggests_progression,
)
from koach.domain.units import to_metric
from koach.errors import AppError, ErrorDetail, InvalidFieldError, NotFoundError
from koach.models.entries import Entry
from koach.models.training import (
    SESSION_ESTIMABLE,
    Exercise,
    RecordedSet,
    RunSplit,
    TrainingSession,
)
from koach.repositories.base import ConflictError
from koach.repositories.entries import EntryRepository
from koach.repositories.plans import OutcomeRepository
from koach.repositories.suggestion_runs import SuggestionRunRepository
from koach.repositories.templates import (
    SetTargetRepository,
    WorkoutExerciseRepository,
)
from koach.repositories.training import (
    ExerciseNoteRepository,
    ExerciseRepository,
    RecordedSetRepository,
    RunSplitRepository,
    TrainingSessionRepository,
)
from koach.repositories.training_maxes import TrainingMaxRepository
from koach.seeds.form_cues import FORM_CUES
from koach.services import goal_links, outcomes, progression_rules
from koach.services.unit_of_work import Actor, unit_of_work

# Distances with a heaviest-load record for US units: 25, 50, 75 and 100 yd.
US_DISTANCES_M: tuple[Decimal, ...] = tuple(
    metres(Decimal(n), "yd") for n in (25, 50, 75, 100)
)


@dataclass(frozen=True)
class SetIn:
    """One recorded set as given; the load is in kg already (D9).

    `set_target_id` names the planned set it answers (T73): one of the User's
    set targets for the same exercise. A removed one is allowed, so an edit can
    send back the link a set already has.
    """

    exercise_id: UUID
    values: SetValues
    set_target_id: UUID | None = None


@dataclass(frozen=True)
class RecordedSession:
    entry: Entry
    session: TrainingSession
    sets: list[RecordedSet]
    # PLAN-11: unrecorded planned rest on the session's date, offered to the
    # person to mark replaced in one tap. Set only when a session is recorded.
    replace_rest_offer: UUID | None = None
    # What `fulfils` made of it: the plan item it fulfils, and with "auto"
    # the choices it left to the person (D6, AGT-4).
    fulfilled: UUID | None = None
    fulfil_choices: Sequence[UUID] = ()
    # This write queued the session's progression suggestion (TDD R2 7): the
    # caller starts it once the write has committed.
    suggestion_queued: bool = False
    # The goals it served and its focus (T72); read with the session.
    goals: "goal_links.EntryGoals | None" = None
    # Its splits, in order: each split's time over its distance.
    splits: Sequence[RunSplit] = ()
    # The person's note on each exercise in it, by exercise (migration 0045).
    exercise_notes: dict[UUID, str] = field(default_factory=dict)


class InvalidSetError(AppError):
    status_code = 422
    code = "validation_failed"

    def __init__(self, position: int, problem: str, field: str = "sets") -> None:
        super().__init__(
            "The request is not valid.",
            [ErrorDetail(field=f"{field}.{position}", problem=problem)],
        )


class ExerciseNameTakenError(AppError):
    status_code = 409
    code = "exercise_name_taken"

    def __init__(self) -> None:
        super().__init__("Your library already has an exercise with that name.")


class MeasuredByFixedError(AppError):
    status_code = 409
    code = "exercise_measured_by_fixed"

    def __init__(self) -> None:
        super().__init__(
            "This exercise has recorded sets, a training max, is in a workout,"
            " or a goal reads it, so how it is measured can't change."
        )


class NotATrainingSessionError(AppError):
    status_code = 409
    code = "not_a_training_session"

    def __init__(self) -> None:
        super().__init__("This entry is not a training session.")


def kilograms(value: Decimal, unit: LoadUnit) -> Decimal:
    """A load in kg, exactly; 0 in any unit is plain 0, "Bodyweight" (TRN-5a)."""
    return Decimal(0) if value == 0 else to_metric(value, unit)


def set_in(
    exercise_id: UUID,
    *,
    set_type: SetType = "working",
    reps: int | None = None,
    duration_seconds: int | None = None,
    distance: tuple[Decimal, DistanceUnit] | None = None,
    load: tuple[Decimal, LoadUnit] | None = None,
    effort: int | None = None,
    set_target_id: UUID | None = None,
) -> SetIn:
    """A set as typed, with its units, in metric (D9); the API and the tools."""
    return SetIn(
        exercise_id=exercise_id,
        set_target_id=set_target_id,
        values=SetValues(
            set_type=set_type,
            reps=reps,
            duration_seconds=duration_seconds,
            distance_m=None if distance is None else metres(*distance),
            load_kg=None if load is None else kilograms(*load),
            effort=effort,
        ),
    )


# ---- Exercises ----


async def list_exercises(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID
) -> Sequence[Exercise]:
    async with sessions() as session:
        return await ExerciseRepository(session, user_id).library()


async def add_exercise(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    *,
    exercise_id: UUID,
    name: str,
    load_convention: LoadConvention,
    unit: LoadUnit,
    measured_by: MeasuredBy,
) -> Exercise:
    """Add an exercise; a name already in the library, in any case, conflicts."""
    name = name.strip()
    async with unit_of_work(actor, sessions) as session:
        exercises = ExerciseRepository(session, actor.user_id)
        clash = await exercises.named(name)
        if clash is not None and clash.id != exercise_id:
            raise ExerciseNameTakenError()
        return await exercises.create(
            exercise_id,
            name=name,
            load_convention=load_convention,
            unit=unit,
            measured_by=measured_by,
            seed_key=None,
        )


async def edit_exercise(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    exercise_id: UUID,
    *,
    name: str | None = None,
    load_convention: LoadConvention | None = None,
    unit: LoadUnit | None = None,
    measured_by: MeasuredBy | None = None,
) -> Exercise:
    """Set what is given; None keeps it. Renaming keeps history (TRN-1)."""
    async with unit_of_work(actor, sessions) as session:
        exercises = ExerciseRepository(session, actor.user_id)
        exercise = await exercises.locked(exercise_id, update=True)
        if exercise is None:
            raise NotFoundError()
        changes: dict[str, object] = {}
        if name is not None and name.strip() != exercise.name:
            clash = await exercises.named(name.strip())
            if clash is not None and clash.id != exercise_id:
                raise ExerciseNameTakenError()
            changes["name"] = name.strip()
        if measured_by is not None and measured_by != exercise.measured_by:
            if (
                await exercises.has_recorded_sets(exercise_id)
                or await exercises.has_goals(exercise_id)
                or await WorkoutExerciseRepository(
                    session, actor.user_id
                ).names_exercise(exercise_id)
                or await TrainingMaxRepository(session, actor.user_id).of_exercise(
                    exercise_id
                )
            ):
                raise MeasuredByFixedError()
            changes["measured_by"] = measured_by
        if load_convention is not None:
            # A percentage needs an estimated one-rep max, which bodyweight
            # plus added has none of (TRN-6, Q16 default): refused on save and
            # here alike. Saves share-lock the exercise this has update-locked.
            if (
                load_convention == "bodyweight_plus"
                and exercise.load_convention != "bodyweight_plus"
                and await WorkoutExerciseRepository(
                    session, actor.user_id
                ).names_exercise(exercise_id, percent=True)
            ):
                raise InvalidFieldError(
                    "load_convention",
                    "a workout gives it a percentage load; change that load first",
                )
            changes["load_convention"] = load_convention
        if unit is not None:
            changes["unit"] = unit
        # Two renames to one name at once: the index refuses the later (409).
        updated = await exercises.update(exercise_id, **changes)
        assert updated is not None
        return updated


def shown_cues(exercise: Exercise) -> tuple[list[str], bool]:
    """The form cues that show for an exercise, and whether they are the person's.

    Their own list replaces Koach's whole, even when empty; an exercise without
    one shows Koach's for its seed, and one they added shows none.
    """
    if exercise.form_cues is not None:
        return list(exercise.form_cues), True
    return list(FORM_CUES.get(exercise.seed_key or "", ())), False


async def set_form_cues(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    exercise_id: UUID,
    cues: Sequence[str] | None,
) -> Exercise:
    """Set the person's own cues for an exercise; None goes back to Koach's."""
    try:
        kept = None if cues is None else form_cues(cues)
    except ValueError as error:
        raise InvalidFieldError("cues", str(error)) from None
    async with unit_of_work(actor, sessions) as session:
        exercises = ExerciseRepository(session, actor.user_id)
        if await exercises.locked(exercise_id, update=True) is None:
            raise NotFoundError()
        updated = await exercises.update(exercise_id, form_cues=kept)
        assert updated is not None
        return updated


async def set_exercise_note(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    entry_id: UUID,
    exercise_id: UUID,
    note: str | None,
) -> str | None:
    """Set the person's note on an exercise in a session, in progress or
    finished; blank or None clears it. Returns the note as kept."""
    kept = (note or "").strip() or None
    async with unit_of_work(actor, sessions) as session:
        user_id = actor.user_id
        # Locked, so two writes of one session's notes take turns.
        if await TrainingSessionRepository(session, user_id).locked(entry_id) is None:
            raise NotFoundError()
        if await ExerciseRepository(session, user_id).get(exercise_id) is None:
            raise InvalidFieldError("exercise_id", "not in your exercise library")
        notes = ExerciseNoteRepository(session, user_id)
        found = await notes.of(entry_id, exercise_id)
        if found is not None and kept is None:
            await notes.soft_delete(found.id)
        elif found is not None:
            await notes.update(found.id, note=kept)
        elif kept is not None:
            await notes.create(
                uuid4(), session_id=entry_id, exercise_id=exercise_id, note=kept
            )
    return kept


async def exercise_records(
    sessions: async_sessionmaker[AsyncSession],
    user_id: UUID,
    exercise_id: UUID,
    units: str,
) -> tuple[Exercise, PersonalRecords]:
    """An exercise and its personal records, from live recorded sets (TRN-8)."""
    async with sessions() as session:
        exercise = await ExerciseRepository(session, user_id).get(exercise_id)
        if exercise is None:
            raise NotFoundError()
        rows = await RecordedSetRepository(session, user_id).of_exercise(exercise_id)
    dated = [
        DatedSet(row.session_id, entry.local_date, _values(row)) for row, entry in rows
    ]
    distances = METRIC_DISTANCES_M if units == "metric" else US_DISTANCES_M
    return exercise, personal_records(
        exercise.measured_by, exercise.load_convention, dated, distances
    )


def _values(row: RecordedSet) -> SetValues:
    return SetValues(
        set_type=row.set_type,
        reps=row.reps,
        duration_seconds=row.duration_seconds,
        distance_m=row.distance_m,
        load_kg=row.load_kg,
        effort=row.effort,
    )


# ---- Training sessions ----


async def _checked_sets(exercises: ExerciseRepository, sets: Sequence[SetIn]) -> None:
    """Each set names a live exercise of the User and fits how it is measured,
    and a set target it answers is a live one of that exercise (T73)."""
    await exercises.lock_shared(sorted({given.exercise_id for given in sets}))
    library = {exercise.id: exercise for exercise in await exercises.library()}
    targets = await SetTargetRepository(
        exercises.session, exercises.user_id
    ).exercises_of(
        sorted({s.set_target_id for s in sets if s.set_target_id is not None})
    )
    for position, given in enumerate(sets):
        exercise = library.get(given.exercise_id)
        if exercise is None:
            raise InvalidSetError(position, "not an exercise in your library")
        refused = refused_fields(exercise.measured_by, given.values)
        if refused:
            raise InvalidSetError(
                position,
                f"{exercise.name} is measured by {exercise.measured_by},"
                f" so a set can't record {', '.join(refused)}",
            )
        if (
            given.set_target_id is not None
            and targets.get(given.set_target_id) != given.exercise_id
        ):
            raise InvalidSetError(
                position, f"not a planned set of {exercise.name} in your plan"
            )


async def _write_sets(
    session: AsyncSession, user_id: UUID, session_id: UUID, sets: Sequence[SetIn]
) -> None:
    for position, given in enumerate(sets):
        v = given.values
        session.add(
            RecordedSet(
                id=uuid4(),
                user_id=user_id,
                session_id=session_id,
                position=position,
                exercise_id=given.exercise_id,
                set_type=v.set_type,
                reps=v.reps,
                duration_seconds=v.duration_seconds,
                distance_m=v.distance_m,
                load_kg=v.load_kg,
                effort=v.effort,
                set_target_id=given.set_target_id,
            )
        )
    await session.flush()


async def _write_splits(
    session: AsyncSession, user_id: UUID, session_id: UUID, splits: Sequence[Split]
) -> None:
    for position, split in enumerate(splits):
        session.add(
            RunSplit(
                id=uuid4(),
                user_id=user_id,
                session_id=session_id,
                position=position,
                duration_seconds=split.duration_seconds,
                distance_m=split.distance_m,
            )
        )
    await session.flush()


def _split_values(rows: Sequence[RunSplit]) -> list[Split]:
    return [Split(row.duration_seconds, row.distance_m) for row in rows]


def _check_splits(activity_type: ActivityType, splits: Sequence[Split]) -> None:
    if splits and activity_type == "strength":
        raise InvalidFieldError(
            "splits", "a strength session has no splits; record them on a run"
        )


def _set_signature(rows: Sequence[RecordedSet]) -> list[tuple]:
    return [
        (
            row.exercise_id,
            row.set_type,
            row.reps,
            row.duration_seconds,
            row.distance_m,
            row.load_kg,
            row.effort,
            row.set_target_id,
        )
        for row in rows
    ]


def _given_signature(sets: Sequence[SetIn]) -> list[tuple]:
    return [
        (
            s.exercise_id,
            s.values.set_type,
            s.values.reps,
            s.values.duration_seconds,
            s.values.distance_m,
            s.values.load_kg,
            s.values.effort,
            s.set_target_id,
        )
        for s in sets
    ]


async def _follow(
    session: AsyncSession,
    user_id: UUID,
    training: TrainingSession,
    sets: Sequence[RecordedSet],
) -> bool:
    """Queue the session's progression suggestion once it qualifies (Q8 default).

    In the write's own transaction, whoever recorded it, once it is finished
    (T74); at most once per session, so later edits and retries add nothing
    (TDD R2 7). The runner starts it after the commit
    (services/suggestion_runs.py). True when this write queued it.
    """
    if training.finished_at is None:
        # A live workout queues it on Finish (T74).
        return False
    if not await qualifies(session, user_id, training, sets):
        return False
    return await SuggestionRunRepository(session, user_id).follow_session(training.id)


async def qualifies(
    session: AsyncSession,
    user_id: UUID,
    training: TrainingSession,
    sets: Sequence[RecordedSet],
) -> bool:
    """Whether a session is followed by a progression suggestion.

    A strength session with a working set whose reps are known (Q8). A run
    (T85) that answered every rep its plan gives a pace range, each with its
    time and distance known, and that a progression rule fits: a run with a
    rep left out or untimed, no planned paces or no rule queues nothing, so
    no Turn is spent on it. Read when queued and again when claimed
    (services/suggestion_runs.py).
    """
    if training.activity_type != "run":
        return suggests_progression(training.activity_type, [_values(s) for s in sets])
    # Imported here: the templates service records through this one.
    from koach.services.templates import _target

    rules = await progression_rules.session_rules(session, user_id, training.id)
    if rules.planned_workout_id is None:
        return False
    exercises = (
        await WorkoutExerciseRepository(session, user_id).for_planned_workouts(
            [rules.planned_workout_id]
        )
    )[rules.planned_workout_id]
    targets = await SetTargetRepository(session, user_id).for_workout_exercises(
        [e.id for e in exercises]
    )
    # Every rep the plan gives a pace range, by set target, with its exercise.
    paced = {
        t.id: e.exercise_id
        for e in exercises
        for t in targets[e.id]
        if t.pace_max_s_per_km is not None and is_rep(t.set_type, t.label)
    }
    answered = {
        s.set_target_id: _values(s)
        for s in sets
        if s.set_target_id is not None and s.set_target_id in paced
    }
    # A steady run's splits judge its one rep, so its own time may be unknown.
    splits = (await RunSplitRepository(session, user_id).for_sessions([training.id]))[
        training.id
    ]
    steady = (
        steady_target([(t.id, _target(t)) for e in exercises for t in targets[e.id]])
        # Only when every segment answers the plan: an added warm-up's mile
        # would be judged as the rep's.
        if splits and all(s.set_target_id is not None for s in sets)
        else None
    )
    if not paces_known(list(paced), answered, steady):
        return False
    return any(
        fit.rule is not None and fit.exercise_id in set(paced.values())
        for fit in rules.exercises
    )


def _marks(marked: Collection[str]) -> Collection[str]:
    unknown = set(marked) - set(SESSION_ESTIMABLE)
    if unknown:
        raise ValueError(f"not an estimable session column: {sorted(unknown)}")
    return marked


async def record_training_session(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    *,
    entry_id: UUID,
    local_date: date,
    activity_type: ActivityType,
    local_time: time | None = None,
    duration_seconds: int | None = None,
    distance_m: Decimal | None = None,
    effort: int | None = None,
    note: str | None = None,
    sets: Sequence[SetIn] = (),
    splits: Sequence[Split] = (),
    estimated: Collection[str] = (),
    fulfils: UUID | Literal["auto"] | None = None,
    fulfils_outcome: FulfilOutcome = "done",
) -> RecordedSession:
    """Record a training session with its sets and splits (TRN-5).

    `fulfils` names a plan item the session fulfils, on any date (D6,
    PLAN-6): in the same transaction it records `fulfils_outcome`, done unless
    said otherwise, with the actor as source. One-tap Done is this with only
    the plan's activity type, so its sets stay empty (D13). `"auto"`, which
    an agent sends, finds the plan item itself (outcomes.fulfil_auto).
    Repeating the create returns the entry and its outcome as they are.
    """
    async with unit_of_work(actor, sessions) as session:
        return await record_in(
            session,
            actor,
            entry_id=entry_id,
            local_date=local_date,
            activity_type=activity_type,
            local_time=local_time,
            duration_seconds=duration_seconds,
            distance_m=distance_m,
            effort=effort,
            note=note,
            sets=sets,
            splits=splits,
            estimated=estimated,
            fulfils=fulfils,
            fulfils_outcome=fulfils_outcome,
        )


async def record_in(
    session: AsyncSession,
    actor: Actor,
    *,
    entry_id: UUID,
    local_date: date,
    activity_type: ActivityType,
    local_time: time | None = None,
    duration_seconds: int | None = None,
    distance_m: Decimal | None = None,
    effort: int | None = None,
    note: str | None = None,
    sets: Sequence[SetIn] = (),
    splits: Sequence[Split] = (),
    estimated: Collection[str] = (),
    fulfils: UUID | Literal["auto"] | None = None,
    fulfils_outcome: FulfilOutcome = "done",
) -> RecordedSession:
    """`record_training_session` inside the caller's transaction (T73).

    With splits, a time or distance left unknown is the splits' sum.
    """
    _check_splits(activity_type, splits)
    if splits:
        if duration_seconds is None:
            duration_seconds = sum(s.duration_seconds for s in splits)
        if distance_m is None:
            distance_m = sum((s.distance_m for s in splits), Decimal(0))
    values = {
        "activity_type": activity_type,
        "duration_seconds": duration_seconds,
        "distance_m": distance_m,
        "effort": effort,
        "note": note,
    }
    marks = marks_after(
        (), values, _marks(estimated), by_person=actor.source == "person"
    )
    entries = EntryRepository(session, actor.user_id)
    trainings = TrainingSessionRepository(session, actor.user_id)
    recorded_sets = RecordedSetRepository(session, actor.user_id)
    run_splits = RunSplitRepository(session, actor.user_id)
    exercises = ExerciseRepository(session, actor.user_id)
    await _checked_sets(exercises, sets)
    repeat = await entries.recorded(entry_id)
    entry = await entries.create(
        entry_id,
        kind="training_session",
        local_date=local_date,
        local_time=local_time,
        source=actor.source,
        agent_id=actor.agent_id,
    )
    training = await trainings.create(
        entry_id, local_date=local_date, **values, estimated=sorted(marks)
    )
    auto = outcomes.AutoFulfil()
    if repeat:
        existing = (await recorded_sets.for_sessions([entry_id]))[entry_id]
        if _set_signature(existing) != _given_signature(sets):
            raise ConflictError(f"{entry_id} already exists with different sets")
        found_splits = (await run_splits.for_sessions([entry_id]))[entry_id]
        if _split_values(found_splits) != list(splits):
            raise ConflictError(f"{entry_id} already exists with different splits")
        made = OutcomeRepository(session, actor.user_id)
        auto = outcomes.AutoFulfil(fulfilled=await made.plan_item_of(entry_id))
    else:
        await _write_sets(session, actor.user_id, entry_id, sets)
        await _write_splits(session, actor.user_id, entry_id, splits)
        if fulfils == "auto":
            auto = await outcomes.fulfil_auto(
                session, actor, entry_id, local_date, activity_type
            )
        elif fulfils is not None:
            await outcomes.fulfil(session, actor, fulfils, entry_id, fulfils_outcome)
            auto = outcomes.AutoFulfil(fulfilled=fulfils)
    found = (await recorded_sets.for_sessions([entry_id]))[entry_id]
    if not repeat:
        # Its plan's goals and the achievements it can move (T72).
        await goal_links.link_by_default(
            session,
            actor.user_id,
            entry_id,
            local_date=local_date,
            activity_type=activity_type,
            duration_seconds=duration_seconds,
            distance_m=distance_m,
            sets=found,
            # A session that replaced a plan never served its goals.
            plan_item_id=None
            if fulfils_outcome == "replaced" and fulfils != "auto"
            else auto.fulfilled,
        )
        await session.refresh(entry)
    queued = await _follow(session, actor.user_id, training, found)
    rest = await outcomes.rest_to_replace(session, actor.user_id, local_date)
    goals = (await goal_links.read_entry_goals(session, actor.user_id, [entry]))[
        entry_id
    ]
    return RecordedSession(
        entry,
        training,
        found,
        rest,
        auto.fulfilled,
        list(auto.choices),
        queued,
        goals,
        (await run_splits.for_sessions([entry_id]))[entry_id],
    )


async def edit_training_session(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    entry_id: UUID,
    *,
    changes: dict[str, object],
    sets: Sequence[SetIn] | None = None,
    splits: Sequence[Split] | None = None,
    estimated: Collection[str] = (),
) -> RecordedSession:
    """Set the given fields; `sets` and `splits`, when given, each replace
    the whole list.

    `changes` may hold local_date, local_time, activity_type, duration_seconds,
    distance_m, effort and note; a value of None clears one.
    """
    marked = _marks(estimated)
    async with unit_of_work(actor, sessions) as session:
        entries = EntryRepository(session, actor.user_id)
        trainings = TrainingSessionRepository(session, actor.user_id)
        recorded_sets = RecordedSetRepository(session, actor.user_id)
        entry = await entries.get(entry_id)
        if entry is None:
            raise NotFoundError()
        training = await trainings.get(entry_id)
        if training is None:
            raise NotATrainingSessionError()
        entry_changes = {
            name: changes[name]
            for name in ("local_date", "local_time")
            if name in changes
        }
        await entries.update(entry_id, **entry_changes)
        written = {
            name: value
            for name, value in changes.items()
            if name not in ("local_date", "local_time")
        }
        marks = marks_after(
            training.estimated, written, marked, by_person=actor.source == "person"
        )
        if set(marks) != set(training.estimated):
            written["estimated"] = sorted(marks)
        await trainings.update(entry_id, **written)
        if sets is not None:
            await _checked_sets(ExerciseRepository(session, actor.user_id), sets)
            current = (await recorded_sets.for_sessions([entry_id]))[entry_id]
            if _set_signature(current) != _given_signature(sets):
                await recorded_sets.soft_delete_for_session(entry_id)
                await _write_sets(session, actor.user_id, entry_id, sets)
        await session.refresh(entry)
        await session.refresh(training)
        run_splits = RunSplitRepository(session, actor.user_id)
        current_splits = (await run_splits.for_sessions([entry_id]))[entry_id]
        # Against the activity as edited: a run with splits can't turn strength
        # unless its splits go too.
        _check_splits(
            training.activity_type,
            _split_values(current_splits) if splits is None else splits,
        )
        if splits is not None and _split_values(current_splits) != list(splits):
            await run_splits.soft_delete_for_session(entry_id)
            await _write_splits(session, actor.user_id, entry_id, splits)
        found = (await recorded_sets.for_sessions([entry_id]))[entry_id]
        queued = await _follow(session, actor.user_id, training, found)
        goals = (await goal_links.read_entry_goals(session, actor.user_id, [entry]))[
            entry_id
        ]
        found_splits = (await run_splits.for_sessions([entry_id]))[entry_id]
        notes = await ExerciseNoteRepository(session, actor.user_id).for_sessions(
            [entry_id]
        )
    return RecordedSession(
        entry,
        training,
        found,
        suggestion_queued=queued,
        goals=goals,
        splits=found_splits,
        exercise_notes=notes[entry_id],
    )


class InvalidWindowError(AppError):
    """A sessions read that mixes or half-gives its two ways (T82)."""

    status_code = 422
    code = "validation_failed"

    def __init__(self, field: str, problem: str) -> None:
        super().__init__(
            "The request is not valid.", [ErrorDetail(field=field, problem=problem)]
        )


# The longest dated window one read returns, as Earlier pages a week at a time.
MAX_SPAN = timedelta(days=366)
# How many sessions a newest-first read returns when no limit is given.
NEWEST_LIMIT = 10


async def list_training_sessions(
    sessions: async_sessionmaker[AsyncSession],
    user_id: UUID,
    *,
    start: date | None = None,
    end: date | None = None,
    before: date | None = None,
    limit: int | None = None,
    activity_type: ActivityType | None = None,
    exercise_id: UUID | None = None,
    exercise: str | None = None,
) -> list[RecordedSession]:
    """The User's finished training sessions matching every filter given.

    With `start` and `end` (at most a year apart), those dated between them,
    oldest first. Otherwise the newest `limit` (default 10) dated before
    `before`, newest first (T82). The two ways do not mix.
    """
    if (start is None) != (end is None):
        raise InvalidWindowError("end", "start and end go together")
    filters = {
        "activity_type": activity_type,
        "exercise_id": exercise_id,
        "exercise": exercise,
    }
    async with sessions() as session:
        repository = TrainingSessionRepository(session, user_id)
        if start is not None and end is not None:
            if end < start or end - start > MAX_SPAN:
                raise InvalidWindowError(
                    "end", "on or after start, at most a year later"
                )
            if before is not None or limit is not None:
                raise InvalidWindowError(
                    "before", "use start and end, or before and limit"
                )
            found = await repository.between(start, end, **filters)
        else:
            found = await repository.newest(before, limit or NEWEST_LIMIT, **filters)
        entries = [entry for entry, _ in found]
        ids = [entry.id for entry in entries]
        sets = await RecordedSetRepository(session, user_id).for_sessions(ids)
        splits = await RunSplitRepository(session, user_id).for_sessions(ids)
        notes = await ExerciseNoteRepository(session, user_id).for_sessions(ids)
        goals = await goal_links.read_entry_goals(session, user_id, entries)
    return [
        RecordedSession(
            entry,
            training,
            sets[entry.id],
            goals=goals[entry.id],
            splits=splits[entry.id],
            exercise_notes=notes[entry.id],
        )
        for entry, training in found
    ]


async def get_training_session(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, entry_id: UUID
) -> RecordedSession:
    async with sessions() as session:
        return await read_in(session, user_id, entry_id)


async def read_in(
    session: AsyncSession, user_id: UUID, entry_id: UUID
) -> RecordedSession:
    """`get_training_session` inside the caller's transaction (T73)."""
    entry = await EntryRepository(session, user_id).get(entry_id)
    training = await TrainingSessionRepository(session, user_id).get(entry_id)
    if entry is None or training is None:
        raise NotFoundError()
    sets = (await RecordedSetRepository(session, user_id).for_sessions([entry_id]))[
        entry_id
    ]
    goals = (await goal_links.read_entry_goals(session, user_id, [entry]))[entry_id]
    splits = (await RunSplitRepository(session, user_id).for_sessions([entry_id]))[
        entry_id
    ]
    notes = await ExerciseNoteRepository(session, user_id).for_sessions([entry_id])
    return RecordedSession(
        entry,
        training,
        sets,
        goals=goals,
        splits=splits,
        exercise_notes=notes[entry_id],
    )
