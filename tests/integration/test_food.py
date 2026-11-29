"""Meals, portions, drinks and usual meals (T12, FOOD-1 to FOOD-5, D5, TDD 5.4).

Signs in through the real Keycloak, as tests/integration/test_entries.py does,
and drives agents through the services with an agent actor, as the tool
catalog (T19, T20) will. Expected totals are worked out by hand.
"""

from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from koach.dtos.food import DrinkEdit, DrinkIn, MealEdit, MealIn, UsualMealIn
from koach.services import food
from koach.services.food import PortionChange
from koach.services.tools import call_tool
from koach.services.unit_of_work import Actor
from tests.integration import test_auth
from tests.integration.conftest import suggestions_settled
from tests.integration.test_progress import _statements
from tests.integration.test_seasons import _turn

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions

pytestmark = pytest.mark.anyio

SUNDAY = date(2026, 11, 29)

OATS = {
    "food": "Rolled oats",
    "amount": "½ cup dry",
    "calories": "150",
    "protein": "5",
    "carbs": "27",
    "fat": "3",
    "labels": ["whole_grain"],
}
YOGHURT = {
    "food": "Greek yoghurt",
    "amount": "170 g",
    "calories": "100",
    "protein": "17",
    "carbs": "6",
    "fat": "0",
}


async def _signed_in(browsers, username: str = "ada"):
    browser = browsers()
    await browser.sign_in(username)
    return browser, UUID((await browser.me()).json()["user_id"])


def _agent(user_id: UUID, agent_id: str = "koach") -> Actor:
    return Actor(user_id=user_id, source="agent", interface="agent", agent_id=agent_id)


async def _entry(browser, entry_id) -> dict:
    response = await browser.koach.get(f"/api/entries/{entry_id}")
    assert response.status_code == 200, response.text
    return response.json()


def _decimals(values: dict) -> dict:
    return {
        k: Decimal(v) if isinstance(v, str) and k != "food" and k != "amount" else v
        for k, v in values.items()
    }


async def _estimated_bowl(sessions, user_id: UUID) -> UUID:
    """An agent's meal: two portions, chicken fully estimated, cheese the person's."""
    entry_id = uuid4()
    await food.record_meal(
        sessions,
        _agent(user_id),
        entry_id=entry_id,
        local_date=SUNDAY,
        description="Burrito bowl",
        portions=[
            _decimals(
                {
                    "food": "Grilled chicken",
                    "amount": "about 4 oz",
                    "calories": "180",
                    "protein": "32",
                    "fat": "7",
                }
            ),
            _decimals(
                {"food": "Cheese", "amount": "¼ cup", "calories": "110", "fat": "9"}
            ),
        ],
        portions_estimated=[{"amount", "calories", "protein", "fat"}, {"calories"}],
    )
    return entry_id


async def test_a_meal_is_recorded_with_portions_or_totals_only(browsers):
    ada, _ = await _signed_in(browsers)
    with_portions = str(uuid4())
    response = await ada.koach.post(
        "/api/meals",
        json={
            "id": with_portions,
            "local_date": "2026-11-29",
            "local_time": "07:45:00",
            "description": "Oats and yoghurt",
            "portions": [OATS, {**YOGHURT, "carbs": None}],
        },
    )
    assert response.status_code == 200, response.text
    meal = response.json()["meal"]
    assert [p["food"] for p in meal["portions"]] == ["Rolled oats", "Greek yoghurt"]
    assert meal["portions"][0]["labels"] == ["whole_grain"]
    assert meal["portions"][0]["calories"] == "150"
    # 150 + 100 kcal, 5 + 17 g protein, 3 + 0 g fat; carbs known for one of two.
    totals = meal["totals"]
    assert (totals["calories"], totals["protein"], totals["fat"]) == ("250", "22", "3")
    assert totals["carbs"] == "27" and totals["incomplete"] == ["carbs"]
    assert totals["estimated"] == []

    totals_only = str(uuid4())
    response = await ada.koach.post(
        "/api/meals",
        json={
            "id": totals_only,
            "local_date": "2026-11-29",
            "description": "Dinner out",
            "totals": {"calories": "800"},
        },
    )
    assert response.status_code == 200, response.text
    meal = response.json()["meal"]
    assert meal["portions"] == []
    # Unknown nutrients are absent, never 0 (constitution 1.1).
    assert meal["totals"] == {
        "calories": "800",
        "protein": None,
        "carbs": None,
        "fat": None,
        "fibre_g": None,
        "sugar_g": None,
        "saturated_fat_g": None,
        "sodium_mg": None,
        "estimated": [],
        "incomplete": [],
    }
    # A meal with portions adds up its totals; it can't hold its own as well.
    both = await ada.koach.post(
        "/api/meals",
        json={
            "id": str(uuid4()),
            "local_date": "2026-11-29",
            "totals": {"calories": "500"},
            "portions": [OATS],
        },
    )
    assert both.status_code == 422
    day = await ada.koach.get(
        "/api/entries", params={"from": "2026-11-29", "to": "2026-11-29"}
    )
    assert {e["id"]: e["kind"] for e in day.json()["entries"]} == {
        with_portions: "meal",
        totals_only: "meal",
    }


async def test_the_minimal_meal_and_drink_need_only_a_date(browsers):
    ada, _ = await _signed_in(browsers)
    for path in ("/api/meals", "/api/drinks"):
        response = await ada.koach.post(
            path, json={"id": str(uuid4()), "local_date": "2026-11-29"}
        )
        assert response.status_code == 200, response.text
        assert response.json()["source"] == "person"


async def test_a_drink_without_calories_stores_absent_not_zero(browsers, owner_engine):
    ada, _ = await _signed_in(browsers)
    entry_id = str(uuid4())
    response = await ada.koach.post(
        "/api/drinks",
        json={
            "id": entry_id,
            "local_date": "2026-11-29",
            "local_time": "14:15:00",
            "what": "Iced oat latte",
            "volume": {"value": "12", "unit": "fl_oz"},
        },
    )
    assert response.status_code == 200, response.text
    # 12 fl oz is 12 × 29.5735295625 ml, exactly.
    assert response.json()["drink"] == {
        "what": "Iced oat latte",
        "volume_ml": "354.8823547500",
        "calories": None,
        "estimated": [],
    }
    stored = await _scalar(
        owner_engine,
        "SELECT calories IS NULL FROM drinks WHERE id = :id",
        id=entry_id,
    )
    assert stored is True
    # Setting calories later, then clearing them, leaves them absent again.
    for calories, expected in (("120", "120"), (None, None)):
        edit = await ada.koach.patch(
            f"/api/drinks/{entry_id}", json={"calories": calories}
        )
        assert edit.status_code == 200, edit.text
        assert edit.json()["drink"]["calories"] == expected
    assert (await _entry(ada, entry_id))["drink"]["what"] == "Iced oat latte"


async def test_a_usual_meal_saved_from_an_estimated_meal_keeps_its_marks(
    browsers, sessions
):
    ada, user_id = await _signed_in(browsers)
    meal_id = await _estimated_bowl(sessions, user_id)
    recorded = await _entry(ada, meal_id)
    assert recorded["meal"]["totals"]["estimated"] == ["calories", "fat", "protein"]

    usual_id = str(uuid4())
    saved = await ada.koach.post(
        "/api/usual-meals",
        json={
            "id": usual_id,
            "name": "Burrito bowl",
            "words": ["Chipotle", " burrito bowl "],
            "from_meal_id": str(meal_id),
        },
    )
    assert saved.status_code == 200, saved.text
    usual = saved.json()
    assert usual["words"] == ["chipotle", "burrito bowl"]
    assert [(p["food"], p["estimated"]) for p in usual["portions"]] == [
        ("Grilled chicken", ["amount", "calories", "fat", "protein"]),
        ("Cheese", ["calories"]),
    ]
    # Repeating the save returns it; the same ID with another name conflicts.
    again = await ada.koach.post(
        "/api/usual-meals",
        json={
            "id": usual_id,
            "name": "Burrito bowl",
            "words": ["chipotle", "burrito bowl"],
            "from_meal_id": str(meal_id),
        },
    )
    assert again.status_code == 200 and again.json() == usual
    clash = await ada.koach.post(
        "/api/usual-meals",
        json={"id": usual_id, "name": "Other", "from_meal_id": str(meal_id)},
    )
    assert clash.status_code == 409

    # Recording it copies the portions and marks onto the new meal (5.4).
    new_meal = str(uuid4())
    body = {"id": new_meal, "local_date": "2026-11-29", "usual_meal_id": usual_id}
    response = await ada.koach.post("/api/meals", json=body)
    assert response.status_code == 200, response.text
    meal = response.json()["meal"]
    assert meal["usual_meal_id"] == usual_id
    assert [(p["food"], p["calories"], p["estimated"]) for p in meal["portions"]] == [
        ("Grilled chicken", "180", ["amount", "calories", "fat", "protein"]),
        ("Cheese", "110", ["calories"]),
    ]
    # 180 + 110 kcal, an estimate; fat 7 + 9, from the chicken's estimate.
    assert meal["totals"]["calories"] == "290"
    assert meal["totals"]["fat"] == "16"
    assert meal["totals"]["estimated"] == ["calories", "fat", "protein"]
    # Repeating the record returns the same meal and copies nothing again.
    assert (await ada.koach.post("/api/meals", json=body)).json()["meal"] == meal
    # Portions can't be sent with a usual meal, so nobody alters them on the way.
    altered = await ada.koach.post(
        "/api/meals",
        json={**body, "id": str(uuid4()), "portions": [OATS]},
    )
    assert altered.status_code == 422

    # The person correcting the chicken's calories in the meal makes them theirs.
    chicken = meal["portions"][0]["id"]
    cheese = meal["portions"][1]["id"]
    edit = await ada.koach.patch(
        f"/api/meals/{new_meal}",
        json={"portions": [{"id": chicken, "calories": "180"}, {"id": cheese}]},
    )
    assert edit.status_code == 200, edit.text
    assert [p["estimated"] for p in edit.json()["meal"]["portions"]] == [
        ["amount", "fat", "protein"],
        ["calories"],
    ]


async def test_editing_a_usual_meal_never_changes_meals_already_recorded(browsers):
    ada, _ = await _signed_in(browsers)
    usual_id = str(uuid4())
    saved = await ada.koach.post(
        "/api/usual-meals",
        json={"id": usual_id, "name": "Weekday oats", "portions": [OATS, YOGHURT]},
    )
    assert saved.status_code == 200, saved.text
    meal_id = str(uuid4())
    recorded = await ada.koach.post(
        "/api/meals",
        json={"id": meal_id, "local_date": "2026-11-29", "usual_meal_id": usual_id},
    )
    before = recorded.json()["meal"]
    assert before["totals"]["calories"] == "250"

    oats_id = saved.json()["portions"][0]["id"]
    berries = {
        "id": str(uuid4()),
        "food": "Mixed berries",
        "calories": "40",
        "labels": ["fruit"],
    }
    edited = await ada.koach.patch(
        f"/api/usual-meals/{usual_id}",
        json={
            "name": "Oats with berries",
            "portions": [{"id": oats_id, "calories": "160"}, berries],
        },
    )
    assert edited.status_code == 200, edited.text
    usual = edited.json()
    # The yoghurt left out of the list is removed; the oats keep their other values.
    assert [(p["food"], p["calories"]) for p in usual["portions"]] == [
        ("Rolled oats", "160"),
        ("Mixed berries", "40"),
    ]
    assert usual["portions"][0]["protein"] == "5"
    assert usual["totals"]["calories"] == "200"
    # Repeating the edit changes nothing.
    again = await ada.koach.patch(
        f"/api/usual-meals/{usual_id}",
        json={"portions": [{"id": oats_id, "calories": "160"}, berries]},
    )
    assert again.json() == usual

    assert (await _entry(ada, meal_id))["meal"] == before
    # Removing the usual meal leaves the meal recorded from it.
    assert (await ada.koach.delete(f"/api/usual-meals/{usual_id}")).status_code == 204
    assert (await ada.koach.delete(f"/api/usual-meals/{usual_id}")).status_code == 204
    assert (await ada.koach.get("/api/usual-meals")).json()["usual_meals"] == []
    assert (await _entry(ada, meal_id))["meal"] == before


async def test_editing_a_meal_never_changes_its_usual_meal(browsers):
    ada, _ = await _signed_in(browsers)
    usual_id = str(uuid4())
    saved = await ada.koach.post(
        "/api/usual-meals", json={"id": usual_id, "name": "Oats", "portions": [OATS]}
    )
    meal_id = str(uuid4())
    meal = await ada.koach.post(
        "/api/meals",
        json={"id": meal_id, "local_date": "2026-11-29", "usual_meal_id": usual_id},
    )
    portion = meal.json()["meal"]["portions"][0]["id"]
    await ada.koach.patch(
        f"/api/meals/{meal_id}",
        json={"portions": [{"id": portion, "calories": "300", "food": "Big oats"}]},
    )
    read = await ada.koach.get(f"/api/usual-meals/{usual_id}")
    assert read.json() == saved.json()


async def test_a_meal_edit_moves_between_portions_and_totals(browsers):
    ada, _ = await _signed_in(browsers)
    meal_id = str(uuid4())
    await ada.koach.post(
        "/api/meals",
        json={"id": meal_id, "local_date": "2026-11-29", "totals": {"calories": "600"}},
    )
    # Portions can replace totals only once the totals are cleared.
    refused = await ada.koach.patch(
        f"/api/meals/{meal_id}", json={"portions": [{"id": str(uuid4()), **OATS}]}
    )
    assert refused.status_code == 422
    moved = await ada.koach.patch(
        f"/api/meals/{meal_id}",
        json={
            "totals": {"calories": None},
            "portions": [{"id": str(uuid4()), **OATS}],
        },
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["meal"]["totals"]["calories"] == "150"
    # A new portion needs its food.
    no_food = await ada.koach.patch(
        f"/api/meals/{meal_id}",
        json={"portions": [{"id": str(uuid4()), "calories": "1"}]},
    )
    assert no_food.status_code == 422


async def test_estimate_marks_on_meals_and_drinks_follow_who_wrote(browsers, sessions):
    ada, user_id = await _signed_in(browsers)
    agent = _agent(user_id)
    drink_id = uuid4()
    await food.record_drink(
        sessions,
        agent,
        entry_id=drink_id,
        local_date=SUNDAY,
        what="Kombucha",
        volume=food.Volume(Decimal(330), "ml"),
        calories=Decimal(50),
        estimated=["calories"],
    )
    # The agent re-estimating calories never clears the mark.
    edited = await food.edit_drink(
        sessions, agent, drink_id, calories=Decimal(45), estimated=["calories"]
    )
    assert edited.drink is not None and edited.drink.estimated == ["calories"]
    # The person's time-only edit keeps it; setting the value clears it.
    kept = await ada.koach.patch(
        f"/api/drinks/{drink_id}", json={"local_time": "20:00:00"}
    )
    assert kept.json()["drink"]["estimated"] == ["calories"]
    cleared = await ada.koach.patch(f"/api/drinks/{drink_id}", json={"calories": "45"})
    assert cleared.json()["drink"]["estimated"] == []

    meal_id = uuid4()
    await food.record_meal(
        sessions,
        agent,
        entry_id=meal_id,
        local_date=SUNDAY,
        totals={"calories": Decimal(800), "protein": Decimal(30)},
        totals_estimated=["calories", "protein"],
    )
    again = await food.edit_meal(
        sessions,
        agent,
        meal_id,
        totals={"calories": Decimal(800)},
        totals_estimated=["calories"],
    )
    assert again.meal is not None and again.meal.estimated == ["calories", "protein"]
    person = await ada.koach.patch(
        f"/api/meals/{meal_id}", json={"totals": {"protein": "35"}}
    )
    assert person.json()["meal"]["totals"]["estimated"] == ["calories"]


async def test_deleting_a_meal_removes_it_and_its_portions_from_reads(
    browsers, owner_engine
):
    ada, _ = await _signed_in(browsers)
    meal_id = str(uuid4())
    await ada.koach.post(
        "/api/meals",
        json={"id": meal_id, "local_date": "2026-11-29", "portions": [OATS, YOGHURT]},
    )
    assert (await ada.koach.delete(f"/api/entries/{meal_id}")).status_code == 204
    assert (await ada.koach.get(f"/api/entries/{meal_id}")).status_code == 404
    edit = await ada.koach.patch(f"/api/meals/{meal_id}", json={"description": "x"})
    assert edit.status_code == 404
    drink_id = str(uuid4())
    await ada.koach.post(
        "/api/drinks", json={"id": drink_id, "local_date": "2026-11-29"}
    )
    assert (await ada.koach.delete(f"/api/entries/{drink_id}")).status_code == 204
    for table in ("portions", "meals", "drinks"):
        live = await _scalar(
            owner_engine, f"SELECT count(*) FROM {table} WHERE deleted_at IS NULL"
        )
        assert live == 0, table
    # Kept as deleted (constitution 6.3).
    assert await _scalar(owner_engine, "SELECT count(*) FROM portions") == 2


async def test_another_users_food_is_not_found(browsers):
    ada, _ = await _signed_in(browsers)
    grace, _ = await _signed_in(browsers, "grace")
    usual_id = str(uuid4())
    await ada.koach.post(
        "/api/usual-meals", json={"id": usual_id, "name": "Oats", "portions": [OATS]}
    )
    meal_id = str(uuid4())
    await ada.koach.post("/api/meals", json={"id": meal_id, "local_date": "2026-11-29"})
    assert (await grace.koach.get(f"/api/usual-meals/{usual_id}")).status_code == 404
    from_ada = await grace.koach.post(
        "/api/meals",
        json={
            "id": str(uuid4()),
            "local_date": "2026-11-29",
            "usual_meal_id": usual_id,
        },
    )
    assert from_ada.status_code == 404
    saved_from = await grace.koach.post(
        "/api/usual-meals",
        json={"id": str(uuid4()), "name": "Mine", "from_meal_id": meal_id},
    )
    assert saved_from.status_code == 404
    assert (
        await grace.koach.patch(f"/api/meals/{meal_id}", json={})
    ).status_code == 404
    edit = await grace.koach.patch(f"/api/usual-meals/{usual_id}", json={"name": "x"})
    assert edit.status_code == 404


async def test_a_usual_meal_name_is_unique_regardless_of_case(browsers):
    ada, _ = await _signed_in(browsers)
    first = await ada.koach.post(
        "/api/usual-meals", json={"id": str(uuid4()), "name": "Weekday oats"}
    )
    assert first.status_code == 200
    clash = await ada.koach.post(
        "/api/usual-meals", json={"id": str(uuid4()), "name": "weekday OATS"}
    )
    assert clash.status_code == 409


async def test_no_food_write_dto_has_a_source(browsers):
    ada, _ = await _signed_in(browsers)
    for dto in (MealIn, MealEdit, DrinkIn, DrinkEdit, UsualMealIn):
        assert not {"source", "agent_id"} & dto.model_fields.keys()
    refused = await ada.koach.post(
        "/api/drinks",
        json={"id": str(uuid4()), "local_date": "2026-11-29", "source": "agent"},
    )
    assert refused.status_code == 422


async def test_koach_app_can_neither_delete_nor_rewrite_who_owns_food(
    browsers, app_engine
):
    ada, _ = await _signed_in(browsers)
    await ada.koach.post(
        "/api/meals",
        json={"id": str(uuid4()), "local_date": "2026-11-29", "portions": [OATS]},
    )
    for sql in (
        "DELETE FROM meals",
        "DELETE FROM portions",
        "DELETE FROM drinks",
        "DELETE FROM usual_meals",
        "DELETE FROM usual_meal_portions",
        "UPDATE meals SET usual_meal_id = NULL",
        "UPDATE portions SET meal_id = gen_random_uuid()",
        "UPDATE usual_meal_portions SET usual_meal_id = gen_random_uuid()",
        "UPDATE drinks SET local_date = '2026-01-01'",
    ):
        async with app_engine.connect() as connection:
            with pytest.raises(DBAPIError, match="permission denied"):
                await connection.execute(text(sql))


async def test_a_portion_change_list_names_each_portion_once(browsers, sessions):
    _, user_id = await _signed_in(browsers)
    meal_id = await _estimated_bowl(sessions, user_id)
    portion = uuid4()
    with pytest.raises(food.InvalidFoodError):
        await food.edit_meal(
            sessions,
            _agent(user_id),
            meal_id,
            portions=[
                PortionChange(portion, {"food": "A"}),
                PortionChange(portion, {"food": "B"}),
            ],
        )


async def test_a_repeated_create_with_different_food_input_is_a_conflict(
    browsers, owner_engine
):
    ada, _ = await _signed_in(browsers)
    meal_id = str(uuid4())
    body = {"id": meal_id, "local_date": "2026-11-29", "portions": [OATS]}
    first = await ada.koach.post("/api/meals", json=body)
    assert (await ada.koach.post("/api/meals", json=body)).json() == first.json()
    for portions in (
        [OATS, YOGHURT],
        [],
        [{**OATS, "labels": ["whole_grain", "fruit"]}],
    ):
        changed = await ada.koach.post(
            "/api/meals", json={**body, "portions": portions}
        )
        assert changed.status_code == 409, portions
    stored = "SELECT count(*) FROM portions WHERE meal_id = :id"
    assert await _scalar(owner_engine, stored, id=meal_id) == 1

    usual_id = str(uuid4())
    usual = {"id": usual_id, "name": "Oats", "words": ["oats"], "portions": [OATS]}
    saved = await ada.koach.post("/api/usual-meals", json=usual)
    assert (await ada.koach.post("/api/usual-meals", json=usual)).json() == saved.json()
    for change in (
        {"words": ["porridge"]},
        {"portions": [OATS, YOGHURT]},
        {"portions": [], "from_meal_id": meal_id},
    ):
        response = await ada.koach.post("/api/usual-meals", json={**usual, **change})
        assert response.status_code == 409, change


async def test_a_usual_meal_is_never_saved_from_a_meal_whose_entry_is_deleted(
    browsers, owner_engine
):
    ada, _ = await _signed_in(browsers)
    meal_id = str(uuid4())
    await ada.koach.post(
        "/api/meals",
        json={"id": meal_id, "local_date": "2026-11-29", "portions": [OATS]},
    )
    # As the release before food would delete it: the entry only.
    async with owner_engine.begin() as connection:
        await connection.execute(
            text(
                "SELECT set_config('koach.user_id', user_id::text, true),"
                " set_config('koach.source', 'person', true),"
                " set_config('koach.agent_id', '', true),"
                " set_config('koach.interface', 'web', true),"
                " set_config('koach.request_id', '', true)"
                " FROM entries WHERE id = :id"
            ),
            {"id": meal_id},
        )
        await connection.execute(
            text("UPDATE entries SET deleted_at = now() WHERE id = :id"),
            {"id": meal_id},
        )
    saved = await ada.koach.post(
        "/api/usual-meals",
        json={"id": str(uuid4()), "name": "Ghost", "from_meal_id": meal_id},
    )
    assert saved.status_code == 404


async def test_the_usual_breakfast_is_the_usual_meal_recorded_most_often_before_11(
    browsers, sessions, app_engine
):
    """UI-10: the chip's usual breakfast, worked out by hand from the log."""
    ada, user_id = await _signed_in(browsers)

    async def usual(name: str) -> str:
        usual_id = str(uuid4())
        body = {"id": usual_id, "name": name, "portions": [OATS]}
        saved = await ada.koach.post("/api/usual-meals", json=body)
        assert saved.status_code == 200, saved.text
        return usual_id

    async def meal(usual_id: str, day: int, at: str | None) -> str:
        meal_id = str(uuid4())
        body = {
            "id": meal_id,
            "local_date": f"2026-11-{day:02d}",
            "local_time": at,
            "usual_meal_id": usual_id,
        }
        response = await ada.koach.post("/api/meals", json=body)
        assert response.status_code == 200, response.text
        return meal_id

    async def breakfast() -> str | None:
        response = await ada.koach.get("/api/usual-meals")
        assert response.status_code == 200, response.text
        return response.json()["usual_breakfast_id"]

    oats, bowl, eggs = await usual("Oats"), await usual("Bowl"), await usual("Eggs")
    # Nothing recorded before 11:00 yet: no usual breakfast, so no chip.
    assert await breakfast() is None
    # The bowl is recorded most often overall, but at 11:00 or later, or untimed.
    for day in (1, 2, 3):
        await meal(bowl, day, "12:30:00")
    await meal(bowl, 4, "11:00:00")
    await meal(bowl, 5, None)
    assert await breakfast() is None
    # Oats twice before 11:00, eggs once.
    await meal(oats, 6, "07:30:00")
    await meal(oats, 7, "10:59:00")
    await meal(eggs, 7, "06:45:00")
    assert await breakfast() == oats
    # Tied at two each, the one recorded later wins, by time on the same day.
    later = await meal(eggs, 7, "10:59:30")
    assert await breakfast() == eggs
    # A deleted meal no longer counts.
    response = await ada.koach.delete(f"/api/entries/{later}")
    assert response.status_code == 204
    assert await breakfast() == oats
    # A removed usual meal is never the usual breakfast.
    response = await ada.koach.delete(f"/api/usual-meals/{oats}")
    assert response.status_code == 204
    assert await breakfast() == eggs

    # The read takes the same queries however long the log (the Accanto lesson).
    async def count() -> int:
        await suggestions_settled()
        with _statements(app_engine) as seen:
            await breakfast()
        return len(seen)

    few = await count()
    for day in range(10, 20):
        await meal(eggs, day, "07:00:00")
        await meal(bowl, day, "07:30:00")
    assert await count() == few

    # An agent reads the same, in Read only too (ADR 0008).
    mode = await ada.koach.put("/api/agent-mode", json={"agent_mode": "read_only"})
    assert mode.status_code == 200, mode.text
    turn = await _turn(sessions, user_id)
    read = await call_tool(sessions, _agent(user_id), turn, 0, "read_usual_meals", {})
    assert read.status == "done", read.reply
    assert read.reply["usual_breakfast_id"] == eggs
