"""The training digest: what both agents know of training as a Turn starts.

Worked out from the log in code, in the person's units, so the agent no
longer rebuilds the season, the plan and recent sessions from reads in kg,
metres and seconds per km (tailoring spike, Aleph's digest). It holds the
current season's goals with their status and what decided it, the plan from
this Monday to next Sunday, the sessions of the last three weeks with what
was planned beside what was done, effort and notes, and the progression
rules. Notes and rules are the person's words, so they reach the model as
`untrusted_text` (constitution 4.3). Bounded: at most `MAX_SESSIONS`
sessions and two weeks of plan. Read only.
"""

import json
from collections.abc import Mapping
from datetime import date, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain import training_digest as fmt
from koach.domain.dates import week_of
from koach.domain.plan_recording import is_rep
from koach.domain.progression_rules import Rule
from koach.domain.units import Unit, Units
from koach.models.templates import SetTargetRow
from koach.models.training import Exercise
from koach.services import goals, plans, progression_rules, seasons, templates
from koach.services import training as training_service
from koach.services.profile import get_profile

# The last days of sessions shown, and at most how many of them.
RECENT_DAYS = 21
MAX_SESSIONS = 12
NOTE_CHARS = 300

_LABELS = {"warm_up": "warm-up", "jog": "jog", "cool_down": "cool-down"}
_OUTCOMES = {
    "done": "done",
    "partly_done": "partly done",
    "skipped": "skipped",
    "replaced": "replaced",
}


def _untrusted(text: str, limit: int = NOTE_CHARS) -> str:
    cut = text if len(text) <= limit else text[:limit] + "…"
    return json.dumps({"untrusted_text": cut}, ensure_ascii=False)


def _day(value: date, today: date) -> str:
    shown = f"{value:%a} {value.day} {value:%b}"
    if value == today:
        return f"{shown} (today)"
    if value == today - timedelta(days=1):
        return f"{shown} (yesterday)"
    if value == today + timedelta(days=1):
        return f"{shown} (tomorrow)"
    return shown


def _reps(target: SetTargetRow) -> str:
    if target.amrap:
        return "AMRAP"
    low, high = target.reps_min, target.reps_max
    if low is None and high is None:
        return ""
    if low is None or high is None or low == high:
        return str(low or high)
    return f"{low}–{high}"


def _target(target: SetTargetRow, exercise: Exercise, unit: fmt.PaceUnit) -> str:
    """One planned set or segment, as "5 @ 255 lb" or "1 mi @ 7:45–8:00/mi"."""
    words: list[str] = []
    if amount := _reps(target):
        words.append(amount)
    elif target.distance_m is not None:
        words.append(fmt.distance(target.distance_m, unit))
    elif target.duration_seconds is not None:
        words.append(fmt.clock(target.duration_seconds))
    if target.load_kg is not None:
        words.append(f"@ {fmt.load(target.load_kg, exercise.unit)}")
    elif target.load_percent is not None:
        words.append(f"@ {target.load_percent.normalize():f}% of training max")
    low, high = target.pace_min_s_per_km, target.pace_max_s_per_km
    if low is not None and high is not None:
        words.append(f"@ {fmt.pace_range(low, high, unit)}")
    if target.label in _LABELS:
        words.append(_LABELS[target.label])
    elif target.set_type == "warm_up":
        words.append("warm-up")
    return " ".join(words) or "a set"


def _workout(
    plan: plans.Plan, library: Mapping[UUID, Exercise], unit: fmt.PaceUnit
) -> str:
    return "; ".join(
        f"{library[e.row.exercise_id].name} "
        + fmt.counted([_target(t, library[e.row.exercise_id], unit) for t in e.sets])
        for e in plan.exercises
        if e.row.exercise_id in library
    )


def _plan_line(plan: plans.Plan, today: date, library, unit) -> str:
    when = _day(plan.item.local_date, today)
    if plan.workout is None:
        return f"- {when}: planned rest"
    if plan.outcome is not None:
        state = _OUTCOMES.get(plan.outcome.outcome, plan.outcome.outcome)
        if plan.outcome.reason:
            state += f", reason {_untrusted(plan.outcome.reason, 120)}"
    elif plan.item.local_date < today:
        state = "not recorded (unknown, not skipped)"
    else:
        state = "planned"
    return f"- {when}: {plan.workout.name} [{state}]: {_workout(plan, library, unit)}"


def _session_line(
    recorded: training_service.RecordedSession,
    plan: plans.Plan | None,
    targets: Mapping[UUID, SetTargetRow],
    today: date,
    library: Mapping[UUID, Exercise],
    unit: fmt.PaceUnit,
) -> str:
    training = recorded.session
    name = plan.workout.name if plan and plan.workout else training.activity_type
    head = f"- {_day(training.local_date, today)}: {name}"
    if plan and plan.outcome is not None:
        head += f" ({_OUTCOMES.get(plan.outcome.outcome, plan.outcome.outcome)})"
    head += (
        f", effort {training.effort}/10"
        if training.effort is not None
        else ", effort not recorded"
    )
    parts: list[str] = []
    if training.activity_type != "strength":
        total = []
        if training.distance_m is not None:
            total.append(fmt.distance(training.distance_m, unit))
        if training.duration_seconds is not None:
            total.append(f"in {fmt.clock(training.duration_seconds)}")
            if training.distance_m:
                average = fmt.pace(training.duration_seconds, training.distance_m, unit)
                total.append(f"({average})")
        if total:
            parts.append(" ".join(total))
        if recorded.splits:
            paces = [
                fmt.pace(s.duration_seconds, s.distance_m, unit) or "?"
                for s in recorded.splits
            ]
            parts.append("splits " + ", ".join(p.split("/")[0] for p in paces))
    planned: dict[UUID, list[str]] = {}
    if plan is not None:
        for e in plan.exercises:
            if e.row.exercise_id in library:
                planned[e.row.exercise_id] = [
                    _target(t, library[e.row.exercise_id], unit)
                    for t in e.sets
                    if is_rep(t.set_type, t.label)
                ]
    done: dict[UUID, list[str]] = {}
    for s in recorded.sets:
        exercise = library.get(s.exercise_id)
        if exercise is None or s.set_type != "working":
            continue
        target = targets.get(s.set_target_id) if s.set_target_id else None
        if target is not None and not is_rep(target.set_type, target.label):
            continue
        if s.duration_seconds is not None and s.distance_m:
            word = fmt.pace(s.duration_seconds, s.distance_m, unit) or ""
            word = word.split("/")[0]
        elif s.reps is not None:
            word = str(s.reps)
            if s.load_kg is not None:
                word = f"{fmt.load(s.load_kg, exercise.unit)} × {s.reps}"
        elif s.distance_m is not None:
            word = fmt.distance(s.distance_m, unit)
        elif s.duration_seconds is not None:
            word = fmt.clock(s.duration_seconds)
        else:
            word = "unknown"
        done.setdefault(s.exercise_id, []).append(word)
    for exercise_id, words in done.items():
        exercise = library[exercise_id]
        kind = "reps" if exercise.measured_by == "distance" else "sets"
        line = f"{exercise.name} {kind} {', '.join(words)}"
        if planned.get(exercise_id):
            line += f" (planned {fmt.counted(planned[exercise_id])})"
        parts.append(line)
    if training.note:
        parts.append(f"note {_untrusted(training.note)}")
    return head + (": " + "; ".join(parts) if parts else "")


def _goal_value(goal: Any, value: Decimal, units: Units) -> str:
    if goal.reads == "best_time":
        distance = (
            fmt.distance(goal.distance_m, fmt.distance_unit(units))
            if goal.distance_m
            else "the distance"
        )
        return (
            f"{fmt.clock(value)}, worked out from the average pace of a run of at "
            f"least {distance} (a training run counts, not only a race)"
        )
    if goal.reads in ("personal_record", "body_weight"):
        unit: Unit = "lb" if (goal.unit == "lb" or units == "us") else "kg"
        shown = fmt.load(value, unit)
        return f"{shown} for {goal.reps}" if goal.reps else shown
    return f"{value.normalize():f} {goal.unit or ''}".strip()


def _rule_scope(
    rule: Rule,
    library: Mapping[UUID, Exercise],
    systems: Mapping[UUID, str],
    template_names: Mapping[UUID, str],
) -> str:
    if rule.kind == "template_exercise":
        exercise = library.get(rule.exercise_id) if rule.exercise_id else None
        template = template_names.get(rule.template_id) if rule.template_id else None
        named = exercise.name if exercise else "an exercise"
        return f"{named} in {template or 'a template'}"
    if rule.kind == "system":
        title = systems.get(rule.system_id) if rule.system_id else None
        return f"the system {title}" if title else "a system"
    return f"every {rule.activity_type} session"


async def training_digest(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, today: date
) -> str:
    """The digest's lines, or "" when the log has no season, plan or session."""
    profile = await get_profile(sessions, user_id)
    units: Units = profile.units
    unit = fmt.distance_unit(units)
    library = {
        e.id: e for e in await training_service.list_exercises(sessions, user_id)
    }
    monday, _ = week_of(today)
    start = min(today - timedelta(days=RECENT_DAYS), monday)
    plan_items = await plans.list_plan_items(
        sessions, user_id, start, monday + timedelta(days=13)
    )
    recorded = await training_service.list_training_sessions(
        sessions, user_id, start=today - timedelta(days=RECENT_DAYS), end=today
    )
    season = await seasons.read_current_season(sessions, user_id, today)
    status = await goals.read_goal_status(sessions, user_id)
    rules = await progression_rules.list_rules(sessions, user_id)
    if season is None and not plan_items and not recorded:
        return ""

    by_entry = {
        p.outcome.entry_id: p
        for p in plan_items
        if p.outcome is not None and p.outcome.entry_id is not None
    }
    targets = {t.id: t for p in plan_items for e in p.exercises for t in e.sets}
    lines = [
        "<training_state>",
        "Worked out by Koach from the log as this Turn started, in the person's "
        f"units ({'lb, miles, min/mi' if units == 'us' else 'kg, km, min/km'}): "
        "use these figures and units in your reply. Read tools give more; what "
        "the person says in this conversation is newer.",
    ]
    if season is not None:
        ends = season.season.ends_on
        lines.append(
            f"Season: {_untrusted(season.season.name, 80)}, from "
            f"{season.season.starts_on:%-d %b %Y}"
            + (f" to {ends:%-d %b %Y}" if ends else "")
            + "."
        )
    if status.goals:
        lines.append("Goals, as of today:")
        for goal, state in status.goals:
            line = f"- {_untrusted(goal.title, 120)}: {state.state.replace('_', ' ')}"
            if state.value is not None:
                line += (
                    f"; deciding value {_goal_value(goal, state.value.value, units)} "
                    f"on {state.value.day:%-d %b}"
                )
            if goal.end_date:
                line += f"; by {goal.end_date:%-d %b %Y}"
            lines.append(line)
    upcoming = [p for p in plan_items if p.item.local_date >= monday]
    if upcoming:
        lines.append(
            f"Plan, this week and next (Mon {monday:%-d %b} to Sun "
            f"{monday + timedelta(days=13):%-d %b}):"
        )
        lines += [_plan_line(p, today, library, unit) for p in upcoming]
    if recorded:
        shown = recorded[-MAX_SESSIONS:][::-1]
        lines.append(
            f"Sessions, newest first (last {RECENT_DAYS} days"
            + (f", newest {MAX_SESSIONS}" if len(recorded) > MAX_SESSIONS else "")
            + "); planned targets in brackets:"
        )
        lines += [
            _session_line(r, by_entry.get(r.entry.id), targets, today, library, unit)
            for r in shown
        ]
    if rules:
        systems = (
            {
                system.system.id: system.system.title
                for goal in season.goals
                for system in goal.systems
            }
            if season is not None
            else {}
        )
        names = {
            t.template.id: t.template.name
            for t in await templates.list_templates(sessions, user_id)
        }
        lines.append("Progression rules, in the person's words:")
        lines += [
            f"- {_rule_scope(r, library, systems, names)}: {_untrusted(r.text)}"
            for r in rules
        ]
    lines.append("</training_state>")
    return "\n".join(lines)
