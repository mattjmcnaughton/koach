"""Habit progress and the recent record from real entries (T17, TDD 7.1, SEA-11).

Signs in through the real Keycloak and records entries through the API, as
the person does. The clock reads 12:00 in New York on Wed 25 Nov 2026; the
week runs Mon 23 to Sun 29 Nov and the habits started Mon 2 Nov.
"""

from contextlib import contextmanager
from uuid import uuid4

import pytest
from sqlalchemy import event

from koach.services import progress
from koach.services.tools import call_tool
from tests.integration import test_auth
from tests.integration.conftest import suggestions_settled
from tests.integration.test_seasons import (
    MONDAY,
    TUESDAY,
    WEDNESDAY,
    _agent,
    _goal,
    _habit,
    _ok,
    _season,
    _signed_in,
    _turn,
    _wednesday,  # noqa: F401  (the clock, autouse)
)

_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions

pytestmark = pytest.mark.anyio

TODAY = WEDNESDAY.isoformat()
CHECK_IN = {"measure": "check_in", "matcher": None, "measurement_kind": None}


@contextmanager
def _statements(engine):
    """Count the SQL statements run on `engine` inside the block."""
    seen: list[str] = []

    def count(_conn, _cursor, statement, *_):
        seen.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", count)
    try:
        yield seen
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", count)


async def _system(browser) -> str:
    season = await _season(browser)
    added = await _ok(await browser.koach.post("/api/goals", json=_goal(season["id"])))
    return added["system"]["id"]


def _target(value: str, direction: str, tolerance: str | None = None) -> dict:
    return {"value": value, "direction": direction, "tolerance": tolerance}


async def _steps(browser, day, value: int) -> None:
    body = {
        "id": str(uuid4()),
        "kind": "steps",
        "local_date": day.isoformat(),
        "value": {"value": str(value), "unit": "count"},
    }
    await _ok(await browser.koach.post("/api/measurements", json=body))


async def _meal(browser, **values) -> str:
    body = {"id": str(uuid4()), "local_date": TODAY, **values}
    await _ok(await browser.koach.post("/api/meals", json=body))
    return body["id"]


async def _progress(browser, day=WEDNESDAY) -> dict:
    found = await _ok(
        await browser.koach.get("/api/progress", params={"on": day.isoformat()})
    )
    return {h["habit_id"]: h for h in found["habits"]}


async def test_today_reads_progress_from_real_entries(browsers):
    ada, _ = await _signed_in(browsers)
    system = await _system(ada)
    steps = await _habit(ada, system, target=_target("8000", "at_least"))
    week_steps = await _habit(
        ada, system, title="56,000 steps a week", period="week",
        target=_target("56000", "at_least"),
    )  # fmt: skip
    calories = await _habit(
        ada, system, title="About 2,200 kcal", matcher="nutrient",
        measurement_kind=None, nutrient="calories",
        target=_target("2200", "about", "150"),
    )  # fmt: skip
    vegetables = await _habit(
        ada, system, title="Vegetables", matcher="food_label",
        measurement_kind=None, food_label="vegetable",
    )  # fmt: skip
    processed = await _habit(
        ada, system, title="Ultra-processed", matcher="food_label",
        measurement_kind=None, food_label="ultra_processed",
        target=_target("1", "at_most"),
    )  # fmt: skip
    meals = await _habit(
        ada, system, title="Meals", measure="count", matcher="meals",
        measurement_kind=None,
    )  # fmt: skip
    alcohol_free = await _habit(ada, system, title="Alcohol-free", **CHECK_IN)

    await _steps(ada, MONDAY, 9000)
    await _steps(ada, WEDNESDAY, 4100)
    await _meal(
        ada,
        portions=[
            {"food": "Broccoli", "calories": "50", "labels": ["vegetable"]},
            {"food": "Lentils", "calories": "200", "labels": ["vegetable", "legume"]},
            {"food": "Crisps", "calories": "300", "labels": ["ultra_processed"]},
        ],
    )
    await _meal(ada, totals={"calories": "800"})
    await _ok(
        await ada.koach.post(
            "/api/drinks", json={"id": str(uuid4()), "local_date": TODAY}
        )
    )
    # A deleted entry is not in the log (LOG-1).
    deleted = await _meal(
        ada,
        portions=[{"food": "Donut", "calories": "400", "labels": ["ultra_processed"]}],
    )
    await _ok(await ada.koach.delete(f"/api/entries/{deleted}"), 204)
    answer = f"/api/habits/{alcohol_free['id']}/check-ins/{TUESDAY}"
    await _ok(await ada.koach.put(answer, json={"id": str(uuid4()), "answer": False}))
    # Another User's steps are never read.
    grace, _ = await _signed_in(browsers, "grace")
    await _steps(grace, WEDNESDAY, 20000)

    found = await _progress(ada)

    def reads(habit):
        p = found[habit["id"]]["progress"]
        return p["state"], p["value"], p["estimated"], p["incomplete"], p["gaps"]

    assert reads(steps) == ("in_progress", "4100", False, False, {})
    # Mon 9,000 and Wed 4,100; Tuesday has no steps entry.
    assert reads(week_steps) == ("in_progress", "13100", False, True, {"day": 1})
    # 50 + 200 + 300 + 800 kcal, and a drink without calories.
    assert reads(calories) == ("in_progress", "1350", False, True, {"drink": 1})
    # 2+ portions: the dinner has no portions (SEA-7).
    assert reads(vegetables) == ("recorded", "2", False, True, {"meal": 1})
    assert reads(processed) == ("in_progress", "1", False, True, {"meal": 1})
    assert reads(meals) == ("recorded", "2", False, False, {})
    assert reads(alcohol_free) == ("not_recorded", None, False, False, {})
    assert found[steps["id"]]["target"]["value"] == "8000"

    def marks(habit):
        return [m["mark"] for m in found[habit["id"]]["record"]]

    # Thu 19 to Wed 25 Nov: Monday reached, today recorded so far.
    assert marks(steps) == [
        "not_recorded", "not_recorded", "not_recorded", "not_recorded",
        "reached", "not_recorded", "recorded",
    ]  # fmt: skip
    # No on Tuesday is recorded but not reached.
    assert marks(alcohol_free)[-3:] == ["not_recorded", "recorded", "not_recorded"]
    assert [m["period_start"] for m in found[week_steps["id"]]["record"]] == [
        "2026-11-02", "2026-11-09", "2026-11-16", "2026-11-23",
    ]  # fmt: skip


async def test_a_target_from_wednesday_judges_that_week_and_not_the_one_before(
    browsers,
):
    ada, _ = await _signed_in(browsers)
    system = await _system(ada)
    habit = await _habit(ada, system, period="week", title="Steps a week")
    await _steps(ada, MONDAY, 30000)
    path = f"/api/habits/{habit['id']}/targets/{TODAY}"
    await _ok(await ada.koach.put(path, json=_target("20000", "at_least")))
    this_week = (await _progress(ada))[habit["id"]]
    assert this_week["progress"]["state"] == "reached"
    last_week = (await _progress(ada, MONDAY.replace(day=16)))[habit["id"]]
    assert last_week["target"] is None
    assert last_week["progress"]["state"] == "not_recorded"


async def _session(browser, day, activity_type: str) -> str:
    body = {"id": str(uuid4()), "local_date": day.isoformat(),
            "activity_type": activity_type}  # fmt: skip
    await _ok(await browser.koach.post("/api/training-sessions", json=body))
    return body["id"]


async def test_a_training_habit_counts_sessions_of_its_activity_type(browsers):
    """Training sessions carry their activity type into progress (T13)."""
    ada, _ = await _signed_in(browsers)
    system = await _system(ada)
    strength = await _habit(
        ada, system, title="Strength twice a week", period="week",
        measure="count", matcher="training", measurement_kind=None,
        activity_type="strength", target=_target("2", "at_least"),
    )  # fmt: skip
    any_training = await _habit(
        ada, system, title="Training", period="week", measure="count",
        matcher="training", measurement_kind=None,
    )  # fmt: skip
    await _session(ada, MONDAY, "strength")
    await _session(ada, TUESDAY, "run")
    await _session(ada, WEDNESDAY, "strength")
    # A deleted session and another User's never count.
    deleted = await _session(ada, TUESDAY, "strength")
    await _ok(await ada.koach.delete(f"/api/entries/{deleted}"), 204)
    grace, _ = await _signed_in(browsers, "grace")
    await _session(grace, WEDNESDAY, "strength")

    found = await _progress(ada)

    def reads(habit):
        p = found[habit["id"]]["progress"]
        return p["state"], p["value"], p["incomplete"]

    # Mon and Wed strength; the run counts only toward any training.
    assert reads(strength) == ("reached", "2", False)
    assert reads(any_training) == ("recorded", "3", False)


async def test_no_current_season_reads_no_habits(browsers):
    ada, _ = await _signed_in(browsers)
    found = await _ok(await ada.koach.get("/api/progress"))
    assert found == {"season_id": None, "on": TODAY, "habits": []}


async def test_reading_progress_takes_the_same_queries_for_any_number_of_habits(
    browsers, sessions, app_engine
):
    """No N+1: each query is a round trip to Neon (the Accanto lesson)."""
    ada, ada_id = await _signed_in(browsers)
    system = await _system(ada)
    await _meal(ada, portions=[{"food": "Kale", "labels": ["vegetable"]}])
    await _steps(ada, WEDNESDAY, 5000)

    async def count() -> int:
        await suggestions_settled()
        with _statements(app_engine) as seen:
            await _progress(ada)
        return len(seen)

    await _habit(ada, system)
    await _habit(ada, system, title="Kale", matcher="food_label",
                 measurement_kind=None, food_label="vegetable")  # fmt: skip
    # One of each kind of read: a check-in reads its answers.
    await _habit(ada, system, title="Check-in", **CHECK_IN)
    few = await count()
    for n in range(6):
        await _habit(ada, system, title=f"Check-in {n}", **CHECK_IN)
        await _habit(
            ada, system, title=f"Week {n}", period="week",
            target=_target(str(n + 1), "at_least"),
        )  # fmt: skip
    many = await count()
    assert many == few, (few, many)
    # The read itself: profile, season tree with its system-goal links (T71),
    # targets, check-ins, the log, its off days and the weekly off days (T42).
    await suggestions_settled()
    with _statements(app_engine) as seen:
        view = await progress.read_progress(sessions, ada_id)
    assert len(view.habits) == 15
    assert len(seen) <= 17, seen


async def test_an_agent_reads_progress_in_every_agent_mode(browsers, sessions):
    ada, ada_id = await _signed_in(browsers)
    system = await _system(ada)
    habit = await _habit(ada, system)
    await _steps(ada, WEDNESDAY, 4100)
    await _ok(await ada.koach.put("/api/agent-mode", json={"agent_mode": "read_only"}))
    turn = await _turn(sessions, ada_id)
    read = await call_tool(sessions, _agent(ada_id), turn, 0, "read_progress", {})
    assert read.status == "done", read.reply
    (found,) = read.reply["progress"]["habits"]
    assert (found["habit_id"], found["progress"]["value"]) == (habit["id"], "4100")
    # The tool call keeps references only, never the values read.
    assert read.result == {
        "season_id": read.reply["progress"]["season_id"],
        "on": TODAY,
    }
