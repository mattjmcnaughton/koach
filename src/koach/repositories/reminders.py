"""Push devices, reminder claims and the reminder schedule (T79).

Not `UserRepository`s: neither table is audited User data
(models/reminders.py). Every query still names its User. Repositories never
commit (U3).
"""

from collections.abc import Sequence
from datetime import date, datetime, time
from uuid import UUID, uuid4

from sqlalchemy import delete, exists, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from koach.domain.reminders import ReminderKind, SendOutcome
from koach.models.profiles import Profile
from koach.models.reminders import PushDevice, ReminderSend
from koach.repositories.base import ConflictError


class ReminderRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def register(
        self,
        user_id: UUID,
        *,
        endpoint: str,
        p256dh: str,
        auth: str,
        user_agent: str | None,
    ) -> UUID:
        """Insert the subscription, or refresh an existing endpoint's keys.

        Another User's endpoint moves to this one only with the same keys:
        the same browser, now signed in as someone else. Knowing an endpoint
        alone never takes it over (`ConflictError`).
        """
        values = dict(
            user_id=user_id,
            p256dh=p256dh,
            auth=auth,
            user_agent=user_agent,
            last_seen_at=func.clock_timestamp(),
        )
        statement = insert(PushDevice).values(id=uuid4(), endpoint=endpoint, **values)
        same_browser = (PushDevice.user_id == statement.excluded.user_id) | (
            (PushDevice.p256dh == statement.excluded.p256dh)
            & (PushDevice.auth == statement.excluded.auth)
        )
        device_id = await self.session.scalar(
            statement.on_conflict_do_update(
                index_elements=[PushDevice.endpoint], set_=values, where=same_browser
            ).returning(PushDevice.id)
        )
        if device_id is None:
            raise ConflictError("this endpoint is registered with other keys")
        return device_id

    async def keep_newest(self, user_id: UUID, count: int) -> None:
        """Forget all but this User's `count` most recently seen devices."""
        newest = (
            select(PushDevice.id)
            .where(PushDevice.user_id == user_id)
            .order_by(PushDevice.last_seen_at.desc(), PushDevice.id.desc())
            .limit(count)
        )
        await self.session.execute(
            delete(PushDevice).where(
                PushDevice.user_id == user_id, PushDevice.id.not_in(newest)
            )
        )

    async def remove(self, user_id: UUID, device_id: UUID) -> None:
        await self.session.execute(
            delete(PushDevice).where(
                PushDevice.id == device_id, PushDevice.user_id == user_id
            )
        )

    async def devices(self, user_id: UUID) -> Sequence[PushDevice]:
        return (
            await self.session.scalars(
                select(PushDevice)
                .where(PushDevice.user_id == user_id)
                .order_by(PushDevice.created_at, PushDevice.id)
            )
        ).all()

    async def remove_gone(self, device: PushDevice) -> None:
        """Delete a device its push service called gone, unless it was
        registered again since: a stale 410 never removes a fresh subscription."""
        await self.session.execute(
            delete(PushDevice).where(
                PushDevice.id == device.id,
                PushDevice.user_id == device.user_id,
                PushDevice.p256dh == device.p256dh,
                PushDevice.auth == device.auth,
                PushDevice.last_seen_at == device.last_seen_at,
            )
        )

    async def schedule(self) -> list[tuple[UUID, str, time | None, time | None]]:
        """Each User with a reminder time set and a device: their zone and times."""
        rows = (
            await self.session.execute(
                select(
                    Profile.user_id,
                    Profile.time_zone,
                    Profile.workout_reminder_at,
                    Profile.logging_reminder_at,
                ).where(
                    Profile.deleted_at.is_(None),
                    or_(
                        Profile.workout_reminder_at.is_not(None),
                        Profile.logging_reminder_at.is_not(None),
                    ),
                    exists().where(PushDevice.user_id == Profile.user_id),
                )
            )
        ).all()
        return [tuple(r) for r in rows]  # type: ignore[misc]

    async def claim(
        self, user_id: UUID, kind: ReminderKind, day: date, now: datetime
    ) -> bool:
        """Whether this call won the day's reminder of this kind."""
        won = await self.session.scalar(
            insert(ReminderSend)
            .values(user_id=user_id, kind=kind, local_date=day, sent_at=now)
            .on_conflict_do_nothing()
            .returning(ReminderSend.user_id)
        )
        return won is not None

    async def settle(
        self, user_id: UUID, kind: ReminderKind, day: date, outcome: SendOutcome
    ) -> None:
        await self.session.execute(
            update(ReminderSend)
            .where(
                ReminderSend.user_id == user_id,
                ReminderSend.kind == kind,
                ReminderSend.local_date == day,
            )
            .values(outcome=outcome)
        )
