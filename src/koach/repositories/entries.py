"""Entries, measurements and reflections: one User's live rows (ADR 0006)."""

from collections.abc import Sequence
from datetime import date
from uuid import UUID

from sqlalchemy import exists, select, text

from koach.models.entries import Entry, Measurement, MeasurementKind
from koach.models.reflections import Reflection
from koach.models.training import TrainingSession
from koach.repositories.base import UserRepository


class EntryRepository(UserRepository[Entry]):
    model = Entry

    async def recorded(self, entry_id: UUID) -> bool:
        """Whether this User ever recorded this ID, deleted or not."""
        found = await self.session.scalar(
            select(Entry.id).where(Entry.id == entry_id, Entry.user_id == self.user_id)
        )
        return found is not None

    async def shared(self, entry_id: UUID) -> Entry | None:
        """The live entry, locked FOR SHARE so a delete waits for this transaction."""
        return await self.session.scalar(
            self.select().where(Entry.id == entry_id).with_for_update(read=True)
        )

    async def between(
        self,
        start: date,
        end: date,
        measurement_kind: MeasurementKind | None = None,
        limit: int | None = None,
    ) -> Sequence[Entry]:
        """Live entries dated `start` to `end`, oldest first: only measurements
        of `measurement_kind` when given, and only the newest `limit` when given.

        A training session in progress is not in the log until it is finished
        (T74): Today, Week, the agent's reads and the log leave it out.
        """
        query = self.select().where(
            Entry.local_date.between(start, end), ~in_progress()
        )
        if measurement_kind is not None:
            query = query.where(
                exists().where(
                    Measurement.id == Entry.id,
                    Measurement.user_id == Entry.user_id,
                    Measurement.kind == measurement_kind,
                    Measurement.deleted_at.is_(None),
                )
            )
        if limit is None:
            oldest_first = query.order_by(
                Entry.local_date,
                Entry.local_time.nulls_last(),
                Entry.created_at,
                Entry.id,
            )
            return (await self.session.scalars(oldest_first)).all()
        # The same order reversed, cut to the newest, then turned back.
        newest = query.order_by(
            Entry.local_date.desc(),
            Entry.local_time.desc().nulls_first(),
            Entry.created_at.desc(),
            Entry.id.desc(),
        ).limit(limit)
        return list(reversed((await self.session.scalars(newest)).all()))


def in_progress():
    """Whether the entry is a training session still in progress (T74)."""
    return exists().where(
        TrainingSession.id == Entry.id,
        TrainingSession.user_id == Entry.user_id,
        TrainingSession.finished_at.is_(None),
        TrainingSession.deleted_at.is_(None),
    )


class MeasurementRepository(UserRepository[Measurement]):
    model = Measurement

    async def for_entries(self, ids: Sequence[UUID]) -> dict[UUID, Measurement]:
        if not ids:
            return {}
        rows = await self.session.scalars(self.select().where(Measurement.id.in_(ids)))
        return {row.id: row for row in rows}

    async def day_total(self, kind: MeasurementKind, day: date) -> Measurement | None:
        return await self.session.scalar(
            self.select().where(Measurement.kind == kind, Measurement.local_date == day)
        )

    async def lock_day_total(self, kind: MeasurementKind, day: date) -> None:
        """Serialize writes of one day total until the transaction ends (LOG-5).

        Two requests entering the same day's steps at once then run one after
        the other, so the later replaces the earlier instead of failing on the
        unique index.
        """
        await self.session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
            {"key": f"day_total:{self.user_id}:{kind}:{day.isoformat()}"},
        )


class ReflectionRepository(UserRepository[Reflection]):
    model = Reflection

    async def for_entries(self, ids: Sequence[UUID]) -> dict[UUID, Reflection]:
        if not ids:
            return {}
        rows = await self.session.scalars(self.select().where(Reflection.id.in_(ids)))
        return {row.id: row for row in rows}
