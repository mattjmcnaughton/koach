"""Ask first drafts every write tool and writes nothing else (T40, TDD R2 10).

The tour of T29 (`test_agent_uses_the_app`) is walked one call at a time. Before
each write runs for real in Apply directly, the same call is made in Ask
first, on a Turn of its own: it must reply `offered: true` with the server's
line, store that line, and change nothing outside the record of agent Turns,
their calls and offers. A ticket that adds a write tool adds its step to the
tour, so it is drafted here too.

`clear_outcome` touches a plan item with an outcome, which no offer may
(PROP-4), so in Ask first it is refused with `offer_touches_recorded_outcome`.
"""

from uuid import UUID

import pytest

from koach.services.agent_mode import change_agent_mode
from koach.services.tools import CATALOG, call_tool
from koach.services.unit_of_work import Actor
from tests.integration import test_agent_uses_the_app as tour
from tests.integration.test_agent_instructions import agent_turn, person

_scalar = tour._scalar
_sign_in_settings = tour._sign_in_settings
app = tour.app
browsers = tour.browsers
sessions = tour.sessions
_wednesday = tour._wednesday
_open_meteo = tour._open_meteo

pytestmark = pytest.mark.anyio

WRITTEN = (
    "SELECT count(*) FROM audit_log WHERE table_name NOT IN"
    " ('tool_calls', 'turns', 'conversations', 'offers',"
    " 'offer_writes')"
)
# Writes no offer may hold, with the reason Ask first gives.
REFUSED = {"clear_outcome": "offer_touches_recorded_outcome"}


async def test_ask_first_drafts_each_write_tool_and_writes_nothing_else(
    browsers, sessions, owner_engine
):
    browser, ids = await tour._signed_in(browsers)
    user_id = UUID((await browser.me()).json()["user_id"])
    agent = Actor(user_id=user_id, source="agent", interface="agent", agent_id="koach")
    drafted: set[str] = set()
    for stage in tour._stages():
        for name, arguments, *keeps in stage(ids):
            if CATALOG[name].writes:
                await change_agent_mode(sessions, person(user_id), "ask_first")
                before = await _scalar(owner_engine, WRITTEN)
                offered = await call_tool(
                    sessions,
                    agent,
                    await agent_turn(sessions, user_id),
                    0,
                    name,
                    arguments,
                )
                assert await _scalar(owner_engine, WRITTEN) == before, name
                if name in REFUSED:
                    assert offered.reply == {"error": REFUSED[name]}, name
                else:
                    assert offered.status == "done", (name, offered.reply)
                    assert offered.reply["offered"] is True, name
                    stored = await _scalar(
                        owner_engine,
                        "SELECT string_agg(line, '|') FROM offer_writes"
                        " WHERE offer_id = :o",
                        o=offered.result["offer_id"],
                    )
                    assert stored, name
                    drafted.add(name)
                await change_agent_mode(sessions, person(user_id), "apply_directly")
            done = await call_tool(
                sessions, agent, await agent_turn(sessions, user_id), 0, name, arguments
            )
            assert done.status == "done", (name, done.reply)
            for kept, path in keeps:
                ids[kept] = tour._at(done.reply, path)
    writes = {n for n, t in CATALOG.items() if t.writes}
    assert drafted == writes - REFUSED.keys()
