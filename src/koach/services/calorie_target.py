"""Maintenance calories, the suggested calorie target, and adopting it (T44).

R2 TDD 5.1, D28, ACC-5, ACC-6. The calculation is worked out on each read
from the profile and the latest weigh-in (`domain/calories.py`) and never
stored (constitution 1.6).

Adopting sets a calorie habit's target from today through the habit target
operation's own repository write (R1 TDD 5.2), so earlier days keep the target
that applied then, and adopting again the same day sets the same row. A habit
qualifies when it is a day habit of the current season, live today, summing
calories. The adopted target keeps the direction and tolerance in force; with
no target in force it is "about" with ± 150 kcal (Q6 default, awaiting Matt).
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.calories import CalorieInputs, CalorieTarget, calorie_target
from koach.domain.seasons import Target
from koach.errors import AppError
from koach.models.seasons import HabitTarget
from koach.repositories.goal_values import latest_body_weight
from koach.repositories.profiles import ProfileRepository
from koach.repositories.seasons import HabitTargetRepository, SeasonRepository
from koach.services.profile import _found as _profile
from koach.services.seasons import (
    HabitView,
    _check_target,
    _target_id,
    _today,
    season_tree,
)
from koach.services.unit_of_work import Actor, unit_of_work

# The target an adopted value takes when its habit has none in force (Q6).
DEFAULT_TOLERANCE = Decimal(150)


class NotACalorieHabitError(AppError):
    status_code = 409
    code = "not_a_calorie_habit"

    def __init__(self) -> None:
        super().__init__(
            "The calorie target goes on a day habit of the current season that "
            "sums calories."
        )


class CalorieTargetUnavailableError(AppError):
    status_code = 409
    code = "calorie_target_unavailable"

    def __init__(self, calculation: CalorieTarget) -> None:
        if calculation.missing:
            message = "Koach can't suggest a target yet: something it needs is missing."
        elif calculation.target is None:
            message = "Add a calorie aim first."
        else:
            message = "The suggested target is not above zero. Check your calorie aim."
        super().__init__(message)


@dataclass(frozen=True)
class CalorieTargetView:
    calculation: CalorieTarget
    # The date of the weigh-in it reads.
    weight_on: date | None
    # Each with the target in force today.
    habits: list[HabitView]


async def _calorie_habits(
    session: AsyncSession, user_id: UUID, today: date
) -> list[HabitView]:
    """The current season's day habits summing calories that show today."""
    season = await SeasonRepository(session, user_id).current()
    if season is None:
        return []
    tree = await season_tree(session, season, today)
    return [
        view
        for goal in tree.goals
        for system in goal.systems
        for view in system.habits
        if view.habit.period == "day"
        and view.habit.matcher == "nutrient"
        and view.habit.nutrient == "calories"
    ]


async def calorie_target_view(
    session: AsyncSession, user_id: UUID
) -> CalorieTargetView:
    profile = _profile(await ProfileRepository(session, user_id).current())
    today = await _today(session, user_id)
    weight = await latest_body_weight(session, user_id, today)
    calculation = calorie_target(
        CalorieInputs(
            today=today,
            birth_date=profile.birth_date,
            sex=profile.sex,
            height_cm=profile.height_cm,
            activity_level=profile.activity_level,
            calorie_aim=profile.calorie_aim,
            weight_kg=None if weight is None else weight.value,
            weight_estimated=weight is not None and weight.estimated,
        )
    )
    return CalorieTargetView(
        calculation,
        None if weight is None else weight.day,
        await _calorie_habits(session, user_id, today),
    )


async def read_calorie_target(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID
) -> CalorieTargetView:
    """Today's calculation with each input and step, and where it can be adopted."""
    async with sessions() as session:
        return await calorie_target_view(session, user_id)


async def adopt_calorie_target(
    sessions: async_sessionmaker[AsyncSession], actor: Actor, habit_id: UUID
) -> tuple[HabitTarget, CalorieTargetView]:
    """Set `habit_id`'s target from today to the suggested calorie target (ACC-6).

    Worked out again here, never taken from the caller. Refused with
    `409 not_a_calorie_habit` for any other habit, and with
    `409 calorie_target_unavailable` without a calorie aim, with an input
    missing, or when the target is not above zero (a habit target is never
    negative). Repeating it on the same day sets the same row. Returns the
    target written and the view read after it.
    """
    async with unit_of_work(actor, sessions) as session:
        view = await calorie_target_view(session, actor.user_id)
        chosen = next((c for c in view.habits if c.habit.id == habit_id), None)
        if chosen is None:
            raise NotACalorieHabitError()
        suggested = view.calculation.target
        if suggested is None or suggested <= 0:
            raise CalorieTargetUnavailableError(view.calculation)
        today = view.calculation.inputs.today
        # The direction and tolerance in force; with none, about ± 150 (Q6).
        kept = chosen.target
        direction, tolerance = (
            (kept.direction, kept.tolerance)
            if kept is not None and kept.value is not None
            else ("about", DEFAULT_TOLERANCE)
        )
        target = Target(Decimal(suggested), direction, tolerance)
        _check_target(chosen.habit.measure, target)
        written = await HabitTargetRepository(session, actor.user_id).set(
            _target_id(habit_id, today),
            habit_id=habit_id,
            effective_from=today,
            value=target.value,
            direction=target.direction,
            tolerance=target.tolerance,
        )
        after = await calorie_target_view(session, actor.user_id)
    return written, after
