"""The write path against Postgres 16, writing as koach_app (ADR 0005, T03).

`test_day_totals` is created by the test migration in conftest.py with
`create_user_table`, and has a partial unique index on (user_id, day).
"""

from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

import anyio
import pytest
from sqlalchemy import Date, Numeric, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from koach.models.base import UserOwned
from koach.models.users import User
from koach.repositories.base import ConflictError, UserRepository
from koach.services.unit_of_work import Actor, delete_user, unit_of_work

pytestmark = pytest.mark.anyio


class _TestBase(DeclarativeBase):
    pass


User.metadata.tables["users"].to_metadata(_TestBase.metadata)


class DayTotal(UserOwned, _TestBase):
    __tablename__ = "test_day_totals"

    day: Mapped[date] = mapped_column(Date)
    value: Mapped[Decimal | None] = mapped_column(Numeric)


class DayTotals(UserRepository[DayTotal]):
    model = DayTotal


DAY = date(2026, 11, 2)


@pytest.fixture
def sessions(app_engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(app_engine, expire_on_commit=False)


async def _new_user(sessions: async_sessionmaker[AsyncSession]) -> UUID:
    # Creating a User is audited from migration 0002, so it needs its actor.
    user_id = uuid4()
    actor = Actor(user_id=user_id, source="person", interface="web")
    async with unit_of_work(actor, sessions) as session:
        session.add(
            User(
                id=user_id,
                issuer="https://id.example.test",
                subject=uuid4().hex,
                email="x@example.test",
            )
        )
    return user_id


@pytest.fixture
async def person(sessions: async_sessionmaker[AsyncSession]) -> Actor:
    return Actor(
        user_id=await _new_user(sessions),
        source="person",
        interface="web",
        request_id="req-1",
    )


async def _audit(engine: AsyncEngine, user_id: UUID) -> list[dict]:
    async with engine.connect() as connection:
        rows = await connection.execute(
            text(
                "SELECT operation, before, after, source, agent_id, interface,"
                " request_id, transaction_id FROM audit_log"
                # Creating the User is audited too (migration 0002).
                " WHERE user_id = :user_id AND table_name = 'test_day_totals'"
                " ORDER BY id"
            ),
            {"user_id": user_id},
        )
        return [dict(row._mapping) for row in rows]


async def test_a_write_without_an_actor_is_rejected(sessions, person):
    with pytest.raises(DBAPIError, match="without an actor"):
        async with sessions.begin() as session:
            session.add(DayTotal(id=uuid4(), user_id=person.user_id, day=DAY))


@pytest.mark.parametrize(
    "statement",
    ["UPDATE test_day_totals SET value = 1", "DELETE FROM test_day_totals"],
)
async def test_an_update_or_delete_without_an_actor_is_rejected(
    sessions, person, statement
):
    async with unit_of_work(person, sessions) as session:
        await DayTotals(session, person.user_id).create(uuid4(), day=DAY)
    with pytest.raises(DBAPIError, match="without an actor"):
        async with sessions.begin() as session:
            await session.execute(text(statement))


async def test_moving_a_row_to_another_user_is_rejected(sessions, person):
    total_id = uuid4()
    async with unit_of_work(person, sessions) as session:
        await DayTotals(session, person.user_id).create(total_id, day=DAY)
    # Even the receiving User, as the actor, cannot take the row over.
    other = Actor(user_id=await _new_user(sessions), source="person", interface="web")
    with pytest.raises(DBAPIError, match="moved a row to another User"):
        async with unit_of_work(other, sessions) as session:
            await session.execute(
                text("UPDATE test_day_totals SET user_id = :u WHERE id = :id"),
                {"u": other.user_id, "id": total_id},
            )


async def test_a_write_for_another_user_is_rejected(sessions, person):
    other = await _new_user(sessions)
    with pytest.raises(DBAPIError, match="for another User"):
        async with unit_of_work(person, sessions) as session:
            await DayTotals(session, other).create(uuid4(), day=DAY)


async def test_insert_update_and_delete_each_append_one_audit_row(
    sessions, person, app_engine
):
    total_id = uuid4()
    async with unit_of_work(person, sessions) as session:
        await DayTotals(session, person.user_id).create(
            total_id, day=DAY, value=Decimal("8000")
        )
    agent = Actor(
        user_id=person.user_id, source="agent", interface="agent", agent_id="koach"
    )
    async with unit_of_work(agent, sessions) as session:
        await DayTotals(session, person.user_id).update(total_id, value=Decimal("9500"))
    async with unit_of_work(person, sessions) as session:
        await session.delete(await session.get_one(DayTotal, total_id))

    insert, update, delete = await _audit(app_engine, person.user_id)
    assert (insert["operation"], insert["before"]) == ("INSERT", None)
    assert insert["after"]["value"] == 8000
    assert (insert["source"], insert["interface"], insert["request_id"]) == (
        "person",
        "web",
        "req-1",
    )
    assert update["operation"] == "UPDATE"
    assert (update["before"]["value"], update["after"]["value"]) == (8000, 9500)
    assert (update["source"], update["agent_id"], update["interface"]) == (
        "agent",
        "koach",
        "agent",
    )
    assert (delete["operation"], delete["after"]) == ("DELETE", None)
    assert delete["before"]["value"] == 9500
    assert (
        len(
            {
                insert["transaction_id"],
                update["transaction_id"],
                delete["transaction_id"],
            }
        )
        == 3
    )


async def test_a_failed_operation_keeps_neither_the_write_nor_its_audit_row(
    sessions, person, app_engine
):
    with pytest.raises(RuntimeError):
        async with unit_of_work(person, sessions) as session:
            await DayTotals(session, person.user_id).create(uuid4(), day=DAY)
            raise RuntimeError("the operation fails after writing")
    async with sessions() as session:
        assert (
            await session.scalars(text("SELECT id FROM test_day_totals"))
        ).all() == []
    assert await _audit(app_engine, person.user_id) == []


async def test_soft_delete_hides_the_row_and_repeating_it_changes_nothing(
    sessions, person, app_engine
):
    total_id = uuid4()
    async with unit_of_work(person, sessions) as session:
        await DayTotals(session, person.user_id).create(total_id, day=DAY)
    for _ in range(2):
        async with unit_of_work(person, sessions) as session:
            await DayTotals(session, person.user_id).soft_delete(total_id)
    async with unit_of_work(person, sessions) as session:
        repository = DayTotals(session, person.user_id)
        assert await repository.get(total_id) is None
        assert await repository.list() == []
        # The partial index lets a new total for the same day replace it.
        await repository.create(uuid4(), day=DAY)
    operations = [row["operation"] for row in await _audit(app_engine, person.user_id)]
    assert operations == ["INSERT", "UPDATE", "INSERT"]


async def test_audit_rows_cannot_be_changed_or_removed_by_koach_app(
    sessions, person, app_engine
):
    async with unit_of_work(person, sessions) as session:
        await DayTotals(session, person.user_id).create(uuid4(), day=DAY)
    for statement in (
        "INSERT INTO audit_log (user_id, table_name, operation, source, interface,"
        f" transaction_id) VALUES ('{person.user_id}', 'test_day_totals', 'DELETE',"
        " 'person', 'web', 1)",
        "UPDATE audit_log SET source = 'device'",
        "DELETE FROM audit_log",
        "TRUNCATE audit_log",
    ):
        with pytest.raises(DBAPIError, match="permission denied for table audit_log"):
            async with unit_of_work(person, sessions) as session:
                await session.execute(text(statement))
    # The marker does not open the audit log to direct statements either.
    with pytest.raises(DBAPIError, match="permission denied"):
        async with unit_of_work(person, sessions) as session:
            await session.execute(
                text("SELECT set_config('koach.deleting_user', :u, true)"),
                {"u": str(person.user_id)},
            )
            await session.execute(text("DELETE FROM audit_log"))
    assert len(await _audit(app_engine, person.user_id)) == 1


async def test_the_guard_rejects_changes_even_from_the_owner(
    sessions, person, owner_engine
):
    async with unit_of_work(person, sessions) as session:
        await DayTotals(session, person.user_id).create(uuid4(), day=DAY)
    for statement in (
        "UPDATE audit_log SET source = 'device'",
        "DELETE FROM audit_log",
        "TRUNCATE audit_log",
    ):
        with pytest.raises(DBAPIError, match="append-only"):
            async with owner_engine.begin() as connection:
                await connection.execute(
                    text("SELECT set_config('koach.deleting_user', :u, true)"),
                    {"u": str(person.user_id)},
                )
                await connection.execute(text(statement))
    assert len(await _audit(owner_engine, person.user_id)) == 1


async def test_deleting_a_user_removes_their_rows_and_audit_rows_only(
    sessions, person, owner_engine
):
    other = Actor(user_id=await _new_user(sessions), source="person", interface="web")
    for actor in (person, other):
        async with unit_of_work(actor, sessions) as session:
            await DayTotals(session, actor.user_id).create(uuid4(), day=DAY)

    async def counts(user_id: UUID) -> tuple[int, int, int]:
        async with owner_engine.connect() as connection:
            row = await connection.execute(
                text(
                    "SELECT (SELECT count(*) FROM users WHERE id = :u),"
                    " (SELECT count(*) FROM test_day_totals WHERE user_id = :u),"
                    " (SELECT count(*) FROM audit_log WHERE user_id = :u)"
                ),
                {"u": user_id},
            )
            return tuple(row.one())

    # Without the marker the cascade is refused (by the audit guard, or by the
    # audit row the trigger tries to write for a User being deleted).
    with pytest.raises(DBAPIError):
        async with unit_of_work(person, sessions) as session:
            await session.delete(await session.get_one(User, person.user_id))
    # Audit rows: the User's creation and the day total.
    assert await counts(person.user_id) == (1, 1, 2)

    async with unit_of_work(person, sessions) as session:
        await delete_user(session, person.user_id)

    assert await counts(person.user_id) == (0, 0, 0)
    assert await counts(other.user_id) == (1, 1, 2)


async def test_repeating_a_create_returns_the_original(sessions, person, app_engine):
    total_id = uuid4()
    for _ in range(2):
        async with unit_of_work(person, sessions) as session:
            total = await DayTotals(session, person.user_id).create(
                total_id, day=DAY, value=Decimal("8000")
            )
            assert (total.id, total.value) == (total_id, Decimal("8000"))
    assert [row["operation"] for row in await _audit(app_engine, person.user_id)] == [
        "INSERT"
    ]

    # Another value, or leaving out a field the original set, is different input.
    for changed in ({"value": Decimal("9000")}, {}):
        with pytest.raises(ConflictError):
            async with unit_of_work(person, sessions) as session:
                await DayTotals(session, person.user_id).create(
                    total_id, day=DAY, **changed
                )


async def test_repeating_a_create_after_deleting_it_is_a_conflict(sessions, person):
    total_id = uuid4()
    async with unit_of_work(person, sessions) as session:
        await DayTotals(session, person.user_id).create(total_id, day=DAY)
        await DayTotals(session, person.user_id).soft_delete(total_id)
    with pytest.raises(ConflictError):
        async with unit_of_work(person, sessions) as session:
            await DayTotals(session, person.user_id).create(total_id, day=DAY)


async def test_reads_and_writes_see_only_the_users_own_rows(sessions, person):
    total_id = uuid4()
    async with unit_of_work(person, sessions) as session:
        await DayTotals(session, person.user_id).create(total_id, day=DAY)
    other = Actor(user_id=await _new_user(sessions), source="person", interface="web")
    async with unit_of_work(other, sessions) as session:
        repository = DayTotals(session, other.user_id)
        assert await repository.get(total_id) is None
        assert await repository.list() == []
        assert await repository.update(total_id, value=Decimal("1")) is None
        await repository.soft_delete(total_id)
    async with unit_of_work(person, sessions) as session:
        total = await DayTotals(session, person.user_id).get(total_id)
        assert total is not None
        assert (total.value, total.deleted_at) == (None, None)


async def test_another_users_id_is_a_conflict(sessions, person):
    total_id = uuid4()
    async with unit_of_work(person, sessions) as session:
        await DayTotals(session, person.user_id).create(total_id, day=DAY)
    other = Actor(user_id=await _new_user(sessions), source="person", interface="web")
    with pytest.raises(ConflictError):
        async with unit_of_work(other, sessions) as session:
            await DayTotals(session, other.user_id).create(total_id, day=DAY)


async def test_concurrent_inserts_into_a_partial_unique_index(
    sessions, person, owner_engine
):
    second: dict[str, object] = {}
    second_pid: list[int] = []

    async def insert_second() -> None:
        try:
            async with unit_of_work(person, sessions) as session:
                second_pid.append(await session.scalar(text("SELECT pg_backend_pid()")))
                await DayTotals(session, person.user_id).create(uuid4(), day=DAY)
            second["result"] = "created"
        except ConflictError as error:
            second["result"] = error

    async def wait_until_blocked() -> None:
        with anyio.fail_after(10):
            while True:
                if second_pid:
                    async with owner_engine.connect() as connection:
                        waiting = await connection.scalar(
                            text(
                                "SELECT wait_event_type = 'Lock' FROM pg_stat_activity"
                                " WHERE pid = :pid"
                            ),
                            {"pid": second_pid[0]},
                        )
                    if waiting:
                        return
                await anyio.sleep(0.01)

    # The first insert stays uncommitted until the second is seen waiting on it.
    async with (
        anyio.create_task_group() as tasks,
        unit_of_work(person, sessions) as session,
    ):
        await DayTotals(session, person.user_id).create(uuid4(), day=DAY)
        tasks.start_soon(insert_second)
        await wait_until_blocked()

    assert isinstance(second["result"], ConflictError)
    async with owner_engine.connect() as connection:
        assert (
            await connection.scalar(text("SELECT count(*) FROM test_day_totals")) == 1
        )
