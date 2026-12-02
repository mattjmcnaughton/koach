"""Seasons, goals, systems, habits, habit targets and check-ins (T16).

The person's routes, from the browser; agents call the same services through
the tool catalog with their own credential, so every write here has the person
as its source (constitution 1.4).
"""

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from koach.dependencies import CurrentUserDep, Sessions
from koach.dtos.goals import SeasonsOut, seasons_out
from koach.dtos.seasons import (
    CheckInIn,
    CheckInOut,
    CurrentSeasonOut,
    GoalAddedOut,
    GoalEdit,
    GoalIn,
    GoalOut,
    HabitAddedOut,
    HabitEdit,
    HabitIn,
    HabitOut,
    SeasonEdit,
    SeasonIn,
    SeasonOut,
    SeasonTreeOut,
    SystemEdit,
    SystemIn,
    SystemOut,
    TargetIn,
    TargetOut,
    measure,
    reading,
    season_out,
    system_out,
    target,
    tree_out,
)
from koach.middleware import request_id
from koach.services import goals, seasons
from koach.services.auth import CurrentUser
from koach.services.unit_of_work import Actor

router = APIRouter(prefix="/api", tags=["seasons"])

On = Annotated[date | None, Query(description="A day of the period to show")]


def _person(user: CurrentUser) -> Actor:
    return Actor(
        user_id=user.user_id,
        source="person",
        interface="web",
        request_id=request_id.get(),
    )


# --- seasons ------------------------------------------------------------------


@router.get("/seasons")
async def list_seasons(
    user: CurrentUserDep, sessions: Sessions, response: Response
) -> SeasonsOut:
    """Every season, newest first, with which one is current and its goals.

    Each goal's status reads as of the season's end date once it has passed,
    otherwise today (SEA-10).
    """
    response.headers["Cache-Control"] = "no-store"
    return seasons_out(await goals.seasons_with_goals(sessions, user.user_id))


@router.post("/seasons")
async def create_season(
    body: SeasonIn, user: CurrentUserDep, sessions: Sessions
) -> SeasonOut:
    """Start a season; `current: true` also makes it current."""
    return season_out(
        await seasons.create_season(
            sessions,
            _person(user),
            season_id=body.id,
            name=body.name,
            starts_on=body.starts_on,
            ends_on=body.ends_on,
            current=body.current,
        )
    )


@router.get("/seasons/current")
async def read_current_season(
    user: CurrentUserDep, sessions: Sessions, response: Response, on: On = None
) -> CurrentSeasonOut:
    """The current season's goals, systems and habits for the periods holding `on`."""
    response.headers["Cache-Control"] = "no-store"
    view = await seasons.read_current_season(sessions, user.user_id, on)
    return CurrentSeasonOut(current=None if view is None else tree_out(view))


@router.get("/seasons/{season_id}")
async def read_season(
    season_id: UUID,
    user: CurrentUserDep,
    sessions: Sessions,
    response: Response,
    on: On = None,
) -> SeasonTreeOut:
    """A season's goals, systems and habits for the periods holding `on`."""
    response.headers["Cache-Control"] = "no-store"
    return tree_out(await seasons.read_season(sessions, user.user_id, season_id, on))


@router.patch("/seasons/{season_id}")
async def edit_season(
    season_id: UUID, body: SeasonEdit, user: CurrentUserDep, sessions: Sessions
) -> SeasonOut:
    """Set a season's name or dates."""
    return season_out(
        await seasons.edit_season(
            sessions, _person(user), season_id, body.model_dump(exclude_unset=True)
        )
    )


@router.post("/seasons/{season_id}/make-current")
async def make_season_current(
    season_id: UUID, user: CurrentUserDep, sessions: Sessions
) -> SeasonOut:
    """Make this the current season; nothing ends and no entry moves."""
    return season_out(
        await seasons.make_season_current(sessions, _person(user), season_id)
    )


# --- goals --------------------------------------------------------------------


@router.post("/goals")
async def add_goal(
    body: GoalIn, user: CurrentUserDep, sessions: Sessions
) -> GoalAddedOut:
    """Add a goal with the systems serving it: a new one, existing ones, or both."""
    first = body.first_system
    goal, system = await seasons.add_goal(
        sessions,
        _person(user),
        goal_id=body.id,
        season_id=body.season_id,
        title=body.title,
        identity=body.identity,
        started_on=body.started_on,
        reading=reading(body),
        system_id=None if first is None else first.id,
        system_title=None if first is None else first.title,
        when_where=None if first is None else first.when_where,
        system_ids=body.system_ids,
    )
    return GoalAddedOut(
        goal=GoalOut.model_validate(goal),
        system=None if system is None else system_out(system),
    )


@router.patch("/goals/{goal_id}")
async def edit_goal(
    goal_id: UUID, body: GoalEdit, user: CurrentUserDep, sessions: Sessions
) -> GoalOut:
    """Set a goal's title or identity line."""
    return GoalOut.model_validate(
        await seasons.edit_goal(
            sessions, _person(user), goal_id, body.model_dump(exclude_unset=True)
        )
    )


@router.delete("/goals/{goal_id}")
async def remove_goal(
    goal_id: UUID, user: CurrentUserDep, sessions: Sessions
) -> GoalOut:
    """End the goal, its systems and habits today; nothing is deleted."""
    return GoalOut.model_validate(
        await seasons.remove_goal(sessions, _person(user), goal_id)
    )


# --- systems ------------------------------------------------------------------


@router.post("/systems")
async def add_system(
    body: SystemIn, user: CurrentUserDep, sessions: Sessions
) -> SystemOut:
    """Add a system serving one or more goals of a season."""
    return system_out(
        await seasons.add_system(
            sessions,
            _person(user),
            system_id=body.id,
            goal_ids=body.goal_ids,
            title=body.title,
            when_where=body.when_where,
            started_on=body.started_on,
        )
    )


@router.patch("/systems/{system_id}")
async def edit_system(
    system_id: UUID, body: SystemEdit, user: CurrentUserDep, sessions: Sessions
) -> SystemOut:
    """Set a system's title, when-and-where line, or the goals it serves."""
    return system_out(
        await seasons.edit_system(
            sessions, _person(user), system_id, body.model_dump(exclude_unset=True)
        )
    )


@router.delete("/systems/{system_id}")
async def remove_system(
    system_id: UUID, user: CurrentUserDep, sessions: Sessions
) -> SystemOut:
    """End the system and its habits today; never a live goal's last system."""
    return system_out(await seasons.remove_system(sessions, _person(user), system_id))


# --- habits -------------------------------------------------------------------


@router.post("/habits")
async def add_habit(
    body: HabitIn, user: CurrentUserDep, sessions: Sessions
) -> HabitAddedOut:
    """Add a habit, with its first target from the day it starts."""
    habit, written = await seasons.add_habit(
        sessions,
        _person(user),
        habit_id=body.id,
        system_id=body.system_id,
        title=body.title,
        cue=body.cue,
        started_on=body.started_on,
        measure=measure(body),
        target=None if body.target is None else target(body.target),
    )
    return HabitAddedOut(
        habit=HabitOut.model_validate(habit),
        target=None if written is None else TargetOut.model_validate(written),
    )


@router.patch("/habits/{habit_id}")
async def edit_habit(
    habit_id: UUID, body: HabitEdit, user: CurrentUserDep, sessions: Sessions
) -> HabitOut:
    """Set a habit's title or cue, or move it to another system of its goal."""
    return HabitOut.model_validate(
        await seasons.edit_habit(
            sessions, _person(user), habit_id, body.model_dump(exclude_unset=True)
        )
    )


@router.delete("/habits/{habit_id}")
async def remove_habit(
    habit_id: UUID, user: CurrentUserDep, sessions: Sessions
) -> HabitOut:
    """End the habit today."""
    return HabitOut.model_validate(
        await seasons.remove_habit(sessions, _person(user), habit_id)
    )


@router.put("/habits/{habit_id}/targets/{effective_from}")
async def set_habit_target(
    habit_id: UUID,
    effective_from: date,
    body: TargetIn,
    user: CurrentUserDep,
    sessions: Sessions,
) -> TargetOut:
    """Set the habit's target from a date; no value means none from then."""
    written = await seasons.set_habit_target(
        sessions, _person(user), habit_id, effective_from, target(body)
    )
    return TargetOut.model_validate(written)


@router.put("/habits/{habit_id}/check-ins/{day}")
async def answer_check_in(
    habit_id: UUID,
    day: date,
    body: CheckInIn,
    user: CurrentUserDep,
    sessions: Sessions,
) -> CheckInOut:
    """Answer the check-in for the period holding `day`; again replaces it."""
    answered = await seasons.answer_check_in(
        sessions,
        _person(user),
        check_in_id=body.id,
        habit_id=habit_id,
        day=day,
        answer=body.answer,
    )
    return CheckInOut.model_validate(answered)


@router.delete(
    "/habits/{habit_id}/check-ins/{day}", status_code=status.HTTP_204_NO_CONTENT
)
async def clear_check_in(
    habit_id: UUID, day: date, user: CurrentUserDep, sessions: Sessions
) -> None:
    """Make the period unanswered again."""
    await seasons.clear_check_in(sessions, _person(user), habit_id, day)
