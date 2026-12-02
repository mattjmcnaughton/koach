"""Progression rules (T50, TRN-9, SEA-9, TDD R2 5.6, D30).

A rule is the person's words for how to progress, on one scope: an activity
type, a system, or an exercise in a workout template. Agents set one as the
person can, through the tool catalog (services/tools/progression_rules.py,
ADR 0008); the agent mode applies there. The agent follows a rule's text and
names it (AGT-15); nothing here interprets it.

Repeat-safe (constitution 3.4): setting a scope's rule replaces its text, so a
repeat sets the same text and writes nothing; removing soft-deletes, and
removing again changes nothing.

An exercise in a planned workout takes no rule (`422`): a planned workout
reads the rule on its template's exercise. Setting a rule on a template's
exercise share-locks that row, so a template save can't replace it meanwhile;
the save moves each rule to the new row for its exercise (services/templates.py).

`rules_for_session` reads which rule fits each exercise of a session
(domain/progression_rules.py).
"""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.progression_rules import (
    MAX_TEXT,
    Fit,
    Rule,
    RuleScope,
    Session,
    fitting,
)
from koach.domain.training import ActivityType
from koach.errors import InvalidFieldError, NotFoundError
from koach.repositories.entries import EntryRepository
from koach.repositories.plans import OutcomeRepository, PlannedWorkoutRepository
from koach.repositories.programs import ProgramRunRepository
from koach.repositories.progression_rules import ProgressionRuleRepository
from koach.repositories.seasons import SystemRepository
from koach.repositories.templates import WorkoutExerciseRepository
from koach.repositories.training import RecordedSetRepository, TrainingSessionRepository
from koach.services.unit_of_work import Actor, unit_of_work


@dataclass(frozen=True)
class SessionRules:
    session_id: UUID
    activity_type: ActivityType
    # The planned workout the session fulfils, if any.
    planned_workout_id: UUID | None
    exercises: list[Fit]


def rule_text(text: str) -> str:
    """The person's words, trimmed; empty or over 1,000 characters is `422`."""
    trimmed = text.strip()
    if not trimmed:
        raise InvalidFieldError("text", "a progression rule says how to progress")
    if len(trimmed) > MAX_TEXT:
        raise InvalidFieldError("text", f"at most {MAX_TEXT:,} characters")
    return trimmed


async def _check_scope(session: AsyncSession, user_id: UUID, scope: RuleScope) -> None:
    if (
        scope.system_id is not None
        and await SystemRepository(session, user_id).get(scope.system_id) is None
    ):
        raise InvalidFieldError("scope.system_id", "not one of your systems")
    if scope.workout_exercise_id is not None:
        row = await WorkoutExerciseRepository(session, user_id).live_shared(
            scope.workout_exercise_id
        )
        if row is None:
            raise InvalidFieldError(
                "scope.workout_exercise_id", "not an exercise in one of your templates"
            )
        if row.planned_workout_id is not None:
            raise InvalidFieldError(
                "scope.workout_exercise_id",
                "an exercise in a planned workout takes no rule; set it on its"
                " template's exercise",
            )


async def list_rules(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID
) -> list[Rule]:
    """The User's live rules, oldest first."""
    async with sessions() as session:
        return await ProgressionRuleRepository(session, user_id).all()


async def set_rule(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    rule_id: UUID,
    scope: RuleScope,
    text: str,
) -> Rule:
    """Set the scope's rule, replacing its text; again sets the same text.

    `rule_id` names the rule when the scope has none yet; when it has one,
    that rule keeps its ID and takes the new text.
    """
    words = rule_text(text)
    async with unit_of_work(actor, sessions) as session:
        await _check_scope(session, actor.user_id, scope)
        return await ProgressionRuleRepository(session, actor.user_id).set(
            rule_id, scope, words
        )


async def remove_rule(
    sessions: async_sessionmaker[AsyncSession], actor: Actor, rule_id: UUID
) -> None:
    """Remove a rule; removing again, or one never set, changes nothing."""
    async with unit_of_work(actor, sessions) as session:
        await ProgressionRuleRepository(session, actor.user_id).soft_delete(rule_id)


async def rules_for_session(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, entry_id: UUID
) -> SessionRules:
    """Which rule fits each exercise of a training session (TRN-9)."""
    async with sessions() as session:
        return await session_rules(session, user_id, entry_id)


async def session_rules(
    session: AsyncSession, user_id: UUID, entry_id: UUID
) -> SessionRules:
    """`rules_for_session` inside the caller's transaction (T85)."""
    entry = await EntryRepository(session, user_id).get(entry_id)
    training = await TrainingSessionRepository(session, user_id).get(entry_id)
    if entry is None or training is None:
        raise NotFoundError()
    sets = (await RecordedSetRepository(session, user_id).for_sessions([entry_id]))[
        entry_id
    ]
    plan_item_id = await OutcomeRepository(session, user_id).plan_item_of(entry_id)
    workout = (
        None
        if plan_item_id is None
        else (
            await PlannedWorkoutRepository(session, user_id).for_items([plan_item_id])
        ).get(plan_item_id)
    )
    run_id = workout.program_run_id if workout else None
    system_id = (
        None
        if run_id is None
        else await ProgramRunRepository(session, user_id).system_of(run_id)
    )
    template_id = workout.template_id if workout else None
    rules = await ProgressionRuleRepository(session, user_id).for_session(
        training.activity_type, system_id, template_id
    )
    exercise_ids = list(dict.fromkeys(s.exercise_id for s in sets))
    return SessionRules(
        session_id=entry_id,
        activity_type=training.activity_type,
        planned_workout_id=workout.id if workout else None,
        exercises=fitting(
            Session(training.activity_type, exercise_ids, template_id, system_id),
            rules,
        ),
    )
