"""Seasons, goals, systems, habits, habit targets and check-ins (T16, TDD 5.2).

Every write is one transaction through `unit_of_work`, so it and its audit rows
commit together, and the audit log names whoever wrote it, person or agent
(ADR 0005). A check-in also keeps the source of whoever first answered it; a
later change never moves that credit (constitution 1.4, ADR 0008).

The same operations serve the person in the browser and agents through the
tool catalog (`services/tools/seasons.py`). No operation here checks who
created a row: the agent mode, which the catalog's write wrapper enforces, is
the only limit on an agent (ADR 0008, D22).

Rules (D2, D11, D17, D18, SEA-1 to SEA-5, T71), the pure ones in
`domain.seasons`:
- goals and systems are peers in a season; a system serves one or more of its
  season's goals (`system_goals`), and each habit has one home system;
- every goal has at least one system: adding a goal names a new system created
  with it, existing systems of its season, or both, with client-chosen IDs so
  a retry returns the same rows. Ending or unlinking the last live system of a
  live goal is refused with `last_system`;
- removing a goal ends it and each system serving only it, with their habits;
  removing a system or habit ends it and the habits under it. Removing again
  keeps the earlier date. A parent is locked while something is added under it
  or it is removed, so nothing live is left under an ended parent;
- making another season current changes only which season is current;
- a goal's kind, end date and reading are fixed once it is added (SEA-2f);
- a habit target from a date applies to every period whose last day is on or
  after it, until the next one;
- a period holds one check-in answer; answering again replaces it.

A personal-record goal reads one of the User's exercises measured by reps
(T13); the exercise is share-locked while the goal is added, so how it is
measured can't change under it.
"""

import uuid
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.dates import local_date
from koach.domain.seasons import (
    GOAL_FIXED,
    GoalReading,
    HabitMeasure,
    Problems,
    Target,
    in_force,
    period_of,
    shows_in,
)
from koach.errors import AppError, ErrorDetail, NotFoundError
from koach.models.seasons import CheckIn, Goal, Habit, HabitTarget, Season, System
from koach.repositories.profiles import ProfileRepository
from koach.repositories.seasons import (
    CheckInRepository,
    ChildRepository,
    GoalRepository,
    HabitRepository,
    HabitTargetRepository,
    SeasonRepository,
    SystemGoalRepository,
    SystemRepository,
)
from koach.repositories.training import ExerciseRepository
from koach.services.unit_of_work import Actor, unit_of_work

now: Callable[[], datetime] = lambda: datetime.now(UTC)  # noqa: E731
"""The clock; tests replace it to remove something on a given day."""


class InvalidSeasonInputError(AppError):
    """A combination the rules in TDD 5.2 do not allow, named field by field."""

    status_code = 422
    code = "validation_failed"

    def __init__(self, problems: Problems) -> None:
        super().__init__(
            "The request is not valid.",
            [ErrorDetail(field=name, problem=problem) for name, problem in problems],
        )


class LastSystemError(AppError):
    status_code = 409
    code = "last_system"

    def __init__(self) -> None:
        super().__init__(
            "Every goal needs at least one system, and this is the last one "
            "serving a goal. Add another system to that goal first, or remove "
            "the goal instead."
        )


class EndedError(AppError):
    status_code = 409
    code = "ended"

    def __init__(self, what: str) -> None:
        super().__init__(
            f"This {what} has been removed, so nothing can be added to it."
        )


class GoalFixedError(AppError):
    status_code = 409
    code = "goal_fixed"

    def __init__(self, names: list[str]) -> None:
        super().__init__(
            "A goal's kind, end date and what it reads are set when it is added "
            f"({', '.join(names)}). Remove the goal and add another."
        )


class OtherSeasonSystemError(AppError):
    status_code = 409
    code = "system_of_another_season"

    def __init__(self) -> None:
        super().__init__("A habit can move only to another system of its season.")


class NotACheckInError(AppError):
    status_code = 409
    code = "not_a_check_in"

    def __init__(self) -> None:
        super().__init__("Only a check-in habit takes a yes or no answer.")


class CheckInHasNoTargetError(AppError):
    status_code = 409
    code = "check_in_has_no_target"

    def __init__(self) -> None:
        super().__init__("A check-in habit is answered yes or no and has no target.")


@dataclass
class HabitView:
    habit: Habit
    # In force on the period's last day (D2).
    target: HabitTarget | None
    check_in: CheckIn | None
    period_start: date
    period_end: date


@dataclass
class SystemView:
    system: System
    # The goals it serves, in the order they were linked (T71).
    goal_ids: list[UUID]
    habits: list[HabitView] = field(default_factory=list)


@dataclass
class GoalView:
    goal: Goal
    systems: list[SystemView] = field(default_factory=list)


@dataclass
class SeasonView:
    season: Season
    on: date
    goals: list[GoalView] = field(default_factory=list)

    def habits(self) -> list[HabitView]:
        """Each habit shown once: a system serving several goals shows under
        each of them, but its habits are its own (T71)."""
        seen: dict[UUID, HabitView] = {}
        for goal in self.goals:
            for system in goal.systems:
                for view in system.habits:
                    seen.setdefault(view.habit.id, view)
        return list(seen.values())


# --- helpers ------------------------------------------------------------------


def _refuse(problems: Problems) -> None:
    if problems:
        raise InvalidSeasonInputError(problems)


def _text(name: str, value: str | None, required: bool = False) -> str | None:
    """Trimmed text; a required one must not be blank, an optional blank is absent."""
    trimmed = value.strip() if value is not None else ""
    if not trimmed:
        _refuse([(name, "must not be blank")] if required else [])
        return None
    return trimmed


def _set_text(
    row: object, changes: Mapping[str, Any], name: str, required: bool = False
) -> None:
    """Set a text field given in `changes`; the same value writes nothing."""
    if name in changes:
        value = _text(name, changes[name], required)
        if value != getattr(row, name):
            setattr(row, name, value)


async def _today(session: AsyncSession, user_id: UUID) -> date:
    profile = await ProfileRepository(session, user_id).current()
    if profile is None:
        raise NotFoundError("This account has no profile yet. Sign in again.")
    return local_date(now(), profile.time_zone)


def _found[M](row: M | None) -> M:
    if row is None:
        raise NotFoundError()
    return row


async def _placement(
    rows: ChildRepository,
    actor: Actor,
    row_id: UUID,
    parent: Goal | System | Season,
    started_on: date | None,
    what: str,
) -> dict[str, Any]:
    """Where a new goal, system or habit goes, and when it starts.

    Repeating a create answers with the original row, so a repeat takes what
    the first one stored: its parent (a habit may have moved since), position,
    start and end (constitution 3.4). A new row under a removed parent is
    refused; the caller has locked the parent.
    """
    earlier = await rows.any_with_id(row_id)
    if earlier is not None:
        return {
            rows.parent_key: getattr(earlier, rows.parent_key),
            "position": earlier.position,
            "started_on": started_on or earlier.started_on,
            "ended_on": earlier.ended_on,
        }
    if getattr(parent, "ended_on", None) is not None:
        raise EndedError(what)
    return {
        rows.parent_key: parent.id,
        "position": await rows.next_position(parent.id),
        "started_on": started_on or await _today(rows.session, actor.user_id),
        "ended_on": None,
    }


# --- seasons ------------------------------------------------------------------


async def _make_current(seasons: SeasonRepository, season_id: UUID) -> Season:
    """Make the season current; read after the lock, so the later call wins."""
    await seasons.lock_current()
    season = _found(await seasons.fresh(season_id))
    if not season.is_current:
        await seasons.clear_current_except(season_id)
        season.is_current = True
        await seasons.session.flush()
    return season


def _check_dates(starts_on: date | None, ends_on: date | None) -> None:
    if starts_on is None:
        _refuse([("starts_on", "a season always has a start date")])
    elif ends_on is not None and ends_on < starts_on:
        _refuse([("ends_on", "on or after starts_on")])


async def create_season(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    *,
    season_id: UUID,
    name: str,
    starts_on: date,
    ends_on: date | None = None,
    current: bool = False,
) -> Season:
    """Start a season (SEA-1); `current` also makes it the current one."""
    _check_dates(starts_on, ends_on)
    async with unit_of_work(actor, sessions) as session:
        seasons = SeasonRepository(session, actor.user_id)
        season = await seasons.create(
            season_id,
            name=_text("name", name, required=True),
            starts_on=starts_on,
            ends_on=ends_on,
        )
        if current:
            season = await _make_current(seasons, season.id)
    return season


async def edit_season(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    season_id: UUID,
    changes: Mapping[str, Any],
) -> Season:
    """Set a season's name or dates; the fields given are set, the rest kept."""
    async with unit_of_work(actor, sessions) as session:
        season = _found(await SeasonRepository(session, actor.user_id).get(season_id))
        _set_text(season, changes, "name", required=True)
        starts_on = changes.get("starts_on", season.starts_on)
        ends_on = changes.get("ends_on", season.ends_on)
        _check_dates(starts_on, ends_on)
        if starts_on != season.starts_on:
            season.starts_on = starts_on
        if ends_on != season.ends_on:
            season.ends_on = ends_on
    return season


async def make_season_current(
    sessions: async_sessionmaker[AsyncSession], actor: Actor, season_id: UUID
) -> Season:
    """Make this the current season (D11): nothing ends and no entry moves."""
    async with unit_of_work(actor, sessions) as session:
        return await _make_current(SeasonRepository(session, actor.user_id), season_id)


async def read_current_season(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, on: date | None = None
) -> SeasonView | None:
    """The current season's tree for the periods holding `on`; None without one."""
    async with sessions() as session:
        season = await SeasonRepository(session, user_id).current()
        return None if season is None else await season_tree(session, season, on)


async def read_season(
    sessions: async_sessionmaker[AsyncSession],
    user_id: UUID,
    season_id: UUID,
    on: date | None = None,
) -> SeasonView:
    """A season's tree for the periods holding `on` (today by default)."""
    async with sessions() as session:
        season = _found(await SeasonRepository(session, user_id).get(season_id))
        return await season_tree(session, season, on)


async def season_tree(
    session: AsyncSession, season: Season, on: date | None
) -> SeasonView:
    """The goals, systems and habits that show in the periods holding `on`.

    Each habit comes with the target in force on its period's last day and its
    check-in answer for that period. A goal or system shows while live on
    `on`, or while one of its habits shows.
    """
    user_id = season.user_id
    day = on or await _today(session, user_id)
    goals = await GoalRepository(session, user_id).under([season.id])
    systems = await SystemRepository(session, user_id).under([season.id])
    serves: dict[UUID, list[UUID]] = defaultdict(list)
    for link in await SystemGoalRepository(session, user_id).of(
        [s.id for s in systems]
    ):
        serves[link.system_id].append(link.goal_id)
    habits = await HabitRepository(session, user_id).under([s.id for s in systems])
    shown = [h for h in habits if shows_in(h.period, day, h.started_on, h.ended_on)]
    targets: dict[UUID, list[HabitTarget]] = defaultdict(list)
    for target in await HabitTargetRepository(session, user_id).for_habits(
        [h.id for h in shown]
    ):
        targets[target.habit_id].append(target)
    periods = {h.id: period_of(h.period, day) for h in shown}
    answers = await CheckInRepository(session, user_id).for_periods(
        [(h.id, periods[h.id][0]) for h in shown if h.measure == "check_in"]
    )
    habits_of: dict[UUID, list[HabitView]] = defaultdict(list)
    for habit in shown:
        first, last = periods[habit.id]
        habits_of[habit.system_id].append(
            HabitView(
                habit,
                in_force(targets[habit.id], last),
                answers.get((habit.id, first)),
                first,
                last,
            )
        )
    # A system serving several goals shows under each of them.
    systems_of: dict[UUID, list[SystemView]] = defaultdict(list)
    for system in systems:
        if habits_of[system.id] or shows_in(
            "day", day, system.started_on, system.ended_on
        ):
            view = SystemView(system, serves[system.id], habits_of[system.id])
            for goal_id in view.goal_ids:
                systems_of[goal_id].append(view)
    views = []
    for goal in goals:
        live = shows_in("day", day, goal.started_on, goal.ended_on)
        # A goal no longer live shows only with systems that ended too, as
        # earlier periods' habits show; a shared system goes on without it.
        shown = [
            view
            for view in systems_of[goal.id]
            if live or view.system.ended_on is not None
        ]
        if live or shown:
            views.append(GoalView(goal, shown))
    return SeasonView(season, day, views)


async def _readable_exercise(
    session: AsyncSession, user_id: UUID, exercise_id: UUID | None
) -> None:
    """A personal-record goal reads a live exercise of the User, measured by reps."""
    if exercise_id is None:
        return  # the reading's own check names the missing exercise
    exercise = await ExerciseRepository(session, user_id).locked(exercise_id)
    if exercise is None:
        _refuse([("exercise_id", "not an exercise in your library")])
    elif exercise.measured_by != "reps":
        _refuse(
            [
                (
                    "exercise_id",
                    "a personal-record goal reads an exercise measured by reps",
                )
            ]
        )


# --- goals --------------------------------------------------------------------


async def _season_systems(
    systems: SystemRepository, season_id: UUID, system_ids: Sequence[UUID]
) -> None:
    """Existing systems a new goal names: live systems of the goal's season."""
    for system_id in system_ids:
        system = await systems.lock(system_id)
        if system is None or system.season_id != season_id:
            _refuse([("system_ids", "a system of this goal's season")])
        elif system.ended_on is not None:
            raise EndedError("system")


async def add_goal(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    *,
    goal_id: UUID,
    season_id: UUID,
    title: str,
    reading: GoalReading,
    system_id: UUID | None = None,
    system_title: str | None = None,
    when_where: str | None = None,
    system_ids: Sequence[UUID] = (),
    identity: str | None = None,
    started_on: date | None = None,
) -> tuple[Goal, SystemView | None]:
    """Add a goal with the systems serving it, in one transaction (SEA-2, T71).

    Every goal has at least one system: a new one created with it
    (`system_id`), existing live systems of its season (`system_ids`), or
    both. Repeating it returns the goal and its new system; the same IDs with
    different input conflict. `started_on`, the day it counts from, defaults
    to today.
    """
    if system_id is None and not system_ids:
        _refuse([("systems", "a goal needs a system: a new one, or system_ids")])
    async with unit_of_work(actor, sessions) as session:
        if reading.reads == "personal_record":
            await _readable_exercise(session, actor.user_id, reading.exercise_id)
        season = _found(await SeasonRepository(session, actor.user_id).get(season_id))
        goals = GoalRepository(session, actor.user_id)
        systems = SystemRepository(session, actor.user_id)
        links = SystemGoalRepository(session, actor.user_id)
        repeat = await goals.any_with_id(goal_id) is not None
        placed = await _placement(goals, actor, goal_id, season, started_on, "season")
        _refuse(reading.problems(placed["started_on"]))
        if not repeat:
            await _season_systems(systems, season.id, system_ids)
        goal = await goals.create(
            goal_id,
            title=_text("title", title, required=True),
            identity=_text("identity", identity),
            **placed,
            **reading.columns(),
        )
        first = None
        if system_id is not None:
            # A repeat compares with what is stored: the system may serve other
            # goals since, so its legacy goal_id may have moved.
            earlier = await systems.any_with_id(system_id) if repeat else None
            system = await systems.create(
                system_id,
                title=_text("system_title", system_title, required=True),
                when_where=_text("when_where", when_where),
                goal_id=goal.id if earlier is None else earlier.goal_id,
                **await _placement(
                    systems, actor, system_id, season, placed["started_on"], "season"
                ),
            )
            if earlier is None:
                await links.link(system.id, [goal.id])
            served = [link.goal_id for link in await links.of([system.id])]
            first = SystemView(system, served)
        if not repeat:
            for existing in system_ids:
                await links.link(existing, [goal.id])
    return goal, first


async def edit_goal(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    goal_id: UUID,
    changes: Mapping[str, Any],
) -> Goal:
    """Set a goal's title or identity line (SEA-2f).

    Changing its kind, end date or what it reads is refused with `goal_fixed`;
    giving the value it already has is not a change.
    """
    async with unit_of_work(actor, sessions) as session:
        goal = _found(await GoalRepository(session, actor.user_id).get(goal_id))
        fixed = sorted(
            name
            for name in GOAL_FIXED
            if name in changes and changes[name] != getattr(goal, name)
        )
        if fixed:
            raise GoalFixedError(fixed)
        _set_text(goal, changes, "title", required=True)
        _set_text(goal, changes, "identity")
    return goal


async def remove_goal(
    sessions: async_sessionmaker[AsyncSession], actor: Actor, goal_id: UUID
) -> Goal:
    """End the goal today, with each system serving only it and their habits.

    A system that also serves another live goal goes on (T71). Removing it
    again keeps the earlier date. Entries, goal values and links stay.
    """
    async with unit_of_work(actor, sessions) as session:
        goal = _found(await GoalRepository(session, actor.user_id).lock(goal_id))
        if goal.ended_on is not None:
            return goal
        day = await _today(session, actor.user_id)
        goal.ended_on = day
        await session.flush()
        served = await _served_by(session, actor.user_id, [goal_id])
        alone = [s.id for s in served if not s.goals]
        await SystemRepository(session, actor.user_id).end(alone, day)
        await HabitRepository(session, actor.user_id).end_live(alone, day)
    return goal


# --- systems ------------------------------------------------------------------


@dataclass
class _Serving:
    """A live system serving a goal, and the other live goals it serves."""

    id: UUID
    goals: set[UUID]


async def _served_by(
    session: AsyncSession, user_id: UUID, goal_ids: Sequence[UUID]
) -> list[_Serving]:
    """The live systems serving these goals, each with the other live goals it
    serves besides `goal_ids`."""
    # Locked, so two goals sharing a system removed at once run one after the
    # other, and the second sees the first goal ended.
    systems = await SystemRepository(session, user_id).serving(goal_ids, locked=True)
    serves: dict[UUID, set[UUID]] = defaultdict(set)
    for link in await SystemGoalRepository(session, user_id).of(
        [s.id for s in systems]
    ):
        serves[link.system_id].add(link.goal_id)
    live = {
        g.id
        for g in await GoalRepository(session, user_id).with_ids(
            list({g for found in serves.values() for g in found})
        )
        if g.ended_on is None
    }
    return [_Serving(s.id, (serves[s.id] & live) - set(goal_ids)) for s in systems]


async def _check_still_served(
    session: AsyncSession, user_id: UUID, system_id: UUID, goal_ids: Sequence[UUID]
) -> None:
    """Refuse leaving a live goal with no live system once `system_id` stops
    serving it (T71). Each goal is locked first, so two removals at once cannot
    both pass the check."""
    goals = GoalRepository(session, user_id)
    for goal_id in sorted(set(goal_ids)):
        goal = await goals.lock(goal_id)
        if goal is None or goal.ended_on is not None:
            continue
        others = [
            s
            for s in await SystemRepository(session, user_id).serving([goal_id])
            if s.id != system_id
        ]
        if not others:
            raise LastSystemError()


async def _new_goals(
    session: AsyncSession, user_id: UUID, goal_ids: Sequence[UUID]
) -> list[Goal]:
    """Goals a system starts serving: live goals of one season, locked."""
    goals = GoalRepository(session, user_id)
    found = [_found(await goals.lock(g)) for g in sorted(set(goal_ids))]
    if len({g.season_id for g in found}) > 1:
        _refuse([("goal_ids", "goals of one season")])
    if any(g.ended_on is not None for g in found):
        raise EndedError("goal")
    return found


async def add_system(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    *,
    system_id: UUID,
    goal_ids: Sequence[UUID],
    title: str,
    when_where: str | None = None,
    started_on: date | None = None,
) -> SystemView:
    """Add a system serving one or more live goals of one season (SEA-2a, T71).

    Repeating it returns the system with the goals it serves now.
    """
    ordered = list(dict.fromkeys(goal_ids))
    if not ordered:
        _refuse([("goal_ids", "a system serves at least one goal")])
    async with unit_of_work(actor, sessions) as session:
        systems = SystemRepository(session, actor.user_id)
        links = SystemGoalRepository(session, actor.user_id)
        earlier = await systems.any_with_id(system_id)
        if earlier is None:
            goals = await _new_goals(session, actor.user_id, ordered)
            parent: Season | System = _found(
                await SeasonRepository(session, actor.user_id).get(goals[0].season_id)
            )
            first_goal = ordered[0]
        else:
            # `_placement` takes a repeat's place from the original.
            parent, first_goal = earlier, earlier.goal_id
        system = await systems.create(
            system_id,
            title=_text("title", title, required=True),
            when_where=_text("when_where", when_where),
            goal_id=first_goal,
            **await _placement(systems, actor, system_id, parent, started_on, "season"),
        )
        if earlier is None:
            await links.link(system.id, ordered)
        served = [link.goal_id for link in await links.of([system.id])]
    return SystemView(system, served)


async def edit_system(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    system_id: UUID,
    changes: Mapping[str, Any],
) -> SystemView:
    """Set a system's title, its when-and-where line, or the goals it serves.

    `goal_ids` replaces the goals it serves with one or more live goals of its
    season. Dropping a goal it is the last live system of is refused (T71).
    """
    async with unit_of_work(actor, sessions) as session:
        systems = SystemRepository(session, actor.user_id)
        links = SystemGoalRepository(session, actor.user_id)
        system = _found(await systems.get(system_id))
        served = [link.goal_id for link in await links.of([system_id])]
        wanted = changes.get("goal_ids")
        if wanted is not None and set(wanted) != set(served):
            if not wanted:
                _refuse([("goal_ids", "a system serves at least one goal")])
            if system.ended_on is not None:
                raise EndedError("system")
            dropped = [g for g in served if g not in set(wanted)]
            added = [g for g in dict.fromkeys(wanted) if g not in set(served)]
            # Every goal touched, locked in one order, so two edits swapping
            # goals cannot deadlock.
            goals = GoalRepository(session, actor.user_id)
            for goal_id in sorted({*dropped, *added}):
                await goals.lock(goal_id)
            await _check_still_served(session, actor.user_id, system_id, dropped)
            if added and any(
                g.season_id != system.season_id
                for g in await _new_goals(session, actor.user_id, added)
            ):
                _refuse([("goal_ids", "goals of the system's season")])
            system = _found(await systems.lock(system_id))
            await links.unlink(system_id, dropped)
            await links.link(system_id, added)
            served = [g for g in served if g not in dropped] + added
            # Kept for the release before T71, until T84 drops it.
            system.goal_id = served[0]
        _set_text(system, changes, "title", required=True)
        _set_text(system, changes, "when_where")
    return SystemView(system, served)


async def remove_system(
    sessions: async_sessionmaker[AsyncSession], actor: Actor, system_id: UUID
) -> SystemView:
    """End the system and its habits today, unless a live goal it serves has no
    other live system: that is refused with `last_system` (T71).

    The goals are locked first, so two removals at once cannot both pass the
    check and leave a goal with none. Removing it again keeps the earlier date.
    """
    async with unit_of_work(actor, sessions) as session:
        systems = SystemRepository(session, actor.user_id)
        system = _found(await systems.get(system_id))
        served = [
            link.goal_id
            for link in await SystemGoalRepository(session, actor.user_id).of(
                [system_id]
            )
        ]
        if system.ended_on is None:
            await _check_still_served(session, actor.user_id, system_id, served)
            system = _found(await systems.lock(system_id))
        if system.ended_on is None:
            day = await _today(session, actor.user_id)
            system.ended_on = day
            await HabitRepository(session, actor.user_id).end_live([system_id], day)
    return SystemView(system, served)


# --- habits -------------------------------------------------------------------


def _target_id(habit_id: UUID, effective_from: date) -> UUID:
    """One row per habit and date, so setting a date's target again updates it."""
    return uuid.uuid5(habit_id, f"target/{effective_from.isoformat()}")


def _check_target(measure: str, target: Target) -> None:
    if measure == "check_in":
        raise CheckInHasNoTargetError()
    _refuse(target.problems())


async def add_habit(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    *,
    habit_id: UUID,
    system_id: UUID,
    title: str,
    measure: HabitMeasure,
    cue: str | None = None,
    target: Target | None = None,
    started_on: date | None = None,
) -> tuple[Habit, HabitTarget | None]:
    """Add a habit to a system, with its first target from the day it starts."""
    _refuse(measure.problems())
    if target is not None:
        _check_target(measure.measure, target)
    async with unit_of_work(actor, sessions) as session:
        system = _found(await SystemRepository(session, actor.user_id).lock(system_id))
        habits = HabitRepository(session, actor.user_id)
        placed = await _placement(habits, actor, habit_id, system, started_on, "system")
        habit = await habits.create(
            habit_id,
            title=_text("title", title, required=True),
            cue=_text("cue", cue),
            **placed,
            period=measure.period,
            measure=measure.measure,
            matcher=measure.matcher,
            activity_type=measure.activity_type,
            nutrient=measure.nutrient,
            food_label=measure.food_label,
            measurement_kind=measure.measurement_kind,
        )
        written = None
        if target is not None and target.value is not None:
            written = await HabitTargetRepository(session, actor.user_id).set(
                _target_id(habit_id, habit.started_on),
                habit_id=habit_id,
                effective_from=habit.started_on,
                value=target.value,
                direction=target.direction,
                tolerance=target.tolerance,
            )
    return habit, written


async def edit_habit(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    habit_id: UUID,
    changes: Mapping[str, Any],
) -> Habit:
    """Set a habit's title or cue, or move it to another system of its season.

    Moving keeps its history and targets (TDD 5.2).
    """
    async with unit_of_work(actor, sessions) as session:
        habit = _found(await HabitRepository(session, actor.user_id).get(habit_id))
        _set_text(habit, changes, "title", required=True)
        _set_text(habit, changes, "cue")
        moved_to = changes.get("system_id")
        if moved_to is not None and moved_to != habit.system_id:
            systems = SystemRepository(session, actor.user_id)
            current = _found(await systems.get(habit.system_id))
            target = _found(await systems.lock(moved_to))
            if target.season_id != current.season_id:
                raise OtherSeasonSystemError()
            if target.ended_on is not None:
                raise EndedError("system")
            habit.system_id = moved_to
    return habit


async def remove_habit(
    sessions: async_sessionmaker[AsyncSession], actor: Actor, habit_id: UUID
) -> Habit:
    """End the habit today; removing it again keeps the earlier date (D2)."""
    async with unit_of_work(actor, sessions) as session:
        habit = _found(await HabitRepository(session, actor.user_id).get(habit_id))
        if habit.ended_on is None:
            habit.ended_on = await _today(session, actor.user_id)
    return habit


async def set_habit_target(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    habit_id: UUID,
    effective_from: date,
    target: Target,
) -> HabitTarget:
    """Set the habit's target from a date (SEA-4); a target of none is awareness only.

    It applies to each period whose last day is on or after the date, until a
    later one, so a week habit's target set on Wednesday applies to that week.
    Setting it again sets the same value.
    """
    async with unit_of_work(actor, sessions) as session:
        habit = _found(await HabitRepository(session, actor.user_id).get(habit_id))
        _check_target(habit.measure, target)
        if effective_from < habit.started_on:
            _refuse([("effective_from", "on or after the day the habit started")])
        return await HabitTargetRepository(session, actor.user_id).set(
            _target_id(habit_id, effective_from),
            habit_id=habit_id,
            effective_from=effective_from,
            value=target.value,
            direction=target.direction,
            tolerance=target.tolerance,
        )


# --- check-ins ----------------------------------------------------------------


async def _check_in_period(
    session: AsyncSession, user_id: UUID, habit_id: UUID, day: date
) -> date:
    habit = _found(await HabitRepository(session, user_id).get(habit_id))
    if habit.measure != "check_in":
        raise NotACheckInError()
    first, _ = period_of(habit.period, day)
    if not shows_in(habit.period, day, habit.started_on, habit.ended_on):
        _refuse([("day", "the habit does not run in this period")])
    if first > await _today(session, user_id):
        _refuse([("day", "a period that has not started")])
    return first


async def answer_check_in(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    *,
    check_in_id: UUID,
    habit_id: UUID,
    day: date,
    answer: bool,
) -> CheckIn:
    """Answer a check-in habit for the period holding `day` (SEA-5).

    A period keeps one answer: answering again replaces it, through any
    interface, and the audit log keeps the earlier one. A new answer takes the
    actor's source (constitution 1.4); a changed one keeps its first source.
    """
    async with unit_of_work(actor, sessions) as session:
        period_start = await _check_in_period(session, actor.user_id, habit_id, day)
        return await CheckInRepository(session, actor.user_id).answer(
            check_in_id,
            habit_id=habit_id,
            period_start=period_start,
            answer=answer,
            source=actor.source,
            agent_id=actor.agent_id,
        )


async def clear_check_in(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    habit_id: UUID,
    day: date,
) -> None:
    """Make the period's check-in unanswered again; clearing again does nothing."""
    async with unit_of_work(actor, sessions) as session:
        period_start = await _check_in_period(session, actor.user_id, habit_id, day)
        answers = CheckInRepository(session, actor.user_id)
        found = await answers.for_period(habit_id, period_start)
        if found is not None:
            await answers.soft_delete(found.id)
