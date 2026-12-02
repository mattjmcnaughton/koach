"""Session → goal links and focus (T72, core refactor plan 1.2).

An entry links to the goals it served, with at most one focus. `entries.goal_links`
says whether that is settled: `undecided` (the default, and every entry
recorded before T72), `linked`, or `none`, the person's explicit No goal.
Unknown is never no (constitution 1.1). A goal's reading never depends on a
link: best and gap are read live from the log (T71).

Templates and planned workouts name the goals they count toward by default,
with their focus; planning a workout copies its template's, as it copies set
targets (constitution 1.7).

**Defaults on record** (`link_by_default`): a new training session links the
goals of the planned workout it fulfils, with its focus (`source = plan`),
plus achievement goals the session can move (`inferred`): a personal-record
goal whose exercise has a working set in it, or a best-time goal a run at
least that long could time. Inference reads goals live on the session's date,
since a goal counts from the day it was created. **State goals are never
linked automatically**, the plan's included. With no link, the session stays
`undecided`.

`set_entry_goals` replaces an entry's links. Links it keeps keep their source;
new ones take the actor's. Setting the same links again changes nothing
(constitution 3.4). Agents reach it through `set_entry_goals` (ADR 0008).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.training import ActivityType
from koach.errors import InvalidFieldError, NotFoundError
from koach.models.entries import Entry, EntryGoal, GoalLinks, LinkSource
from koach.models.plans import PlannedWorkoutGoal
from koach.models.templates import TemplateGoal
from koach.models.training import RecordedSet
from koach.repositories import goal_links as links
from koach.repositories.entries import EntryRepository
from koach.repositories.plans import PlannedWorkoutRepository
from koach.services.entries import KEEP, _Keep
from koach.services.unit_of_work import Actor, unit_of_work


@dataclass(frozen=True)
class WorkoutGoals:
    """The goals a workout counts toward, its focus first when it has one."""

    focus_goal_id: UUID | None = None
    goal_ids: tuple[UUID, ...] = ()


NO_GOALS = WorkoutGoals()


def counts_toward(
    focus_goal_id: UUID | None, goal_ids: Sequence[UUID] = ()
) -> WorkoutGoals:
    """The focus is always one of the goals, and listed first; no repeats."""
    first = [] if focus_goal_id is None else [focus_goal_id]
    return WorkoutGoals(focus_goal_id, tuple(dict.fromkeys([*first, *goal_ids])))


def edited(
    current: WorkoutGoals,
    *,
    focus_goal_id: UUID | None | _Keep = KEEP,
    goal_ids: Sequence[UUID] | None = None,
) -> WorkoutGoals:
    """An edit's goals: `goal_ids` replaces the list, `focus_goal_id` sets the
    focus (None clears it). A list given without the current focus, and no
    focus given, drops the focus with it."""
    ids = current.goal_ids if goal_ids is None else tuple(goal_ids)
    if isinstance(focus_goal_id, _Keep):
        focus = current.focus_goal_id
        if goal_ids is not None and focus not in ids:
            focus = None
    else:
        focus = focus_goal_id
    return counts_toward(focus, ids)


async def check_goals(
    session: AsyncSession, user_id: UUID, goals: WorkoutGoals
) -> None:
    """Each goal is one of the User's, not removed; share-locked meanwhile."""
    found = await links.live_goals(session, user_id, goals.goal_ids)
    if missing := [g for g in goals.goal_ids if g not in found]:
        named = "focus_goal_id" if missing[0] == goals.focus_goal_id else "goal_ids"
        raise InvalidFieldError(named, "not a goal of yours")


async def edit_workout_goals(
    session: AsyncSession,
    user_id: UUID,
    model: type[links.WorkoutGoal],
    owner_id: UUID,
    current_focus: UUID | None,
    *,
    focus_goal_id: UUID | None | _Keep,
    goal_ids: Sequence[UUID] | None,
) -> WorkoutGoals | None:
    """Apply an edit of a locked template's or planned workout's goals.

    Returns the new goals, or None when the edit leaves them alone; the caller
    writes the focus to its own row when it changed.
    """
    if goal_ids is None and isinstance(focus_goal_id, _Keep):
        return None
    current = (await links.workout_goals(session, user_id, model, [owner_id]))[owner_id]
    goals = edited(
        counts_toward(current_focus, current),
        focus_goal_id=focus_goal_id,
        goal_ids=goal_ids,
    )
    await check_goals(session, user_id, goals)
    await links.replace_workout_goals(session, user_id, model, owner_id, goals.goal_ids)
    return goals


async def template_defaults(
    session: AsyncSession, user_id: UUID, template_id: UUID, focus: UUID | None
) -> WorkoutGoals:
    """A template's goals as planning copies them: only goals still live, so
    a removed goal is no default (T72)."""
    ids = (await links.workout_goals(session, user_id, TemplateGoal, [template_id]))[
        template_id
    ]
    live = await links.live_goals(session, user_id, ids)
    return counts_toward(
        focus if focus in live else None, [g for g in ids if g in live]
    )


# --- entries ------------------------------------------------------------------


@dataclass(frozen=True)
class EntryGoals:
    """An entry's goal links as read: settled or not, and the links."""

    entry_id: UUID
    goal_links: GoalLinks
    links: list[EntryGoal]


async def read_entry_goals(
    session: AsyncSession, user_id: UUID, entries: Sequence[Entry]
) -> dict[UUID, EntryGoals]:
    """Each entry's links in one query, whatever the number."""
    found = await links.entry_links(session, user_id, [e.id for e in entries])
    return {
        e.id: EntryGoals(e.id, e.goal_links, list(found.get(e.id, []))) for e in entries
    }


def _link_source(actor: Actor) -> LinkSource:
    return "agent" if actor.source == "agent" else "person"


async def set_entry_goals(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    entry_id: UUID,
    *,
    goal_ids: Sequence[UUID] = (),
    focus_goal_id: UUID | None = None,
    none: bool = False,
) -> EntryGoals:
    """Set the goals an entry served, its focus among them, or No goal.

    `none` is the explicit No goal and takes no goals. No goals without `none`
    makes the entry undecided again.
    """
    async with unit_of_work(actor, sessions) as session:
        return await set_in(
            session,
            actor,
            entry_id,
            goal_ids=goal_ids,
            focus_goal_id=focus_goal_id,
            none=none,
        )


async def set_in(
    session: AsyncSession,
    actor: Actor,
    entry_id: UUID,
    *,
    goal_ids: Sequence[UUID] = (),
    focus_goal_id: UUID | None = None,
    none: bool = False,
) -> EntryGoals:
    """`set_entry_goals` inside the caller's transaction (Finish, T74)."""
    if none and (goal_ids or focus_goal_id is not None):
        raise InvalidFieldError("none", "No goal links no goals; leave them out")
    wanted = counts_toward(focus_goal_id, goal_ids)
    entries = EntryRepository(session, actor.user_id)
    # Locked, so two sets of one entry's goals run one after the other.
    entry = await session.scalar(
        entries.select().where(Entry.id == entry_id).with_for_update()
    )
    if entry is None:
        raise NotFoundError()
    await check_goals(session, actor.user_id, wanted)
    current = (await links.entry_links(session, actor.user_id, [entry_id]))[entry_id]
    keep = {
        row.goal_id
        for row in current
        if row.goal_id in wanted.goal_ids
        and row.is_focus == (row.goal_id == wanted.focus_goal_id)
    }
    dropped = [row for row in current if row.goal_id not in keep]
    for row in dropped:
        row.deleted_at = func.now()
    await session.flush()
    await links.link_entry(
        session,
        actor.user_id,
        entry_id,
        [(g, _link_source(actor)) for g in wanted.goal_ids if g not in keep],
        wanted.focus_goal_id,
    )
    status: GoalLinks = "none" if none else "linked" if wanted.goal_ids else "undecided"
    if entry.goal_links != status:
        await entries.update(entry_id, goal_links=status)
    await session.refresh(entry)
    return (await read_entry_goals(session, actor.user_id, [entry]))[entry_id]


async def default_links(
    session: AsyncSession,
    user_id: UUID,
    *,
    local_date: date,
    activity_type: ActivityType,
    duration_seconds: int | None,
    distance_m: Decimal | None,
    sets: Sequence[RecordedSet],
    plan_item_id: UUID | None,
) -> tuple[dict[UUID, LinkSource], UUID | None]:
    """The goals a session links by default, with their sources, and its focus.

    Reads only: a live workout shows them in Finish before it is finished
    (T74), and `link_by_default` writes them.
    """
    plan = NO_GOALS
    if plan_item_id is not None:
        workout = await PlannedWorkoutRepository(session, user_id).get(plan_item_id)
        if workout is not None:
            ids = (
                await links.workout_goals(
                    session, user_id, PlannedWorkoutGoal, [plan_item_id]
                )
            )[plan_item_id]
            plan = counts_toward(workout.focus_goal_id, ids)
    planned = await links.live_goals(session, user_id, plan.goal_ids)
    chosen: dict[UUID, LinkSource] = {
        g: "plan"
        for g in plan.goal_ids
        if g in planned
        and planned[g].kind == "reach"
        and planned[g].started_on <= local_date
    }
    exercises = {s.exercise_id for s in sets if s.set_type != "warm_up"}
    for goal in await links.goals_on(session, user_id, local_date):
        if goal.kind != "reach" or goal.id in chosen:
            continue
        # A run times a goal only with both its time and distance known.
        moves = (goal.reads == "personal_record" and goal.exercise_id in exercises) or (
            goal.reads == "best_time"
            and activity_type == "run"
            and duration_seconds is not None
            and distance_m is not None
            and goal.distance_m is not None
            and distance_m >= goal.distance_m
        )
        if moves:
            chosen[goal.id] = "inferred"
    focus = plan.focus_goal_id if plan.focus_goal_id in chosen else None
    return chosen, focus


async def link_by_default(
    session: AsyncSession,
    user_id: UUID,
    entry_id: UUID,
    *,
    local_date: date,
    activity_type: ActivityType,
    duration_seconds: int | None,
    distance_m: Decimal | None,
    sets: Sequence[RecordedSet],
    plan_item_id: UUID | None,
) -> None:
    """Link a new session to its plan's goals and the achievements it can move.

    Runs in the session's own transaction, once, when it is recorded or
    finished (T74). The caller passes `plan_item_id` only for a plan the
    session fulfils, never one it replaced. Leaves it undecided when nothing
    links.
    """
    chosen, focus = await default_links(
        session,
        user_id,
        local_date=local_date,
        activity_type=activity_type,
        duration_seconds=duration_seconds,
        distance_m=distance_m,
        sets=sets,
        plan_item_id=plan_item_id,
    )
    if not chosen:
        return
    await links.link_entry(session, user_id, entry_id, list(chosen.items()), focus)
    await EntryRepository(session, user_id).update(entry_id, goal_links="linked")
