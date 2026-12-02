"""Reminders over Web Push (T79, plan 4.4, ported from Aleph).

**Settings** are the person's alone, in You › Reminders (PERSON_ONLY): the two
times, and the devices their browsers registered. An agent can't change them.

**The tick** runs every 5 minutes in each process (ADR 0014's pattern; it is
the first scheduled job built). For each person whose reminder time has
passed today, at most 2 hours ago, it:

1. **claims** the day's reminder of that kind in `reminder_sends`, `on
   conflict do nothing`, and goes on only if it won, so a reminder goes at
   most once per kind per local day, across ticks and machines;
2. works out what is missing (domain/reminders.py), from the plan and the log
   with in-progress sessions excluded, and on an off day nothing at all;
3. sends to each device, deleting one its push service calls gone, and
   stores how it went: `delivered`, `gone`, `error`, `disabled` or
   `nothing_due`.

A reminder more than 2 hours late, after a deploy or a pause, is dropped.

**Neon stays asleep between reminders.** Neon suspends its compute after 5
idle minutes, so a tick that queried every 5 minutes would keep it awake all
day. The tick holds the schedule (each person's zone and times, for people
with a device) in memory, loaded at start and again after this process
changes a time, a device or a time zone, and touches the database only when a
reminder falls due. The claim still makes a send once a day if Koach ever runs
on more than one machine; until then a change made on another machine reaches
this one's schedule at its next start.
"""

import asyncio
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.push import is_allowed_endpoint, subscription_keys
from koach.domain.reminders import (
    REMINDER_KINDS,
    OpenWorkout,
    PushMessage,
    ReminderKind,
    SendOutcome,
    due,
    logging_message,
    workout_message,
)
from koach.errors import AppError, InvalidFieldError
from koach.repositories.off_days import OffDayRepository
from koach.repositories.plans import (
    OutcomeRepository,
    PlanItemRepository,
    PlannedWorkoutRepository,
)
from koach.repositories.profiles import ProfileRepository
from koach.repositories.progress import log_between
from koach.repositories.reminders import ReminderRepository
from koach.repositories.training import TrainingSessionRepository
from koach.services import profile, progress
from koach.services.push import PushResult, PushSender, configured_sender, public_key
from koach.services.unit_of_work import Actor, unit_of_work

log = structlog.get_logger(__name__)

TICK = timedelta(minutes=5)
# Devices kept per person; registering another forgets the least recently seen.
MAX_DEVICES = 10


class EndpointNotAllowedError(AppError):
    status_code = 422
    code = "push_endpoint_not_allowed"

    def __init__(self) -> None:
        super().__init__(
            "This browser's push service isn't one Koach sends to. Try Safari on"
            " iPhone, or Chrome, Firefox or Edge."
        )


# --- settings ----------------------------------------------------------------


@dataclass(frozen=True)
class ReminderSettings:
    workout_at: time | None
    logging_at: time | None
    # The key browsers subscribe with; None when push is off on this server.
    vapid_public_key: str | None


async def read_settings(
    sessions: async_sessionmaker[AsyncSession], actor: Actor
) -> ReminderSettings:
    profile.require_person_in_browser(actor)
    async with sessions() as session:
        found = profile._found(
            await ProfileRepository(session, actor.user_id).current()
        )
    return ReminderSettings(
        found.workout_reminder_at, found.logging_reminder_at, public_key()
    )


async def set_times(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    *,
    workout_at: time | None,
    logging_at: time | None,
) -> ReminderSettings:
    """Set both times; None turns one off. The same times again write nothing."""
    profile.require_person_in_browser(actor)
    async with unit_of_work(actor, sessions) as session:
        found = profile._found(
            await ProfileRepository(session, actor.user_id).current()
        )
        if found.workout_reminder_at != workout_at:
            found.workout_reminder_at = workout_at
        if found.logging_reminder_at != logging_at:
            found.logging_reminder_at = logging_at
    changed()
    return ReminderSettings(workout_at, logging_at, public_key())


async def register_device(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    *,
    endpoint: str,
    p256dh: str,
    auth: str,
    user_agent: str | None,
) -> UUID:
    """Keep this browser's subscription; repeating it refreshes its keys."""
    profile.require_person_in_browser(actor)
    if not is_allowed_endpoint(endpoint):
        raise EndpointNotAllowedError()
    try:
        subscription_keys(p256dh, auth)
    except ValueError:
        raise InvalidFieldError("keys", "a Web Push subscription's keys") from None
    async with unit_of_work(actor, sessions) as session:
        device_id = await ReminderRepository(session).register(
            actor.user_id,
            endpoint=endpoint,
            p256dh=p256dh,
            auth=auth,
            user_agent=user_agent[:512] if user_agent else None,
        )
        # A person has a few phones and browsers, not hundreds: each reminder
        # goes to every device, one at a time, inside the shared tick.
        await ReminderRepository(session).keep_newest(actor.user_id, MAX_DEVICES)
    changed()
    return device_id


async def remove_device(
    sessions: async_sessionmaker[AsyncSession], actor: Actor, device_id: UUID
) -> None:
    """Forget a device; one that is already gone, or another's, changes nothing."""
    profile.require_person_in_browser(actor)
    async with unit_of_work(actor, sessions) as session:
        await ReminderRepository(session).remove(actor.user_id, device_id)
    changed()


# --- what is missing ---------------------------------------------------------


async def _open_workouts(
    session: AsyncSession, user_id: UUID, day: date
) -> list[OpenWorkout]:
    """Today's planned workouts with no outcome."""
    items = [
        i
        for i in await PlanItemRepository(session, user_id).between(day, day)
        if i.kind == "workout"
    ]
    ids = [i.id for i in items]
    recorded = await OutcomeRepository(session, user_id).for_items(ids)
    workouts = await PlannedWorkoutRepository(session, user_id).for_items(ids)
    live = await TrainingSessionRepository(session, user_id).in_progress()
    started = None if live is None else live.started_from_plan_item_id
    return [
        OpenWorkout(workouts[i].name, in_progress=i == started)
        for i in ids
        if i not in recorded and i in workouts
    ]


async def message_for(
    sessions: async_sessionmaker[AsyncSession],
    user_id: UUID,
    kind: ReminderKind,
    day: date,
) -> PushMessage | None:
    """The day's reminder of this kind, or None when nothing is missing.

    Nothing is missing on an off day, for either kind.
    """
    async with sessions() as session:
        if await OffDayRepository(session, user_id).on(day) is not None:
            return None
        if kind == "workout":
            return workout_message(
                day.isoformat(), await _open_workouts(session, user_id, day)
            )
        no_meals = not (await log_between(session, user_id, day, day)).meals
    habits = (await progress.read_progress(sessions, user_id, day)).habits
    return logging_message(
        day.isoformat(),
        no_meals=no_meals,
        habits=[
            h.habit.title
            for h in habits
            if h.habit.period == "day" and h.reading.state == "not_recorded"
        ],
    )


# --- sending -----------------------------------------------------------------


async def _deliver(
    sessions: async_sessionmaker[AsyncSession],
    sender: PushSender,
    user_id: UUID,
    message: PushMessage,
) -> SendOutcome:
    async with sessions() as session:
        devices = await ReminderRepository(session).devices(user_id)
    results: set[PushResult] = set()
    for device in devices:
        try:
            async with asyncio.timeout(15):
                result = await sender.send(device, message)
        except Exception:
            result = PushResult.ERROR
            # Never the device, endpoint, payload or exception text (5.4, 8.2).
            log.warning("reminder_send_failed")
        if result == PushResult.GONE:
            async with sessions() as session:
                await ReminderRepository(session).remove_gone(device)
                await session.commit()
            changed()
        results.add(result)
    # One device's success doesn't hide another's failure. With no device
    # left, they were all gone.
    order: tuple[SendOutcome, ...] = ("error", "delivered", "gone", "disabled")
    return next((o for o in order if PushResult(o) in results), "gone")


async def _remind(
    sessions: async_sessionmaker[AsyncSession],
    sender: PushSender,
    user_id: UUID,
    kind: ReminderKind,
    day: date,
    now: datetime,
) -> str:
    async with sessions() as session:
        won = await ReminderRepository(session).claim(user_id, kind, day, now)
        await session.commit()
    if not won:
        return "already_claimed"
    outcome: SendOutcome
    try:
        message = await message_for(sessions, user_id, kind, day)
        outcome = (
            "nothing_due"
            if message is None
            else await _deliver(sessions, sender, user_id, message)
        )
    except Exception:
        outcome = "error"
        log.warning("reminder_failed", kind=kind)
    async with sessions() as session:
        await ReminderRepository(session).settle(user_id, kind, day, outcome)
        await session.commit()
    log.info("reminder", kind=kind, outcome=outcome)
    return outcome


@dataclass(frozen=True)
class Scheduled:
    user_id: UUID
    time_zone: str
    workout_at: time | None
    logging_at: time | None

    def at(self, kind: ReminderKind) -> time | None:
        return self.workout_at if kind == "workout" else self.logging_at


async def load_schedule(
    sessions: async_sessionmaker[AsyncSession],
) -> list[Scheduled]:
    async with sessions() as session:
        return [Scheduled(*row) for row in await ReminderRepository(session).schedule()]


async def send_due(
    sessions: async_sessionmaker[AsyncSession],
    sender: PushSender,
    now: datetime,
    schedule: Iterable[Scheduled],
    handled: set[tuple[UUID, ReminderKind, date]],
) -> Counter[str]:
    """Send every reminder due at `now`; one tick. Returns how each went.

    `handled` holds what this process already claimed or lost, so a due
    reminder costs one claim. A claim that fails, such as for a User deleted
    since the schedule was read or on a dropped connection, isn't added: it is
    tried again next tick, and the people after it still get theirs.
    """
    counts: Counter[str] = Counter()
    for row in schedule:
        local = now.astimezone(ZoneInfo(row.time_zone))
        for kind in REMINDER_KINDS:
            key = (row.user_id, kind, local.date())
            if key in handled or not due(row.at(kind), local):
                continue
            try:
                outcome = await _remind(
                    sessions, sender, row.user_id, kind, local.date(), now
                )
            except Exception:
                log.warning("reminder_claim_failed", kind=kind)
                counts["claim_failed"] += 1
                continue
            handled.add(key)
            counts[outcome] += 1
    return counts


# --- the job -----------------------------------------------------------------

_schedule: list[Scheduled] | None = None
# Counts changes, so a schedule read while one happened isn't kept.
_generation = 0
_handled: set[tuple[UUID, ReminderKind, date]] = set()


def changed() -> None:
    """A time, device, time zone or User changed: read the schedule again."""
    global _schedule, _generation
    _schedule = None
    _generation += 1


async def tick(
    sessions: async_sessionmaker[AsyncSession], now: datetime
) -> Counter[str]:
    """One tick of the job, with the schedule held between ticks."""
    global _schedule
    sender = configured_sender()
    if sender.public_key is None:
        # No VAPID key, so no browser could have subscribed.
        return Counter()
    schedule = _schedule
    if schedule is None:
        generation = _generation
        schedule = await load_schedule(sessions)
        # A change committed while this read ran may be missing from it.
        if generation == _generation:
            _schedule = schedule
    # Two days back is past any reminder's window in any zone.
    oldest = now.date() - timedelta(days=2)
    _handled.difference_update({k for k in _handled if k[2] < oldest})
    return await send_due(sessions, sender, now, schedule, _handled)


async def run(sessions: async_sessionmaker[AsyncSession]) -> None:
    """Tick every 5 minutes until cancelled at shutdown."""
    while True:
        try:
            await tick(sessions, datetime.now(UTC))
        except Exception:
            log.warning("reminder_tick_failed")
        await asyncio.sleep(TICK.total_seconds())
