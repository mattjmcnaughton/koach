"""The User's suggestion runs (T51, TDD R2 7)."""

import uuid
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.postgresql import insert

from koach.models.conversation import Turn
from koach.models.suggestion_runs import RunStatus, SkippedReason, SuggestionRun
from koach.repositories.base import UserRepository


class SuggestionRunRepository(UserRepository[SuggestionRun]):
    model = SuggestionRun

    async def follow_session(self, training_session_id: UUID) -> bool:
        """Insert the session's waiting run, once: the unique index makes a
        repeat add nothing (3.4). True when it inserted one."""
        queued = await self.session.scalar(
            insert(SuggestionRun)
            .values(
                id=uuid.uuid4(),
                user_id=self.user_id,
                kind="progression",
                training_session_id=training_session_id,
                status="waiting",
            )
            .on_conflict_do_nothing()
            .returning(SuggestionRun.id)
        )
        return queued is not None

    async def oldest_waiting(self) -> SuggestionRun | None:
        """The oldest waiting run, locked: a second claim waits for the first."""
        return await self.session.scalar(
            self.select()
            .where(SuggestionRun.status == "waiting")
            .order_by(SuggestionRun.created_at, SuggestionRun.id)
            .limit(1)
            .with_for_update()
        )

    async def skip(self, run_id: UUID, reason: SkippedReason) -> None:
        await self._set(run_id, status="skipped", skipped_reason=reason)

    async def start(self, run_id: UUID, turn_id: UUID) -> None:
        await self._set(run_id, status="running", turn_id=turn_id)

    async def _set(self, run_id: UUID, **values: object) -> None:
        await self.session.execute(
            update(SuggestionRun)
            .where(
                SuggestionRun.id == run_id,
                SuggestionRun.user_id == self.user_id,
                SuggestionRun.status == "waiting",
            )
            .values(**values, updated_at=func.clock_timestamp())
        )

    async def finish_turn(self, turn_id: UUID, status: RunStatus) -> None:
        """End the running run of this Turn, once."""
        await self.session.execute(
            update(SuggestionRun)
            .where(
                SuggestionRun.user_id == self.user_id,
                SuggestionRun.turn_id == turn_id,
                SuggestionRun.status == "running",
            )
            .values(status=status, updated_at=func.clock_timestamp())
        )

    async def fail_lost(self, started_before: datetime) -> None:
        """Mark failed the runs whose Turn failed or died with its process."""
        lost = select(Turn.id).where(
            Turn.user_id == self.user_id,
            or_(
                Turn.status == "failed",
                (Turn.status == "running") & (Turn.started_at < started_before),
            ),
        )
        await self.session.execute(
            update(SuggestionRun)
            .where(
                SuggestionRun.user_id == self.user_id,
                SuggestionRun.status == "running",
                SuggestionRun.turn_id.in_(lost),
            )
            .values(status="failed", updated_at=func.clock_timestamp())
        )
