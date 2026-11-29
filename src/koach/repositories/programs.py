"""Programs, program slots and program runs, one User's (TDD R2 5.5)."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import func, select, update

from koach.models.programs import Program, ProgramRun, ProgramSlot
from koach.repositories.base import UserRepository


class ProgramRepository(UserRepository[Program]):
    model = Program

    async def all(self) -> Sequence[Program]:
        """The User's live programs, by name."""
        return (
            await self.session.scalars(
                self.select().order_by(func.lower(Program.name), Program.id)
            )
        ).all()

    async def locked(self, program_id: UUID, *, share: bool = False) -> Program | None:
        """The live program, locked until the transaction ends.

        An edit takes it FOR UPDATE and a start FOR SHARE, so a start reads
        the slots its basis names, never a list an edit is replacing.
        """
        return await self.session.scalar(
            self.select()
            .where(Program.id == program_id)
            .with_for_update(read=share)
            .execution_options(populate_existing=True)
        )

    async def names(self, ids: Sequence[UUID]) -> dict[UUID, str]:
        """Programs' names, removed ones too: their workouts still name them."""
        if not ids:
            return {}
        rows = await self.session.execute(
            select(Program.id, Program.name).where(
                Program.user_id == self.user_id, Program.id.in_(ids)
            )
        )
        return dict(rows.tuples().all())

    async def system_of(self, run_id: UUID) -> UUID | None:
        """The system of a run's program; a removed program still names it (Q17)."""
        return await self.session.scalar(
            select(Program.system_id)
            .join(ProgramRun, ProgramRun.program_id == Program.id)
            .where(ProgramRun.id == run_id, ProgramRun.user_id == self.user_id)
        )


class ProgramSlotRepository(UserRepository[ProgramSlot]):
    model = ProgramSlot

    async def for_programs(self, ids: Sequence[UUID]) -> dict[UUID, list[ProgramSlot]]:
        """Each program's live slots by week, weekday and position; one query."""
        found: dict[UUID, list[ProgramSlot]] = {i: [] for i in ids}
        if not ids:
            return found
        rows = await self.session.scalars(
            self.select()
            .where(ProgramSlot.program_id.in_(ids))
            .order_by(ProgramSlot.week, ProgramSlot.weekday, ProgramSlot.position)
        )
        for row in rows:
            found[row.program_id].append(row)
        return found

    async def ever(self, program_id: UUID) -> int:
        """How many slot rows the program has had, removed ones included."""
        return (
            await self.session.scalar(
                select(func.count())
                .select_from(ProgramSlot)
                .where(
                    ProgramSlot.user_id == self.user_id,
                    ProgramSlot.program_id == program_id,
                )
            )
            or 0
        )

    async def soft_delete_for(self, program_id: UUID) -> list[UUID]:
        deleted = await self.session.scalars(
            update(ProgramSlot)
            .where(
                ProgramSlot.user_id == self.user_id,
                ProgramSlot.program_id == program_id,
                ProgramSlot.deleted_at.is_(None),
            )
            .values(deleted_at=func.now())
            .returning(ProgramSlot.id)
        )
        return list(deleted)


class ProgramRunRepository(UserRepository[ProgramRun]):
    model = ProgramRun

    async def ever(self, run_id: UUID) -> ProgramRun | None:
        """This User's run with this ID, removed or not."""
        return await self.session.scalar(
            select(ProgramRun).where(
                ProgramRun.id == run_id, ProgramRun.user_id == self.user_id
            )
        )

    async def program_of(self, run_ids: Sequence[UUID]) -> dict[UUID, UUID]:
        if not run_ids:
            return {}
        rows = await self.session.execute(
            select(ProgramRun.id, ProgramRun.program_id).where(
                ProgramRun.user_id == self.user_id, ProgramRun.id.in_(run_ids)
            )
        )
        return dict(rows.tuples().all())

    async def system_of(self, run_id: UUID) -> UUID | None:
        """The system of a run's program; a removed program still names it (Q17)."""
        return await self.session.scalar(
            select(Program.system_id)
            .join(ProgramRun, ProgramRun.program_id == Program.id)
            .where(ProgramRun.id == run_id, ProgramRun.user_id == self.user_id)
        )
