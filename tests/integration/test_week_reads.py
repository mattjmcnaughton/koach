"""Week and Earlier read in a fixed number of queries (T23, UI-5, UI-6).

Week shows a week through one range read each of entries, training sessions
and plan items (T15), the season tree and habit progress for the week; Earlier
adds the three range reads per week it loads.
Each statement is a round trip to Neon, so none of them may grow with the
number of days, entries, portions, sets or habits (the Accanto lesson). Progress
has its own proof in test_progress.py. The clock reads Wed 25 Nov 2026.
"""

from datetime import timedelta
from uuid import uuid4

import pytest

from tests.integration import test_auth
from tests.integration.conftest import suggestions_settled
from tests.integration.test_progress import _statements, _steps, _system
from tests.integration.test_seasons import (
    MONDAY,
    _habit,
    _ok,
    _signed_in,
    _wednesday,  # noqa: F401  (the clock, autouse)
)

_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions

pytestmark = pytest.mark.anyio

SUNDAY = MONDAY + timedelta(days=6)
WEEK = {"from": MONDAY.isoformat(), "to": SUNDAY.isoformat()}


async def _record_a_day(browser, day) -> None:
    """A meal with portions, a meal with totals, a drink and a measurement."""
    date = day.isoformat()
    portions = [
        {"food": "Oats", "calories": "300", "labels": ["whole_grain"]},
        {"food": "Blueberries", "calories": "60", "labels": ["fruit"]},
        {"food": "Kale", "labels": ["vegetable"]},
    ]
    for body in (
        {"portions": portions},
        {"totals": {"calories": "650", "protein": "40"}},
    ):
        meal = {"id": str(uuid4()), "local_date": date, **body}
        await _ok(await browser.koach.post("/api/meals", json=meal))
    drink = {"id": str(uuid4()), "local_date": date, "what": "Tea"}
    await _ok(await browser.koach.post("/api/drinks", json=drink))
    await _steps(browser, day, 7000)


async def test_a_week_of_entries_takes_the_same_queries_however_full(
    browsers, app_engine
):
    ada, _ = await _signed_in(browsers)
    await _record_a_day(ada, MONDAY)

    async def count() -> tuple[int, int]:
        await suggestions_settled()
        with _statements(app_engine) as seen:
            found = await _ok(await ada.koach.get("/api/entries", params=WEEK))
        return len(seen), len(found["entries"])

    few, shown = await count()
    assert shown == 4
    for n in range(1, 3):
        await _record_a_day(ada, MONDAY + timedelta(days=n))
    many, shown = await count()
    assert shown == 12
    assert many == few, (few, many)


async def test_the_week_s_season_tree_takes_the_same_queries_for_any_number_of_habits(
    browsers, app_engine
):
    ada, _ = await _signed_in(browsers)
    system = await _system(ada)
    await _habit(ada, system, title="56,000 steps a week", period="week")
    # One of each kind of read: a check-in habit reads its answers.
    check_in = {"period": "week", "measure": "check_in", "matcher": None}
    await _habit(ada, system, title="Alcohol-free", measurement_kind=None, **check_in)

    async def count() -> int:
        await suggestions_settled()
        with _statements(app_engine) as seen:
            await _ok(
                await ada.koach.get(
                    "/api/seasons/current", params={"on": MONDAY.isoformat()}
                )
            )
        return len(seen)

    few = await count()
    for n in range(6):
        await _habit(ada, system, title=f"Week {n}", period="week")
        await _habit(
            ada, system, title=f"Check-in {n}", measurement_kind=None, **check_in
        )
    many = await count()
    assert many == few, (few, many)


async def _workout(browser, day, library: dict[str, str], sets: int) -> None:
    """A strength session with sets across two exercises, and a run."""
    work = [
        {
            "exercise_id": library[name],
            "reps": 5,
            "load": {"value": "100", "unit": "kg"},
        }
        for name in ("Back squat", "Bench press")
        for _ in range(sets)
    ]
    for body in (
        {"activity_type": "strength", "sets": work},
        {"activity_type": "run", "distance": {"value": "5", "unit": "km"}},
    ):
        session = {"id": str(uuid4()), "local_date": day.isoformat(), **body}
        await _ok(await browser.koach.post("/api/training-sessions", json=session))


async def test_a_week_of_training_takes_the_same_queries_however_full(
    browsers, app_engine
):
    ada, _ = await _signed_in(browsers)
    found = await _ok(await ada.koach.get("/api/exercises"))
    library = {e["name"]: e["id"] for e in found["exercises"]}
    await _workout(ada, MONDAY, library, sets=1)

    async def count() -> tuple[int, int]:
        await suggestions_settled()
        with _statements(app_engine) as seen:
            found = await _ok(
                await ada.koach.get("/api/training-sessions", params=WEEK)
            )
        return len(seen), sum(len(s["sets"]) for s in found["training_sessions"])

    few, sets = await count()
    assert sets == 2
    for n in range(1, 3):
        await _workout(ada, MONDAY + timedelta(days=n), library, sets=4)
    many, sets = await count()
    assert sets == 18
    assert many == few, (few, many)


async def _plan_a_day(browser, day, template_id: str, session_id: str) -> None:
    """A workout planned from a template and done, one skipped, and planned rest."""
    date = day.isoformat()
    for done in (True, False):
        planned = await _ok(
            await browser.koach.post(
                "/api/planned-workouts",
                json={
                    "id": str(uuid4()),
                    "local_date": date,
                    "template_id": template_id,
                },
            )
        )
        outcome = (
            {"outcome": "done", "entry_id": session_id}
            if done
            else {"outcome": "skipped", "reason": "Busy"}
        )
        path = f"/api/plan-items/{planned['id']}/outcome"
        await _ok(await browser.koach.put(path, json=outcome))
    rest = {"id": str(uuid4()), "local_date": date}
    await _ok(await browser.koach.post("/api/planned-rest", json=rest))


async def test_a_week_of_plans_takes_the_same_queries_however_full(
    browsers, app_engine
):
    """Week's one plan-items read per week (T15), with targets and outcomes."""
    ada, _ = await _signed_in(browsers)
    found = await _ok(await ada.koach.get("/api/exercises"))
    library = {e["name"]: e["id"] for e in found["exercises"]}
    sets = [{"reps_min": 5, "reps_max": 5}] * 3
    template = await _ok(
        await ada.koach.post(
            "/api/templates",
            json={
                "id": str(uuid4()),
                "name": "Strength A",
                "activity_type": "strength",
                "exercises": [
                    {"exercise_id": library[name], "sets": sets}
                    for name in ("Back squat", "Bench press")
                ],
            },
        )
    )
    session = {"id": str(uuid4()), "local_date": MONDAY.isoformat()}
    session |= {"activity_type": "strength"}
    await _ok(await ada.koach.post("/api/training-sessions", json=session))
    await _plan_a_day(ada, MONDAY, template["id"], session["id"])

    async def count() -> tuple[int, int]:
        await suggestions_settled()
        with _statements(app_engine) as seen:
            found = await _ok(await ada.koach.get("/api/plan-items", params=WEEK))
        return len(seen), len(found["plan_items"])

    few, shown = await count()
    assert shown == 3
    for n in range(1, 4):
        await _plan_a_day(
            ada, MONDAY + timedelta(days=n), template["id"], session["id"]
        )
    many, shown = await count()
    assert shown == 12
    assert many == few, (few, many)
