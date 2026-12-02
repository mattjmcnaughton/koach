"""Which goals an entry, a template or a planned workout counts toward (T72).

Links are never updated but to soft-delete them: replacing a set of links
ends the old rows and inserts new ones, so each row keeps who made it. Rows
inserted together keep the order given (`clock_timestamp()` per row).
"""

from collections import defaultdict
from collections.abc import Sequence
from datetime import date
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from koach.models.entries import EntryGoal, LinkSource
from koach.models.plans import PlannedWorkoutGoal
from koach.models.seasons import Goal
from koach.models.templates import TemplateGoal

WorkoutGoal = TemplateGoal | PlannedWorkoutGoal


def _owner(model: type[WorkoutGoal]):
    return (
        TemplateGoal.template_id
        if model is TemplateGoal
        else PlannedWorkoutGoal.planned_workout_id
    )


async def live_goals(
    session: AsyncSession, user_id: UUID, ids: Sequence[UUID]
) -> dict[UUID, Goal]:
    """These goals where they are the User's and not removed (removing a goal
    ends it, D2), share-locked so none is removed meanwhile."""
    if not ids:
        return {}
    rows = await session.scalars(
        select(Goal)
        .where(
            Goal.user_id == user_id,
            Goal.deleted_at.is_(None),
            Goal.ended_on.is_(None),
            Goal.id.in_(ids),
        )
        .order_by(Goal.id)
        .with_for_update(read=True)
    )
    return {goal.id: goal for goal in rows}


async def goals_on(session: AsyncSession, user_id: UUID, day: date) -> list[Goal]:
    """Achievement and state goals a session on `day` can serve: started on
    or before it (a goal counts from its start, T71) and not removed."""
    rows = await session.scalars(
        select(Goal)
        .where(
            Goal.user_id == user_id,
            Goal.deleted_at.is_(None),
            Goal.started_on <= day,
            Goal.ended_on.is_(None),
        )
        .order_by(Goal.position, Goal.created_at, Goal.id)
    )
    return list(rows)


# --- workouts ---------------------------------------------------------------


async def workout_goals(
    session: AsyncSession,
    user_id: UUID,
    model: type[WorkoutGoal],
    owners: Sequence[UUID],
) -> dict[UUID, list[UUID]]:
    """Each template's or planned workout's live goal IDs, in order; one query."""
    found: dict[UUID, list[UUID]] = {owner: [] for owner in owners}
    if not owners:
        return found
    owner = _owner(model)
    rows = await session.execute(
        select(owner, model.goal_id)
        .where(
            model.user_id == user_id,
            model.deleted_at.is_(None),
            owner.in_(owners),
        )
        .order_by(model.created_at, model.id)
    )
    for owner_id, goal_id in rows.tuples():
        found[owner_id].append(goal_id)
    return found


async def write_workout_goals(
    session: AsyncSession,
    user_id: UUID,
    model: type[WorkoutGoal],
    owner_id: UUID,
    goal_ids: Sequence[UUID],
) -> None:
    """Insert links from a new template or planned workout, in order."""
    key = _owner(model).key
    for goal_id in goal_ids:
        session.add(
            model(
                id=uuid4(),
                user_id=user_id,
                goal_id=goal_id,
                created_at=func.clock_timestamp(),
                **{key: owner_id},
            )
        )
    await session.flush()


async def replace_workout_goals(
    session: AsyncSession,
    user_id: UUID,
    model: type[WorkoutGoal],
    owner_id: UUID,
    goal_ids: Sequence[UUID],
) -> None:
    """Replace the whole list; the same list again changes nothing."""
    current = (await workout_goals(session, user_id, model, [owner_id]))[owner_id]
    if current == list(goal_ids):
        return
    await session.execute(
        update(model)
        .where(
            model.user_id == user_id,
            _owner(model) == owner_id,
            model.deleted_at.is_(None),
        )
        .values(deleted_at=func.now())
    )
    await write_workout_goals(session, user_id, model, owner_id, goal_ids)


# --- entries ------------------------------------------------------------------


async def entry_links(
    session: AsyncSession, user_id: UUID, entries: Sequence[UUID]
) -> dict[UUID, list[EntryGoal]]:
    """Each entry's live links, the focus first, then in the order linked."""
    found: dict[UUID, list[EntryGoal]] = defaultdict(list)
    if not entries:
        return found
    rows = await session.scalars(
        select(EntryGoal)
        .where(
            EntryGoal.user_id == user_id,
            EntryGoal.deleted_at.is_(None),
            EntryGoal.entry_id.in_(entries),
        )
        .order_by(EntryGoal.is_focus.desc(), EntryGoal.created_at, EntryGoal.id)
    )
    for row in rows:
        found[row.entry_id].append(row)
    return found


async def link_entry(
    session: AsyncSession,
    user_id: UUID,
    entry_id: UUID,
    links: Sequence[tuple[UUID, LinkSource]],
    focus: UUID | None,
) -> None:
    """Insert an entry's links, in order; `focus` is one of their goals."""
    for goal_id, source in links:
        session.add(
            EntryGoal(
                id=uuid4(),
                user_id=user_id,
                entry_id=entry_id,
                goal_id=goal_id,
                is_focus=goal_id == focus,
                source=source,
                created_at=func.clock_timestamp(),
            )
        )
    await session.flush()
