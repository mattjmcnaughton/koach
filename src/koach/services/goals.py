"""Goal values and goal status (T18, TDD 5.2, 7.2, D18, SEA-2c to SEA-2g).

Every write is one transaction through `unit_of_work`, so it and its audit rows
commit together, and the audit log names whoever wrote it (ADR 0005). A value
keeps the source of whoever recorded it; an edit never moves that credit
(constitution 1.4, ADR 0008). The person records values in the browser and
agents through the catalog (`services/tools/goals.py`), at the person's
explicit request; no operation here checks who recorded a value, so an agent
may edit or delete the person's, as the agent mode allows (D22).

Recording (SEA-2e), repeat-safe (constitution 3.4):
- it takes a client-chosen ID, so repeating it returns the original value;
- a date holds one value per goal: recording on a date that has one replaces
  it, and the earlier one is soft-deleted, so the audit log keeps it; the
  goal is locked first, so two at once replace one another;
- a value is refused for a goal that doesn't read goal values, for a removed
  goal, and for a date before the goal started or after today, on recording
  and on editing alike; moving one onto a date that has one is a conflict;
- deleting again changes nothing.

Goal values are never estimates, so they carry no estimate marks. A body
weight's mark reaches its goal's status, and no write here touches one.

Status is computed on every read, never stored (constitution 1.6); the rules
are pure, in `domain.goal_status`. Reading every goal's status takes a fixed
number of queries however many goals the season has. The season list reads
here too (`seasons_with_goals`, SEA-10), since each season carries its goals'
status, and services/seasons cannot import this module back.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.goal_status import (
    DayValue,
    GoalRule,
    GoalStatus,
    best_times,
    goal_status,
    latest_per_day,
    personal_records,
)
from koach.errors import AppError
from koach.models.goal_values import GoalValue
from koach.models.seasons import Goal, Season
from koach.repositories.goal_values import (
    GoalValueRepository,
    body_weights,
    runs,
    working_sets,
)
from koach.repositories.seasons import GoalRepository, SeasonRepository
from koach.services.seasons import EndedError, InvalidSeasonInputError, _found, _today
from koach.services.unit_of_work import Actor, unit_of_work


class NotGoalValuesError(AppError):
    status_code = 409
    code = "goal_reads_something_else"

    def __init__(self) -> None:
        super().__init__(
            "This goal reads the log, not values you record, so it takes none."
        )


@dataclass(frozen=True)
class GoalStatusView:
    # None when no season is current.
    season_id: UUID | None
    today: date
    goals: list[tuple[Goal, GoalStatus]]


def _check(goal: Goal, on_date: date, today: date) -> None:
    """Whether the goal takes a value on this date (SEA-2e)."""
    if goal.reads != "goal_values":
        raise NotGoalValuesError()
    if goal.ended_on is not None:
        raise EndedError("goal")
    if on_date < goal.started_on:
        raise InvalidSeasonInputError(
            [("on_date", "on or after the day the goal started")]
        )
    if on_date > today:
        raise InvalidSeasonInputError([("on_date", "today or earlier")])


async def _locked_goal(session: AsyncSession, user_id: UUID, goal_id: UUID) -> Goal:
    """The goal, locked so a value and the goal's removal run one at a time."""
    return _found(await GoalRepository(session, user_id).lock(goal_id))


async def record_goal_value(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    *,
    value_id: UUID,
    goal_id: UUID,
    on_date: date,
    value: Decimal,
) -> GoalValue:
    """Record the goal's value for a date, replacing the date's value if it has one."""
    async with unit_of_work(actor, sessions) as session:
        values = GoalValueRepository(session, actor.user_id)
        fields = {
            "goal_id": goal_id,
            "on_date": on_date,
            "value": value,
            "source": actor.source,
            "agent_id": actor.agent_id,
        }
        # A repeat is answered by create with the original, never replaced or
        # refused because the goal or the day has moved on since.
        if await values.recorded(value_id):
            return await values.create(value_id, **fields)
        goal = await _locked_goal(session, actor.user_id, goal_id)
        # Checked again under the lock: a concurrent repeat of this ID may
        # have committed while this one waited.
        if await values.recorded(value_id):
            return await values.create(value_id, **fields)
        _check(goal, on_date, await _today(session, actor.user_id))
        current = await values.on(goal_id, on_date)
        if current is not None:
            await values.soft_delete(current.id)
        return await values.create(value_id, **fields)


async def edit_goal_value(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    value_id: UUID,
    changes: Mapping[str, Any],
) -> GoalValue:
    """Set a value's date or number; the fields given are set, the rest kept."""
    async with unit_of_work(actor, sessions) as session:
        values = GoalValueRepository(session, actor.user_id)
        row = _found(await values.get(value_id))
        goal = await _locked_goal(session, actor.user_id, row.goal_id)
        written = {
            name: changes[name]
            for name in ("on_date", "value")
            if changes.get(name) is not None and changes[name] != getattr(row, name)
        }
        _check(
            goal,
            written.get("on_date", row.on_date),
            await _today(session, actor.user_id),
        )
        # Moving onto a date that has a value breaks the unique index: a
        # conflict, as for a day total.
        if written:
            await values.update(value_id, **written, updated_at=func.now())
            await session.refresh(row)
    return row


async def delete_goal_value(
    sessions: async_sessionmaker[AsyncSession], actor: Actor, value_id: UUID
) -> None:
    """Soft-delete a goal value; deleting again, or another User's, does nothing."""
    async with unit_of_work(actor, sessions) as session:
        await GoalValueRepository(session, actor.user_id).soft_delete(value_id)


async def list_goal_values(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, goal_id: UUID
) -> list[GoalValue]:
    """A goal's live values, newest first (SEA-2e)."""
    async with sessions() as session:
        _found(await GoalRepository(session, user_id).get(goal_id))
        return list(await GoalValueRepository(session, user_id).newest_first(goal_id))


def rule_of(goal: Goal) -> GoalRule:
    return GoalRule(
        kind=goal.kind,
        direction=goal.direction,
        threshold=goal.threshold,
        started_on=goal.started_on,
        threshold_high=goal.threshold_high,
        end_date=goal.end_date,
        ended_on=goal.ended_on,
    )


async def _statuses(
    session: AsyncSession,
    user_id: UUID,
    goals: Sequence[Goal],
    as_of: Mapping[UUID, date],
) -> list[tuple[Goal, GoalStatus]]:
    """Each goal's status as of its season's day in `as_of`.

    One query each for every goal value, and every weigh-in, working set and
    run up to the latest as-of day, however many goals. An achievement counts
    only from its start, but reads from the first day of the log, so its
    all-time best shows beside it (T71).
    """
    if not goals:
        return []
    first = min(date.min if g.kind == "reach" else g.started_on for g in goals)
    last = max(as_of.values())
    reading = {g.reads for g in goals}
    values = await GoalValueRepository(session, user_id).for_goals(
        [g.id for g in goals if g.reads == "goal_values"]
    )
    weights = (
        latest_per_day(await body_weights(session, user_id, first, last))
        if "body_weight" in reading
        else []
    )
    sets = (
        await working_sets(
            session,
            user_id,
            [g.exercise_id for g in goals if g.exercise_id is not None],
            first,
            last,
        )
        if "personal_record" in reading
        else []
    )
    run_facts = (
        await runs(session, user_id, first, last) if "best_time" in reading else []
    )

    def series(goal: Goal) -> list[DayValue]:
        match goal.reads:
            case "goal_values":
                return values.get(goal.id, [])
            case "body_weight":
                return weights
            case "personal_record":
                assert goal.exercise_id is not None and goal.reps is not None
                return personal_records(sets, goal.exercise_id, goal.reps)
            case "best_time":
                assert goal.distance_m is not None
                return best_times(run_facts, goal.distance_m)

    return [
        (goal, goal_status(rule_of(goal), series(goal), as_of[goal.season_id]))
        for goal in goals
    ]


async def read_goal_status(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID
) -> GoalStatusView:
    """Each current-season goal's status as of today (7.2).

    One query each for the profile, the season, its goals, every goal value
    and every weigh-in since the earliest goal started, however many goals.
    """
    async with sessions() as session:
        today = await _today(session, user_id)
        season = await SeasonRepository(session, user_id).current()
        if season is None:
            return GoalStatusView(None, today, [])
        goals = await GoalRepository(session, user_id).under([season.id])
        return GoalStatusView(
            season.id,
            today,
            await _statuses(session, user_id, goals, {season.id: today}),
        )


@dataclass(frozen=True)
class SeasonGoals:
    """A season with its goals, each with its status as of `as_of` (SEA-10)."""

    season: Season
    as_of: date
    goals: list[tuple[Goal, GoalStatus]]


def season_as_of(season: Season, today: date) -> date:
    """The season's end date once it has passed, otherwise today (TDD R2 Q14)."""
    if season.ends_on is not None and season.ends_on < today:
        return season.ends_on
    return today


async def seasons_with_goals(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID
) -> list[SeasonGoals]:
    """Every season, newest first, with its goals and their status (SEA-10).

    A goal removed on or before its season's as-of day is left out; one
    removed later stays, read as of the day before it was removed or the
    season's as-of day, whichever is earlier. A goal that starts after that
    day stays too, with nothing counted yet, so a season planned ahead lists
    its goals. One query each for the profile, the seasons, their goals and
    what the goals read, however many seasons and goals.
    """
    async with sessions() as session:
        today = await _today(session, user_id)
        found = await SeasonRepository(session, user_id).newest_first()
        as_of = {s.id: season_as_of(s, today) for s in found}
        goals = [
            g
            for g in await GoalRepository(session, user_id).under(list(as_of))
            if g.ended_on is None or g.ended_on > as_of[g.season_id]
        ]
        statuses = await _statuses(session, user_id, goals, as_of)
    return [
        SeasonGoals(s, as_of[s.id], [r for r in statuses if r[0].season_id == s.id])
        for s in found
    ]
