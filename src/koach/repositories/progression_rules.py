"""Progression rules, one User's (T50, TDD R2 5.6)."""

from collections.abc import Mapping, Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, Select, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert

from koach.domain.progression_rules import Rule, RuleScope
from koach.domain.training import ActivityType
from koach.models.progression_rules import ProgressionRule
from koach.models.templates import WorkoutExercise
from koach.repositories.base import ConflictError, UserRepository


def scope_filter(scope: RuleScope) -> ColumnElement[bool]:
    """The rules on this scope: the column its one set field names."""
    if scope.activity_type is not None:
        return ProgressionRule.activity_type == scope.activity_type
    if scope.system_id is not None:
        return ProgressionRule.system_id == scope.system_id
    return ProgressionRule.workout_exercise_id == scope.workout_exercise_id


def _rule(
    row: ProgressionRule, template_id: UUID | None, exercise_id: UUID | None
) -> Rule:
    return Rule(
        id=row.id,
        text=row.text,
        created_at=row.created_at,
        activity_type=row.activity_type,
        system_id=row.system_id,
        workout_exercise_id=row.workout_exercise_id,
        template_id=template_id,
        exercise_id=exercise_id,
    )


class ProgressionRuleRepository(UserRepository[ProgressionRule]):
    model = ProgressionRule

    def _with_template(self) -> Select[Any]:
        return (
            select(
                ProgressionRule,
                WorkoutExercise.template_id,
                WorkoutExercise.exercise_id,
            )
            .outerjoin(
                WorkoutExercise,
                WorkoutExercise.id == ProgressionRule.workout_exercise_id,
            )
            .where(
                ProgressionRule.user_id == self.user_id,
                ProgressionRule.deleted_at.is_(None),
            )
        )

    async def _rules(self, statement: Select[Any]) -> list[Rule]:
        rows = await self.session.execute(statement)
        return [_rule(*row) for row in rows.tuples()]

    async def all(self) -> list[Rule]:
        """The User's live rules, oldest first."""
        return await self._rules(
            self._with_template().order_by(
                ProgressionRule.created_at, ProgressionRule.id
            )
        )

    async def for_session(
        self,
        activity_type: ActivityType,
        system_id: UUID | None,
        template_id: UUID | None,
    ) -> list[Rule]:
        """The live rules that could fit a session, template ones in list order."""
        could = [ProgressionRule.activity_type == activity_type]
        if system_id is not None:
            could.append(ProgressionRule.system_id == system_id)
        if template_id is not None:
            could.append(
                (WorkoutExercise.template_id == template_id)
                & WorkoutExercise.deleted_at.is_(None)
            )
        return await self._rules(
            self._with_template().where(or_(*could)).order_by(WorkoutExercise.position)
        )

    async def _live_on(self, scope: RuleScope) -> ProgressionRule | None:
        """The scope's live rule, update-locked so its text changes once."""
        return await self.session.scalar(
            self.select()
            .where(scope_filter(scope))
            .with_for_update()
            .execution_options(populate_existing=True)
        )

    async def set(self, rule_id: UUID, scope: RuleScope, text: str) -> Rule:
        """Set the scope's rule: replace its text, or create it as `rule_id`.

        When the scope has a live rule, that rule keeps its own ID and takes
        the text; `rule_id` is used only for a scope with none. The same text
        again writes nothing, so it adds no audit row. Of two first rules for
        one scope at once, one is created and the other replaces its text. A
        new rule whose `rule_id` another rule has used, live or removed, is
        `ConflictError`.
        """
        rule = await self._live_on(scope)
        if rule is None:
            created = await self.session.scalar(
                insert(ProgressionRule)
                .values(
                    id=rule_id,
                    user_id=self.user_id,
                    activity_type=scope.activity_type,
                    system_id=scope.system_id,
                    workout_exercise_id=scope.workout_exercise_id,
                    text=text,
                )
                # On the ID, or on the scope's live rule committed meanwhile:
                # without a target this also covers the partial unique indexes.
                .on_conflict_do_nothing()
                .returning(ProgressionRule.id)
            )
            rule = await self._live_on(scope)
            if rule is None:
                # Nothing holds the scope, so the conflict was on the ID.
                raise ConflictError(f"{rule_id} already names another rule")
            if created is None and rule.text != text:
                rule.text = text
        elif rule.text != text:
            rule.text = text
        await self.session.flush()
        found = await self.one(rule.id)
        assert found is not None
        return found

    async def one(self, rule_id: UUID) -> Rule | None:
        return next(
            iter(
                await self._rules(
                    self._with_template()
                    .where(ProgressionRule.id == rule_id)
                    .execution_options(populate_existing=True)
                )
            ),
            None,
        )

    async def move(self, moved: Mapping[UUID, UUID | None]) -> None:
        """Move the rules on these workout exercises; to `None` removes them."""
        if not moved:
            return
        rules = await self.session.scalars(
            self.select()
            .where(ProgressionRule.workout_exercise_id.in_(list(moved)))
            .with_for_update()
        )
        for rule in rules:
            assert rule.workout_exercise_id is not None
            to = moved[rule.workout_exercise_id]
            if to is None:
                rule.deleted_at = func.now()
            else:
                rule.workout_exercise_id = to
        await self.session.flush()

    async def remove_for(self, workout_exercise_ids: Sequence[UUID]) -> None:
        """Remove the rules on these workout exercises, as their template goes."""
        if not workout_exercise_ids:
            return
        await self.session.execute(
            update(ProgressionRule)
            .where(
                ProgressionRule.user_id == self.user_id,
                ProgressionRule.workout_exercise_id.in_(workout_exercise_ids),
                ProgressionRule.deleted_at.is_(None),
            )
            .values(deleted_at=func.now())
        )
