"""The weekly usual meal offer (services/usual_meal_runs.py).

Signs in through the real Keycloak and drives the scan and the suggestion
runner with a scripted stub model that only names the meal. Meals, lines and
expected values are written by hand; waits are polls. All data is synthetic.
"""

from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from koach.domain.dates import local_date
from koach.services import suggestion_runs, usual_meal_runs
from koach.services.models_stub import scripted_model
from tests.integration import test_suggestion_runs as runs
from tests.integration.conversations import all_turns

# The fixtures this module shares with the progression runs.
app = runs.app
browsers = runs.browsers
sessions = runs.sessions
catalog = runs.catalog
gate = runs.gate
suggestion_model = runs.suggestion_model
_nothing_left_running = runs._nothing_left_running
_sign_in_settings = runs._sign_in_settings

pytestmark = pytest.mark.anyio

OATS = [
    {"food": "Rolled oats", "amount": "60 g", "calories": "230"},
    {"food": "Milk", "amount": "200 ml", "calories": "100"},
    {"food": "Blueberries", "amount": "80 g", "calories": "45"},
]
BOWL = [
    {"food": "Chicken breast", "amount": "150 g"},
    {"food": "White rice", "amount": "1 cup"},
]


async def _today(browser) -> date:
    zone = (await browser.koach.get("/api/profile")).json()["time_zone"]
    return local_date(datetime.now(UTC), zone)


async def _meal(browser, on: date, portions: list[dict], at: str = "07:30:00") -> str:
    meal_id = str(uuid4())
    response = await browser.koach.post(
        "/api/meals",
        json={
            "id": meal_id,
            "local_date": on.isoformat(),
            "local_time": at,
            "description": "oats",
            "portions": portions,
        },
    )
    assert response.status_code == 200, response.text
    return meal_id


async def _scan(sessions, user_id: UUID) -> int:
    queued = await usual_meal_runs.scan(sessions, user_id, datetime.now(UTC))
    suggestion_runs.kick(sessions, user_id)
    return queued


async def _decided_earlier(engine, user_id: UUID, weeks: int) -> None:
    """Move every decided offer back `weeks`, as if the person decided then."""
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "SELECT set_config('koach.user_id', :u, true),"
                " set_config('koach.source', 'person', true),"
                " set_config('koach.interface', 'web', true)"
            ),
            {"u": str(user_id)},
        )
        await connection.execute(
            text(
                "UPDATE offers SET decided_at = decided_at - make_interval(weeks => :w)"
                " WHERE user_id = :u AND decided_at IS NOT NULL"
            ),
            {"u": user_id, "w": weeks},
        )


async def _offer(browser) -> dict:
    """The newest usual meal suggestion's Turn, with its offer."""
    shown = [t for t in await all_turns(browser.koach) if t["kind"] == "suggestion"]
    return shown[-1]


async def test_a_meal_eaten_four_times_is_offered_once_then_held_back(
    browsers, sessions, suggestion_model, owner_engine
):
    ada, user_id = await runs._signed_in(browsers)
    today = await _today(ada)
    for days_ago in (20, 13, 6, 1):
        await _meal(ada, today - timedelta(days=days_ago), OATS)
    # Three times is not yet recurring.
    for days_ago in (5, 4, 3):
        await _meal(ada, today - timedelta(days=days_ago), BOWL, "12:30:00")
    suggestion_model(scripted_model("Overnight oats", '"Overnight oats."'))

    assert await _scan(sessions, user_id) == 1
    [run] = await runs._ended(owner_engine, user_id)
    assert run["status"] == "done"
    turn = await _offer(ada)
    assert turn["text"] == (
        "Eaten 4 times in 6 weeks, usually before 11:00. As you had it "
        "yesterday: Rolled oats (60 g), Milk (200 ml), Blueberries (80 g). Save "
        "it as a usual meal to log it in one tap."
    )
    offer = turn["offer"]
    assert (offer["status"], offer["title"]) == ("open", "Usual meal: Overnight oats")
    assert [w["line"] for w in offer["lines"]] == [
        "Usual meal “Overnight oats” (“Rolled oats”, “Milk”, “Blueberries”)"
    ]

    # Open, then declined: no second offer inside the 12-week default.
    assert await _scan(sessions, user_id) == 0
    declined = await ada.koach.post(f"/api/offers/{offer['id']}/decline")
    assert declined.status_code == 200, declined.text
    assert await _scan(sessions, user_id) == 0

    # The window is the person's: at 1 week, a decline 2 weeks ago has passed.
    put = await ada.koach.put("/api/usual-meal-offers", json={"back_off_weeks": 1})
    assert put.json() == {"back_off_weeks": 1}
    await _decided_earlier(owner_engine, user_id, 2)
    assert await _scan(sessions, user_id) == 1
    await runs._ended(owner_engine, user_id, count=2)
    again = (await _offer(ada))["offer"]
    applied = await ada.koach.post(f"/api/offers/{again['id']}/apply")
    assert applied.status_code == 200, applied.text

    [usual] = (await ada.koach.get("/api/usual-meals")).json()["usual_meals"]
    assert usual["name"] == "Overnight oats"
    assert [(p["food"], p["amount"]) for p in usual["portions"]] == [
        ("Rolled oats", "60 g"),
        ("Milk", "200 ml"),
        ("Blueberries", "80 g"),
    ]
    # A usual meal holds those foods now, whatever the window says.
    await _decided_earlier(owner_engine, user_id, 5)
    assert await _scan(sessions, user_id) == 0


async def test_in_read_only_the_run_is_skipped_and_nothing_is_offered(
    browsers, sessions, suggestion_model, owner_engine
):
    ada, user_id = await runs._signed_in(browsers)
    today = await _today(ada)
    for days_ago in (4, 3, 2, 1):
        await _meal(ada, today - timedelta(days=days_ago), OATS)
    mode = await ada.koach.put("/api/agent-mode", json={"agent_mode": "read_only"})
    assert mode.status_code == 200, mode.text
    suggestion_model(scripted_model("Overnight oats"))

    assert await _scan(sessions, user_id) == 1
    [run] = await runs._ended(owner_engine, user_id)
    assert (run["status"], run["skipped_reason"]) == ("skipped", "read_only")
    assert await runs._suggestion_turns(owner_engine, user_id) == []


async def test_only_the_person_in_the_browser_sets_the_back_off_window(browsers):
    ada, _ = await runs._signed_in(browsers)
    assert (await ada.koach.get("/api/usual-meal-offers")).json() == {
        "back_off_weeks": 12
    }
    never = await ada.koach.put("/api/usual-meal-offers", json={"back_off_weeks": None})
    assert never.json() == {"back_off_weeks": None}
    too_long = await ada.koach.put(
        "/api/usual-meal-offers", json={"back_off_weeks": 105}
    )
    assert too_long.status_code == 422
