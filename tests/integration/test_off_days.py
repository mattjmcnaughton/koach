"""Off days (T42, PLAN-1, PLAN-8 to PLAN-10, TDD R2 5.2 and 5.7, D26).

Signs in through the real Keycloak, as tests/integration/test_plans.py does,
and drives agents through the tool catalog with an agent actor. Waits are
polls of Postgres, never fixed sleeps. All data is synthetic. The off day is
Wed 2 Dec 2026.
"""

import asyncio
from datetime import date, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from koach.errors import AppError
from koach.repositories.off_days import OffDayRepository
from koach.services import off_days, plans, seasons
from koach.services.tools import call_tool
from tests.integration import test_auth, test_progress, test_seasons
from tests.integration.test_plans import _outcome, _person, _plan, _read, _rest
from tests.integration.test_templates import _ok
from tests.integration.test_training import _agent, _signed_in, _turn

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions

pytestmark = pytest.mark.anyio

WEDNESDAY, THURSDAY = "2026-12-02", "2026-12-03"
WRITTEN = "SELECT count(*) FROM audit_log WHERE table_name <> 'tool_calls'"
WAITING = "SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND NOT granted"
LIVE_PLANS = (
    "SELECT count(*) FROM plan_items WHERE local_date = :d AND deleted_at IS NULL"
)
LIVE_OFF = "SELECT count(*) FROM off_days WHERE on_date = :d AND deleted_at IS NULL"


async def _preview(browser, day: str = WEDNESDAY) -> dict:
    return await _ok(await browser.koach.get(f"/api/off-days/{day}/preview"))


async def _set(browser, ids: list[str], day: str = WEDNESDAY):
    return await browser.koach.put(
        f"/api/off-days/{day}", json={"remove_plan_item_ids": ids}
    )


async def _clear(browser, day: str = WEDNESDAY):
    return await browser.koach.delete(f"/api/off-days/{day}")


async def _listed(browser) -> list[dict]:
    span = {"from": WEDNESDAY, "to": THURSDAY}
    return (await _ok(await browser.koach.get("/api/off-days", params=span)))[
        "off_days"
    ]


async def _wednesday(browser) -> tuple[dict, dict, dict]:
    """Two unrecorded plan items on Wednesday, and one with an outcome."""
    run = await _ok(
        await _plan(
            browser,
            local_date=WEDNESDAY,
            local_time="07:00",
            name="Synthetic run",
            activity_type="run",
        )
    )
    rest = await _ok(await _rest(browser, WEDNESDAY))
    ride = await _ok(
        await _plan(
            browser, local_date=WEDNESDAY, name="Synthetic ride", activity_type="ride"
        )
    )
    await _ok(await _outcome(browser, ride["id"], outcome="skipped"))
    return run, rest, ride


@pytest.fixture
async def _held(owner_engine):
    """Hold a User's lock on a date, so writes start and wait on it together."""

    async def hold(user_id: UUID, day: str):
        # The repository's own lock, taken on a connection the test holds.
        connection = await owner_engine.connect()
        await connection.begin()
        await OffDayRepository(AsyncSession(bind=connection), user_id).lock_date(
            date.fromisoformat(day)
        )
        return connection

    return hold


async def _released(owner_engine, holder, tasks: list[asyncio.Task], waiting: int):
    # Bounded: a write that skipped the lock fails here instead of hanging.
    async with asyncio.timeout(30):
        while await _scalar(owner_engine, WAITING) < waiting:
            assert not any(t.done() for t in tasks), "a write ran without the lock"
            await asyncio.sleep(0)  # yield, then poll again
    await holder.rollback()
    await holder.close()
    return await asyncio.gather(*tasks)


async def test_setting_an_off_day_removes_what_its_preview_listed_and_keeps_outcomes(
    browsers, owner_engine
):
    ada, _ = await _signed_in(browsers)
    run, rest, ride = await _wednesday(ada)

    preview = await _preview(ada)
    # Rest first, then by time; the one with an outcome is not listed.
    assert preview["lines"] == ["Planned rest", "Synthetic run · 07:00"]
    assert (preview["count"], preview["off_day"]) == (2, None)
    assert preview["basis"] == [rest["id"], run["id"]]

    off = await _ok(await _set(ada, preview["basis"]))
    assert off["on_date"] == WEDNESDAY
    [kept] = (
        await _ok(
            await ada.koach.get(
                "/api/plan-items", params={"from": WEDNESDAY, "to": WEDNESDAY}
            )
        )
    )["plan_items"]
    assert (kept["id"], kept["outcome"]["outcome"]) == (ride["id"], "skipped")
    assert [o["on_date"] for o in await _listed(ada)] == [WEDNESDAY]
    assert (await _preview(ada))["off_day"]["on_date"] == WEDNESDAY

    # A repeat finds the off day and nothing to remove, and writes nothing.
    before = await _scalar(owner_engine, WRITTEN)
    assert await _ok(await _set(ada, preview["basis"])) == off
    assert await _ok(await _set(ada, [])) == off
    assert await _scalar(owner_engine, WRITTEN) == before

    # The kept ride's outcome is cleared, so it is unrecorded on an off day:
    # the preview lists it, and setting the date again removes it.
    await ada.koach.delete(f"/api/plan-items/{ride['id']}/outcome")
    again = await _preview(ada)
    assert (again["lines"], again["basis"]) == (["Synthetic ride"], [ride["id"]])
    stale = await _set(ada, [])
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "changed_since_listed"
    assert await _ok(await _set(ada, again["basis"])) == off
    gone = await ada.koach.get(f"/api/plan-items/{ride['id']}")
    assert gone.status_code == 404


async def test_naming_only_some_of_what_is_listed_is_refused_and_changes_nothing(
    browsers, owner_engine
):
    ada, _ = await _signed_in(browsers)
    run, rest, _ = await _wednesday(ada)
    before = await _scalar(owner_engine, WRITTEN)

    refused = await _set(ada, [run["id"]])
    assert refused.status_code == 409, refused.text
    error = refused.json()["error"]
    assert error["code"] == "changed_since_listed"
    assert {d["problem"] for d in error["details"]} == {run["id"], rest["id"]}
    # Nothing at all: no off day, both plan items live.
    assert await _scalar(owner_engine, WRITTEN) == before
    assert await _listed(ada) == []
    assert (await _read(ada, run["id"]))["id"] == run["id"]
    assert (await _read(ada, rest["id"]))["id"] == rest["id"]

    # A plan item added after the preview is refused the same way.
    listed = (await _preview(ada))["basis"]
    await _ok(await _plan(ada, local_date=WEDNESDAY, name="Late", activity_type="walk"))
    late = await _set(ada, listed)
    assert late.status_code == 409
    assert late.json()["error"]["code"] == "changed_since_listed"
    assert await _listed(ada) == []


async def test_planning_on_an_off_day_is_refused_and_clearing_brings_nothing_back(
    browsers, owner_engine
):
    ada, _ = await _signed_in(browsers)
    run, rest, _ = await _wednesday(ada)
    thursday = await _ok(
        await _plan(
            ada, local_date=THURSDAY, name="Synthetic walk", activity_type="walk"
        )
    )
    await _ok(await _set(ada, (await _preview(ada))["basis"]))

    for refused in (
        await _plan(ada, local_date=WEDNESDAY, name="Run", activity_type="run"),
        await _rest(ada, WEDNESDAY),
        await ada.koach.patch(
            f"/api/planned-workouts/{thursday['id']}", json={"local_date": WEDNESDAY}
        ),
    ):
        assert refused.status_code == 409, refused.text
        assert refused.json()["error"]["code"] == "off_day"
    assert (await _read(ada, thursday["id"]))["local_date"] == THURSDAY

    # Clearing needs no confirmation; nothing removed comes back.
    cleared = await _clear(ada)
    assert cleared.status_code == 204
    assert await _listed(ada) == []
    assert await _scalar(owner_engine, LIVE_PLANS, d=date(2026, 12, 2)) == 1
    for removed in (run, rest):
        gone = await ada.koach.get(f"/api/plan-items/{removed['id']}")
        assert gone.status_code == 404
    # Clearing again changes nothing; the date takes plans again.
    before = await _scalar(owner_engine, WRITTEN)
    assert (await _clear(ada)).status_code == 204
    assert await _scalar(owner_engine, WRITTEN) == before
    await _ok(await _rest(ada, WEDNESDAY))


async def test_an_off_day_and_a_plan_on_its_date_at_once_never_leave_both(
    browsers, sessions, owner_engine, _held
):
    ada, ada_id = await _signed_in(browsers)
    person = _person(ada_id)
    day = date.fromisoformat(WEDNESDAY)
    holder = await _held(ada_id, WEDNESDAY)
    tasks = [
        asyncio.create_task(
            off_days.set_off_day(sessions, person, day, remove_plan_item_ids=[])
        ),
        asyncio.create_task(
            plans.plan_rest(sessions, person, plan_item_id=uuid4(), local_date=day)
        ),
    ]
    with pytest.raises(AppError) as refused:
        await _released(owner_engine, holder, tasks, waiting=2)
    # Whichever ran second was refused: off_day, or the plan it never listed.
    assert refused.value.code in {"off_day", "changed_since_listed"}
    await asyncio.gather(*tasks, return_exceptions=True)
    off = await _scalar(owner_engine, LIVE_OFF, d=day)
    planned = await _scalar(owner_engine, LIVE_PLANS, d=day)
    assert (off, planned) in {(1, 0), (0, 1)}


async def test_two_off_days_set_for_one_date_at_once_leave_one(
    browsers, owner_engine, _held
):
    ada, ada_id = await _signed_in(browsers)
    holder = await _held(ada_id, WEDNESDAY)
    tasks = [asyncio.create_task(_set(ada, [])) for _ in range(2)]
    answers = await _released(owner_engine, holder, tasks, waiting=2)
    assert [a.status_code for a in answers] == [200, 200], [a.text for a in answers]
    assert answers[0].json() == answers[1].json()
    assert await _scalar(owner_engine, LIVE_OFF, d=date(2026, 12, 2)) == 1


async def test_agents_preview_set_and_clear_off_days_as_the_mode_allows(
    browsers, sessions, owner_engine
):
    ada, ada_id = await _signed_in(browsers)
    run, rest, _ = await _wednesday(ada)
    agent = _agent(ada_id)
    turn = await _turn(sessions, ada_id)

    previewed = await call_tool(
        sessions, agent, turn, 0, "preview_off_day", {"on_date": WEDNESDAY}
    )
    assert previewed.status == "done"
    # The person's workout name reaches the model wrapped as data.
    assert previewed.reply["lines"][1] == {"untrusted_text": "Synthetic run · 07:00"}
    basis = previewed.reply["basis"]

    # Read only refuses the writes and stores nothing but the failed calls.
    await ada.koach.put("/api/agent-mode", json={"agent_mode": "read_only"})
    before = await _scalar(owner_engine, WRITTEN)
    for position, (name, arguments) in enumerate(
        [
            ("set_off_day", {"on_date": WEDNESDAY, "remove_plan_item_ids": basis}),
            ("clear_off_day", {"on_date": WEDNESDAY}),
        ],
        start=1,
    ):
        refused = await call_tool(sessions, agent, turn, position, name, arguments)
        assert refused.result == {"error": "agent_mode_read_only"}, name
    assert await _scalar(owner_engine, WRITTEN) == before
    assert await _listed(ada) == []

    # Apply directly runs it, with the agent in the audit log.
    await ada.koach.put("/api/agent-mode", json={"agent_mode": "apply_directly"})
    partial = await call_tool(
        sessions,
        agent,
        turn,
        3,
        "set_off_day",
        {"on_date": WEDNESDAY, "remove_plan_item_ids": basis[:1]},
    )
    assert partial.result == {"error": "changed_since_listed"}
    done = await call_tool(
        sessions,
        agent,
        turn,
        4,
        "set_off_day",
        {"on_date": WEDNESDAY, "remove_plan_item_ids": basis},
    )
    assert done.status == "done", done.reply
    assert done.reply["on_date"] == WEDNESDAY
    assert sorted(done.result["removed"]) == sorted(basis)
    assert [o["on_date"] for o in await _listed(ada)] == [WEDNESDAY]
    audited = await _scalar(
        owner_engine,
        "SELECT agent_id FROM audit_log WHERE table_name = 'off_days'"
        " AND operation = 'INSERT'",
    )
    assert audited == "koach"
    listed = await call_tool(
        sessions,
        agent,
        turn,
        5,
        "read_off_days",
        {"start": WEDNESDAY, "end": THURSDAY},
    )
    assert [o["on_date"] for o in listed.reply["off_days"]] == [WEDNESDAY]
    cleared = await call_tool(
        sessions, agent, turn, 6, "clear_off_day", {"on_date": WEDNESDAY}
    )
    assert cleared.status == "done"
    assert await _listed(ada) == []


async def test_progress_reads_a_day_habit_off_and_counts_its_steps_in_the_week(
    browsers, monkeypatch
):
    """The read path (PLAN-9), on test_progress's Wed 25 Nov 2026."""
    monkeypatch.setattr(seasons, "now", test_seasons._on(test_seasons.WEDNESDAY))
    day = test_seasons.WEDNESDAY
    ada, _ = await _signed_in(browsers)
    system = await test_progress._system(ada)
    steps = await test_seasons._habit(
        ada, system, target=test_progress._target("8000", "at_least")
    )
    week = await test_seasons._habit(
        ada, system, title="9,000 steps a week", period="week",
        target=test_progress._target("9000", "at_least"),
    )  # fmt: skip
    await test_progress._steps(ada, day, 4100)
    await test_progress._steps(ada, day - timedelta(days=1), 9000)
    await _ok(await _set(ada, [], day.isoformat()))

    found = await test_progress._progress(ada)
    today = found[steps["id"]]
    assert (today["progress"]["state"], today["progress"]["value"]) == ("off", None)
    assert [m["mark"] for m in today["record"]][-2:] == ["reached", "off"]
    # The 4,100 steps stay in the log and count toward the week: 13,100.
    assert found[week["id"]]["progress"]["value"] == "13100"
    assert found[week["id"]]["progress"]["state"] == "reached"


# Weekly off days. Today is Wed 2 Dec 2026; the Sundays around it are
# 29 Nov (before the rule), 6 Dec and 13 Dec.
SUN_PAST, SAT, SUN, SUN_NEXT = "2026-11-29", "2026-12-05", "2026-12-06", "2026-12-13"


async def _weekly_preview(browser, weekdays: list[int]) -> dict:
    return await _ok(
        await browser.koach.get(
            "/api/off-days/weekly/preview", params={"weekdays": weekdays}
        )
    )


async def _set_weekly(browser, weekdays: list[int], ids: list[str]):
    return await browser.koach.put(
        "/api/off-days/weekly",
        json={"weekdays": weekdays, "remove_plan_item_ids": ids},
    )


async def _off_between(browser, start: str, end: str) -> dict[str, bool]:
    found = await _ok(
        await browser.koach.get("/api/off-days", params={"from": start, "to": end})
    )
    return {o["on_date"]: o["weekly"] for o in found["off_days"]}


async def test_weekly_off_days_apply_from_today_and_one_sunday_can_be_trained_on(
    browsers, owner_engine, monkeypatch
):
    monkeypatch.setattr(seasons, "now", test_seasons._on(date(2026, 12, 2)))
    ada, _ = await _signed_in(browsers)
    assert await _ok(await ada.koach.get("/api/off-days/weekly")) == {
        "weekdays": [],
        "set_at": None,
    }
    past = await _ok(
        await _plan(ada, local_date=SUN_PAST, name="Old run", activity_type="run")
    )
    saturday = await _ok(
        await _plan(ada, local_date=SAT, name="Saturday ride", activity_type="ride")
    )
    sunday = await _ok(
        await _plan(
            ada, local_date=SUN, local_time="09:00", name="Sunday run",
            activity_type="run",
        )
    )  # fmt: skip
    kept = await _ok(
        await _plan(ada, local_date=SUN_NEXT, name="Long walk", activity_type="walk")
    )
    await _ok(await _outcome(ada, kept["id"], outcome="skipped"))

    # Only coming Sundays' unrecorded plans are listed, dated.
    preview = await _weekly_preview(ada, [7])
    assert preview["lines"] == ["Sunday run · 09:00 · Sun 6 Dec"]
    assert preview["basis"] == [sunday["id"]]
    refused = await _set_weekly(ada, [7], [])
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "changed_since_listed"

    set_ = await _ok(await _set_weekly(ada, [7], preview["basis"]))
    assert set_["weekdays"] == [7]
    for gone, alive in ((sunday, False), (past, True), (saturday, True), (kept, True)):
        found = await ada.koach.get(f"/api/plan-items/{gone['id']}")
        assert (found.status_code == 200) is alive, gone["id"]
    # The Sunday before the rule stays an ordinary date.
    assert await _off_between(ada, SUN_PAST, SUN_NEXT) == {SUN: True, SUN_NEXT: True}
    for day in (SUN, SUN_NEXT):
        planned = await _rest(ada, day)
        assert planned.json()["error"]["code"] == "off_day", day
    # Setting the same weekdays again writes nothing.
    before = await _scalar(owner_engine, WRITTEN)
    await _ok(await _set_weekly(ada, [7], []))
    assert await _scalar(owner_engine, WRITTEN) == before

    # Clearing one Sunday makes it ordinary: it takes plans, the next stays off.
    assert (await _clear(ada, SUN)).status_code == 204
    assert await _off_between(ada, SUN, SUN_NEXT) == {SUN_NEXT: True}
    rest = await _ok(await _rest(ada, SUN))
    # Setting it off again lists that rest, and the rule applies there again.
    again = await _preview(ada, SUN)
    assert (again["off_day"], again["basis"]) == (None, [rest["id"]])
    off = await _ok(await _set(ada, again["basis"], SUN))
    assert off["weekly"] is True
    assert await _off_between(ada, SUN, SUN) == {SUN: True}
    assert await _scalar(owner_engine, LIVE_OFF, d=date(2026, 12, 6)) == 0

    # A one-off off day on a Saturday reads as its own, beside the rule.
    await _ok(await _set(ada, (await _preview(ada, SAT))["basis"], SAT))
    assert await _off_between(ada, SAT, SUN) == {SAT: False, SUN: True}

    # A week later the rule is cleared: Sundays from then on are ordinary,
    # and the Sunday already past keeps the rule that applied then.
    monkeypatch.setattr(seasons, "now", test_seasons._on(date(2026, 12, 9)))
    await _ok(await _set_weekly(ada, [], (await _weekly_preview(ada, []))["basis"]))
    assert await _off_between(ada, SUN, SUN_NEXT) == {SUN: True}
    assert (await _ok(await ada.koach.get("/api/off-days/weekly")))["weekdays"] == []


async def test_agents_set_weekly_off_days_through_the_catalog(
    browsers, sessions, monkeypatch
):
    monkeypatch.setattr(seasons, "now", test_seasons._on(date(2026, 12, 2)))
    ada, ada_id = await _signed_in(browsers)
    sunday = await _ok(
        await _plan(ada, local_date=SUN, name="Synthetic ruck", activity_type="ruck")
    )
    agent = _agent(ada_id)
    turn = await _turn(sessions, ada_id)

    previewed = await call_tool(
        sessions, agent, turn, 0, "preview_weekly_off_days", {"weekdays": [7]}
    )
    assert previewed.reply["lines"] == [
        {"untrusted_text": "Synthetic ruck · Sun 6 Dec"}
    ]
    done = await call_tool(
        sessions, agent, turn, 1, "set_weekly_off_days",
        {"weekdays": [7], "remove_plan_item_ids": previewed.reply["basis"]},
    )  # fmt: skip
    assert done.status == "done", done.reply
    assert done.result["removed"] == [sunday["id"]]
    read = await call_tool(sessions, agent, turn, 2, "read_weekly_off_days", {})
    assert read.reply["weekdays"] == [7]
    listed = await call_tool(
        sessions, agent, turn, 3, "read_off_days", {"start": SAT, "end": SUN}
    )
    assert listed.reply["off_days"][0]["weekly"] is True


async def test_progress_skips_a_weekly_off_day_in_a_day_habits_record(
    browsers, monkeypatch
):
    """Set on Fri 20 Nov; read on test_progress's Wed 25 Nov 2026."""
    monkeypatch.setattr(seasons, "now", test_seasons._on(date(2026, 11, 20)))
    ada, _ = await _signed_in(browsers)
    await _ok(await _set_weekly(ada, [7], []))
    monkeypatch.setattr(seasons, "now", test_seasons._on(test_seasons.WEDNESDAY))
    system = await test_progress._system(ada)
    steps = await test_seasons._habit(
        ada, system, target=test_progress._target("8000", "at_least")
    )
    for back in (1, 2, 4):  # Tue, Mon and Sat reached; Sun 22 Nov unrecorded.
        await test_progress._steps(
            ada, test_seasons.WEDNESDAY - timedelta(days=back), 9000
        )

    found = (await test_progress._progress(ada))[steps["id"]]
    assert [m["mark"] for m in found["record"]][-5:-1] == [
        "reached",
        "off",
        "reached",
        "reached",
    ]
