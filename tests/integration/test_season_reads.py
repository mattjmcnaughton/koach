"""Season reads in a fixed number of queries however full it is (T24, UI-7).

Season opens with one read each of the profile, the current season's tree, the
season list, habit progress, goal status and, when a personal-record goal is on
the screen, the exercise library. Each statement is a round trip to Neon, so
none may grow with the number of goals, systems, habits, goal values, weigh-ins
or sets (the Accanto lesson). The Playwright proof in season.spec.ts checks the
browser makes exactly these requests. The clock reads Wed 25 Nov 2026.
"""

from datetime import timedelta
from uuid import uuid4

import pytest

from tests.integration import test_auth
from tests.integration.conftest import suggestions_settled
from tests.integration.test_goal_values import (
    FIVE_K,
    WAIST,
    _add_goal,
    _deadlift,
    _lift,
    _record_goal,
    _session,
    _value,
    _weigh_in,
)
from tests.integration.test_progress import _statements, _steps
from tests.integration.test_seasons import (
    MONDAY,
    WEDNESDAY,
    _habit,
    _ok,
    _season,
    _signed_in,
    _wednesday,  # noqa: F401  (the clock, autouse)
)

_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions

pytestmark = pytest.mark.anyio

ON = {"on": WEDNESDAY.isoformat()}
SEASON_READS = (
    ("/api/profile", None),
    ("/api/seasons/current", ON),
    ("/api/seasons", None),
    ("/api/progress", ON),
    ("/api/goal-status", None),
    ("/api/exercises", None),
)


async def _goal_with_habits(browser, season_id: str, deadlift: str, n: int) -> None:
    """One goal of each reading, a second system, and one habit of each measure."""
    five_k = await _add_goal(browser, season_id, **{**FIVE_K, "title": f"5 km {n}"})
    await _ok(await _value(browser, five_k["id"], MONDAY, "25.4"))
    await _add_goal(browser, season_id, **{**WAIST, "title": f"Waist {n}"})
    await _add_goal(browser, season_id, title=f"Body weight {n}", end_date=None)
    record = await _add_goal(
        browser, season_id, **_record_goal(deadlift, title=f"Deadlift {n}")
    )
    system = await _ok(
        await browser.koach.post(
            "/api/systems",
            json={
                "id": str(uuid4()),
                "goal_ids": [record["id"]],
                "title": f"Lift {n}",
            },
        )
    )
    await _habit(browser, system["id"], title=f"Steps {n}")
    await _habit(
        browser,
        system["id"],
        title=f"Check-in {n}",
        measure="check_in",
        matcher=None,
        measurement_kind=None,
    )
    await _habit(
        browser,
        system["id"],
        title=f"Strength {n}",
        period="week",
        measure="count",
        matcher="training",
        measurement_kind=None,
        activity_type="strength",
    )


async def test_season_takes_the_same_queries_however_full(browsers, app_engine):
    ada, _ = await _signed_in(browsers)
    season = await _season(ada)
    await _season(ada, current=False, name="Summer base")
    deadlift = await _deadlift(ada)

    async def count() -> int:
        await suggestions_settled()
        with _statements(app_engine) as seen:
            for path, params in SEASON_READS:
                await _ok(await ada.koach.get(path, params=params))
        return len(seen)

    await _goal_with_habits(ada, season["id"], deadlift, 0)
    await _steps(ada, MONDAY, 8000)
    await _weigh_in(ada, MONDAY, "77")
    await _session(ada, MONDAY, [_lift(deadlift, "120", 3)])
    few = await count()

    for n in range(1, 4):
        await _goal_with_habits(ada, season["id"], deadlift, n)
        # Other seasons list their goals' status too (T54, SEA-10).
        earlier = await _season(ada, current=False, name=f"Earlier {n}")
        await _goal_with_habits(ada, earlier["id"], deadlift, 10 + n)
    for day in range(3):
        on = MONDAY - timedelta(days=7 * day + 1)
        await _steps(ada, on, 9000)
        await _weigh_in(ada, on, "76.5")
        await _session(ada, on, [_lift(deadlift, "125", 3) for _ in range(3)])
    tree = await _ok(await ada.koach.get("/api/seasons/current", params=ON))
    assert len(tree["current"]["goals"]) == 16
    many = await count()
    assert many == few, (few, many)
