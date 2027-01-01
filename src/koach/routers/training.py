"""The exercise library and training sessions (T13): the person's, from the browser.

Agents record through the tool catalog (T19), which calls the same services
with an agent actor; every write here has the person as its source
(constitution 1.4). Units are converted here going in (D9); responses are
metric, with derived values (estimated one-rep max, personal records) computed
on read (constitution 1.6).
"""

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response

from koach.dependencies import CurrentUserDep, Sessions
from koach.domain.one_rep_max import estimated_one_rep_max
from koach.domain.personal_records import PersonalRecords
from koach.domain.training import ActivityType, Split, metres
from koach.dtos.entries import entry_goals_out
from koach.dtos.training import (
    DistanceIn,
    ExerciseEdit,
    ExerciseIn,
    ExerciseNoteIn,
    ExerciseNoteOut,
    ExerciseOut,
    ExerciseRecordsOut,
    ExercisesOut,
    FormCuesIn,
    RecordedSetIn,
    RecordedSetOut,
    RecordOut,
    SplitIn,
    SplitOut,
    TrainingSessionEdit,
    TrainingSessionIn,
    TrainingSessionOut,
    TrainingSessionsOut,
)
from koach.middleware import request_id
from koach.models.training import Exercise, RecordedSet
from koach.services import suggestion_runs, training
from koach.services.auth import CurrentUser
from koach.services.profile import get_profile
from koach.services.unit_of_work import Actor

router = APIRouter(prefix="/api", tags=["training"])


def _person(user: CurrentUser) -> Actor:
    return Actor(
        user_id=user.user_id,
        source="person",
        interface="web",
        request_id=request_id.get(),
    )


def _exercise_out(exercise: Exercise) -> ExerciseOut:
    cues, own = training.shown_cues(exercise)
    return ExerciseOut(
        id=exercise.id,
        name=exercise.name,
        load_convention=exercise.load_convention,
        unit=exercise.unit,
        measured_by=exercise.measured_by,
        seeded=exercise.seed_key is not None,
        seed_key=exercise.seed_key,
        form_cues=cues,
        form_cues_own=own,
    )


def _distance(value: DistanceIn | None):
    return None if value is None else metres(value.value, value.unit)


def set_in(s: RecordedSetIn) -> training.SetIn:
    return training.set_in(
        s.exercise_id,
        set_type=s.set_type,
        reps=s.reps,
        duration_seconds=s.duration_seconds,
        distance=None if s.distance is None else (s.distance.value, s.distance.unit),
        load=None if s.load is None else (s.load.value, s.load.unit),
        effort=s.effort,
        set_target_id=s.set_target_id,
    )


def _sets(sets: list[RecordedSetIn]) -> list[training.SetIn]:
    return [set_in(s) for s in sets]


def splits_in(splits: list[SplitIn]) -> list[Split]:
    return [
        Split(s.duration_seconds, metres(s.distance.value, s.distance.unit))
        for s in splits
    ]


def set_out(row: RecordedSet, exercises: dict[UUID, Exercise]) -> RecordedSetOut:
    exercise = exercises.get(row.exercise_id)
    one_rep_max = (
        None
        if exercise is None
        or exercise.measured_by != "reps"
        or exercise.load_convention == "bodyweight_plus"
        else estimated_one_rep_max(row.load_kg, row.reps, row.set_type)
    )
    return RecordedSetOut(
        id=row.id,
        exercise_id=row.exercise_id,
        set_type=row.set_type,
        reps=row.reps,
        duration_seconds=row.duration_seconds,
        distance_m=row.distance_m,
        load_kg=row.load_kg,
        effort=row.effort,
        estimated_one_rep_max_kg=one_rep_max,
        set_target_id=row.set_target_id,
    )


def session_out(
    recorded: training.RecordedSession, exercises: dict[UUID, Exercise]
) -> TrainingSessionOut:
    entry, session = recorded.entry, recorded.session

    return TrainingSessionOut(
        id=entry.id,
        local_date=entry.local_date,
        local_time=entry.local_time,
        source=entry.source,
        agent_id=entry.agent_id,
        created_at=entry.created_at,
        activity_type=session.activity_type,
        duration_seconds=session.duration_seconds,
        distance_m=session.distance_m,
        effort=session.effort,
        note=session.note,
        estimated=list(session.estimated),
        replace_rest_offer=recorded.replace_rest_offer,
        goal_links=entry.goal_links,
        goals=[] if recorded.goals is None else entry_goals_out(recorded.goals).goals,
        started_at=session.started_at,
        finished_at=session.finished_at,
        sets=[set_out(row, exercises) for row in recorded.sets],
        splits=[
            SplitOut(duration_seconds=s.duration_seconds, distance_m=s.distance_m)
            for s in recorded.splits
        ],
        exercise_notes=[
            ExerciseNoteOut(exercise_id=exercise_id, note=note)
            for exercise_id, note in recorded.exercise_notes.items()
        ],
    )


async def exercise_library(
    sessions: Sessions, user: CurrentUser
) -> dict[UUID, Exercise]:
    return {
        exercise.id: exercise
        for exercise in await training.list_exercises(sessions, user.user_id)
    }


def _records(records: PersonalRecords) -> list[RecordOut]:
    out: list[RecordOut] = []
    if records.one_rep_max:
        out.append(
            RecordOut(
                kind="estimated_one_rep_max",
                amount=None,
                sets=None,
                load_kg=records.one_rep_max.load_kg,
                local_date=records.one_rep_max.local_date,
            )
        )
    out += [
        RecordOut(
            kind="reps",
            amount=r.reps,
            sets=None,
            load_kg=r.load_kg,
            local_date=r.local_date,
        )
        for r in records.reps
    ]
    out += [
        RecordOut(
            kind="sets",
            amount=r.reps,
            sets=r.sets,
            load_kg=r.load_kg,
            local_date=r.local_date,
        )
        for r in records.sets
    ]
    if records.longest:
        out.append(
            RecordOut(
                kind="longest",
                amount=records.longest.amount,
                sets=None,
                load_kg=None,
                local_date=records.longest.local_date,
            )
        )
    out += [
        RecordOut(
            kind="load_for",
            amount=r.amount,
            sets=None,
            load_kg=r.load_kg,
            local_date=r.local_date,
        )
        for r in records.load_for
    ]
    return out


# ---- Exercises ----


@router.get("/exercises")
async def read_exercises(
    user: CurrentUserDep, sessions: Sessions, response: Response
) -> ExercisesOut:
    """The User's exercise library, by name."""
    response.headers["Cache-Control"] = "no-store"
    found = await training.list_exercises(sessions, user.user_id)
    return ExercisesOut(exercises=[_exercise_out(e) for e in found])


@router.post("/exercises")
async def add_exercise(
    body: ExerciseIn, user: CurrentUserDep, sessions: Sessions
) -> ExerciseOut:
    """Add an exercise; a name already in the library, in any case, is 409."""
    exercise = await training.add_exercise(
        sessions,
        _person(user),
        exercise_id=body.id,
        name=body.name,
        load_convention=body.load_convention,
        unit=body.unit,
        measured_by=body.measured_by,
    )
    return _exercise_out(exercise)


@router.patch("/exercises/{exercise_id}")
async def edit_exercise(
    exercise_id: UUID, body: ExerciseEdit, user: CurrentUserDep, sessions: Sessions
) -> ExerciseOut:
    """Rename or change an exercise. Renaming keeps its history (TRN-1)."""
    exercise = await training.edit_exercise(
        sessions,
        _person(user),
        exercise_id,
        name=body.name,
        load_convention=body.load_convention,
        unit=body.unit,
        measured_by=body.measured_by,
    )
    return _exercise_out(exercise)


@router.put("/exercises/{exercise_id}/form-cues")
async def set_form_cues(
    exercise_id: UUID, body: FormCuesIn, user: CurrentUserDep, sessions: Sessions
) -> ExerciseOut:
    """Set the person's own form cues for an exercise, or go back to Koach's."""
    exercise = await training.set_form_cues(
        sessions, _person(user), exercise_id, body.cues
    )
    return _exercise_out(exercise)


@router.get("/exercises/{exercise_id}/records")
async def read_exercise_records(
    exercise_id: UUID, user: CurrentUserDep, sessions: Sessions, response: Response
) -> ExerciseRecordsOut:
    """An exercise's personal records, derived from recorded working sets."""
    response.headers["Cache-Control"] = "no-store"
    profile = await get_profile(sessions, user.user_id)
    exercise, records = await training.exercise_records(
        sessions, user.user_id, exercise_id, profile.units
    )
    return ExerciseRecordsOut(
        exercise=_exercise_out(exercise), records=_records(records)
    )


# ---- Training sessions ----


@router.get("/training-sessions")
async def read_training_sessions(
    user: CurrentUserDep,
    sessions: Sessions,
    response: Response,
    start: Annotated[date | None, Query(alias="from")] = None,
    end: Annotated[date | None, Query(alias="to")] = None,
    before: date | None = None,
    limit: Annotated[int | None, Query(ge=1, le=50)] = None,
    activity_type: ActivityType | None = None,
    exercise_id: UUID | None = None,
    exercise: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
) -> TrainingSessionsOut:
    """The User's finished training sessions matching every filter given.

    With `from` and `to`, those dated between them inclusive, oldest first.
    Without them, the newest `limit` (default 10) dated before `before`,
    newest first (T82). `exercise` matches an exercise name, ignoring case.
    """
    response.headers["Cache-Control"] = "no-store"
    found = await training.list_training_sessions(
        sessions,
        user.user_id,
        start=start,
        end=end,
        before=before,
        limit=limit,
        activity_type=activity_type,
        exercise_id=exercise_id,
        exercise=exercise,
    )
    library = await exercise_library(sessions, user)
    return TrainingSessionsOut(
        training_sessions=[session_out(s, library) for s in found]
    )


@router.get("/training-sessions/{entry_id}")
async def read_training_session(
    entry_id: UUID, user: CurrentUserDep, sessions: Sessions, response: Response
) -> TrainingSessionOut:
    response.headers["Cache-Control"] = "no-store"
    found = await training.get_training_session(sessions, user.user_id, entry_id)
    return session_out(found, await exercise_library(sessions, user))


@router.post("/training-sessions")
async def record_training_session(
    body: TrainingSessionIn, user: CurrentUserDep, sessions: Sessions
) -> TrainingSessionOut:
    """Record a training session with its sets (TRN-5)."""
    recorded = await training.record_training_session(
        sessions,
        _person(user),
        entry_id=body.id,
        local_date=body.local_date,
        local_time=body.local_time,
        activity_type=body.activity_type,
        duration_seconds=body.duration_seconds,
        distance_m=_distance(body.distance),
        effort=body.effort,
        note=body.note,
        sets=_sets(body.sets),
        splits=splits_in(body.splits),
        fulfils=body.fulfils,
        fulfils_outcome=body.fulfils_outcome or "done",
    )
    if recorded.suggestion_queued:
        # After the commit: the session's suggestion starts (TDD R2 7).
        suggestion_runs.kick(sessions, user.user_id)
    return session_out(recorded, await exercise_library(sessions, user))


@router.patch("/training-sessions/{entry_id}")
async def edit_training_session(
    entry_id: UUID,
    body: TrainingSessionEdit,
    user: CurrentUserDep,
    sessions: Sessions,
) -> TrainingSessionOut:
    """Set what is given; `null` clears a value; `sets` and `splits` each
    replace the whole list."""
    given = body.model_fields_set
    changes: dict[str, object] = {
        name: getattr(body, name)
        for name in (
            "local_date",
            "local_time",
            "activity_type",
            "duration_seconds",
            "effort",
            "note",
        )
        if name in given
    }
    if "distance" in given:
        changes["distance_m"] = _distance(body.distance)
    recorded = await training.edit_training_session(
        sessions,
        _person(user),
        entry_id,
        changes=changes,
        sets=_sets(body.sets) if body.sets is not None else None,
        splits=splits_in(body.splits) if body.splits is not None else None,
    )
    if recorded.suggestion_queued:
        suggestion_runs.kick(sessions, user.user_id)
    return session_out(recorded, await exercise_library(sessions, user))


@router.put("/training-sessions/{entry_id}/exercise-notes/{exercise_id}")
async def set_exercise_note(
    entry_id: UUID,
    exercise_id: UUID,
    body: ExerciseNoteIn,
    user: CurrentUserDep,
    sessions: Sessions,
) -> ExerciseNoteIn:
    """Set the person's note on an exercise in a session, in progress or
    finished; blank or `null` clears it. Returns the note as kept."""
    kept = await training.set_exercise_note(
        sessions, _person(user), entry_id, exercise_id, body.note
    )
    return ExerciseNoteIn(note=kept)
