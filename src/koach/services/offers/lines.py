"""The server's line for each catalog write, as an offer's card shows it (D23).

One function per write tool, `(context, input) -> OfferedLine`: what applying
that write would do, in the person's terms and units, with the current names
of what it touches ("Upper A on Mon 7 Dec", "Protein target: at least 140 g
a day from today, instead of 120 g"). The model never writes a line, so a
misled model cannot label one write as another (constitution 4.3). Each line
is written once, when the write is drafted, from the names then (TDD R2 6.8).

A line also says what the write touches: a `noun` for the card's count, the
plan items it changes or fulfils, which applying checks for outcomes
(PROP-4), and its dates. `tests/unit/test_catalog.py` fails when a write tool
has no line here; a ticket that adds a write tool adds its function.

Lines are plain text: the card renders them as text, and the model receives
them as `untrusted_text`, since names in them are the person's words.
"""

from collections.abc import Awaitable, Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal, Protocol
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from koach.domain.programs import LeftOut
from koach.domain.progression_rules import RuleScope
from koach.domain.training import metres
from koach.domain.units import Unit, Units, from_metric
from koach.models.agent_instructions import AgentSkill
from koach.models.base import UserOwned
from koach.models.entries import Entry, Measurement
from koach.models.food import Drink, Meal, UsualMeal
from koach.models.goal_values import GoalValue
from koach.models.plans import PlanItem, PlannedWorkout
from koach.models.programs import Program
from koach.models.progression_rules import ProgressionRule
from koach.models.reflections import RATINGS
from koach.models.seasons import Goal, Habit, HabitTarget, Season, System
from koach.models.templates import SetTargetRow, WorkoutExercise, WorkoutTemplate
from koach.models.training import Exercise, RecordedSet, TrainingSession
from koach.models.training_maxes import TrainingMax
from koach.repositories.progression_rules import scope_filter
from koach.repositories.seasons import SeasonRepository
from koach.services import weather
from koach.services.calorie_target import DEFAULT_TOLERANCE, calorie_target_view
from koach.services.goal_links import counts_toward
from koach.services.programs import start_preview
from koach.services.templates import target_in


@dataclass(frozen=True)
class OfferedLine:
    text: str
    # What it touches, for the card's count: "workout", "habit target", ...
    noun: str
    plan_item_ids: tuple[UUID, ...] = ()
    dates: tuple[date, ...] = ()
    # How many of `noun` it makes: a program start's workouts, else 1.
    count: int = 1


@dataclass(frozen=True)
class LineContext:
    """Reads for the names a line needs, and the person's today and units."""

    session: AsyncSession
    user_id: UUID
    today: date
    units: Units = "metric"

    async def row[T: UserOwned](self, model: type[T], row_id: UUID | None) -> T | None:
        """One of the person's rows, deleted or not, so a line can still name it."""
        if row_id is None:
            return None
        return await self.session.scalar(
            select(model).where(model.id == row_id, model.user_id == self.user_id)
        )

    def day(self, value: date) -> str:
        return day_phrase(value, self.today)


# --- wording ------------------------------------------------------------------


def day_phrase(value: date, today: date) -> str:
    """A day as a line says it: "today", "tomorrow", or "on Mon 7 Dec"."""
    relative = {
        today: "today",
        today - timedelta(days=1): "yesterday",
        today + timedelta(days=1): "tomorrow",
    }
    if value in relative:
        return relative[value]
    shown = f"{value:%a} {value.day} {value:%b}"
    if value.year != today.year:
        shown += f" {value.year}"
    return f"on {shown}"


def number(value: Decimal | int) -> str:
    """8000 is "8,000"; 7.50 is "7.5"."""
    exact = Decimal(value).normalize()
    if exact == exact.to_integral_value():
        return f"{int(exact):,}"
    return format(exact, "f")


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]


def quoted(text: str) -> str:
    """Words the person or an agent wrote, set apart from the server's own.

    A name such as "Rest day tomorrow" then reads as a name, never as a change
    the line describes (constitution 4.3).
    """
    return f"\u201c{text}\u201d"


def _named(name: str | None, fallback: str) -> str:
    """A row's name in quotes, or what to call it without one."""
    return quoted(name) if name else fallback


# Fields whose values are free text, quoted when a change line shows them.
_FREE_TEXT = frozenset(
    {"name", "title", "identity", "cue", "when_where", "description", "what", "note"}
)


def _set(body: BaseModel, exclude: Iterable[str] = ()) -> list[str]:
    """The fields a change gives, in the order its input declares them."""
    skip = set(exclude)
    return [
        name
        for name in type(body).model_fields
        if name in body.model_fields_set and name not in skip
    ]


_FIELD_WORDS = {
    "local_date": "date",
    "local_time": "time",
    "starts_on": "start",
    "ends_on": "end",
    "when_where": "when and where",
    "time_zone": "time zone",
    "activity_type": "activity",
    "duration_seconds": "duration",
    "load_convention": "load",
    "measured_by": "measured by",
    "system_id": "system",
    "on_date": "date",
}


def _value(context: LineContext, value: Any) -> str:
    if value is None:
        return "none"
    if isinstance(value, date):
        return context.day(value).removeprefix("on ")
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, Decimal | int):
        return number(value)
    if isinstance(value, BaseModel):
        given = value.model_dump()
        if set(given) == {"value", "unit"}:
            return f"{number(given['value'])} {given['unit']}"
        return "new values"
    if isinstance(value, list):
        return "a new list"
    return str(value).replace("_", " ")


def _changes(context: LineContext, body: BaseModel, *, exclude: Iterable[str]) -> str:
    """ "name to Upper B, date to Tue 8 Dec", or "no change"."""
    parts = []
    for name in _set(body, exclude):
        if name == "estimated" or name.endswith("_estimated"):
            continue
        words = _FIELD_WORDS.get(name, name.replace("_", " "))
        value = getattr(body, name)
        shown = (
            quoted(value)
            if name in _FREE_TEXT and isinstance(value, str)
            else _value(context, value)
        )
        parts.append(f"{words} to {shown}")
    return ", ".join(parts) or "no change"


# --- profile ------------------------------------------------------------------


async def _edit_profile(context: LineContext, body: Any) -> OfferedLine:
    others = _set(body, exclude=("home_place",))
    if "home_place" not in body.model_fields_set:
        return OfferedLine(
            f"Profile: {_changes(context, body, exclude=())}", "profile setting"
        )
    # The provider's name and area, as applying would store them (R4 TDD 6.5).
    change = body.home_place_change()
    if change is None:
        home = "remove home city"
    else:
        # Quoted: GeoNames' words, not a change the line describes (4.3).
        home = "set home city to " + quoted((await weather.find_place(*change)).label)
    if not others:
        return OfferedLine(_capital(home), "profile setting")
    rest = _changes(context, body, exclude=("home_place",))
    return OfferedLine(f"Profile: {rest}; {home}", "profile setting")


# --- entries ------------------------------------------------------------------

_KINDS = {"steps": "Steps", "sleep": "Sleep", "body_weight": "Body weight"}
_UNITS = {"count": "", "h": " h", "kg": " kg", "lb": " lb"}


def _estimate(marked: bool) -> str:
    return " (estimate)" if marked else ""


async def _record_entry(context: LineContext, body: Any) -> OfferedLine:
    value = (
        "unknown"
        if body.value is None
        else f"{number(body.value)}{_UNITS[body.unit]}{_estimate(body.estimated)}"
    )
    return OfferedLine(
        f"{_KINDS[body.kind]} {context.day(body.local_date)}: {value}",
        "measurement",
        dates=(body.local_date,),
    )


def _metric_value(context: LineContext, kind: str, value: Decimal | None) -> str:
    if value is None:
        return "unknown"
    if kind == "body_weight":
        unit = "lb" if context.units == "us" else "kg"
        return f"{number(from_metric(value, unit).quantize(Decimal('0.1')))} {unit}"
    return f"{number(value)}{' h' if kind == 'sleep' else ''}"


async def _entry_named(context: LineContext, entry_id: UUID) -> tuple[str, date | None]:
    """What an entry is called on a line, and its date."""
    entry = await context.row(Entry, entry_id)
    if entry is None:
        return "an entry", None
    when = context.day(entry.local_date)
    if entry.kind == "measurement":
        measurement = await context.row(Measurement, entry_id)
        kind = measurement.kind if measurement else "steps"
        return f"{_KINDS[kind].lower()} {when}", entry.local_date
    if entry.kind == "meal":
        meal = await context.row(Meal, entry_id)
        what = _named(meal.description if meal else None, "meal")
        return f"{what} {when}", entry.local_date
    if entry.kind == "drink":
        drink = await context.row(Drink, entry_id)
        what = _named(drink.what if drink else None, "drink")
        return f"{what} {when}", entry.local_date
    if entry.kind == "reflection":
        return f"reflection {when}", entry.local_date
    session = await context.row(TrainingSession, entry_id)
    activity = session.activity_type if session else "training"
    return f"{activity} session {when}", entry.local_date


async def _edit_measurement(context: LineContext, body: Any) -> OfferedLine:
    measurement = await context.row(Measurement, body.entry_id)
    named, on = await _entry_named(context, body.entry_id)
    parts = []
    if "value" in body.model_fields_set:
        new = (
            "unknown"
            if body.value is None
            else f"{number(body.value.value)}{_UNITS[body.value.unit]}"
        )
        before = (
            ""
            if measurement is None
            else ", instead of "
            + _metric_value(context, measurement.kind, measurement.value)
        )
        parts.append(f"{new}{_estimate(body.estimated)}{before}")
    others = _changes(context, body, exclude=("entry_id", "value"))
    if others != "no change" or not parts:
        parts.append(others)
    return OfferedLine(
        f"{_capital(named)}: {', '.join(parts)}",
        "measurement",
        dates=tuple(d for d in (on, body.local_date) if d),
    )


async def _set_entry_goals(context: LineContext, body: Any) -> OfferedLine:
    named, on = await _entry_named(context, body.entry_id)
    dates = (on,) if on else ()
    if body.none:
        return OfferedLine(f"{_capital(named)}: No goal", "session goals", dates=dates)
    ids = counts_toward(body.focus_goal_id, body.goal_ids).goal_ids
    if not ids:
        return OfferedLine(
            f"{_capital(named)}: goals not decided", "session goals", dates=dates
        )
    goals = await _goals_named(context, ids)
    focus = (
        f", focus {await _goal_named(context, body.focus_goal_id)}"
        if body.focus_goal_id
        else ""
    )
    return OfferedLine(
        f"{_capital(named)} counts toward {goals}{focus}",
        "session goals",
        dates=dates,
    )


async def _delete_entry(context: LineContext, body: Any) -> OfferedLine:
    named, on = await _entry_named(context, body.entry_id)
    return OfferedLine(f"Delete {named}", "deletion", dates=(on,) if on else ())


# --- food ---------------------------------------------------------------------


def _foods(portions: list[Any]) -> str:
    names = [quoted(p.food) for p in portions if getattr(p, "food", None)]
    return ", ".join(names)


def _calories(portions: list[Any], totals: Any) -> str:
    if portions:
        known = [p.calories for p in portions if getattr(p, "calories", None)]
        if not known or len(known) != len(portions):
            return ""
        return f", {number(sum(known, Decimal(0)))} kcal"
    if totals is not None and totals.calories is not None:
        return f", {number(totals.calories)} kcal"
    return ""


async def _record_meal(context: LineContext, body: Any) -> OfferedLine:
    if body.usual_meal_id is not None:
        usual = await context.row(UsualMeal, body.usual_meal_id)
        what = f"your usual meal {_named(usual.name if usual else None, '')}".strip()
    else:
        what = (
            (quoted(body.description) if body.description else None)
            or _foods(body.portions)
            or "a meal"
        )
    return OfferedLine(
        f"Meal {context.day(body.local_date)}: {what}"
        f"{_calories(body.portions, body.totals)}",
        "meal",
        dates=(body.local_date,),
    )


async def _edit_meal(context: LineContext, body: Any) -> OfferedLine:
    named, on = await _entry_named(context, body.entry_id)
    changes = _changes(context, body, exclude=("entry_id",))
    return OfferedLine(
        f"Change {named}: {changes}",
        "meal",
        dates=tuple(d for d in (on, body.local_date) if d),
    )


async def _record_drink(context: LineContext, body: Any) -> OfferedLine:
    parts = [quoted(body.what) if body.what else "a drink"]
    if body.volume is not None:
        parts.append(
            f"{number(body.volume.value)} {body.volume.unit}".replace("_", " ")
        )
    if body.calories is not None:
        parts.append(f"{number(body.calories)} kcal")
    return OfferedLine(
        f"Drink {context.day(body.local_date)}: {', '.join(parts)}",
        "drink",
        dates=(body.local_date,),
    )


async def _edit_drink(context: LineContext, body: Any) -> OfferedLine:
    named, on = await _entry_named(context, body.entry_id)
    return OfferedLine(
        f"Change {named}: {_changes(context, body, exclude=('entry_id',))}",
        "drink",
        dates=tuple(d for d in (on, body.local_date) if d),
    )


async def _save_usual_meal(context: LineContext, body: Any) -> OfferedLine:
    foods = _foods(body.portions)
    return OfferedLine(
        f"Usual meal {quoted(body.name)}" + (f" ({foods})" if foods else ""),
        "usual meal",
    )


async def _usual_named(context: LineContext, usual_meal_id: UUID) -> str:
    usual = await context.row(UsualMeal, usual_meal_id)
    return _named(usual.name if usual else None, "a usual meal")


async def _edit_usual_meal(context: LineContext, body: Any) -> OfferedLine:
    named = await _usual_named(context, body.usual_meal_id)
    changes = _changes(context, body, exclude=("usual_meal_id",))
    return OfferedLine(f"Change usual meal {named}: {changes}", "usual meal")


async def _delete_usual_meal(context: LineContext, body: Any) -> OfferedLine:
    named = await _usual_named(context, body.usual_meal_id)
    return OfferedLine(f"Remove usual meal {named}", "usual meal")


# --- reflections --------------------------------------------------------------


def _ratings(body: Any) -> str:
    """ "energy 4, mood 3 (estimate)": the ratings given, with their marks."""
    return ", ".join(
        f"{name.replace('_', ' ')} {getattr(body, name)}"
        + _estimate(name in body.estimated)
        for name in RATINGS
        if getattr(body, name) is not None
    )


async def _record_reflection(context: LineContext, body: Any) -> OfferedLine:
    parts = [p for p in (_ratings(body), "with a note" if body.note else "") if p]
    line = f"Reflection {context.day(body.local_date)}"
    return OfferedLine(
        f"{line}: {', '.join(parts)}" if parts else line,
        "reflection",
        dates=(body.local_date,),
    )


async def _edit_reflection(context: LineContext, body: Any) -> OfferedLine:
    named, on = await _entry_named(context, body.entry_id)
    # A note can run long: the line says that it changes, not what it says.
    parts = []
    if _set(body, exclude=("entry_id", "note", "estimated")):
        parts.append(_changes(context, body, exclude=("entry_id", "note")))
    if "note" in body.model_fields_set:
        parts.append("a new note" if body.note else "note cleared")
    return OfferedLine(
        f"Change {named}: {', '.join(parts) or 'no change'}",
        "reflection",
        dates=tuple(d for d in (on, body.local_date) if d),
    )


# --- seasons, goals, systems, habits ------------------------------------------


async def _instead_of_current(context: LineContext, season_id: UUID | None) -> str:
    """The current season a write would replace, as the line's end: ", instead
    of “Autumn cut”"; nothing when there is none or it is this one."""
    current = await SeasonRepository(context.session, context.user_id).current()
    if current is None or current.id == season_id:
        return ""
    return f", instead of {quoted(current.name)}"


async def _create_season(context: LineContext, body: Any) -> OfferedLine:
    span = f"from {_value(context, body.starts_on)}"
    if body.ends_on is not None:
        span += f" to {_value(context, body.ends_on)}"
    current = (
        ", as the current season" + await _instead_of_current(context, None)
        if body.current
        else ""
    )
    return OfferedLine(f"Season {quoted(body.name)}, {span}{current}", "season")


async def _season_named(context: LineContext, season_id: UUID) -> str:
    season = await context.row(Season, season_id)
    return _named(season.name if season else None, "a season")


async def _edit_season(context: LineContext, body: Any) -> OfferedLine:
    named = await _season_named(context, body.season_id)
    changes = _changes(context, body, exclude=("season_id",))
    return OfferedLine(f"Change season {named}: {changes}", "season")


async def _make_season_current(context: LineContext, body: Any) -> OfferedLine:
    # The season it replaces then shows under Other seasons (R3 TDD 7.1).
    named = await _season_named(context, body.season_id)
    instead = await _instead_of_current(context, body.season_id)
    return OfferedLine(f"Make {named} current{instead}", "season")


async def _goal_named(context: LineContext, goal_id: UUID) -> str:
    goal = await context.row(Goal, goal_id)
    return _named(goal.title if goal else None, "a goal")


async def _goals_named(context: LineContext, goal_ids: Iterable[UUID]) -> str:
    """“Squat 140 kg” and “Deadlift 180 kg”."""
    names = [await _goal_named(context, goal_id) for goal_id in goal_ids]
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)


async def _add_goal(context: LineContext, body: Any) -> OfferedLine:
    # Achievement and State are the screens' names for reach and keep (T71).
    kind = "Achievement" if body.kind == "reach" else "State"
    season = await _season_named(context, body.season_id)
    systems = [quoted(body.first_system.title)] if body.first_system else []
    systems += [await _system_named(context, s) for s in body.system_ids]
    served = " and ".join(
        [", ".join(systems[:-1]), systems[-1]] if len(systems) > 1 else systems
    )
    word = "systems" if len(systems) > 1 else "system"
    return OfferedLine(
        f"{kind} {quoted(body.title)} in {season}, served by the {word} {served}",
        "goal",
    )


async def _edit_goal(context: LineContext, body: Any) -> OfferedLine:
    named = await _goal_named(context, body.goal_id)
    changes = _changes(context, body, exclude=("goal_id",))
    return OfferedLine(f"Change goal {named}: {changes}", "goal")


async def _remove_goal(context: LineContext, body: Any) -> OfferedLine:
    named = await _goal_named(context, body.goal_id)
    return OfferedLine(f"End goal {named} from today", "goal")


async def _system_named(context: LineContext, system_id: UUID) -> str:
    system = await context.row(System, system_id)
    return _named(system.title if system else None, "a system")


async def _add_system(context: LineContext, body: Any) -> OfferedLine:
    goals = await _goals_named(context, body.goal_ids)
    return OfferedLine(f"System {quoted(body.title)} for {goals}", "system")


async def _edit_system(context: LineContext, body: Any) -> OfferedLine:
    named = await _system_named(context, body.system_id)
    changes = _changes(context, body, exclude=("system_id", "goal_ids"))
    if body.goal_ids is not None:
        serves = f"goals to {await _goals_named(context, body.goal_ids)}"
        changes = serves if changes == "no change" else f"{changes}, {serves}"
    return OfferedLine(f"Change system {named}: {changes}", "system")


async def _remove_system(context: LineContext, body: Any) -> OfferedLine:
    named = await _system_named(context, body.system_id)
    return OfferedLine(f"End system {named} from today", "system")


_NUTRIENT_UNITS = {
    "calories": "kcal",
    "protein": "g",
    "carbs": "g",
    "fat": "g",
    "fibre_g": "g",
    "sugar_g": "g",
    "saturated_fat_g": "g",
    "sodium_mg": "mg",
}
_DIRECTIONS = {"at_least": "at least", "at_most": "at most", "about": "about"}


def _unit(nutrient: str | None, measurement_kind: str | None, measure: str) -> str:
    """What a habit's target counts in, with its leading space."""
    if nutrient is not None:
        return f" {_NUTRIENT_UNITS[nutrient]}"
    if measurement_kind == "sleep":
        return " h"
    if measurement_kind == "steps":
        return " steps"
    return " times" if measure == "count" else ""


def _target(
    value: Decimal | None,
    direction: str | None,
    tolerance: Decimal | None,
    unit: str,
    period: str,
) -> str:
    if value is None:
        return "no target"
    words = _DIRECTIONS.get(direction or "at_least", "at least")
    spread = f" ± {number(tolerance)}" if tolerance is not None else ""
    return f"{words} {number(value)}{spread}{unit} a {period}"


async def _habit_named(
    context: LineContext, habit_id: UUID
) -> tuple[str, Habit | None]:
    habit = await context.row(Habit, habit_id)
    return _named(habit.title if habit else None, "a habit"), habit


async def _add_habit(context: LineContext, body: Any) -> OfferedLine:
    system = await _system_named(context, body.system_id)
    line = f"Habit {quoted(body.title)} in {system}"
    if body.target is not None and body.target.value is not None:
        unit = _unit(body.nutrient, body.measurement_kind, body.measure)
        line += ", " + _target(
            body.target.value,
            body.target.direction,
            body.target.tolerance,
            unit,
            body.period,
        )
    return OfferedLine(line, "habit")


async def _edit_habit(context: LineContext, body: Any) -> OfferedLine:
    named, _ = await _habit_named(context, body.habit_id)
    parts = []
    for name in _set(body, ("habit_id",)):
        if name == "system_id":
            parts.append(f"system to {await _system_named(context, body.system_id)}")
        else:
            value = getattr(body, name)
            shown = (
                quoted(value)
                if name in _FREE_TEXT and value
                else _value(context, value)
            )
            parts.append(f"{name} to {shown}")
    return OfferedLine(
        f"Change habit {named}: {', '.join(parts) or 'no change'}", "habit"
    )


async def _remove_habit(context: LineContext, body: Any) -> OfferedLine:
    named, _ = await _habit_named(context, body.habit_id)
    return OfferedLine(f"End habit {named} from today", "habit")


async def _set_habit_target(context: LineContext, body: Any) -> OfferedLine:
    named, habit = await _habit_named(context, body.habit_id)
    period = habit.period if habit else "day"
    unit = (
        ""
        if habit is None
        else _unit(habit.nutrient, habit.measurement_kind, habit.measure)
    )
    in_force = await context.session.scalar(
        select(HabitTarget)
        .where(
            HabitTarget.user_id == context.user_id,
            HabitTarget.habit_id == body.habit_id,
            HabitTarget.effective_from <= body.effective_from,
            HabitTarget.deleted_at.is_(None),
        )
        .order_by(HabitTarget.effective_from.desc())
        .limit(1)
    )
    new = _target(body.value, body.direction, body.tolerance, unit, period)
    from_day = context.day(body.effective_from).removeprefix("on ")
    line = f"{named} target: {new} from {from_day}"
    if in_force is not None:
        old = _target(
            in_force.value, in_force.direction, in_force.tolerance, unit, period
        )
        line += f", instead of {old.removesuffix(f' a {period}')}"
    return OfferedLine(line, "habit target", dates=(body.effective_from,))


async def _adopt_calorie_target(context: LineContext, body: Any) -> OfferedLine:
    """The suggestion as drafted; Apply works it out again, as You's Adopt does."""
    named, _ = await _habit_named(context, body.habit_id)
    view = await calorie_target_view(context.session, context.user_id)
    chosen = next((c for c in view.habits if c.habit.id == body.habit_id), None)
    kept = None if chosen is None or chosen.target is None else chosen.target
    if kept is None or kept.value is None:
        direction, tolerance = "about", DEFAULT_TOLERANCE
    else:
        direction, tolerance = kept.direction, kept.tolerance
    suggested = view.calculation.target
    new = (
        "the suggested calorie target"
        if suggested is None
        else _target(Decimal(suggested), direction, tolerance, " kcal", "day")
    )
    line = f"{named} target: {new} from today"
    if kept is not None and kept.value is not None:
        old = _target(kept.value, kept.direction, kept.tolerance, " kcal", "day")
        line += f", instead of {old.removesuffix(' a day')}"
    return OfferedLine(line, "habit target", dates=(view.calculation.inputs.today,))


async def _answer_check_in(context: LineContext, body: Any) -> OfferedLine:
    named, _ = await _habit_named(context, body.habit_id)
    answer = "yes" if body.answer else "no"
    return OfferedLine(
        f"{named} {context.day(body.day)}: {answer}", "check-in", dates=(body.day,)
    )


async def _clear_check_in(context: LineContext, body: Any) -> OfferedLine:
    named, _ = await _habit_named(context, body.habit_id)
    return OfferedLine(
        f"Clear the {named} check-in {context.day(body.day)}",
        "check-in",
        dates=(body.day,),
    )


# --- goal values --------------------------------------------------------------


async def _goal_value_line(
    context: LineContext, goal_id: UUID | None, value: Decimal | None
) -> tuple[str, str]:
    goal = await context.row(Goal, goal_id)
    unit = f" {goal.unit}" if goal and goal.unit else ""
    named = _named(goal.title if goal else None, "a goal")
    return named, "unknown" if value is None else f"{number(value)}{unit}"


async def _record_goal_value(context: LineContext, body: Any) -> OfferedLine:
    named, value = await _goal_value_line(context, body.goal_id, body.value)
    return OfferedLine(
        f"{named}: {value} {context.day(body.on_date)}",
        "goal value",
        dates=(body.on_date,),
    )


async def _edit_goal_value(context: LineContext, body: Any) -> OfferedLine:
    row = await context.row(GoalValue, body.value_id)
    named, _ = await _goal_value_line(context, row.goal_id if row else None, None)
    when = "" if row is None else f" {context.day(row.on_date)}"
    changes = _changes(context, body, exclude=("value_id",))
    return OfferedLine(f"Change the {named} value{when}: {changes}", "goal value")


async def _delete_goal_value(context: LineContext, body: Any) -> OfferedLine:
    row = await context.row(GoalValue, body.value_id)
    named, value = await _goal_value_line(
        context, row.goal_id if row else None, row.value if row else None
    )
    when = "" if row is None else f" {context.day(row.on_date)}"
    return OfferedLine(f"Delete the {named} value {value}{when}", "goal value")


# --- exercises and training ---------------------------------------------------


async def _exercise_named(context: LineContext, exercise_id: UUID) -> str:
    exercise = await context.row(Exercise, exercise_id)
    return _named(exercise.name if exercise else None, "an exercise")


async def _add_exercise(context: LineContext, body: Any) -> OfferedLine:
    return OfferedLine(f"Exercise {quoted(body.name)}, in {body.unit}", "exercise")


async def _edit_exercise(context: LineContext, body: Any) -> OfferedLine:
    named = await _exercise_named(context, body.exercise_id)
    changes = _changes(context, body, exclude=("exercise_id",))
    return OfferedLine(f"Change exercise {named}: {changes}", "exercise")


async def _set_form_cues(context: LineContext, body: Any) -> OfferedLine:
    named = await _exercise_named(context, body.exercise_id)
    if body.cues is None:
        return OfferedLine(f"Form cues for {named}: back to Koach's", "exercise")
    cues = [cue.strip() for cue in body.cues if cue.strip()]
    shown = ", ".join(quoted(cue) for cue in cues) if cues else "none, hidden"
    return OfferedLine(f"Form cues for {named}: {shown}", "exercise")


async def _set_exercise_note(context: LineContext, body: Any) -> OfferedLine:
    named = await _exercise_named(context, body.exercise_id)
    note = (body.note or "").strip()
    if not note:
        return OfferedLine(f"Clear your note on {named}", "exercise note")
    return OfferedLine(f"Note on {named}: {quoted(note)}", "exercise note")


async def _training_max_in_force(
    context: LineContext, exercise_id: UUID, on: date, *, exactly: bool
) -> TrainingMax | None:
    """The live training max from `on` (`exactly`) or the one in force on it."""
    query = select(TrainingMax).where(
        TrainingMax.user_id == context.user_id,
        TrainingMax.exercise_id == exercise_id,
        TrainingMax.deleted_at.is_(None),
    )
    if exactly:
        query = query.where(TrainingMax.effective_from == on)
    else:
        query = query.where(TrainingMax.effective_from <= on)
    return await context.session.scalar(
        query.order_by(TrainingMax.effective_from.desc()).limit(1)
    )


def _load(load_kg: Decimal, exercise: Exercise | None) -> str:
    unit = exercise.unit if exercise is not None else "kg"
    return f"{number(from_metric(load_kg, unit))} {unit}"


async def _set_training_max(context: LineContext, body: Any) -> OfferedLine:
    exercise = await context.row(Exercise, body.exercise_id)
    named = _named(exercise.name if exercise else None, "an exercise")
    from_day = context.day(body.effective_from).removeprefix("on ")
    line = (
        f"{named} training max: {number(body.load.value)} {body.load.unit}"
        f" from {from_day}"
    )
    in_force = await _training_max_in_force(
        context, body.exercise_id, body.effective_from, exactly=False
    )
    if in_force is not None:
        line += f", instead of {_load(in_force.load_kg, exercise)}"
    return OfferedLine(line, "training max", dates=(body.effective_from,))


async def _clear_training_max(context: LineContext, body: Any) -> OfferedLine:
    exercise = await context.row(Exercise, body.exercise_id)
    named = _named(exercise.name if exercise else None, "an exercise")
    row = await _training_max_in_force(
        context, body.exercise_id, body.effective_from, exactly=True
    )
    value = "" if row is None else f" of {_load(row.load_kg, exercise)}"
    from_day = context.day(body.effective_from).removeprefix("on ")
    return OfferedLine(
        f"Remove the training max{value} for {named} from {from_day}",
        "training max",
        dates=(body.effective_from,),
    )


async def _plan_item_named(
    context: LineContext, plan_item_id: UUID
) -> tuple[str, date | None]:
    item = await context.row(PlanItem, plan_item_id)
    if item is None:
        return "a plan item", None
    if item.kind == "rest":
        return f"planned rest {context.day(item.local_date)}", item.local_date
    workout = await context.row(PlannedWorkout, plan_item_id)
    name = _named(workout.name if workout else None, "a planned workout")
    return f"{name} {context.day(item.local_date)}", item.local_date


async def _record_training_session(context: LineContext, body: Any) -> OfferedLine:
    line = f"{_capital(body.activity_type)} session {context.day(body.local_date)}"
    if body.sets:
        line += f", {len(body.sets)} set{'s' if len(body.sets) != 1 else ''}"
    fulfils: tuple[UUID, ...] = ()
    if isinstance(body.fulfils, UUID):
        item = await context.row(PlanItem, body.fulfils)
        workout = await context.row(PlannedWorkout, body.fulfils)
        name = _named(workout.name if workout else None, "a planned workout")
        how = body.fulfils_outcome.replace("_", " ")
        when = (
            ""
            if item is None or item.local_date == body.local_date
            else f" {context.day(item.local_date)}"
        )
        line += f", marks {name}{when} {how}"
        fulfils = (body.fulfils,)
    return OfferedLine(line, "session", fulfils, (body.local_date,))


async def _record_session_from_plan(context: LineContext, body: Any) -> OfferedLine:
    """ "Record “Upper A” today as planned, except Bench press set 3: 4 reps"."""
    if isinstance(body.plan_item_id, UUID):
        named, on = await _plan_item_named(context, body.plan_item_id)
        items: tuple[UUID, ...] = (body.plan_item_id,)
    else:
        # Without a date the dry run refuses it; the line only must not fail.
        on = body.local_date
        named = f"the planned {body.activity_type or 'workout'}" + (
            f" {context.day(on)}" if on else ""
        )
        items = ()
    parts = []
    for change in body.changes:
        exercise = await context.row(Exercise, change.exercise_id)
        name = exercise.name if exercise else "an exercise"
        which = f"{name} set {change.set}" if change.set else f"an added {name} set"
        said = [
            f"{change.reps} reps" if change.reps is not None else "",
            f"{change.load.value} {change.load.unit}" if change.load else "",
            f"{change.distance.value} {change.distance.unit}"
            if change.distance
            else "",
            f"{change.duration_seconds} s"
            if change.duration_seconds is not None
            else "",
        ]
        what = "not done" if change.remove else ", ".join(x for x in said if x)
        parts.append(f"{which}: {what}")
    line = f"Record {named} as planned"
    if parts:
        line += ", except " + "; ".join(parts)
    if body.outcome:
        line += f" ({body.outcome.replace('_', ' ')})"
    dates = tuple(d for d in (on, body.local_date) if d)
    return OfferedLine(line, "session", items, dates)


async def _start_workout(context: LineContext, body: Any) -> OfferedLine:
    """ "Start “Upper A” today, live"."""
    if isinstance(body.plan_item_id, UUID):
        named, on = await _plan_item_named(context, body.plan_item_id)
        items: tuple[UUID, ...] = (body.plan_item_id,)
    else:
        on = body.local_date
        named = f"the planned {body.activity_type or 'workout'}" + (
            f" {context.day(on)}" if on else ""
        )
        items = ()
    dates = tuple(d for d in (on, body.local_date) if d)
    return OfferedLine(f"Start {named}, live", "session", items, dates)


async def _start_unplanned_workout(context: LineContext, body: Any) -> OfferedLine:
    return OfferedLine(
        f"Start a {body.activity_type} workout {context.day(body.local_date)}, live",
        "session",
        dates=(body.local_date,),
    )


async def _set_named(context: LineContext, body: Any) -> str:
    exercise = await context.row(Exercise, body.exercise_id)
    return exercise.name if exercise else "an exercise"


async def _record_set(context: LineContext, body: Any) -> OfferedLine:
    """ "Bench press set: 4 reps, 175 lb, in Upper A today"."""
    named, on = await _entry_named(context, body.entry_id)
    said = [
        f"{body.reps} reps" if body.reps is not None else "",
        f"{number(body.load.value)} {body.load.unit}" if body.load else "",
        f"{number(body.distance.value)} {body.distance.unit}" if body.distance else "",
        f"{body.duration_seconds} s" if body.duration_seconds is not None else "",
    ]
    what = ", ".join(x for x in said if x) or "values unknown"
    verb = "Change" if body.set_id else "Record"
    line = f"{verb} a {await _set_named(context, body)} set: {what}, in {named}"
    return OfferedLine(line, "set", dates=(on,) if on else ())


async def _remove_set(context: LineContext, body: Any) -> OfferedLine:
    named, on = await _entry_named(context, body.entry_id)
    row = await context.row(RecordedSet, body.set_id)
    exercise = await context.row(Exercise, row.exercise_id if row else None)
    name = exercise.name if exercise else "a"
    return OfferedLine(
        f"Remove {name} set from {named}", "set", dates=(on,) if on else ()
    )


async def _finish_workout(context: LineContext, body: Any) -> OfferedLine:
    named, on = await _entry_named(context, body.entry_id)
    session = await context.row(TrainingSession, body.entry_id)
    item = session.started_from_plan_item_id if session else None
    line = f"Finish {named}"
    if body.outcome:
        line += f" ({body.outcome.replace('_', ' ')})"
    if body.effort is not None:
        line += f", effort {body.effort}"
    return OfferedLine(
        line, "session", (item,) if item else (), dates=(on,) if on else ()
    )


async def _edit_training_session(context: LineContext, body: Any) -> OfferedLine:
    named, on = await _entry_named(context, body.entry_id)
    changes = _changes(context, body, exclude=("entry_id",))
    return OfferedLine(
        f"Change {named}: {changes}",
        "session",
        dates=tuple(d for d in (on, body.local_date) if d),
    )


# --- templates and plans ------------------------------------------------------


def _exercise_count(exercises: list[Any] | None) -> str:
    if not exercises:
        return ""
    count = len(exercises)
    return f", {count} exercise{'s' if count != 1 else ''}"


async def _create_template(context: LineContext, body: Any) -> OfferedLine:
    return OfferedLine(
        f"Template {quoted(body.name)}{_exercise_count(body.exercises)}", "template"
    )


async def _template_named(context: LineContext, template_id: UUID | None) -> str:
    template = await context.row(WorkoutTemplate, template_id)
    return _named(template.name if template else None, "a template")


async def _edit_template(context: LineContext, body: Any) -> OfferedLine:
    named = await _template_named(context, body.template_id)
    changes = _changes(context, body, exclude=("template_id",))
    return OfferedLine(f"Change template {named}: {changes}", "template")


async def _remove_template(context: LineContext, body: Any) -> OfferedLine:
    named = await _template_named(context, body.template_id)
    return OfferedLine(f"Remove template {named}", "template")


async def _plan_workout(context: LineContext, body: Any) -> OfferedLine:
    name = (
        quoted(body.name)
        if body.name
        else await _template_named(context, body.template_id)
    )
    return OfferedLine(
        f"{name} {context.day(body.local_date)}{_exercise_count(body.exercises)}",
        "workout",
        dates=(body.local_date,),
    )


class _Target(Protocol):
    """A set target, stored (`SetTargetRow`) or as offered (`SetTarget`)."""

    @property
    def set_type(self) -> str: ...

    @property
    def reps_min(self) -> int | None: ...

    @property
    def reps_max(self) -> int | None: ...

    @property
    def amrap(self) -> bool: ...

    @property
    def duration_seconds(self) -> int | None: ...

    @property
    def distance_m(self) -> Decimal | None: ...

    @property
    def load_kg(self) -> Decimal | None: ...

    @property
    def load_percent(self) -> Decimal | None: ...

    @property
    def pace_min_s_per_km(self) -> Decimal | None: ...

    @property
    def pace_max_s_per_km(self) -> Decimal | None: ...

    @property
    def label(self) -> str | None: ...


PaceUnit = Literal["km", "mi"]


def _pace(seconds_per_km: Decimal, unit: PaceUnit) -> str:
    """Seconds per km as "7:35" per `unit`, to the nearest second."""
    per_unit = seconds_per_km * metres(Decimal(1), unit) / 1000
    seconds = int(per_unit.quantize(Decimal(1), ROUND_HALF_UP))
    return f"{seconds // 60}:{seconds % 60:02d}"


def _target_pace(target: _Target, unit: PaceUnit) -> str:
    """A run segment's pace range, as "7:35–7:45"; empty without one (T85)."""
    low, high = target.pace_min_s_per_km, target.pace_max_s_per_km
    if low is None or high is None:
        return ""
    fast, slow = _pace(low, unit), _pace(high, unit)
    return fast if fast == slow else f"{fast}–{slow}"


def _amount(target: _Target) -> str:
    if target.amrap:
        return "AMRAP"
    if target.reps_min is not None or target.reps_max is not None:
        low, high = target.reps_min, target.reps_max
        return (
            str(low or high) if low in (None, high) or high is None else f"{low}–{high}"
        )
    if target.duration_seconds is not None:
        return f"{number(target.duration_seconds)} s"
    if target.distance_m is not None:
        return f"{number(target.distance_m)} m"
    return ""


def _target_load(target: _Target, unit: Unit) -> str:
    if target.load_kg is not None:
        shown = from_metric(target.load_kg, unit).quantize(Decimal("0.01"))
        return f"{number(shown)} {unit}"
    if target.load_percent is not None:
        return f"{number(target.load_percent)}%"
    return ""


def _sets_summary(
    sets: Sequence[_Target],
    unit: Unit,
    *,
    loads: bool = True,
    paces: PaceUnit | None,
) -> str:
    """ "1×5 warm-up, 3×5 @ 135 lb": runs of alike sets, in order.

    A run segment's pace range reads "4×1,609.344 m @ 7:35–7:45/mi".
    """
    runs: list[list[Any]] = []
    for target in sets:
        key = (
            target.set_type,
            _amount(target),
            _target_load(target, unit) if loads else "",
            f"{pace}/{paces}"
            if paces and (pace := _target_pace(target, paces))
            else "",
        )
        if runs and runs[-1][0] == key:
            runs[-1][1] += 1
        else:
            runs.append([key, 1])
    words = []
    for (set_type, amount, load, pace), count in runs:
        word = (
            f"{count}×{amount}" if amount else f"{count} set{'s' if count != 1 else ''}"
        )
        if load:
            word += f" @ {load}"
        if pace:
            word += f" @ {pace}"
        if set_type != "working":
            word += f" {set_type.replace('_', '-')}"
        words.append(word)
    return ", ".join(words) or "no sets"


def _paces_change(
    name: str, before: Sequence[_Target], after: Sequence[_Target], unit: PaceUnit
) -> str:
    """Only paces change: "“Run” 4 reps 7:35–7:45 → 7:30–7:40/mi" (T85)."""
    groups: dict[tuple[str, str, str], int] = {}
    for was, now in zip(before, after, strict=True):
        old, new = _target_pace(was, unit), _target_pace(now, unit)
        if old != new:
            label = (was.label or "set").replace("_", "-")
            key = (label, old or "no pace", new or "no pace")
            groups[key] = groups.get(key, 0) + 1
    return f"{name} " + ", ".join(
        f"{count} {label}{'s' if count != 1 else ''} {old} → {new}/{unit}"
        for (label, old, new), count in groups.items()
    )


def exercise_change(
    name: str,
    unit: Unit,
    before: Sequence[_Target],
    after: Sequence[_Target],
    pace_unit: PaceUnit,
) -> str | None:
    """How one exercise's sets change, with values; None when they do not.

    A change of load alone reads "“Bench press” 135 → 140 lb", and of run
    paces alone "“Run” 4 reps 7:35–7:45 → 7:30–7:40/mi".
    """
    old = _sets_summary(before, unit, paces=pace_unit)
    new = _sets_summary(after, unit, paces=pace_unit)
    if old == new:
        return None
    if len(before) == len(after) and _sets_summary(
        before, unit, paces=None
    ) == _sets_summary(after, unit, paces=None):
        return _paces_change(name, before, after, pace_unit)
    old_loads = {_target_load(t, unit) for t in before} - {""}
    new_loads = {_target_load(t, unit) for t in after} - {""}
    same_sets = _sets_summary(
        before, unit, loads=False, paces=pace_unit
    ) == _sets_summary(after, unit, loads=False, paces=pace_unit)
    if same_sets and len(old_loads) == len(new_loads) == 1:
        [was], [now] = old_loads, new_loads
        if was.endswith(f" {unit}") and now.endswith(f" {unit}"):
            was = was.removesuffix(f" {unit}")
        return f"{name} {was} → {now}"
    return f"{name} {old} → {new}"


async def _exercises_change(
    context: LineContext, plan_item_id: UUID, offered: list[Any]
) -> str:
    """Each exercise the offered list adds, removes or changes, with its sets."""
    rows = (
        await context.session.scalars(
            select(WorkoutExercise)
            .where(
                WorkoutExercise.user_id == context.user_id,
                WorkoutExercise.planned_workout_id == plan_item_id,
                WorkoutExercise.deleted_at.is_(None),
            )
            .order_by(WorkoutExercise.position)
        )
    ).all()
    before: dict[UUID, list[_Target]] = {}
    for row in rows:
        sets = await context.session.scalars(
            select(SetTargetRow)
            .where(
                SetTargetRow.user_id == context.user_id,
                SetTargetRow.workout_exercise_id == row.id,
                SetTargetRow.deleted_at.is_(None),
            )
            .order_by(SetTargetRow.position)
        )
        before.setdefault(row.exercise_id, []).extend(sets.all())
    after: dict[UUID, list[_Target]] = {}
    for given in offered:
        after.setdefault(given.exercise_id, []).extend(
            target_in(
                set_type=s.set_type,
                reps_min=s.reps_min,
                reps_max=s.reps_max,
                amrap=s.amrap,
                duration_seconds=s.duration_seconds,
                distance=None
                if s.distance is None
                else (s.distance.value, s.distance.unit),
                load=None if s.load is None else (s.load.value, s.load.unit),
                load_percent=s.load_percent,
                pace=None
                if s.pace is None
                else (s.pace.min_seconds, s.pace.max_seconds, s.pace.unit),
                label=s.label,
            )
            for s in given.sets
        )
    fallback: Unit = "lb" if context.units == "us" else "kg"
    pace_unit: PaceUnit = "mi" if context.units == "us" else "km"
    parts = []
    for exercise_id in [*after, *(e for e in before if e not in after)]:
        exercise = await context.row(Exercise, exercise_id)
        name = _named(exercise.name if exercise else None, "an exercise")
        unit: Unit = exercise.unit if exercise else fallback
        if exercise_id not in after:
            parts.append(f"remove {name}")
        elif exercise_id not in before:
            parts.append(
                f"add {name} "
                + _sets_summary(after[exercise_id], unit, paces=pace_unit)
            )
        elif changed := exercise_change(
            name, unit, before[exercise_id], after[exercise_id], pace_unit
        ):
            parts.append(changed)
    return "; ".join(parts) or "exercises unchanged"


async def _revise_planned_workout(context: LineContext, body: Any) -> OfferedLine:
    named, on = await _plan_item_named(context, body.plan_item_id)
    changes = [
        _changes(context, body, exclude=("plan_item_id", "exercises")),
        await _exercises_change(context, body.plan_item_id, body.exercises)
        if body.exercises is not None
        else "",
    ]
    shown = "; ".join(c for c in changes if c and c != "no change") or "no change"
    return OfferedLine(
        f"Change {named}: {shown}",
        "workout",
        (body.plan_item_id,),
        tuple(d for d in (on, body.local_date) if d),
    )


async def _plan_rest(context: LineContext, body: Any) -> OfferedLine:
    return OfferedLine(
        f"Rest day {context.day(body.local_date)}",
        "rest day",
        dates=(body.local_date,),
    )


async def _remove_plan_item(context: LineContext, body: Any) -> OfferedLine:
    named, on = await _plan_item_named(context, body.plan_item_id)
    return OfferedLine(
        f"Remove {named}", "plan item", (body.plan_item_id,), (on,) if on else ()
    )


async def _record_outcome(context: LineContext, body: Any) -> OfferedLine:
    named, on = await _plan_item_named(context, body.plan_item_id)
    outcome = body.outcome.replace("_", " ")
    reason = f" ({quoted(body.reason)})" if body.reason else ""
    return OfferedLine(
        f"{_capital(named)}: {outcome}{reason}",
        "outcome",
        (body.plan_item_id,),
        (on,) if on else (),
    )


async def _clear_outcome(context: LineContext, body: Any) -> OfferedLine:
    named, on = await _plan_item_named(context, body.plan_item_id)
    return OfferedLine(
        f"Clear the outcome of {named}",
        "outcome",
        (body.plan_item_id,),
        (on,) if on else (),
    )


async def _set_off_day(context: LineContext, body: Any) -> OfferedLine:
    # It removes the plan items it names, so Apply checks them for outcomes.
    # Left out in an offer, drafting fills them in and writes this again (D39).
    removes = tuple(body.remove_plan_item_ids or ())
    line = f"Off day {context.day(body.on_date)}"
    if removes:
        count = len(removes)
        line += f", removing {count} plan item{'s' if count != 1 else ''}"
    return OfferedLine(line, "off day", removes, (body.on_date,))


async def _clear_off_day(context: LineContext, body: Any) -> OfferedLine:
    return OfferedLine(
        f"Clear the off day {context.day(body.on_date)}",
        "off day",
        dates=(body.on_date,),
    )


_WEEKDAYS = (
    "Mondays",
    "Tuesdays",
    "Wednesdays",
    "Thursdays",
    "Fridays",
    "Saturdays",
    "Sundays",
)


async def _set_weekly_off_days(context: LineContext, body: Any) -> OfferedLine:
    removes = tuple(body.remove_plan_item_ids or ())
    days = sorted(set(body.weekdays))
    line = (
        "Off days every week: " + ", ".join(_WEEKDAYS[d - 1] for d in days)
        if days
        else "No weekly off days"
    )
    if removes:
        line += f", removing {_plural(len(removes), 'plan item')}"
    return OfferedLine(line, "off day", removes)


# --- programs -----------------------------------------------------------------


def _plural(count: int, noun: str) -> str:
    return f"{count} {noun}{'s' if count != 1 else ''}"


async def _program_named(context: LineContext, program_id: UUID) -> str:
    program = await context.row(Program, program_id)
    return _named(program.name if program else None, "a program")


async def _create_program(context: LineContext, body: Any) -> OfferedLine:
    return OfferedLine(
        f"Program {quoted(body.name)}: {_plural(body.weeks, 'week')},"
        f" {_plural(len(body.slots), 'workout')} a run",
        "program",
    )


async def _edit_program(context: LineContext, body: Any) -> OfferedLine:
    named = await _program_named(context, body.program_id)
    changes = _changes(context, body, exclude=("program_id",))
    return OfferedLine(f"Change program {named}: {changes}", "program")


async def _remove_program(context: LineContext, body: Any) -> OfferedLine:
    named = await _program_named(context, body.program_id)
    return OfferedLine(
        f"Remove program {named}; the workouts it planned stay", "program"
    )


# Why a slot is not planned, as the start's confirmation sheet says it
# (features/programs/programs.ts).
_LEFT_OUT: dict[LeftOut, str] = {
    "before_start": "before the start",
    "off_day": "off day",
    "template_removed": "workout removed",
}


async def _start_program(context: LineContext, body: Any) -> OfferedLine:
    # Drafting fills a left out `slots` with the preview's basis before this
    # line is written again, so the count is the workouts Apply will plan.
    program = await context.row(Program, body.program_id)
    named = _named(program.name if program else None, "a program")
    slots = set(body.slots or ())
    line = (
        f"Start {named} {context.day(body.starts_on)}: {_plural(len(slots), 'workout')}"
    )
    dates: tuple[date, ...] = (body.starts_on,)
    if program is not None and program.deleted_at is None:
        found = await start_preview(
            context.session, context.user_id, program, body.starts_on
        )
        # The dates of the workouts it plans.
        dates = tuple(p.on for p in found.placed if p.slot.id in slots) or dates
        skipped = [
            f"{_value(context, p.on)}, {_LEFT_OUT[reason]}"
            for p, reason in found.left_out
        ]
        if skipped:
            line += ". Not planned: " + "; ".join(skipped)
    return OfferedLine(line, "workout", dates=dates, count=len(slots))


async def _edit_later_weeks(context: LineContext, body: Any) -> OfferedLine:
    named, on = await _plan_item_named(context, body.plan_item_id)
    ids = tuple(body.planned_workout_ids or ())
    return OfferedLine(
        f"Change {named} and later weeks: {_plural(len(ids), 'workout')},"
        f" {_plural(len(body.exercises), 'exercise')}",
        "workout",
        ids,
        (on,) if on else (),
        count=len(ids),
    )


# --- progression rules --------------------------------------------------------

_ACTIVITIES = {
    "strength": "strength sessions",
    "ride": "rides",
    "run": "runs",
    "walk": "walks",
    "ruck": "rucks",
    "other": "other sessions",
}


async def _scope_named(context: LineContext, scope: RuleScope | ProgressionRule) -> str:
    """A rule's scope: "strength sessions", "system “…”", "“…” in template “…”"."""
    if scope.activity_type is not None:
        return _ACTIVITIES[scope.activity_type]
    if scope.system_id is not None:
        return f"system {await _system_named(context, scope.system_id)}"
    row = await context.row(WorkoutExercise, scope.workout_exercise_id)
    if row is None:
        return "an exercise in a template"
    exercise = await _exercise_named(context, row.exercise_id)
    return f"{exercise} in template {await _template_named(context, row.template_id)}"


async def _live_rule(context: LineContext, scope: RuleScope) -> ProgressionRule | None:
    return await context.session.scalar(
        select(ProgressionRule).where(
            ProgressionRule.user_id == context.user_id,
            ProgressionRule.deleted_at.is_(None),
            scope_filter(scope),
        )
    )


async def _set_progression_rule(context: LineContext, body: Any) -> OfferedLine:
    # The whole text: it is what the person applies (constitution 2.1).
    text = body.text.strip()
    line = (
        f"Progression rule for {await _scope_named(context, body.scope.given())}:"
        f" {quoted(text)}"
    )
    held = await _live_rule(context, body.scope.given())
    if held is not None and held.text != text:
        line += f", instead of {quoted(held.text)}"
    return OfferedLine(line, "progression rule")


async def _remove_progression_rule(context: LineContext, body: Any) -> OfferedLine:
    rule = await context.row(ProgressionRule, body.rule_id)
    if rule is None:
        return OfferedLine("Remove a progression rule", "progression rule")
    return OfferedLine(
        f"Remove the progression rule for {await _scope_named(context, rule)}:"
        f" {quoted(rule.text)}",
        "progression rule",
    )


# --- Instructions and skills (T52, TDD R2 6.6) --------------------------------
# The drafted Markdown is shown on the card through SafeText, not in the line.


def _lines_of(text: str) -> str:
    return _plural(len(text.strip().splitlines()), "line")


async def _edit_instructions(context: LineContext, body: Any) -> OfferedLine:
    if not body.text.strip():
        return OfferedLine("Clear your Instructions", "Instructions change")
    return OfferedLine(
        f"Replace your Instructions with the text below ({_lines_of(body.text)})",
        "Instructions change",
    )


async def _skill_named(context: LineContext, skill_id: UUID) -> str:
    skill = await context.row(AgentSkill, skill_id)
    return _named(skill.name if skill else None, "a skill")


async def _create_skill(context: LineContext, body: Any) -> OfferedLine:
    return OfferedLine(f"New skill {quoted(body.name)}", "skill")


async def _edit_skill(context: LineContext, body: Any) -> OfferedLine:
    named = await _skill_named(context, body.skill_id)
    changes = []
    if body.name is not None:
        changes.append(f"rename it {quoted(body.name)}")
    if body.when_to_use is not None:
        changes.append("new when to use")
    if body.instructions is not None:
        changes.append(f"new instructions ({_lines_of(body.instructions)})")
    if body.enabled is not None:
        changes.append("turn it on" if body.enabled else "turn it off")
    said = ", ".join(changes) or "no change"
    return OfferedLine(f"Change skill {named}: {said}", "skill")


async def _delete_skill(context: LineContext, body: Any) -> OfferedLine:
    named = await _skill_named(context, body.skill_id)
    return OfferedLine(f"Delete skill {named}", "skill")


# --- the card's count -----------------------------------------------------------

# Nouns in the order the card's count lists them (`OfferView.counts`), so a
# season setup reads the same each time (R3 TDD 7.1); any other noun follows,
# in the order first drafted.
NOUN_ORDER = (
    "season",
    "goal",
    "system",
    "habit",
    "habit target",
    "exercise",
    "template",
    "program",
    "workout",
    "progression rule",
    "training max",
)


LineFunction = Callable[[LineContext, Any], Awaitable[OfferedLine]]

LINES: dict[str, LineFunction] = {
    "edit_profile": _edit_profile,
    "record_entry": _record_entry,
    "edit_measurement": _edit_measurement,
    "delete_entry": _delete_entry,
    "set_entry_goals": _set_entry_goals,
    "record_meal": _record_meal,
    "edit_meal": _edit_meal,
    "record_drink": _record_drink,
    "edit_drink": _edit_drink,
    "save_usual_meal": _save_usual_meal,
    "edit_usual_meal": _edit_usual_meal,
    "delete_usual_meal": _delete_usual_meal,
    "create_season": _create_season,
    "edit_season": _edit_season,
    "make_season_current": _make_season_current,
    "add_goal": _add_goal,
    "edit_goal": _edit_goal,
    "remove_goal": _remove_goal,
    "add_system": _add_system,
    "edit_system": _edit_system,
    "remove_system": _remove_system,
    "add_habit": _add_habit,
    "edit_habit": _edit_habit,
    "remove_habit": _remove_habit,
    "set_habit_target": _set_habit_target,
    "answer_check_in": _answer_check_in,
    "clear_check_in": _clear_check_in,
    "record_goal_value": _record_goal_value,
    "edit_goal_value": _edit_goal_value,
    "delete_goal_value": _delete_goal_value,
    "add_exercise": _add_exercise,
    "edit_exercise": _edit_exercise,
    "set_form_cues": _set_form_cues,
    "set_exercise_note": _set_exercise_note,
    "record_reflection": _record_reflection,
    "edit_reflection": _edit_reflection,
    "record_training_session": _record_training_session,
    "edit_training_session": _edit_training_session,
    "create_template": _create_template,
    "edit_template": _edit_template,
    "remove_template": _remove_template,
    "plan_workout": _plan_workout,
    "revise_planned_workout": _revise_planned_workout,
    "plan_rest": _plan_rest,
    "remove_plan_item": _remove_plan_item,
    "record_outcome": _record_outcome,
    "record_session_from_plan": _record_session_from_plan,
    "start_workout": _start_workout,
    "start_unplanned_workout": _start_unplanned_workout,
    "record_set": _record_set,
    "remove_set": _remove_set,
    "finish_workout": _finish_workout,
    "clear_outcome": _clear_outcome,
    "adopt_calorie_target": _adopt_calorie_target,
    "set_training_max": _set_training_max,
    "clear_training_max": _clear_training_max,
    "set_off_day": _set_off_day,
    "clear_off_day": _clear_off_day,
    "set_weekly_off_days": _set_weekly_off_days,
    "create_program": _create_program,
    "edit_program": _edit_program,
    "remove_program": _remove_program,
    "start_program": _start_program,
    "edit_later_weeks": _edit_later_weeks,
    "set_progression_rule": _set_progression_rule,
    "remove_progression_rule": _remove_progression_rule,
    "edit_instructions": _edit_instructions,
    "create_skill": _create_skill,
    "edit_skill": _edit_skill,
    "delete_skill": _delete_skill,
}
"""Every catalog write tool's line function, by tool name."""
