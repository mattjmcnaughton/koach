"""Usual meal runs: each week, offer the meals the person keeps eating.

A suggestion run of kind `usual_meal` (services/suggestion_runs.py, TDD R2 7):

- **The scan** runs on Monday at 05:30 in each person's time zone (`run`). It
  groups the last 6 weeks of meals by their foods (domain/usual_meals.py),
  with no model, and queues one waiting run per recurring meal, at most
  `MAX_OFFERS`, most eaten first. It never queues one whose foods are like
  those of a live usual meal, of a run still waiting, running or offered, or
  of an offer the person applied or declined within their back-off window
  (`profiles.usual_meal_back_off_weeks`; null is never again). The window is
  read at each scan, so changing it changes no stored row.
- **Starting** is the suggestion runner's: one run at a time, as its own
  Turn. It is skipped when its meal was deleted, a usual meal now holds its
  foods (`covered`), today is an off day, the agent mode is Read only, or
  there is no model key.
- **The Turn** asks the model only for the meal's name (agents/usual_meals.py),
  then offers `save_usual_meal` with the latest such meal's portions and their
  estimate marks through `offer_changes`, so the card is an ordinary offer:
  Yes saves it, Not now declines it. The reply says why, such as "Eaten 9
  times in 6 weeks, usually before 11:00."

**Neon stays asleep between scans**: the loop reads the time zones once a day
and sleeps until the next scan is due.

Log lines carry IDs and codes only (constitution 8.2).
"""

import asyncio
import itertools
import uuid
from collections.abc import Collection, Iterable, Sequence
from datetime import UTC, date, datetime, time, timedelta
from typing import TYPE_CHECKING, Any
from uuid import UUID
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain import usual_meals as recurring_meals
from koach.domain.dates import local_date
from koach.domain.food import NUTRIENTS
from koach.domain.usual_meals import LoggedMeal
from koach.models.entries import Entry
from koach.models.food import Meal, Portion
from koach.models.offers import Offer
from koach.models.profiles import Profile
from koach.models.suggestion_runs import SkippedReason, SuggestionRun
from koach.repositories.entries import EntryRepository
from koach.repositories.food import (
    MealRepository,
    PortionRepository,
    UsualMealPortionRepository,
    UsualMealRepository,
)
from koach.repositories.off_days import OffDayRepository
from koach.repositories.profiles import ProfileRepository
from koach.services import profile as profile_service
from koach.services.agent_mode import mode_for_write
from koach.services.unit_of_work import Actor, unit_of_work

if TYPE_CHECKING:
    from pydantic_ai.models import Model

    from koach.services.conversation import _Reply

log = structlog.get_logger(__name__)

SCAN_WEEKDAY = 0  # Monday
SCAN_AT = time(5, 30)
# A scan up to this late, after a deploy or a pause, still runs.
LATE = timedelta(hours=2)
DEFAULT_BACK_OFF_WEEKS = 12
TITLE = "A usual meal to save"


# --- reading the log ----------------------------------------------------------


async def _logged(
    session: AsyncSession, user_id: UUID, since: date, until: date
) -> tuple[list[LoggedMeal], dict[UUID, Meal]]:
    """The live meals dated `since` to `until`, with their foods."""
    rows = (
        await session.execute(
            select(Entry, Meal)
            .join(Meal, (Meal.id == Entry.id) & (Meal.user_id == Entry.user_id))
            .where(
                Entry.user_id == user_id,
                Entry.deleted_at.is_(None),
                Meal.deleted_at.is_(None),
                Entry.local_date >= since,
                Entry.local_date <= until,
            )
        )
    ).all()
    portions = await PortionRepository(session, user_id).for_meals(
        [meal.id for _, meal in rows]
    )
    logged = [
        LoggedMeal(
            id=entry.id,
            local_date=entry.local_date,
            local_time=entry.local_time,
            foods=recurring_meals.foods_of(p.food for p in portions[meal.id]),
        )
        for entry, meal in rows
    ]
    return logged, {meal.id: meal for _, meal in rows}


async def _usual_foods(session: AsyncSession, user_id: UUID) -> list[frozenset[str]]:
    """Each live usual meal's foods."""
    usual = await UsualMealRepository(session, user_id).all()
    portions = await UsualMealPortionRepository(session, user_id).for_usual_meals(
        [u.id for u in usual]
    )
    return [recurring_meals.foods_of(p.food for p in portions[u.id]) for u in usual]


def _blocks(
    status: str,
    offer_status: str | None,
    decided_at: datetime | None,
    back_off_weeks: int | None,
    now: datetime,
) -> bool:
    """Whether an earlier run keeps its foods from being offered again now."""
    if status in ("waiting", "running") or offer_status in ("drafting", "open"):
        return True
    if offer_status in ("applied", "declined"):
        if back_off_weeks is None or decided_at is None:
            return True
        return now - decided_at < timedelta(weeks=back_off_weeks)
    # Skipped, failed, refused or dropped: the next scan may offer it.
    return False


async def _held_back(
    session: AsyncSession, user_id: UUID, back_off_weeks: int | None, now: datetime
) -> list[frozenset[str]]:
    rows = (
        await session.execute(
            select(
                SuggestionRun.foods,
                SuggestionRun.status,
                Offer.status,
                Offer.decided_at,
            )
            .outerjoin(
                Offer,
                (Offer.turn_id == SuggestionRun.turn_id)
                & (Offer.user_id == SuggestionRun.user_id),
            )
            .where(
                SuggestionRun.user_id == user_id,
                SuggestionRun.kind == "usual_meal",
                SuggestionRun.deleted_at.is_(None),
            )
        )
    ).all()
    return [
        frozenset(foods or ())
        for foods, status, offer_status, decided_at in rows
        if _blocks(status, offer_status, decided_at, back_off_weeks, now)
    ]


def _like_any(foods: Collection[str], others: Iterable[frozenset[str]]) -> bool:
    return any(recurring_meals.similar(foods, other) for other in others)


# --- the scan -----------------------------------------------------------------


async def scan(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, now: datetime
) -> int:
    """Queue a waiting run for each recurring meal not yet offered; returns how many.

    The caller kicks the runner after it commits.
    """
    actor = Actor(user_id=user_id, source="agent", interface="agent", agent_id="koach")
    async with unit_of_work(actor, sessions) as session:
        found = await ProfileRepository(session, user_id).current()
        if found is None:
            return 0
        today = local_date(now, found.time_zone)
        since = today - timedelta(days=recurring_meals.WINDOW_DAYS - 1)
        logged, _ = await _logged(session, user_id, since, today)
        taken = [
            *await _usual_foods(session, user_id),
            *await _held_back(session, user_id, found.usual_meal_back_off_weeks, now),
        ]
        queued = 0
        for meal in recurring_meals.recurring(logged):
            if queued == recurring_meals.MAX_OFFERS:
                break
            if _like_any(meal.foods, taken):
                continue
            session.add(
                SuggestionRun(
                    id=uuid.uuid4(),
                    user_id=user_id,
                    kind="usual_meal",
                    foods=list(meal.foods),
                    meal_id=meal.meal_id,
                    status="waiting",
                )
            )
            taken.append(frozenset(meal.foods))
            queued += 1
    if queued:
        log.info("usual_meal_runs_queued", user_id=str(user_id), count=queued)
    return queued


def next_scan(after: datetime, time_zone: str) -> datetime:
    """The first scan moment strictly after `after`, in UTC."""
    zone = ZoneInfo(time_zone)
    local = after.astimezone(zone)
    monday = local.date() - timedelta(days=(local.weekday() - SCAN_WEEKDAY) % 7)
    for week in range(3):
        moment = datetime.combine(
            monday + timedelta(weeks=week), SCAN_AT, tzinfo=zone
        ).astimezone(UTC)
        if moment > after:
            return moment
    raise AssertionError("unreachable")


async def _zones(sessions: async_sessionmaker[AsyncSession]) -> dict[UUID, str]:
    async with sessions() as session:
        rows = await session.execute(
            select(Profile.user_id, Profile.time_zone).where(
                Profile.deleted_at.is_(None)
            )
        )
        return {user_id: zone for user_id, zone in rows.all()}


async def scan_due(
    sessions: async_sessionmaker[AsyncSession], since: datetime, now: datetime
) -> dict[UUID, str]:
    """Scan everyone whose scan moment fell in (since, now]; returns the zones."""
    from koach.services import suggestion_runs

    zones = await _zones(sessions)
    for user_id, zone in zones.items():
        if next_scan(since, zone) > now:
            continue
        try:
            if await scan(sessions, user_id, now):
                suggestion_runs.kick(sessions, user_id)
        except Exception as error:
            log.warning(
                "usual_meal_scan_failed",
                user_id=str(user_id),
                error=type(error).__name__,
            )
    return zones


async def run(sessions: async_sessionmaker[AsyncSession]) -> None:
    """Scan when each person's Monday 05:30 comes, until cancelled at shutdown.

    Wakes at the next scan moment, and at least daily to read new people and
    time zones.
    """
    since = datetime.now(UTC) - LATE
    while True:
        now = datetime.now(UTC)
        wait = timedelta(days=1)
        try:
            zones = await scan_due(sessions, since, now)
            since = now
            if zones:
                wait = min(wait, min(next_scan(now, z) for z in zones.values()) - now)
        except Exception as error:
            log.warning("usual_meal_scan_failed", error=type(error).__name__)
            wait = timedelta(hours=1)
        await asyncio.sleep(max(wait.total_seconds(), 1))


# --- the run's Turn -----------------------------------------------------------


async def skip_reason(
    session: AsyncSession, user_id: UUID, run: SuggestionRun, has_key: bool
) -> SkippedReason | None:
    assert run.meal_id is not None and run.foods is not None
    entry = await EntryRepository(session, user_id).get(run.meal_id)
    meal = await MealRepository(session, user_id).get(run.meal_id)
    if entry is None or meal is None:
        return "deleted"
    if _like_any(run.foods, await _usual_foods(session, user_id)):
        return "covered"
    found = profile_service._found(await ProfileRepository(session, user_id).current())
    today = local_date(datetime.now(UTC), found.time_zone)
    if await OffDayRepository(session, user_id).is_off(today):
        return "off_day"
    if await mode_for_write(session, user_id) == "read_only":
        return "read_only"
    if not has_key:
        return "no_model_key"
    return None


def _untrusted(text: str) -> str:
    """The person's words for the prompt, unable to close the <meal> block."""
    return text.replace("<", "‹").replace(">", "›")


def _amount_text(portion: Portion) -> str:
    return f"{portion.food} ({portion.amount})" if portion.amount else portion.food


def _portion_arguments(portions: Sequence[Portion]) -> list[dict[str, Any]]:
    return [
        {
            "food": p.food,
            **({"amount": p.amount} if p.amount else {}),
            **{n: str(getattr(p, n)) for n in NUTRIENTS if getattr(p, n) is not None},
            "labels": list(p.labels),
            "estimated": list(p.estimated),
        }
        for p in portions
    ]


def _free_name(name: str, taken: Iterable[str]) -> str:
    used = {t.strip().lower() for t in taken}
    if name.lower() not in used:
        return name
    for n in itertools.count(2):
        candidate = f"{name} {n}"
        if candidate.lower() not in used:
            return candidate
    raise AssertionError("unreachable")


async def suggest(
    reply: "_Reply",
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    model: "Model",
    run: SuggestionRun,
) -> str:
    """Name the meal with the model, then offer it as a usual meal."""
    from pydantic_ai.usage import UsageLimits

    from koach.agents.usual_meals import clean_name, namer
    from koach.services import conversation
    from koach.services.offers.lines import day_phrase
    from koach.services.tools import call_tool

    assert run.meal_id is not None and run.foods is not None
    user_id = actor.user_id
    async with sessions() as session:
        found = profile_service._found(
            await ProfileRepository(session, user_id).current()
        )
        today = local_date(datetime.now(UTC), found.time_zone)
        since = today - timedelta(days=recurring_meals.WINDOW_DAYS - 1)
        logged, meals = await _logged(session, user_id, since, today)
        source = await EntryRepository(session, user_id).get(run.meal_id)
        portions = (await PortionRepository(session, user_id).for_meals([run.meal_id]))[
            run.meal_id
        ]
        taken = [u.name for u in await UsualMealRepository(session, user_id).all()]
    assert source is not None
    eaten = recurring_meals.matching(logged, run.foods)
    descriptions = list(
        dict.fromkeys(
            d.strip() for m in eaten if (d := meals[m.id].description) and d.strip()
        )
    )[:5]
    fallback = descriptions[0] if descriptions else ", ".join(run.foods).capitalize()
    prompt = (
        "<meal>\nFoods: "
        + _untrusted(", ".join(p.food for p in portions))
        + "\nTheir own descriptions: "
        + _untrusted("; ".join(descriptions) or "none")
        + "\n</meal>\nNames already taken: "
        + _untrusted("; ".join(taken) or "none")
    )
    named = await namer.run(
        prompt, model=model, usage_limits=UsageLimits(request_limit=1)
    )
    name = _free_name(clean_name(named.output, fallback[:60]), taken)
    words = list(dict.fromkeys([name.lower(), *(d.lower() for d in descriptions)]))
    call = await call_tool(
        sessions,
        actor,
        reply.agent_turn_id,
        0,
        "offer_changes",
        {
            "title": f"Usual meal: {name}"[:80],
            "writes": [
                {
                    "tool": "save_usual_meal",
                    "arguments": {
                        "name": name,
                        "words": [w[:60] for w in words],
                        "portions": _portion_arguments(portions),
                    },
                }
            ],
        },
        conversation.CATALOG,
    )
    await reply.publish(conversation.tool_call_event(call))
    if (offered := conversation.offer_event(call)) is not None:
        await reply.publish(offered)
    if call.offer_id is None:
        # Refused: the Turn fails, so nothing is shown and the next scan may
        # offer it again.
        raise RuntimeError("usual meal offer refused")
    return (
        f"{recurring_meals.explanation(eaten)} As you had it "
        f"{day_phrase(source.local_date, today)}: "
        f"{', '.join(_amount_text(p) for p in portions)}. Save it as a usual "
        "meal to log it in one tap."
    )


# --- the setting --------------------------------------------------------------


async def read_back_off(
    sessions: async_sessionmaker[AsyncSession], actor: Actor
) -> int | None:
    profile_service.require_person_in_browser(actor)
    async with sessions() as session:
        found = profile_service._found(
            await ProfileRepository(session, actor.user_id).current()
        )
    return found.usual_meal_back_off_weeks


async def set_back_off(
    sessions: async_sessionmaker[AsyncSession], actor: Actor, weeks: int | None
) -> int | None:
    """Set the back-off window; None is never again. The same again writes nothing."""
    profile_service.require_person_in_browser(actor)
    async with unit_of_work(actor, sessions) as session:
        found = profile_service._found(
            await ProfileRepository(session, actor.user_id).current()
        )
        if found.usual_meal_back_off_weeks != weeks:
            found.usual_meal_back_off_weeks = weeks
    return weeks
