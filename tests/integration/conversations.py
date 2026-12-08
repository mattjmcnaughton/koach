"""Reading the person's Turns across conversations, for tests (T81).

Most tests check which Turns were saved, not where: this reads every listed
conversation and merges their Turns, oldest first, as the one conversation
before T81 read.
"""

from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text


async def all_turns(client, **params: Any) -> list[dict[str, Any]]:
    """Every listed conversation's Turns, oldest first."""
    listed = await client.get("/api/conversations", params={"limit": 100})
    assert listed.status_code == 200, listed.text
    turns: list[dict[str, Any]] = []
    for row in listed.json()["conversations"]:
        read = await client.get(f"/api/conversations/{row['id']}", params=params)
        assert read.status_code == 200, read.text
        turns += read.json()["turns"]
    return sorted(turns, key=lambda t: t["started_at"])


async def koach_conversation(session, user_id: UUID) -> UUID:
    """The User's newest live conversation they started, made as "Koach" when
    there is none, for Turns a test inserts by hand (a Turn needs one, 0041)."""
    found = await session.scalar(
        text(
            "SELECT id FROM conversations WHERE user_id = :u"
            " AND started_by = 'person' AND deleted_at IS NULL"
            " AND archived_at IS NULL ORDER BY last_turn_at DESC NULLS LAST LIMIT 1"
        ),
        {"u": user_id},
    )
    if found is not None:
        return found
    made = uuid4()
    await session.execute(
        text(
            "INSERT INTO conversations (id, user_id, title, started_by)"
            " VALUES (:c, :u, 'Koach', 'person')"
        ),
        {"c": made, "u": user_id},
    )
    return made
