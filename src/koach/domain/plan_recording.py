"""Recording a session from its plan (T73, core refactor plan 1.3).

"Did it as planned" records **the plan's sets**: each set target becomes a
recorded set that names it (`set_target_id`), with the target's values. What
the plan doesn't fix stays unknown, never guessed (constitution 1.1):

- reps given as a range (4–6) or as many as possible;
- a load given as a percentage that doesn't resolve for that day;
- a run segment's time, when it is planned by distance, and its distance,
  when it is planned by time (a 2:00 jog).

"As planned, except…" is the same with only the differences named: a set of
an exercise changed (by its number among that exercise's sets in the plan,
from 1, as read_plan_item lists them), removed, or added. The server expands
the rest, so an agent never retypes sets (§4).

The **suggested outcome** compares each working target with the set that
answers it: Done when every one was met, Partly done when one was missed,
removed, came in under its reps, load or distance, or (for a run segment)
ran slower than its pace range. Unknown is never a miss and never met: a
range left unknown or an untimed segment decides nothing. Warm-ups, a run's
warm-up, jog and cool-down segments, and added sets decide nothing. The
person confirms it.

A **steady run** is a plan whose one target is a rep with a pace range
("5 mi @ 8:45–9:15"). When the run has splits, its splits judge that rep: it
is on pace when no split ran slower than the range, so one slow mile counts
even when the average hides it. A last split shorter than the others (the
0.2 mi left over) decides nothing. A plan with warm-up, jog or cool-down
segments is not steady: its splits can't be told apart from its reps, so
each rep's own time judges it.

Pure, with no database (constitution 3.2).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Literal
from uuid import UUID

from koach.domain.set_targets import SetTarget
from koach.domain.training import MeasuredBy, SetType, SetValues, Split

MissKind = Literal["not_done", "reps", "load", "distance", "time", "pace"]
SuggestedOutcome = Literal["done", "partly_done"]
Field = Literal["reps", "duration_seconds", "distance_m", "load_kg"]

_AMOUNTS: tuple[Field, ...] = ("reps", "duration_seconds", "distance_m", "load_kg")


@dataclass(frozen=True)
class PlannedExercise:
    """One exercise of the plan with its targets, by set target ID, in order."""

    exercise_id: UUID
    measured_by: MeasuredBy
    targets: Sequence[tuple[UUID, SetTarget]]


@dataclass(frozen=True)
class PlannedSet:
    """A set target as a set: what the plan fixes, and what it leaves unknown."""

    exercise_id: UUID
    measured_by: MeasuredBy
    set_target_id: UUID
    # Its number among the exercise's sets in the plan, from 1.
    number: int
    target: SetTarget
    # The target's load in kg: absolute, or its percentage resolved for the
    # workout's date; None when unknown.
    load_kg: Decimal | None

    def values(self) -> SetValues:
        t = self.target
        exact = t.reps_min if not t.amrap and t.reps_min == t.reps_max else None
        return SetValues(
            set_type=t.set_type,
            reps=exact,
            duration_seconds=t.duration_seconds,
            distance_m=t.distance_m,
            load_kg=self.load_kg,
        )

    def unknown(self) -> list[Field]:
        """What a set recorded as planned leaves unknown."""
        values = self.values()
        missing: list[Field] = []
        if self.measured_by == "reps" and values.reps is None:
            missing.append("reps")
        if self.measured_by == "time" and values.duration_seconds is None:
            missing.append("duration_seconds")
        if self.measured_by == "distance":
            # A segment has a pace once both are known.
            if values.duration_seconds is None:
                missing.append("duration_seconds")
            if values.distance_m is None:
                missing.append("distance_m")
        if self.target.load_kind == "percent" and self.load_kg is None:
            missing.append("load_kg")
        return missing


def expand(
    exercises: Sequence[PlannedExercise], loads: Mapping[UUID, Decimal | None]
) -> list[PlannedSet]:
    """The plan's set targets as sets, in plan order.

    `loads` gives each percentage target's load for the workout's date.
    """
    planned: list[PlannedSet] = []
    numbers: dict[UUID, int] = {}
    for exercise in exercises:
        for target_id, target in exercise.targets:
            numbers[exercise.exercise_id] = numbers.get(exercise.exercise_id, 0) + 1
            load = (
                loads.get(target_id)
                if target.load_kind == "percent"
                else target.load_kg
            )
            planned.append(
                PlannedSet(
                    exercise.exercise_id,
                    exercise.measured_by,
                    target_id,
                    numbers[exercise.exercise_id],
                    target,
                    load,
                )
            )
    return planned


@dataclass(frozen=True)
class SetChange:
    """One difference from the plan, as the person said it.

    `number` names a planned set of `exercise_id` (from 1); None adds a set.
    Only the values said are given, metric; `remove` drops the set.
    """

    exercise_id: UUID
    number: int | None = None
    remove: bool = False
    set_type: SetType = "working"
    reps: int | None = None
    duration_seconds: int | None = None
    distance_m: Decimal | None = None
    load_kg: Decimal | None = None

    def said(self) -> dict[str, int | Decimal]:
        return {f: getattr(self, f) for f in _AMOUNTS if getattr(self, f) is not None}


class ChangeError(ValueError):
    """A change that doesn't fit the plan; `index` is its place in the list."""

    def __init__(self, index: int, problem: str) -> None:
        super().__init__(problem)
        self.index = index
        self.problem = problem


@dataclass(frozen=True)
class RecordedFromPlan:
    """A recorded set's values, the target it answers, and which values came
    from the plan unchanged, were changed, or stay unknown."""

    values: SetValues
    set_target_id: UUID | None
    number: int | None
    from_plan: tuple[Field, ...] = ()
    changed: tuple[Field, ...] = ()
    # Said where the plan left it open, such as reps inside a range.
    stated: tuple[Field, ...] = ()
    unknown: tuple[Field, ...] = ()


def describe(planned: PlannedSet | None, values: SetValues) -> RecordedFromPlan:
    """Which of a set's values came from the plan unchanged, were changed,
    were said where the plan left them open, or stay unknown.

    `planned` is the set target it answers; None for a set the plan didn't
    have, whose every value was said.
    """
    if planned is None:
        said = tuple(f for f in _AMOUNTS if getattr(values, f) is not None)
        return RecordedFromPlan(
            values=values, set_target_id=None, number=None, changed=said
        )
    plan = planned.values()
    open_ = set(planned.unknown())
    from_plan: list[Field] = []
    changed: list[Field] = []
    stated: list[Field] = []
    unknown: list[Field] = []
    for f in _AMOUNTS:
        want, got = getattr(plan, f), getattr(values, f)
        if want is not None:
            (from_plan if got == want else changed).append(f)
        elif got is None:
            if f in open_:
                unknown.append(f)
        elif f in open_ and _inside(planned.target, f, got):
            stated.append(f)
        else:
            changed.append(f)
    return RecordedFromPlan(
        values,
        planned.set_target_id,
        planned.number,
        tuple(from_plan),
        tuple(changed),
        tuple(stated),
        tuple(unknown),
    )


def apply(
    planned: Sequence[PlannedSet], changes: Sequence[SetChange]
) -> list[tuple[UUID, SetValues, UUID | None]]:
    """The plan's sets with the changes made, in plan order, as (exercise,
    values, set target); an added set comes after its exercise's last set,
    or at the end."""
    by_key = {(p.exercise_id, p.number): p for p in planned}
    edits: dict[tuple[UUID, int], SetChange] = {}
    added: list[SetChange] = []
    for index, change in enumerate(changes):
        if change.number is None:
            if change.remove:
                raise ChangeError(index, "name the set number to remove")
            if not change.said():
                raise ChangeError(index, "an added set needs what was done")
            added.append(change)
            continue
        key = (change.exercise_id, change.number)
        if key not in by_key:
            count = sum(1 for p in planned if p.exercise_id == change.exercise_id)
            raise ChangeError(
                index,
                f"the plan has {count} set{'s' if count != 1 else ''} of this "
                "exercise; leave out the number to add one",
            )
        if key in edits:
            raise ChangeError(index, "this set is already changed; say it once")
        if not change.remove and not change.said():
            raise ChangeError(index, "say what changed, or remove the set")
        edits[key] = change

    recorded: list[tuple[UUID, SetValues, UUID | None]] = []
    for p in planned:
        change = edits.get((p.exercise_id, p.number))
        if change is not None and change.remove:
            continue
        values = p.values()
        if change is not None:
            values = replace(values, **change.said())
        recorded.append((p.exercise_id, values, p.set_target_id))
    for change in added:
        values = SetValues(
            set_type=change.set_type,
            reps=change.reps,
            duration_seconds=change.duration_seconds,
            distance_m=change.distance_m,
            load_kg=change.load_kg,
        )
        last = max(
            (i for i, r in enumerate(recorded) if r[0] == change.exercise_id),
            default=len(recorded) - 1,
        )
        recorded.insert(last + 1, (change.exercise_id, values, None))
    return recorded


def _inside(target: SetTarget, name: Field, value: int | Decimal) -> bool:
    """Whether a value said where the plan left it open is within the plan:
    reps inside the range (or at least the floor of as many as possible), and
    any time or distance of a segment."""
    if name != "reps":
        return True
    low = target.reps_min or 0
    return value >= low and (
        target.amrap or target.reps_max is None or value <= target.reps_max
    )


@dataclass(frozen=True)
class Miss:
    """A working target that wasn't met: which, how, planned and actual."""

    exercise_id: UUID
    number: int
    kind: MissKind
    # Reps, kg, metres, seconds, or seconds per km for a pace; None when not done.
    planned: Decimal | None = None
    actual: Decimal | None = None
    # A steady run's slow split, numbered from 1, when splits judged it.
    split: int | None = None


@dataclass(frozen=True)
class Suggestion:
    outcome: SuggestedOutcome
    misses: list[Miss]


def pace_s_per_km(seconds: int, metres: Decimal) -> Decimal:
    """Seconds per km, to a tenth of a second."""
    return (Decimal(seconds) * 1000 / metres).quantize(Decimal("0.1"))


def _miss(p: PlannedSet, actual: SetValues) -> Miss | None:
    t = p.target

    def missed(kind: MissKind, planned, got) -> Miss:
        return Miss(p.exercise_id, p.number, kind, Decimal(planned), Decimal(got))

    if t.reps_min is not None and actual.reps is not None and actual.reps < t.reps_min:
        return missed("reps", t.reps_min, actual.reps)
    if (
        p.load_kg is not None
        and actual.load_kg is not None
        and actual.load_kg < p.load_kg
    ):
        return missed("load", p.load_kg, actual.load_kg)
    if (
        t.distance_m is not None
        and actual.distance_m is not None
        and actual.distance_m < t.distance_m
    ):
        return missed("distance", t.distance_m, actual.distance_m)
    if (
        p.measured_by == "time"
        and t.duration_seconds is not None
        and actual.duration_seconds is not None
        and actual.duration_seconds < t.duration_seconds
    ):
        return missed("time", t.duration_seconds, actual.duration_seconds)
    if (
        t.pace_max_s_per_km is not None
        and actual.duration_seconds is not None
        and actual.distance_m
        and _slower(t.pace_max_s_per_km, actual.duration_seconds, actual.distance_m)
    ):
        return missed(
            "pace",
            t.pace_max_s_per_km,
            pace_s_per_km(actual.duration_seconds, actual.distance_m),
        )
    return None


def _slower(limit: Decimal, seconds: int, metres: Decimal) -> bool:
    """Whether a pace is slower than its range's limit, in seconds per km.

    Compared at the precision the limit is stored in, so a run exactly at a
    per-mile limit is on pace.
    """
    exact = Decimal(seconds) * 1000 / metres
    return exact.quantize(Decimal("0.000001")) > limit


def steady_target(targets: Sequence[tuple[UUID, SetTarget]]) -> UUID | None:
    """The one target of a steady run, whose splits judge it; else None.

    A plan is steady when its only target is a rep with a pace range. With
    warm-up, jog or cool-down segments its splits span them too, so they
    can't judge a rep.
    """
    if len(targets) != 1:
        return None
    target_id, target = targets[0]
    if target.pace_max_s_per_km is None or not is_rep(target.set_type, target.label):
        return None
    return target_id


def judged_splits(splits: Sequence[Split]) -> list[tuple[int, Split]]:
    """The splits that judge a steady run, numbered from 1: every one but a
    last split shorter than the others, the 0.2 mi left over."""
    numbered = list(enumerate(splits, start=1))
    if len(splits) > 1 and splits[-1].distance_m < max(
        s.distance_m for s in splits[:-1]
    ):
        numbered.pop()
    return numbered


def slow_split(target: SetTarget, splits: Sequence[Split]) -> tuple[int, Split] | None:
    """A steady run's slowest split that ran slower than its range, if any."""
    limit = target.pace_max_s_per_km
    if limit is None:
        return None
    slow = [
        (n, s)
        for n, s in judged_splits(splits)
        if _slower(limit, s.duration_seconds, s.distance_m)
    ]
    return (
        max(slow, key=lambda ns: Decimal(ns[1].duration_seconds) / ns[1].distance_m)
        if slow
        else None
    )


_EASY = ("warm_up", "jog", "cool_down")


def is_rep(set_type: SetType, label: str | None) -> bool:
    """A target that decides the outcome: a working set, and not a run's
    warm-up, jog or cool-down, whatever set type it was planned with."""
    return set_type == "working" and label not in _EASY


def paces_known(
    paced: Sequence[UUID],
    answered: Mapping[UUID, SetValues],
    by_splits: UUID | None = None,
) -> bool:
    """Whether a run's paces are known well enough to progress (T85).

    `paced` are the plan's reps with a pace range, by set target ID, and
    `answered` the recorded segment answering each. Every one answered, each
    with its time and distance: a rep left out or untimed has an unknown
    pace, and unknown is never on pace (constitution 1.1). `by_splits` is a
    steady run's rep when its splits judge it, so its own time may be unknown.
    """
    return bool(paced) and all(
        (s := answered.get(t)) is not None
        and (
            t == by_splits
            or (
                s.duration_seconds is not None
                and s.distance_m is not None
                and s.distance_m > 0
            )
        )
        for t in paced
    )


def suggest(
    planned: Sequence[PlannedSet],
    recorded: Mapping[UUID, SetValues],
    splits: Sequence[Split] = (),
) -> Suggestion:
    """Done when every working target was met; otherwise Partly done.

    `recorded` is each answered target's recorded values, by set target ID,
    and `splits` the session's, which judge a steady run's pace. The caller
    passes none when the session added a segment the plan didn't have, whose
    split would be judged as the rep's.
    """
    steady = (
        steady_target([(p.set_target_id, p.target) for p in planned])
        if splits
        else None
    )
    misses: list[Miss] = []
    for p in planned:
        if not is_rep(p.target.set_type, p.target.label):
            continue
        actual = recorded.get(p.set_target_id)
        if actual is None:
            misses.append(Miss(p.exercise_id, p.number, "not_done"))
        elif p.set_target_id == steady:
            # Its distance as any rep's; its pace by its splits, not its average.
            if (miss := _miss(p, replace(actual, duration_seconds=None))) is not None:
                misses.append(miss)
            elif (slow := slow_split(p.target, splits)) is not None:
                number, split = slow
                assert p.target.pace_max_s_per_km is not None
                misses.append(
                    Miss(
                        p.exercise_id,
                        p.number,
                        "pace",
                        p.target.pace_max_s_per_km,
                        pace_s_per_km(split.duration_seconds, split.distance_m),
                        split=number,
                    )
                )
        elif (miss := _miss(p, actual)) is not None:
            misses.append(miss)
    return Suggestion("partly_done" if misses else "done", misses)
