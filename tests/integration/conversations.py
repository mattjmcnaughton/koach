"""Reading the person's Turns across conversations, for tests (T81).

Most tests check which Turns were saved, not where: this reads every listed
conversation and merges their Turns, oldest first, as the one conversation
before T81 read.
"""

from typing import Any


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
