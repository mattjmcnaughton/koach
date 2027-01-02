"""Catalog tools for the exercise library and training sessions (T13).

By the owner's parity decision (2026-11-29), an agent can do with training
whatever the person can through the API: one tool per API operation, each
calling the service that operation calls. A session is deleted with the entry
tool `delete_entry`. Writes go through `call_tool`, so the
agent mode applies (Read only refuses them) and each write keeps the agent as
its source (constitution 1.4). Creates take their ID from the Turn and
position, so a repeated call creates once (3.4).

Replies carry metric values: loads in kg, distances in metres, durations in
seconds. Names and notes the person wrote reach the model as `UntrustedText`
(constitution 4.3). A tool call's `result` keeps references only.
"""

from datetime import date, time
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from koach.domain.personal_records import PersonalRecords
from koach.domain.plans import FulfilOutcome
from koach.domain.training import (
    ActivityType,
    DistanceUnit,
    LoadConvention,
    LoadUnit,
    MeasuredBy,
    SetType,
    Split,
    metres,
)
from koach.domain.training_digest import (
    PaceUnit,
    Shown,
    clock,
    distance,
    pace,
    set_text,
)
from koach.dtos.entries import EntryGoalOut, entry_goals_out
from koach.models.entries import GoalLinks
from koach.models.training import Exercise
from koach.services import training
from koach.services.profile import get_profile
from koach.services.tools import (
    CatalogTool,
    ToolCallContext,
    ToolInput,
    ToolInputError,
    ToolOutcome,
    UntrustedText,
)
from koach.services.training_digest import shown_for

# --- shared shapes ------------------------------------------------------------


class LoadArg(ToolInput):
    """A load as the person said it; 0 is "Bodyweight" on a bodyweight-plus one."""

    value: Decimal = Field(ge=0, max_digits=20, decimal_places=6)
    unit: LoadUnit


class DistanceArg(ToolInput):
    value: Decimal = Field(ge=0, max_digits=20, decimal_places=6)
    unit: DistanceUnit


class SetArg(ToolInput):
    """One set. Give reps, seconds or a distance, by how the exercise is measured
    (a distance exercise's set, such as a Run segment, may give its seconds too).
    A ruck is one set of the Ruck exercise: its pack weight as the load, its
    seconds and, when said, its distance. A ruck or carry inside a lifting
    session is the same: its load and seconds, the distance only when said.

    Leave out what the person didn't say: unknown, never 0. Keep a set's
    `set_target_id` as read when you send the sets back.
    """

    exercise_id: UUID
    set_type: SetType = "working"
    reps: int | None = Field(default=None, ge=0, le=1000)
    duration_seconds: int | None = Field(default=None, ge=0, le=86_400)
    distance: DistanceArg | None = None
    load: LoadArg | None = None
    effort: int | None = Field(default=None, ge=1, le=10)
    set_target_id: UUID | None = None


class SplitArg(ToolInput):
    """One split of a run, in order: its time over its distance, both as the
    person or their watch gave them. Mile splits are 1 mi each, the last often
    shorter (the 0.2 mi left over)."""

    duration_seconds: int = Field(ge=1, le=86_400)
    distance: DistanceArg


def splits_in(splits: list[SplitArg]) -> list[Split]:
    found = []
    for i, s in enumerate(splits):
        if s.distance.value <= 0:
            raise ToolInputError(f"splits.{i}: a split's distance is above 0.")
        found.append(
            Split(s.duration_seconds, metres(s.distance.value, s.distance.unit))
        )
    return found


class SplitReply(BaseModel):
    duration_seconds: int
    distance_m: Decimal
    # In the person's units, as "1 mi in 7:52 (7:52/mi)".
    shown: str | None = None


def _sets(sets: list[SetArg]) -> list[training.SetIn]:
    return [
        training.set_in(
            s.exercise_id,
            set_type=s.set_type,
            reps=s.reps,
            duration_seconds=s.duration_seconds,
            distance=None
            if s.distance is None
            else (s.distance.value, s.distance.unit),
            load=None if s.load is None else (s.load.value, s.load.unit),
            effort=s.effort,
            set_target_id=s.set_target_id,
        )
        for s in sets
    ]


class ExerciseReply(BaseModel):
    id: UUID
    name: UntrustedText
    load_convention: LoadConvention
    unit: LoadUnit
    measured_by: MeasuredBy
    # The form cues that show for it, in order; `form_cues_own` is true when
    # they are the person's own list, false when they are Koach's.
    form_cues: list[UntrustedText]
    form_cues_own: bool


def _exercise(exercise: Exercise) -> ExerciseReply:
    cues, own = training.shown_cues(exercise)
    return ExerciseReply(
        id=exercise.id,
        name=exercise.name,
        load_convention=exercise.load_convention,
        unit=exercise.unit,
        measured_by=exercise.measured_by,
        form_cues=cues,
        form_cues_own=own,
    )


class SetReply(BaseModel):
    exercise_id: UUID
    set_type: SetType
    reps: int | None
    duration_seconds: int | None
    distance_m: Decimal | None
    load_kg: Decimal | None
    effort: int | None
    # The planned set it answers (T73).
    set_target_id: UUID | None = None
    # In the person's units, as "255 lb × 5"; quote this, not load_kg.
    shown: str | None = None


class SessionReply(BaseModel):
    entry_id: UUID
    local_date: date
    local_time: time | None
    activity_type: ActivityType
    duration_seconds: int | None
    distance_m: Decimal | None
    effort: int | None
    note: UntrustedText | None
    estimated: list[str]
    sets: list[SetReply]
    # The person's own note on an exercise that session, by exercise ID.
    exercise_notes: dict[UUID, UntrustedText] = Field(default_factory=dict)
    # A run's splits in order, each its time over its distance.
    splits: list[SplitReply] = Field(default_factory=list)
    # PLAN-11: unrecorded planned rest that day, which the person can mark
    # replaced with one tap. Set only when a session is recorded.
    replace_rest_offer: UUID | None = None
    # The plan item this session fulfils, and planned workouts the person can
    # pick from with one tap when "auto" found more than one, or `other` ones.
    fulfilled: UUID | None = None
    fulfil_choices: list[UUID] = Field(default_factory=list)
    # The goals it served, focus first, and whether that is settled (T72):
    # undecided, linked, or none (the person's No goal).
    goal_links: GoalLinks = "undecided"
    goals: list[EntryGoalOut] = Field(default_factory=list)
    # Its distance, time and average pace in the person's units, as "4 mi in
    # 34:05 (8:31/mi)"; null when not known.
    shown: str | None = None


def _total(session: Any, unit: PaceUnit) -> str | None:
    words = []
    if session.distance_m is not None:
        words.append(distance(session.distance_m, unit))
    if session.duration_seconds is not None:
        words.append(f"in {clock(session.duration_seconds)}")
        if session.distance_m:
            words.append(
                f"({pace(session.duration_seconds, session.distance_m, unit)})"
            )
    return " ".join(words) or None


def session_reply(
    recorded: training.RecordedSession, shown: Shown | None = None
) -> SessionReply:
    entry, session = recorded.entry, recorded.session
    unit = shown.distance if shown else None
    return SessionReply(
        shown=None if unit is None else _total(session, unit),
        entry_id=entry.id,
        local_date=entry.local_date,
        local_time=entry.local_time,
        activity_type=session.activity_type,
        duration_seconds=session.duration_seconds,
        distance_m=session.distance_m,
        effort=session.effort,
        note=session.note,
        exercise_notes=dict(recorded.exercise_notes),
        estimated=list(session.estimated),
        replace_rest_offer=recorded.replace_rest_offer,
        fulfilled=recorded.fulfilled,
        fulfil_choices=list(recorded.fulfil_choices),
        goal_links=entry.goal_links,
        goals=[] if recorded.goals is None else entry_goals_out(recorded.goals).goals,
        sets=[
            SetReply(
                exercise_id=row.exercise_id,
                set_type=row.set_type,
                reps=row.reps,
                duration_seconds=row.duration_seconds,
                distance_m=row.distance_m,
                load_kg=row.load_kg,
                effort=row.effort,
                set_target_id=row.set_target_id,
                shown=None
                if shown is None
                else set_text(
                    row, shown.loads.get(row.exercise_id, "kg"), shown.distance
                ),
            )
            for row in recorded.sets
        ],
        splits=[
            SplitReply(
                duration_seconds=s.duration_seconds,
                distance_m=s.distance_m,
                shown=None if unit is None else set_text(s, "kg", unit),
            )
            for s in recorded.splits
        ],
    )


def _session_outcome(
    recorded: training.RecordedSession, shown: Shown | None = None
) -> ToolOutcome:
    entry_id = recorded.entry.id
    result: dict[str, Any] = {
        "entry_id": str(entry_id),
        "kind": "training_session",
        "local_date": recorded.entry.local_date.isoformat(),
    }
    if recorded.replace_rest_offer is not None:
        result["replace_rest_offer"] = str(recorded.replace_rest_offer)
    if recorded.fulfilled is not None:
        result["fulfilled"] = str(recorded.fulfilled)
    if recorded.fulfil_choices:
        result["fulfil_choices"] = [str(i) for i in recorded.fulfil_choices]
    return ToolOutcome(
        reply=session_reply(recorded, shown), result=result, entry_id=entry_id
    )


# --- exercises ----------------------------------------------------------------


class ListExercisesIn(ToolInput):
    pass


class ExercisesReply(BaseModel):
    exercises: list[ExerciseReply]


async def _list_exercises(context: ToolCallContext, _: ListExercisesIn) -> ToolOutcome:
    found = await training.list_exercises(context.sessions, context.actor.user_id)
    return ToolOutcome(
        reply=ExercisesReply(exercises=[_exercise(e) for e in found]),
        result={"read": "exercises"},
    )


class AddExerciseIn(ToolInput):
    name: str = Field(min_length=1, max_length=80)
    load_convention: LoadConvention
    unit: LoadUnit
    measured_by: MeasuredBy = "reps"


async def _add_exercise(context: ToolCallContext, body: AddExerciseIn) -> ToolOutcome:
    exercise = await training.add_exercise(
        context.sessions,
        context.actor,
        exercise_id=context.derived_id(),
        name=body.name,
        load_convention=body.load_convention,
        unit=body.unit,
        measured_by=body.measured_by,
    )
    return ToolOutcome(
        reply=_exercise(exercise), result={"exercise_id": str(exercise.id)}
    )


class EditExerciseIn(ToolInput):
    """Set what is given; leave out what stays. Renaming keeps its history."""

    exercise_id: UUID
    name: str | None = Field(default=None, min_length=1, max_length=80)
    load_convention: LoadConvention | None = None
    unit: LoadUnit | None = None
    measured_by: MeasuredBy | None = None


async def _edit_exercise(context: ToolCallContext, body: EditExerciseIn) -> ToolOutcome:
    exercise = await training.edit_exercise(
        context.sessions,
        context.actor,
        body.exercise_id,
        name=body.name,
        load_convention=body.load_convention,
        unit=body.unit,
        measured_by=body.measured_by,
    )
    return ToolOutcome(
        reply=_exercise(exercise), result={"exercise_id": str(exercise.id)}
    )


class SetFormCuesIn(ToolInput):
    """The whole list that will show, in order, replacing what shows now; send
    null to go back to Koach's cues."""

    exercise_id: UUID
    cues: list[str] | None = Field(max_length=6)


async def _set_form_cues(context: ToolCallContext, body: SetFormCuesIn) -> ToolOutcome:
    exercise = await training.set_form_cues(
        context.sessions, context.actor, body.exercise_id, body.cues
    )
    return ToolOutcome(
        reply=_exercise(exercise), result={"exercise_id": str(exercise.id)}
    )


class ExerciseNoteReply(BaseModel):
    # Null when it was cleared.
    note: UntrustedText | None


class SetExerciseNoteIn(ToolInput):
    """The note replaces any note on the exercise in that session; blank or
    null clears it."""

    entry_id: UUID
    exercise_id: UUID
    note: str | None = Field(max_length=4000)


async def _set_exercise_note(
    context: ToolCallContext, body: SetExerciseNoteIn
) -> ToolOutcome:
    kept = await training.set_exercise_note(
        context.sessions, context.actor, body.entry_id, body.exercise_id, body.note
    )
    return ToolOutcome(
        reply=ExerciseNoteReply(note=kept),
        result={"entry_id": str(body.entry_id), "exercise_id": str(body.exercise_id)},
    )


class ReadExerciseRecordsIn(ToolInput):
    exercise_id: UUID


class RecordsReply(BaseModel):
    exercise: ExerciseReply
    # Loads in kg; amounts in reps, seconds or metres, by the exercise.
    records: PersonalRecords


async def _read_exercise_records(
    context: ToolCallContext, body: ReadExerciseRecordsIn
) -> ToolOutcome:
    user_id = context.actor.user_id
    profile = await get_profile(context.sessions, user_id)
    exercise, records = await training.exercise_records(
        context.sessions, user_id, body.exercise_id, profile.units
    )
    return ToolOutcome(
        reply=RecordsReply(exercise=_exercise(exercise), records=records),
        result={"read": "exercise_records", "exercise_id": str(exercise.id)},
    )


# --- training sessions --------------------------------------------------------


class ListTrainingSessionsIn(ToolInput):
    """Either `start` and `end` (inclusive, at most a year apart, oldest
    first), or the newest `limit` sessions dated before `before`, newest
    first. The other filters apply either way; `exercise` matches an exercise
    name, ignoring case."""

    start: date | None = None
    end: date | None = None
    before: date | None = None
    limit: int | None = Field(default=None, ge=1, le=50)
    activity_type: ActivityType | None = None
    exercise_id: UUID | None = None
    exercise: str | None = Field(default=None, min_length=1, max_length=100)


class SessionsReply(BaseModel):
    training_sessions: list[SessionReply]


async def _list_training_sessions(
    context: ToolCallContext, body: ListTrainingSessionsIn
) -> ToolOutcome:
    found = await training.list_training_sessions(
        context.sessions,
        context.actor.user_id,
        **body.model_dump(exclude_none=True),
    )
    shown = await shown_for(context.sessions, context.actor.user_id)
    return ToolOutcome(
        reply=SessionsReply(training_sessions=[session_reply(s, shown) for s in found]),
        result={
            "read": "training_sessions",
            # References only: `exercise` is the person's words.
            **body.model_dump(mode="json", exclude_none=True, exclude={"exercise"}),
            "found": len(found),
        },
    )


class ReadTrainingSessionIn(ToolInput):
    entry_id: UUID


async def _read_training_session(
    context: ToolCallContext, body: ReadTrainingSessionIn
) -> ToolOutcome:
    found = await training.get_training_session(
        context.sessions, context.actor.user_id, body.entry_id
    )
    return ToolOutcome(
        reply=session_reply(
            found, await shown_for(context.sessions, context.actor.user_id)
        ),
        result={"read": "training_session", "entry_id": str(body.entry_id)},
    )


_ESTIMABLE = {"duration_seconds", "distance"}


class RecordTrainingSessionIn(ToolInput):
    """Only the date and activity type are needed; leave out what wasn't said."""

    local_date: date
    local_time: time | None = None
    activity_type: ActivityType
    duration_seconds: int | None = Field(default=None, ge=0, le=86_400)
    distance: DistanceArg | None = None
    effort: int | None = Field(default=None, ge=1, le=10)
    note: str | None = Field(default=None, max_length=4000)
    sets: list[SetArg] = Field(default_factory=list, max_length=200)
    # A run's splits in order, when the person gave them; its time and
    # distance are their sums unless given.
    splits: list[SplitArg] = Field(default_factory=list, max_length=200)
    # Which of duration_seconds and distance are your estimates.
    estimated: list[str] = Field(default_factory=list)
    # "auto" finds the planned workout it fulfils; an ID when the person names
    # it; null fulfils none.
    fulfils: UUID | Literal["auto"] | None = "auto"
    fulfils_outcome: FulfilOutcome = "done"


def _session_marks(marked: list[str]) -> list[str]:
    unknown = set(marked) - _ESTIMABLE
    if unknown:
        raise ToolInputError("Only duration_seconds and distance can be estimates.")
    return ["distance_m" if name == "distance" else name for name in marked]


async def _record_training_session(
    context: ToolCallContext, body: RecordTrainingSessionIn
) -> ToolOutcome:
    distance = body.distance
    recorded = await training.record_training_session(
        context.sessions,
        context.actor,
        entry_id=context.derived_id(),
        local_date=body.local_date,
        local_time=body.local_time,
        activity_type=body.activity_type,
        duration_seconds=body.duration_seconds,
        distance_m=None if distance is None else metres(distance.value, distance.unit),
        effort=body.effort,
        note=body.note,
        sets=_sets(body.sets),
        splits=splits_in(body.splits),
        estimated=_session_marks(body.estimated),
        fulfils=body.fulfils,
        fulfils_outcome=body.fulfils_outcome,
    )
    return _session_outcome(
        recorded, await shown_for(context.sessions, context.actor.user_id)
    )


class EditTrainingSessionIn(ToolInput):
    """Set the fields given; `null` clears one; `sets` or `splits`, if given,
    replaces that whole list ([] clears the splits)."""

    entry_id: UUID
    local_date: date | None = None
    local_time: time | None = None
    activity_type: ActivityType | None = None
    duration_seconds: int | None = Field(default=None, ge=0, le=86_400)
    distance: DistanceArg | None = None
    effort: int | None = Field(default=None, ge=1, le=10)
    note: str | None = Field(default=None, max_length=4000)
    sets: list[SetArg] | None = Field(default=None, max_length=200)
    splits: list[SplitArg] | None = Field(default=None, max_length=200)
    estimated: list[str] = Field(default_factory=list)


async def _edit_training_session(
    context: ToolCallContext, body: EditTrainingSessionIn
) -> ToolOutcome:
    given = body.model_fields_set
    for name in ("local_date", "activity_type", "sets", "splits"):
        if name in given and getattr(body, name) is None:
            raise ToolInputError(f"{name} can't be null.")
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
        distance = body.distance
        changes["distance_m"] = (
            None if distance is None else metres(distance.value, distance.unit)
        )
    recorded = await training.edit_training_session(
        context.sessions,
        context.actor,
        body.entry_id,
        changes=changes,
        sets=None if body.sets is None else _sets(body.sets),
        splits=None if body.splits is None else splits_in(body.splits),
        estimated=_session_marks(body.estimated),
    )
    return _session_outcome(
        recorded, await shown_for(context.sessions, context.actor.user_id)
    )


TRAINING_TOOLS: tuple[CatalogTool, ...] = (
    CatalogTool(
        name="list_exercises",
        description=(
            "The person's exercise library: each exercise's ID, name, load "
            "convention (total, per hand, or bodyweight plus added), the unit "
            "they use, whether it is measured by reps, time or distance, and "
            "the form cues they see for it."
        ),
        operation="GET /api/exercises",
        input=ListExercisesIn,
        run=_list_exercises,
        writes=False,
    ),
    CatalogTool(
        name="add_exercise",
        description=(
            "Add an exercise to the person's library. A name already there, in "
            "any case, is refused."
        ),
        operation="POST /api/exercises",
        input=AddExerciseIn,
        run=_add_exercise,
        writes=True,
        creates=True,
    ),
    CatalogTool(
        name="edit_exercise",
        description=(
            "Rename an exercise or change its load convention, unit or what it is "
            "measured by. Renaming keeps its history. How it is measured can't "
            "change once it has recorded sets."
        ),
        operation="PATCH /api/exercises/{exercise_id}",
        input=EditExerciseIn,
        run=_edit_exercise,
        writes=True,
    ),
    CatalogTool(
        name="set_form_cues",
        description=(
            "Set the form cues the person sees for an exercise during a "
            "workout: the whole list, in order, replacing what shows now (read "
            "it with list_exercises first, and keep the cues they didn't ask to "
            "change). At most 6, each a short phrase of at most 80 characters. "
            "null goes back to Koach's cues, [] hides them all. Cues are "
            "reminders of form, never advice to push through pain."
        ),
        operation="PUT /api/exercises/{exercise_id}/form-cues",
        input=SetFormCuesIn,
        run=_set_form_cues,
        writes=True,
    ),
    CatalogTool(
        name="set_exercise_note",
        description=(
            "Set the person's note on one exercise in a training session, in "
            "progress or finished: how it felt, a twinge, what to change next "
            "time. Write only what they told you, in their words; it shows as "
            "their note beside the exercise next time. It replaces any note "
            "already there (read it first and keep what they didn't ask to "
            "change); blank clears it. The note on the whole session is the "
            "session's `note`."
        ),
        operation="PUT /api/training-sessions/{entry_id}/exercise-notes/{exercise_id}",
        input=SetExerciseNoteIn,
        run=_set_exercise_note,
        writes=True,
    ),
    CatalogTool(
        name="read_exercise_records",
        description=(
            "An exercise's personal records, derived from recorded working sets: "
            "best estimated one-rep max, heaviest load for 1, 3, 5, 8 and 10 reps, "
            "set records, or for time and distance exercises the longest set and "
            "heaviest load for a time or distance. Loads in kg."
        ),
        operation="GET /api/exercises/{exercise_id}/records",
        input=ReadExerciseRecordsIn,
        run=_read_exercise_records,
        writes=False,
    ),
    CatalogTool(
        name="list_training_sessions",
        description=(
            "The person's finished training sessions with their sets: between "
            "two dates, oldest first, or the newest ones before a date, newest "
            "first. Filter by activity_type, exercise_id or exercise (a name). "
            "For the last session with an exercise, give exercise and limit 1. "
            "Loads in kg, distances in metres, durations in seconds."
        ),
        operation="GET /api/training-sessions",
        input=ListTrainingSessionsIn,
        run=_list_training_sessions,
        writes=False,
    ),
    CatalogTool(
        name="read_training_session",
        description="One training session with its sets.",
        operation="GET /api/training-sessions/{entry_id}",
        input=ReadTrainingSessionIn,
        run=_read_training_session,
        writes=False,
    ),
    CatalogTool(
        name="record_training_session",
        description=(
            "Record a training session the person asked you to record that was "
            "not a planned workout (for a planned one, use "
            "record_session_from_plan): its "
            "activity type and date, and whatever they said of duration, "
            "distance, effort (1 to 10), a note and sets. Use exercise IDs from "
            "list_exercises. Leave out anything they didn't say. Leave `fulfils` "
            "as auto: the one unrecorded planned workout of that activity on "
            "that date is marked done, and the reply's `fulfilled` names it, "
            "so tell them. When they name a planned workout, send its plan item "
            "ID as `fulfils` instead (and `fulfils_outcome` partly_done if they "
            "say so). If the reply has `fulfil_choices` or `replace_rest_offer`, "
            "tell them they can mark which plan it was, or the planned rest "
            "replaced, with one tap on Week; don't record either yourself. "
            "When they give a run's splits (mile by mile, from their watch), "
            "send them in order as `splits`, each its time and distance; the "
            "last is often shorter. Never make splits up from an average."
        ),
        operation="POST /api/training-sessions",
        input=RecordTrainingSessionIn,
        run=_record_training_session,
        writes=True,
    ),
    CatalogTool(
        name="edit_training_session",
        description=(
            "Change a training session as the person asked. Send `sets` only to "
            "replace the whole list of sets, and `splits` only to replace every "
            "split of a run ([] removes them)."
        ),
        operation="PATCH /api/training-sessions/{entry_id}",
        input=EditTrainingSessionIn,
        run=_edit_training_session,
        writes=True,
    ),
)
