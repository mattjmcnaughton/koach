"""An exercise's personal records, derived from recorded working sets (TRN-8, TDD 7).

Computed on read, never entered (constitution 1.6). Warm-up sets and unknown
values never make a record, and there are no volume records.

An exercise measured by reps has:
- its best estimated one-rep max and its date (none for bodyweight plus added);
- the heaviest load lifted for at least 1, 3, 5, 8 and 10 reps, where a set
  counts for every rep count it reaches;
- set records: the heaviest load at which every working set of one session
  reached at least N reps, such as "3 × 5 at 205 lb". A session counts when it
  has two or more working sets and every one has its reps and load known.

An exercise measured by time or distance has two: its longest working set, and
the heaviest load used for at least a given time or distance, such as "32 kg
per hand for 40 m".

Bodyweight-plus-added exercises keep records on the added load, where
"Bodyweight" is an added load of 0. Loads are in kg. A tie keeps the earlier
date: a record is when it was first reached.
"""

from collections.abc import Hashable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from koach.domain.one_rep_max import estimated_one_rep_max
from koach.domain.training import LoadConvention, MeasuredBy, SetValues

REP_COUNTS: tuple[int, ...] = (1, 3, 5, 8, 10)
# Times, in seconds, with a heaviest-load record for at least that long.
SECONDS: tuple[int, ...] = (30, 45, 60, 90, 120)
# Distances with a heaviest-load record, in the profile's units; the service
# passes them in metres.
METRIC_DISTANCES_M: tuple[Decimal, ...] = tuple(Decimal(n) for n in (20, 40, 60, 100))


@dataclass(frozen=True)
class DatedSet:
    """A recorded set with its session and the session's date."""

    session: Hashable
    local_date: date
    values: SetValues


@dataclass(frozen=True)
class OneRepMaxRecord:
    load_kg: Decimal
    local_date: date


@dataclass(frozen=True)
class RepRecord:
    reps: int
    load_kg: Decimal
    local_date: date


@dataclass(frozen=True)
class SetRecord:
    sets: int
    reps: int
    load_kg: Decimal
    local_date: date


@dataclass(frozen=True)
class LongestRecord:
    """Seconds for an exercise measured by time, metres for one by distance."""

    amount: Decimal
    local_date: date


@dataclass(frozen=True)
class LoadForRecord:
    amount: Decimal
    load_kg: Decimal
    local_date: date


@dataclass(frozen=True)
class PersonalRecords:
    one_rep_max: OneRepMaxRecord | None = None
    reps: list[RepRecord] = field(default_factory=list)
    sets: list[SetRecord] = field(default_factory=list)
    longest: LongestRecord | None = None
    load_for: list[LoadForRecord] = field(default_factory=list)


def _amount(measured_by: MeasuredBy, values: SetValues) -> Decimal | None:
    if measured_by == "time":
        seconds = values.duration_seconds
        return None if seconds is None else Decimal(seconds)
    return values.distance_m


def personal_records(
    measured_by: MeasuredBy,
    load_convention: LoadConvention,
    sets: Iterable[DatedSet],
    distances_m: Sequence[Decimal] = METRIC_DISTANCES_M,
) -> PersonalRecords:
    """The records `sets` of one exercise make; `distances_m` for distance ones."""
    working = sorted(
        (s for s in sets if s.values.set_type == "working"),
        key=lambda s: s.local_date,
    )
    if measured_by == "reps":
        return _rep_records(load_convention, working)
    return _amount_records(
        measured_by,
        working,
        tuple(Decimal(n) for n in SECONDS)
        if measured_by == "time"
        else tuple(distances_m),
    )


def _rep_records(
    load_convention: LoadConvention, working: list[DatedSet]
) -> PersonalRecords:
    known = [
        (s, s.values.reps, s.values.load_kg)
        for s in working
        if s.values.reps is not None and s.values.load_kg is not None
    ]

    one_rep_max: OneRepMaxRecord | None = None
    if load_convention != "bodyweight_plus":
        for s, reps, load in known:
            estimate = estimated_one_rep_max(load, reps, "working")
            if estimate is not None and (
                one_rep_max is None or estimate > one_rep_max.load_kg
            ):
                one_rep_max = OneRepMaxRecord(estimate, s.local_date)

    rep_records = []
    for count in REP_COUNTS:
        best: RepRecord | None = None
        for s, reps, load in known:
            if reps >= count and (best is None or load > best.load_kg):
                best = RepRecord(count, load, s.local_date)
        if best is not None:
            rep_records.append(best)

    by_session: dict[Hashable, list[DatedSet]] = {}
    for s in working:
        by_session.setdefault(s.session, []).append(s)
    schemes: dict[tuple[int, int], SetRecord] = {}
    for session_sets in by_session.values():
        values = [s.values for s in session_sets]
        if len(values) < 2 or any(v.reps is None or v.load_kg is None for v in values):
            continue
        reps = min(v.reps for v in values if v.reps is not None)
        if reps < 1:
            continue  # A missed rep is a failed attempt, not "2 × 0".
        load = min(v.load_kg for v in values if v.load_kg is not None)
        record = SetRecord(len(values), reps, load, session_sets[0].local_date)
        current = schemes.get((record.sets, record.reps))
        if current is None or load > current.load_kg:
            schemes[(record.sets, record.reps)] = record
    set_records = sorted(schemes.values(), key=lambda r: (-r.sets, r.reps))

    return PersonalRecords(one_rep_max=one_rep_max, reps=rep_records, sets=set_records)


def _amount_records(
    measured_by: MeasuredBy, working: list[DatedSet], thresholds: Sequence[Decimal]
) -> PersonalRecords:
    measured = [
        (s, amount)
        for s in working
        if (amount := _amount(measured_by, s.values)) is not None
    ]

    longest: LongestRecord | None = None
    for s, amount in measured:
        if longest is None or amount > longest.amount:
            longest = LongestRecord(amount, s.local_date)

    load_for = []
    for threshold in thresholds:
        best: LoadForRecord | None = None
        for s, amount in measured:
            load = s.values.load_kg
            if (
                load is not None
                and amount >= threshold
                and (best is None or load > best.load_kg)
            ):
                best = LoadForRecord(threshold, load, s.local_date)
        if best is not None:
            load_for.append(best)

    return PersonalRecords(longest=longest, load_for=load_for)
