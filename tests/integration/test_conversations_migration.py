"""Migration 0035 on rows the release before T81 left and keeps writing (ADR 0017).

The backfill files every existing Turn: person Turns, Koach's replies and its
suggestions in one "Koach" conversation per User, and each external agent's
in its own, named after its key. Until 0041 made `conversation_id` required,
a trigger filed the Turns the old release inserted without one.
"""

from uuid import uuid4

import pytest
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import command
from tests.integration.conftest import ROOT, _url

pytestmark = pytest.mark.anyio


def _upgrade(connection, revision: str) -> None:
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))
    config.attributes["connection"] = connection
    command.upgrade(config, revision)


REPLICA = "SET LOCAL session_replication_role = replica"
_AS_APP = (
    "SELECT set_config('koach.user_id', :u, true),"
    " set_config('koach.source', 'person', true),"
    " set_config('koach.interface', 'web', true)"
)


async def test_0035_files_old_turns_and_those_the_old_release_writes(
    migrated_template,
):
    name = f"koach_test_{uuid4().hex}"
    admin = create_async_engine(_url("postgres"), isolation_level="AUTOCOMMIT")
    async with admin.connect() as connection:
        await connection.execute(text(f"CREATE DATABASE {name}"))
    engine = create_async_engine(_url(name))
    try:
        async with engine.begin() as connection:
            for grant in (
                "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO koach_app",
                "GRANT USAGE, SELECT ON SEQUENCES TO koach_app",
            ):
                await connection.execute(
                    text(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public {grant}")
                )
            await connection.run_sync(_upgrade, "0034")

        user, key, gone = uuid4(), uuid4(), str(uuid4())
        person, reply, photo, claude, other = (uuid4() for _ in range(5))
        async with engine.begin() as connection:
            await connection.execute(text(REPLICA))
            await connection.execute(
                text(
                    "INSERT INTO users (id, issuer, subject, email)"
                    " VALUES (:u, 'test', 'ada', 'ada@example.test')"
                ),
                {"u": user},
            )
            await connection.execute(
                text(
                    "INSERT INTO api_keys (id, user_id, name, key_hash)"
                    " VALUES (:k, :u, 'Claude Code', repeat('a', 64))"
                ),
                {"k": key, "u": user},
            )
            for id_, author, agent, reply_to, sent, minutes in (
                (person, "person", None, None, False, 50),
                (reply, "agent", "koach", person, False, 49),
                (photo, "person", None, None, True, 40),
                (claude, "agent", str(key), None, False, 30),
                (other, "agent", gone, None, False, 20),
            ):
                await connection.execute(
                    text(
                        "INSERT INTO turns (id, user_id, author, agent_id,"
                        " reply_to, text, status, photo_sent, started_at)"
                        " VALUES (:id, :u, :a, :g, :r, 'words', 'done', :p,"
                        " now() - make_interval(mins => :m))"
                    ),
                    {
                        "id": id_,
                        "u": user,
                        "a": author,
                        "g": agent,
                        "r": reply_to,
                        "p": sent,
                        "m": minutes,
                    },
                )
            await connection.run_sync(_upgrade, "0035")

        async def filed() -> dict:
            async with engine.connect() as connection:
                rows = await connection.execute(
                    text(
                        "SELECT t.id, c.title, c.started_by, t.photo_count"
                        " FROM turns t JOIN conversations c"
                        " ON c.id = t.conversation_id AND c.user_id = t.user_id"
                    )
                )
                return {r.id: (r.title, r.started_by, r.photo_count) for r in rows}

        # The backfill: one "Koach" chat, one per agent, and no Turn left out.
        assert await filed() == {
            person: ("Koach", "person", 0),
            reply: ("Koach", "person", 0),
            photo: ("Koach", "person", 1),
            claude: ("Claude Code", "external_agent", 0),
            other: ("Outside agent", "external_agent", 0),
        }

        # The old release, as koach_app, names no conversation: the trigger
        # files each Turn and keeps its conversation's last Turn current.
        new_key = uuid4()
        late_person, late_reply, late_agent, again = (uuid4() for _ in range(4))
        async with engine.begin() as connection:
            await connection.execute(text(REPLICA))
            await connection.execute(
                text(
                    "INSERT INTO api_keys (id, user_id, name, key_hash)"
                    " VALUES (:k, :u, 'Cursor', repeat('b', 64))"
                ),
                {"k": new_key, "u": user},
            )
        async with engine.begin() as connection:
            await connection.execute(text("SET LOCAL ROLE koach_app"))
            await connection.execute(text(_AS_APP), {"u": str(user)})
            for id_, author, agent, reply_to, sent in (
                (late_person, "person", None, None, True),
                (late_reply, "agent", "koach", late_person, False),
                (late_agent, "agent", str(new_key), None, False),
                (again, "agent", str(key), None, False),
            ):
                await connection.execute(
                    text(
                        "INSERT INTO turns (id, user_id, author, agent_id,"
                        " reply_to, text, status, photo_sent)"
                        " VALUES (:id, :u, :a, :g, :r, 'later', 'done', :p)"
                    ),
                    {
                        "id": id_,
                        "u": user,
                        "a": author,
                        "g": agent,
                        "r": reply_to,
                        "p": sent,
                    },
                )
        now_filed = await filed()
        assert now_filed[late_person] == ("Koach", "person", 1)
        assert now_filed[late_reply] == ("Koach", "person", 0)
        assert now_filed[late_agent] == ("Cursor", "external_agent", 0)
        assert now_filed[again] == ("Claude Code", "external_agent", 0)
        async with engine.connect() as connection:
            counts = (
                await connection.execute(
                    text(
                        "SELECT count(*) AS chats, count(*) FILTER (WHERE"
                        " last_turn_at < now() - interval '1 minute') AS stale"
                        " FROM conversations"
                    )
                )
            ).one()
        # Koach, Claude Code, the removed key's and Cursor's; each touched now,
        # but the removed key's, which wrote nothing since.
        assert (counts.chats, counts.stale) == (4, 1)
    finally:
        await engine.dispose()
        async with admin.connect() as connection:
            await connection.execute(text(f"DROP DATABASE {name} (FORCE)"))
        await admin.dispose()
