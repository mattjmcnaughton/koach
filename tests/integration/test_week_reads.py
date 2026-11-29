"""Week and Earlier read in a fixed number of queries (T23, UI-5, UI-6).

Week shows a week through one range read of entries, the season tree and
habit progress for the week; Earlier adds one range read per week it loads.
Each statement is a round trip to Neon, so none of them may grow with the
number of days, entries, portions or habits (the Accanto lesson). Progress
has its own proof in test_progress.py. The clock reads Wed 25 Nov 2026.
"""

from datetime import timedelta
from uuid import uuid4

import pytest

from tests.integration import test_auth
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
