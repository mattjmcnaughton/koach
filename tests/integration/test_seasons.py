"""Seasons, goals, systems, habits, habit targets and check-ins (T16, TDD 5.2).

Signs in through the real Keycloak, as tests/integration/test_entries.py does,
and drives agents through the tool catalog with an agent actor. The clock is
`koach.services.seasons.now`, set to the day each test needs; the profile's
zone is America/New_York. Weeks: Mon 16 to Sun 22 and Mon 23 to Sun 29 Nov.
"""

import asyncio
from datetime import UTC, date, datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from koach.repositories.base import ConflictError
from koach.services import seasons
from koach.services.seasons import GoalFixedError, LastSystemError
from koach.services.tools import call_tool
from koach.services.tools.seasons import SEASON_TOOLS
from koach.services.unit_of_work import Actor, unit_of_work
from tests.integration import test_auth

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions

pytestmark = pytest.mark.anyio

STARTED = date(2026, 11, 2)
LAST_SUNDAY = date(2026, 11, 22)
MONDAY, TUESDAY, WEDNESDAY = date(2026, 11, 23), date(2026, 11, 24), date(2026, 11, 25)


def _on(day: date):
    """A clock reading 12:00 in New York on `day`."""
    return lambda: datetime(day.year, day.month, day.day, 17, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _wednesday(monkeypatch):
    monkeypatch.setattr(seasons, "now", _on(WEDNESDAY))


def _agent(user_id: UUID) -> Actor:
    return Actor(user_id=user_id, source="agent", interface="agent", agent_id="koach")


def _person(user_id: UUID) -> Actor:
    return Actor(user_id=user_id, source="person", interface="web")


async def _signed_in(browsers, username: str = "ada"):
    browser = browsers()
    await browser.sign_in(username)
    return browser, UUID((await browser.me()).json()["user_id"])


async def _ok(response, code: int = 200) -> dict:
    assert response.status_code == code, response.text
    return response.json() if response.content else {}


async def _season(
    browser,
    current: bool = True,
    name: str = "Winter strength",
    starts_on: date = STARTED,
    ends_on: date | None = None,
):
    return await _ok(
        await browser.koach.post(
            "/api/seasons",
            json={
                "id": str(uuid4()),
                "name": name,
                "starts_on": starts_on.isoformat(),
                "ends_on": None if ends_on is None else ends_on.isoformat(),
                "current": current,
            },
        )
    )


def _goal(season_id: str, **overrides) -> dict:
    return {
        "id": str(uuid4()),
        "season_id": season_id,
        "title": "Body weight 75 to 78 kg",
        "started_on": STARTED.isoformat(),
        "kind": "keep",
        "reads": "body_weight",
        "direction": "between",
        "threshold": "75",
        "threshold_high": "78",
        "load_unit": "kg",
        "first_system": {"id": str(uuid4()), "title": "Weekday eating"},
        **overrides,
    }


async def _habit(browser, system_id: str, **overrides) -> dict:
    body = {
        "id": str(uuid4()),
        "system_id": system_id,
        "title": "8,000 steps",
        "started_on": STARTED.isoformat(),
        "period": "day",
        "measure": "amount",
        "matcher": "measurement",
        "measurement_kind": "steps",
        **overrides,
    }
    return (await _ok(await browser.koach.post("/api/habits", json=body)))["habit"]


async def _tree(browser, on: date) -> dict:
    found = await _ok(
        await browser.koach.get("/api/seasons/current", params={"on": on.isoformat()})
    )
    return found["current"]


def _habit_ids(tree: dict | None) -> set[str]:
    if tree is None:
        return set()
    return {
        node["habit"]["id"]
        for goal in tree["goals"]
        for system in goal["systems"]
        for node in system["habits"]
    }


async def test_adding_a_goal_creates_its_first_system_and_a_retry_returns_both(
    browsers, owner_engine
):
    ada, ada_id = await _signed_in(browsers)
    season = await _season(ada)
    body = _goal(season["id"], threshold="165", threshold_high="172", load_unit="lb")

    added = await _ok(await ada.koach.post("/api/goals", json=body))
    assert added["system"]["goal_ids"] == [added["goal"]["id"]] == [body["id"]]
    assert added["system"]["season_id"] == season["id"]
    assert added["goal"]["counts_from"] == added["goal"]["started_on"]
    # Stored in kg exactly: 165 lb and 172 lb (constitution 6.2).
    assert added["goal"]["threshold"] == "74.84274105"
    assert added["goal"]["threshold_high"] == "78.01788764"
    again = await _ok(await ada.koach.post("/api/goals", json=body))
    assert again == added
    changed = {**body, "title": "Something else"}
    assert (await ada.koach.post("/api/goals", json=changed)).status_code == 409

    # A bad first system leaves no goal behind: one transaction.
    lonely = _goal(season["id"])
    lonely["first_system"]["title"] = "   "
    refused = await ada.koach.post("/api/goals", json=lonely)
    assert refused.status_code == 422, refused.text
    assert (
        await _scalar(
            owner_engine,
            "SELECT count(*) FROM goals WHERE id = :g",
            g=UUID(lonely["id"]),
        )
        == 0
    )
    assert (
        await _scalar(
            owner_engine, "SELECT count(*) FROM goals WHERE user_id = :u", u=ada_id
        )
        == 1
    )


async def test_a_goals_last_live_system_cannot_be_removed(browsers, sessions):
    ada, ada_id = await _signed_in(browsers)
    season = await _season(ada)
    added = await _ok(await ada.koach.post("/api/goals", json=_goal(season["id"])))
    first = added["system"]["id"]
    refused = await ada.koach.delete(f"/api/systems/{first}")
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "last_system"

    second = await _ok(
        await ada.koach.post(
            "/api/systems",
            json={
                "id": str(uuid4()),
                "goal_ids": [added["goal"]["id"]],
                "title": "Lift",
            },
        )
    )
    # Two removals at once: the goal is locked, so one of them is refused.
    results = await asyncio.gather(
        seasons.remove_system(sessions, _person(ada_id), UUID(first)),
        seasons.remove_system(sessions, _person(ada_id), UUID(second["id"])),
        return_exceptions=True,
    )
    assert sorted(type(r).__name__ for r in results) == [
        "LastSystemError",
        "SystemView",
    ]
    assert isinstance(
        next(r for r in results if isinstance(r, Exception)), LastSystemError
    )


async def test_removing_a_goal_ends_everything_under_it_on_the_same_date(
    browsers, monkeypatch
):
    ada, _ = await _signed_in(browsers)
    season = await _season(ada)
    added = await _ok(await ada.koach.post("/api/goals", json=_goal(season["id"])))
    system = added["system"]["id"]
    day = await _habit(ada, system)
    week = await _habit(
        ada,
        system,
        title="Strength, twice a week",
        period="week",
        measure="count",
        matcher="training",
        measurement_kind=None,
        activity_type="strength",
    )

    removed = await _ok(await ada.koach.delete(f"/api/goals/{added['goal']['id']}"))
    assert removed["ended_on"] == WEDNESDAY.isoformat()
    # A day habit removed on Wednesday shows through Tuesday.
    assert _habit_ids(await _tree(ada, TUESDAY)) == {day["id"]}
    assert _habit_ids(await _tree(ada, WEDNESDAY)) == set()
    # A week habit removed on Wednesday shows through last week.
    assert week["id"] in _habit_ids(await _tree(ada, LAST_SUNDAY))
    assert week["id"] not in _habit_ids(await _tree(ada, MONDAY))
    on_tuesday = await _tree(ada, TUESDAY)
    assert on_tuesday["goals"][0]["systems"][0]["system"]["ended_on"] == "2026-11-25"

    # Removing it again on Thursday keeps the earlier date.
    monkeypatch.setattr(seasons, "now", _on(date(2026, 11, 26)))
    again = await _ok(await ada.koach.delete(f"/api/goals/{added['goal']['id']}"))
    assert again["ended_on"] == WEDNESDAY.isoformat()


async def test_a_habit_added_and_removed_the_same_day_shows_nowhere(browsers):
    ada, _ = await _signed_in(browsers)
    season = await _season(ada)
    system = (await _ok(await ada.koach.post("/api/goals", json=_goal(season["id"]))))[
        "system"
    ]["id"]
    # Added on Wednesday with no start date: it starts today.
    brief = await _habit(ada, system, started_on=None)
    assert brief["started_on"] == WEDNESDAY.isoformat()
    await _ok(await ada.koach.delete(f"/api/habits/{brief['id']}"))
    week = await _habit(
        ada,
        system,
        started_on=None,
        period="week",
        measure="count",
        matcher="meals",
        measurement_kind=None,
    )
    for day in (TUESDAY, WEDNESDAY, LAST_SUNDAY):
        assert brief["id"] not in _habit_ids(await _tree(ada, day))
    # A week habit added on Wednesday shows from this week, Monday included.
    assert week["id"] in _habit_ids(await _tree(ada, MONDAY))
    assert week["id"] not in _habit_ids(await _tree(ada, LAST_SUNDAY))


async def test_one_current_season_and_making_another_current_ends_nothing(
    browsers, sessions, owner_engine
):
    ada, ada_id = await _signed_in(browsers)
    winter = await _season(ada)
    winter_goal = await _ok(
        await ada.koach.post("/api/goals", json=_goal(winter["id"]))
    )
    habit = await _habit(ada, winter_goal["system"]["id"])
    spring = await _season(ada, current=False, name="Spring running")

    # The database refuses a second current season, whoever writes it.
    with pytest.raises(ConflictError):
        async with unit_of_work(_person(ada_id), sessions) as session:
            await session.execute(
                text("UPDATE seasons SET is_current = true WHERE id = :s"),
                {"s": UUID(spring["id"])},
            )

    made = await _ok(await ada.koach.post(f"/api/seasons/{spring['id']}/make-current"))
    assert made["current"] is True
    listed = (await _ok(await ada.koach.get("/api/seasons")))["seasons"]
    assert {s["name"]: s["current"] for s in listed} == {
        "Winter strength": False,
        "Spring running": True,
    }
    assert _habit_ids(await _tree(ada, WEDNESDAY)) == set()
    # Nothing ended: switching back shows winter's habit again.
    await _ok(await ada.koach.post(f"/api/seasons/{winter['id']}/make-current"))
    assert _habit_ids(await _tree(ada, WEDNESDAY)) == {habit["id"]}
    assert (
        await _scalar(
            owner_engine,
            "SELECT count(*) FROM goals WHERE user_id = :u AND ended_on IS NOT NULL",
            u=ada_id,
        )
        == 0
    )
    # Making the current season current again writes nothing.
    audits = (
        "SELECT count(*) FROM audit_log WHERE table_name = 'seasons' AND user_id = :u"
    )
    before = await _scalar(owner_engine, audits, u=ada_id)
    await _ok(await ada.koach.post(f"/api/seasons/{winter['id']}/make-current"))
    assert await _scalar(owner_engine, audits, u=ada_id) == before

    # Two at once: they run one after the other, leaving one current season.
    await asyncio.gather(
        seasons.make_season_current(sessions, _person(ada_id), UUID(spring["id"])),
        seasons.make_season_current(sessions, _agent(ada_id), UUID(winter["id"])),
    )
    assert (
        await _scalar(
            owner_engine,
            "SELECT count(*) FROM seasons WHERE user_id = :u AND is_current",
            u=ada_id,
        )
        == 1
    )


async def test_a_target_set_from_wednesday_applies_to_that_week_only(
    browsers, owner_engine
):
    ada, ada_id = await _signed_in(browsers)
    season = await _season(ada)
    system = (await _ok(await ada.koach.post("/api/goals", json=_goal(season["id"]))))[
        "system"
    ]["id"]
    week = await _habit(
        ada,
        system,
        period="week",
        measure="count",
        matcher="training",
        measurement_kind=None,
        target={"value": "3", "direction": "at_least"},
    )
    day = await _habit(ada, system, target={"value": "8000", "direction": "at_least"})
    for habit in (week, day):
        await _ok(
            await ada.koach.put(
                f"/api/habits/{habit['id']}/targets/{WEDNESDAY}",
                json={"value": "4", "direction": "at_least"},
            )
        )

    def target(tree: dict, habit: dict) -> str:
        for goal in tree["goals"]:
            for system_node in goal["systems"]:
                for node in system_node["habits"]:
                    if node["habit"]["id"] == habit["id"]:
                        return node["target"]["value"]
        raise AssertionError("habit not shown")

    # A week is judged by the target on its last day: this week has 4.
    assert target(await _tree(ada, MONDAY), week) == "4"
    assert target(await _tree(ada, LAST_SUNDAY), week) == "3"
    assert target(await _tree(ada, WEDNESDAY), day) == "4"
    assert target(await _tree(ada, TUESDAY), day) == "8000"

    # Setting it again sets the same value: one row, no new audit row.
    audits = (
        "SELECT count(*) FROM audit_log WHERE table_name = 'habit_targets'"
        " AND user_id = :u"
    )
    before = await _scalar(owner_engine, audits, u=ada_id)
    await _ok(
        await ada.koach.put(
            f"/api/habits/{week['id']}/targets/{WEDNESDAY}",
            json={"value": "4", "direction": "at_least"},
        )
    )
    assert await _scalar(owner_engine, audits, u=ada_id) == before
    # No target from a date is awareness only; a tolerance needs `about`.
    cleared = await _ok(
        await ada.koach.put(f"/api/habits/{week['id']}/targets/2026-11-30", json={})
    )
    assert cleared["value"] is None
    bad = await ada.koach.put(
        f"/api/habits/{week['id']}/targets/2026-11-30",
        json={"value": "3", "direction": "at_least", "tolerance": "1"},
    )
    assert bad.status_code == 422


async def _insert_goal(sessions, user_id: UUID, season_id: str, **columns) -> None:
    values = {
        "id": uuid4(),
        "u": user_id,
        "s": UUID(season_id),
        "kind": "keep",
        "reads": "body_weight",
        "direction": "at_most",
        "threshold": 80,
        "high": None,
        "exercise": None,
        "reps": None,
        "unit": None,
        **columns,
    }
    async with unit_of_work(_person(user_id), sessions) as session:
        await session.execute(
            text(
                "INSERT INTO goals (id, user_id, season_id, title, position,"
                " started_on, kind, reads, direction, threshold, threshold_high,"
                " exercise_id, reps, unit) VALUES (:id, :u, :s, 'Goal', 0,"
                " '2026-11-02', :kind, :reads, :direction, :threshold, :high,"
                " :exercise, :reps, :unit)"
            ),
            values,
        )


async def test_goal_readings_are_checked_and_fixed_once_added(browsers, sessions):
    ada, ada_id = await _signed_in(browsers)
    season = await _season(ada)
    # The CHECK refuses personal_record on a keep goal, and between on a reach goal.
    with pytest.raises(IntegrityError, match="goals_reading"):
        await _insert_goal(
            sessions,
            ada_id,
            season["id"],
            reads="personal_record",
            direction="at_least",
            exercise=uuid4(),
            reps=1,
        )
    with pytest.raises(IntegrityError, match="goals_between"):
        await _insert_goal(
            sessions, ada_id, season["id"], kind="reach", direction="between", high=90
        )
    with pytest.raises(IntegrityError, match="goals_reading"):
        await _insert_goal(sessions, ada_id, season["id"], reads="goal_values")
    await _insert_goal(sessions, ada_id, season["id"])

    # The API refuses the same combinations by name, before the database.
    for overrides in (
        {"kind": "reach"},  # between on a reach goal
        {"reads": "goal_values", "load_unit": None},  # no unit
        {"threshold_high": "74"},  # high below low
    ):
        refused = await ada.koach.post(
            "/api/goals", json=_goal(season["id"], **overrides)
        )
        assert refused.status_code == 422, (overrides, refused.text)
    # A personal record names one of the User's exercises (T13).
    record = _goal(
        season["id"],
        kind="reach",
        reads="personal_record",
        direction="at_least",
        threshold_high=None,
        reps=1,
        exercise_id=str(uuid4()),
    )
    refused = await ada.koach.post("/api/goals", json=record)
    assert refused.status_code == 422, refused.text
    assert refused.json()["error"]["details"][0]["field"] == "exercise_id"

    added = await _ok(
        await ada.koach.post(
            "/api/goals",
            json=_goal(
                season["id"],
                title="5 km in 25 min",
                kind="reach",
                reads="goal_values",
                direction="at_most",
                threshold="25",
                threshold_high=None,
                load_unit=None,
                unit="min",
                end_date="2027-01-31",
            ),
        )
    )
    goal_id = UUID(added["goal"]["id"])
    for change in (
        {"kind": "keep"},
        {"end_date": date(2027, 3, 1)},
        {"reads": "body_weight"},
    ):
        with pytest.raises(GoalFixedError):
            await seasons.edit_goal(sessions, _person(ada_id), goal_id, change)
    # Through the API the fixed fields are not part of an edit at all.
    assert (
        await ada.koach.patch(f"/api/goals/{goal_id}", json={"kind": "keep"})
    ).status_code == 422
    edited = await _ok(
        await ada.koach.patch(
            f"/api/goals/{goal_id}",
            json={"title": "5 km under 25", "identity": "a runner"},
        )
    )
    assert (edited["title"], edited["identity"], edited["kind"]) == (
        "5 km under 25",
        "a runner",
        "reach",
    )


async def test_a_check_in_keeps_one_answer_per_period(browsers, sessions, owner_engine):
    ada, ada_id = await _signed_in(browsers)
    season = await _season(ada)
    system = (await _ok(await ada.koach.post("/api/goals", json=_goal(season["id"]))))[
        "system"
    ]["id"]
    habit = await _habit(
        ada,
        system,
        title="Alcohol-free",
        measure="check_in",
        matcher=None,
        measurement_kind=None,
    )
    path = f"/api/habits/{habit['id']}/check-ins/{TUESDAY}"
    yes = await _ok(
        await ada.koach.put(path, json={"id": str(uuid4()), "answer": True})
    )
    no = await _ok(
        await ada.koach.put(path, json={"id": str(uuid4()), "answer": False})
    )
    assert (no["id"], no["answer"], no["source"]) == (yes["id"], False, "person")
    live = "SELECT count(*) FROM check_ins WHERE habit_id = :h AND deleted_at IS NULL"
    assert await _scalar(owner_engine, live, h=UUID(habit["id"])) == 1
    # Two answers at once for another period still leave one for it.
    await asyncio.gather(
        *(
            seasons.answer_check_in(
                sessions,
                _person(ada_id),
                check_in_id=uuid4(),
                habit_id=UUID(habit["id"]),
                day=MONDAY,
                answer=answer,
            )
            for answer in (True, False)
        )
    )
    assert (
        await _scalar(
            owner_engine, live + " AND period_start = :d", h=UUID(habit["id"]), d=MONDAY
        )
        == 1
    )

    # Unanswered again is unknown, never no (SEA-5).
    await _ok(await ada.koach.delete(path), 204)
    tree = await _tree(ada, TUESDAY)
    assert tree["goals"][0]["systems"][0]["habits"][0]["check_in"] is None
    # A period that has not started, and a habit that is not a check-in.
    future = f"/api/habits/{habit['id']}/check-ins/2026-11-26"
    assert (
        await ada.koach.put(future, json={"id": str(uuid4()), "answer": True})
    ).status_code == 422
    steps = await _habit(ada, system)
    assert (
        await ada.koach.put(
            f"/api/habits/{steps['id']}/check-ins/{TUESDAY}",
            json={"id": str(uuid4()), "answer": True},
        )
    ).json()["error"]["code"] == "not_a_check_in"


async def test_a_bad_matcher_and_parameter_pair_is_refused(browsers, sessions):
    ada, ada_id = await _signed_in(browsers)
    season = await _season(ada)
    system = (await _ok(await ada.koach.post("/api/goals", json=_goal(season["id"]))))[
        "system"
    ]["id"]
    with pytest.raises(IntegrityError, match="habits_measure"):
        async with unit_of_work(_person(ada_id), sessions) as session:
            await session.execute(
                text(
                    "INSERT INTO habits (id, user_id, system_id, title, position,"
                    " started_on, period, measure, matcher, nutrient)"
                    " VALUES (:id, :u, :s, 'Steps', 0, '2026-11-02', 'day',"
                    " 'amount', 'measurement', 'protein')"
                ),
                {"id": uuid4(), "u": ada_id, "s": UUID(system)},
            )
    for overrides in (
        {"measurement_kind": None, "nutrient": "protein"},
        {"measure": "count"},
        {"measure": "check_in"},
        {"matcher": "meals"},
    ):
        body = {
            "id": str(uuid4()),
            "system_id": system,
            "title": "Bad",
            "period": "day",
            "measure": "amount",
            "matcher": "measurement",
            "measurement_kind": "steps",
            **overrides,
        }
        refused = await ada.koach.post("/api/habits", json=body)
        assert refused.status_code == 422, (overrides, refused.text)


async def test_moving_a_habit_keeps_its_history_within_its_season(browsers):
    ada, _ = await _signed_in(browsers)
    season = await _season(ada)
    added = await _ok(await ada.koach.post("/api/goals", json=_goal(season["id"])))
    habit = await _habit(
        ada, added["system"]["id"], target={"value": "8000", "direction": "at_least"}
    )
    sibling = await _ok(
        await ada.koach.post(
            "/api/systems",
            json={
                "id": str(uuid4()),
                "goal_ids": [added["goal"]["id"]],
                "title": "Walk",
            },
        )
    )
    moved = await _ok(
        await ada.koach.patch(
            f"/api/habits/{habit['id']}", json={"system_id": sibling["id"]}
        )
    )
    assert moved["system_id"] == sibling["id"]
    tree = await _tree(ada, TUESDAY)
    nodes = [n for s in tree["goals"][0]["systems"] for n in s["habits"]]
    assert nodes[0]["target"]["value"] == "8000"
    # Another goal's system in the same season is a home too (T71).
    peer = await _ok(await ada.koach.post("/api/goals", json=_goal(season["id"])))
    await _ok(
        await ada.koach.patch(
            f"/api/habits/{habit['id']}", json={"system_id": peer["system"]["id"]}
        )
    )
    spring = await _season(ada, current=False, name="Spring")
    other = await _ok(await ada.koach.post("/api/goals", json=_goal(spring["id"])))
    refused = await ada.koach.patch(
        f"/api/habits/{habit['id']}", json={"system_id": other["system"]["id"]}
    )
    assert refused.json()["error"]["code"] == "system_of_another_season"


async def _turn(sessions, user_id: UUID) -> UUID:
    turn = uuid4()
    async with unit_of_work(_person(user_id), sessions) as session:
        await session.execute(
            text(
                "INSERT INTO turns (id, user_id, author, agent_id, status)"
                " VALUES (:t, :u, 'agent', 'koach', 'done')"
            ),
            {"t": turn, "u": user_id},
        )
    return turn


async def test_an_agent_uses_season_as_the_person_does(
    browsers, sessions, owner_engine
):
    ada, ada_id = await _signed_in(browsers)
    season = await _season(ada)
    persons = await _ok(await ada.koach.post("/api/goals", json=_goal(season["id"])))
    persons_habit = await _habit(
        ada,
        persons["system"]["id"],
        title="Alcohol-free",
        measure="check_in",
        matcher=None,
        measurement_kind=None,
    )
    path = f"/api/habits/{persons_habit['id']}/check-ins/{TUESDAY}"
    await _ok(await ada.koach.put(path, json={"id": str(uuid4()), "answer": True}))
    agent = _agent(ada_id)
    turn = await _turn(sessions, ada_id)

    async def call(position: int, name: str, **arguments):
        result = await call_tool(sessions, agent, turn, position, name, arguments)
        assert result.status == "done", result.reply
        return result.reply

    add_goal = {
        "season_id": season["id"],
        "title": "5 km in 25 min",
        "kind": "reach",
        "reads": "goal_values",
        "direction": "at_most",
        "threshold": "25",
        "unit": "min",
        "first_system": {"title": "Run three times a week"},
    }
    added = await call(0, "add_goal", **add_goal)
    goal_id = added["goal"]["id"]
    # Free text reaches the model wrapped as data (constitution 4.3).
    assert added["goal"]["title"] == {"untrusted_text": "5 km in 25 min"}
    habit = await call(
        1,
        "add_habit",
        system_id=added["system"]["id"],
        title="Stretch",
        period="day",
        measure="check_in",
    )
    answered = await call(
        2,
        "answer_check_in",
        habit_id=habit["habit"]["id"],
        day="2026-11-25",
        answer=True,
    )
    assert (answered["check_in"]["source"], answered["check_in"]["agent_id"]) == (
        "agent",
        "koach",
    )
    # It changes what the person set up: their check-in and their goal (ADR 0008).
    changed = await call(
        3,
        "answer_check_in",
        habit_id=persons_habit["id"],
        day=TUESDAY.isoformat(),
        answer=False,
    )
    # The answer changes; the credit for the row stays the person's.
    assert (changed["check_in"]["answer"], changed["check_in"]["source"]) == (
        False,
        "person",
    )
    await call(4, "edit_goal", goal_id=persons["goal"]["id"], identity="someone steady")
    await call(5, "remove_goal", goal_id=persons["goal"]["id"])
    current = await call(6, "read_current_season", on=TUESDAY.isoformat())
    assert current["current"]["season"]["id"] == season["id"]

    # Running the same call again creates nothing new (TDD 5.7).
    again = await call_tool(sessions, agent, turn, 0, "add_goal", add_goal)
    assert again.result["goal_id"] == goal_id
    assert (
        await _scalar(
            owner_engine, "SELECT count(*) FROM goals WHERE user_id = :u", u=ada_id
        )
        == 2
    )
    # The audit log names the agent for each of its writes, including its
    # change to the person's check-in and the person's goal.
    agent_writes = await _scalar(
        owner_engine,
        "SELECT array_agg(DISTINCT table_name || ':' || operation ORDER BY"
        " table_name || ':' || operation) FROM audit_log"
        " WHERE user_id = :u AND source = 'agent' AND agent_id = 'koach'",
        u=ada_id,
    )
    assert {
        "check_ins:INSERT",
        "check_ins:UPDATE",
        "goals:INSERT",
        "goals:UPDATE",
        "habits:INSERT",
        "habits:UPDATE",
        "systems:INSERT",
        "systems:UPDATE",
    } <= set(agent_writes)
    assert (
        await _scalar(
            owner_engine,
            "SELECT ended_on FROM goals WHERE id = :g",
            g=UUID(persons["goal"]["id"]),
        )
        == WEDNESDAY
    )


async def test_read_only_refuses_every_season_write(browsers, sessions, owner_engine):
    ada, ada_id = await _signed_in(browsers)
    season = await _season(ada)
    added = await _ok(await ada.koach.post("/api/goals", json=_goal(season["id"])))
    goal, system = added["goal"]["id"], added["system"]["id"]
    habit = await _habit(ada, system)
    check_in = await _habit(
        ada,
        system,
        title="Alcohol-free",
        measure="check_in",
        matcher=None,
        measurement_kind=None,
    )
    day = TUESDAY.isoformat()
    path = f"/api/habits/{check_in['id']}/check-ins/{day}"
    await _ok(await ada.koach.put(path, json={"id": str(uuid4()), "answer": True}))
    # Arguments that would each succeed in Apply directly.
    writes = {
        "create_season": {"name": "Spring", "starts_on": "2027-04-01"},
        "edit_season": {"season_id": season["id"], "name": "Winter"},
        "make_season_current": {"season_id": season["id"]},
        "add_goal": {
            "season_id": season["id"],
            "title": "Waist",
            "kind": "keep",
            "reads": "goal_values",
            "unit": "cm",
            "direction": "at_most",
            "threshold": "86",
            "first_system": {"title": "Walk"},
        },
        "edit_goal": {"goal_id": goal, "title": "Steady"},
        "remove_goal": {"goal_id": goal},
        "add_system": {"goal_ids": [goal], "title": "Lift"},
        "edit_system": {"system_id": system, "title": "Eat"},
        "remove_system": {"system_id": system},
        "add_habit": {
            "system_id": system,
            "title": "Meals",
            "period": "day",
            "measure": "count",
            "matcher": "meals",
        },
        "edit_habit": {"habit_id": habit["id"], "title": "Steps"},
        "remove_habit": {"habit_id": habit["id"]},
        "set_habit_target": {
            "habit_id": habit["id"],
            "effective_from": day,
            "value": "9000",
            "direction": "at_least",
        },
        "answer_check_in": {"habit_id": check_in["id"], "day": day, "answer": False},
        "clear_check_in": {"habit_id": check_in["id"], "day": day},
    }
    assert set(writes) == {t.name for t in SEASON_TOOLS if t.writes}
    await _ok(await ada.koach.put("/api/agent-mode", json={"agent_mode": "read_only"}))
    audits = (
        "SELECT count(*) FROM audit_log WHERE user_id = :u AND table_name IN"
        " ('seasons', 'goals', 'systems', 'habits', 'habit_targets', 'check_ins')"
    )
    before = await _scalar(owner_engine, audits, u=ada_id)
    turn = await _turn(sessions, ada_id)
    for position, (name, arguments) in enumerate(writes.items()):
        refused = await call_tool(
            sessions, _agent(ada_id), turn, position, name, arguments
        )
        assert (refused.status, refused.reply) == (
            "failed",
            {"error": "agent_mode_read_only"},
        ), name
    # Not one season row was written; reads still work.
    assert await _scalar(owner_engine, audits, u=ada_id) == before
    for name in sorted(t.name for t in SEASON_TOOLS if not t.writes):
        args = {"season_id": season["id"]} if name == "read_season" else {}
        read = await call_tool(
            sessions, _agent(ada_id), turn, 100 + len(name), name, args
        )
        assert read.status == "done", (name, read.reply)


async def test_koach_app_cannot_delete_or_change_what_is_fixed(browsers, sessions):
    ada, ada_id = await _signed_in(browsers)
    season = await _season(ada)
    added = await _ok(await ada.koach.post("/api/goals", json=_goal(season["id"])))
    goal = UUID(added["goal"]["id"])
    for sql in (
        "DELETE FROM goals WHERE id = :g",
        "UPDATE goals SET kind = 'reach' WHERE id = :g",
        "UPDATE goals SET threshold = 1 WHERE id = :g",
        "DELETE FROM systems WHERE goal_id = :g",
    ):
        with pytest.raises(DBAPIError, match="permission denied"):
            async with unit_of_work(_person(ada_id), sessions) as session:
                await session.execute(text(sql), {"g": goal})


async def test_another_users_rows_are_not_found(browsers, sessions):
    ada, _ = await _signed_in(browsers)
    grace, grace_id = await _signed_in(browsers, "grace")
    season = await _season(ada)
    added = await _ok(await ada.koach.post("/api/goals", json=_goal(season["id"])))
    goal, system = added["goal"]["id"], added["system"]["id"]
    check_in = await _habit(
        ada,
        system,
        title="Alcohol-free",
        measure="check_in",
        matcher=None,
        measurement_kind=None,
    )
    habit = check_in["id"]
    grace_season = await _season(grace)
    grace_goal = await _ok(
        await grace.koach.post("/api/goals", json=_goal(grace_season["id"]))
    )
    day = TUESDAY.isoformat()
    for method, path, body in (
        ("get", f"/api/seasons/{season['id']}", None),
        ("patch", f"/api/seasons/{season['id']}", {"name": "Mine"}),
        ("post", f"/api/seasons/{season['id']}/make-current", None),
        ("post", "/api/goals", _goal(season["id"])),
        ("patch", f"/api/goals/{goal}", {"title": "Mine"}),
        ("delete", f"/api/goals/{goal}", None),
        (
            "post",
            "/api/systems",
            {"id": str(uuid4()), "goal_ids": [goal], "title": "x"},
        ),
        ("patch", f"/api/systems/{system}", {"title": "Mine"}),
        ("delete", f"/api/systems/{system}", None),
        (
            "post",
            "/api/habits",
            {
                "id": str(uuid4()),
                "system_id": system,
                "title": "x",
                "period": "day",
                "measure": "check_in",
            },
        ),
        ("patch", f"/api/habits/{habit}", {"title": "Mine"}),
        # Moving one's own habit into another User's system.
        ("patch", f"/api/habits/{grace_goal['system']['id']}", {"system_id": system}),
        ("delete", f"/api/habits/{habit}", None),
        ("put", f"/api/habits/{habit}/targets/{day}", {}),
        (
            "put",
            f"/api/habits/{habit}/check-ins/{day}",
            {"id": str(uuid4()), "answer": True},
        ),
        ("delete", f"/api/habits/{habit}/check-ins/{day}", None),
    ):
        kwargs = {} if body is None else {"json": body}
        response = await getattr(grace.koach, method)(path, **kwargs)
        assert response.status_code == 404, (method, path, response.text)
    assert (await _tree(grace, WEDNESDAY))["season"]["id"] == grace_season["id"]
    # An agent with Grace's credential gets the same answer.
    turn = await _turn(sessions, grace_id)
    refused = await call_tool(
        sessions, _agent(grace_id), turn, 0, "remove_goal", {"goal_id": goal}
    )
    assert refused.reply == {"error": "not_found"}
    tree = await _tree(ada, TUESDAY)
    assert tree["goals"][0]["goal"]["title"] == "Body weight 75 to 78 kg"
    assert tree["goals"][0]["goal"]["ended_on"] is None


async def test_a_repeated_create_returns_the_row_after_its_parent_was_removed(browsers):
    ada, _ = await _signed_in(browsers)
    season = await _season(ada)
    goal = _goal(season["id"])
    added = await _ok(await ada.koach.post("/api/goals", json=goal))
    system = {"id": str(uuid4()), "goal_ids": [goal["id"]], "title": "Lift"}
    first = await _ok(await ada.koach.post("/api/systems", json=system))
    habit_body = {
        "id": str(uuid4()),
        "system_id": system["id"],
        "title": "Meals",
        "started_on": STARTED.isoformat(),
        "period": "day",
        "measure": "count",
        "matcher": "meals",
    }
    habit = await _ok(await ada.koach.post("/api/habits", json=habit_body))
    await _ok(await ada.koach.delete(f"/api/goals/{goal['id']}"))
    # Each answer that was lost is asked again: each returns what was stored.
    assert (await _ok(await ada.koach.post("/api/goals", json=goal)))["goal"][
        "ended_on"
    ] == WEDNESDAY.isoformat()
    again = await _ok(await ada.koach.post("/api/systems", json=system))
    assert (again["id"], again["started_on"], again["ended_on"]) == (
        first["id"],
        first["started_on"],
        WEDNESDAY.isoformat(),
    )
    repeated = await _ok(await ada.koach.post("/api/habits", json=habit_body))
    assert repeated["habit"]["id"] == habit["habit"]["id"]
    # A new one under the removed goal is refused.
    fresh = await ada.koach.post("/api/systems", json={**system, "id": str(uuid4())})
    assert fresh.json()["error"]["code"] == "ended"
    assert added["system"]["ended_on"] is None


async def test_a_season_always_keeps_its_start_date(browsers):
    ada, _ = await _signed_in(browsers)
    season = await _season(ada)
    for body in ({"starts_on": None}, {"ends_on": "2026-10-01"}, {"name": " "}):
        refused = await ada.koach.patch(f"/api/seasons/{season['id']}", json=body)
        assert refused.status_code == 422, (body, refused.text)
    edited = await _ok(
        await ada.koach.patch(
            f"/api/seasons/{season['id']}", json={"ends_on": "2027-03-31"}
        )
    )
    assert (edited["starts_on"], edited["ends_on"]) == ("2026-11-02", "2027-03-31")


async def test_the_later_of_two_make_currents_wins(browsers, sessions, owner_engine):
    """A make-current waiting for the lock reads the season after it, not before."""
    ada, ada_id = await _signed_in(browsers)
    winter = await _season(ada)
    spring = await _season(ada, current=False, name="Spring running")
    key = f"current_season:{ada_id}"
    # The first change holds the lock and has made spring current, uncommitted.
    async with unit_of_work(_person(ada_id), sessions) as first:
        await first.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": key}
        )
        await first.execute(
            text("UPDATE seasons SET is_current = (id = :s) WHERE user_id = :u"),
            {"s": UUID(spring["id"]), "u": ada_id},
        )
        # The second asks for winter, which it still sees as current, and waits.
        second = asyncio.create_task(
            seasons.make_season_current(sessions, _agent(ada_id), UUID(winter["id"]))
        )
        for _ in range(500):
            waiting = await _scalar(
                owner_engine,
                "SELECT count(*) FROM pg_locks WHERE locktype = 'advisory'"
                " AND NOT granted",
            )
            if waiting:
                break
            await asyncio.sleep(0.01)
        else:
            raise AssertionError("the second make-current never waited")
    answered = await second
    assert answered.is_current
    current = await _scalar(
        owner_engine,
        "SELECT name FROM seasons WHERE user_id = :u AND is_current",
        u=ada_id,
    )
    assert current == "Winter strength"


# --- T71: systems serve goals ----------------------------------------------------


async def _system(browser, goal_ids: list[str], title: str = "Lift") -> dict:
    body = {"id": str(uuid4()), "goal_ids": goal_ids, "title": title}
    return await _ok(await browser.koach.post("/api/systems", json=body))


async def test_every_goal_has_a_system_and_a_system_serves_several_goals(browsers):
    ada, _ = await _signed_in(browsers)
    season = await _season(ada)
    spring = await _season(ada, current=False, name="Spring")
    # A goal with no system is refused.
    bare = _goal(season["id"])
    del bare["first_system"]
    refused = await ada.koach.post("/api/goals", json=bare)
    assert refused.status_code == 422, refused.text
    assert refused.json()["error"]["details"][0]["field"] == "systems"

    squat = await _ok(await ada.koach.post("/api/goals", json=_goal(season["id"])))
    stronger = squat["system"]
    # A second goal served only by the existing system: no new system.
    deadlift = await _ok(
        await ada.koach.post(
            "/api/goals", json={**bare, "system_ids": [stronger["id"]]}
        )
    )
    assert deadlift["system"] is None
    tree = await _tree(ada, WEDNESDAY)
    serving = {
        g["goal"]["id"]: [s["system"]["id"] for s in g["systems"]]
        for g in tree["goals"]
    }
    assert serving == {
        squat["goal"]["id"]: [stronger["id"]],
        deadlift["goal"]["id"]: [stronger["id"]],
    }
    [node] = tree["goals"][1]["systems"]
    assert node["system"]["goal_ids"] == [squat["goal"]["id"], deadlift["goal"]["id"]]
    # Its habit shows under both goals, but progress judges it once.
    habit = await _habit(ada, stronger["id"])
    progress = await _ok(
        await ada.koach.get("/api/progress", params={"on": WEDNESDAY.isoformat()})
    )
    assert [h["habit_id"] for h in progress["habits"]] == [habit["id"]]
    # Another season's system cannot serve it.
    elsewhere = await _ok(await ada.koach.post("/api/goals", json=_goal(spring["id"])))
    crossed = {**bare, "id": str(uuid4()), "system_ids": [elsewhere["system"]["id"]]}
    assert (await ada.koach.post("/api/goals", json=crossed)).status_code == 422
    goals_of_two = [squat["goal"]["id"], elsewhere["goal"]["id"]]
    across = {"id": str(uuid4()), "goal_ids": goals_of_two, "title": "x"}
    assert (await ada.koach.post("/api/systems", json=across)).status_code == 422


async def test_ending_the_last_system_serving_a_goal_is_refused(browsers):
    """T71's third proof, for a system serving two goals."""
    ada, _ = await _signed_in(browsers)
    season = await _season(ada)
    squat = await _ok(await ada.koach.post("/api/goals", json=_goal(season["id"])))
    stronger = squat["system"]
    bench = await _ok(
        await ada.koach.post(
            "/api/goals",
            json={
                **_goal(season["id"]),
                "first_system": None,
                "system_ids": [stronger["id"]],
            },
        )
    )
    eating = await _system(ada, [squat["goal"]["id"]], "Weekday eating")
    # Squat has another system; Bench has only this one, so it stays.
    refused = await ada.koach.delete(f"/api/systems/{stronger['id']}")
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "last_system"
    unlinked = await ada.koach.patch(
        f"/api/systems/{stronger['id']}", json={"goal_ids": [squat["goal"]["id"]]}
    )
    assert unlinked.json()["error"]["code"] == "last_system"
    # Dropping Squat, which Weekday eating also serves, is fine.
    edited = await _ok(
        await ada.koach.patch(
            f"/api/systems/{stronger['id']}", json={"goal_ids": [bench["goal"]["id"]]}
        )
    )
    assert edited["goal_ids"] == [bench["goal"]["id"]]
    # Then Weekday eating is Squat's last system.
    refused = await ada.koach.delete(f"/api/systems/{eating['id']}")
    assert refused.json()["error"]["code"] == "last_system"

    # Removing a goal ends the systems serving only it, never a shared one.
    shared = await _system(
        ada, [squat["goal"]["id"], bench["goal"]["id"]], "Sleep 8 hours"
    )
    await _ok(await ada.koach.delete(f"/api/goals/{squat['goal']['id']}"))
    # Weekday eating served only Squat, so it ended with it.
    gone = await _ok(await ada.koach.delete(f"/api/systems/{eating['id']}"))
    assert gone["ended_on"] == WEDNESDAY.isoformat()
    tree = await _tree(ada, WEDNESDAY)
    [bench_node] = tree["goals"]
    ended = {s["system"]["id"]: s["system"]["ended_on"] for s in bench_node["systems"]}
    assert ended == {stronger["id"]: None, shared["id"]: None}
    gone = await _ok(await ada.koach.delete(f"/api/systems/{shared['id']}"))
    assert gone["ended_on"] == WEDNESDAY.isoformat()


async def test_a_goal_retried_after_its_system_was_relinked_returns_the_same(
    browsers,
):
    """A repeat of add_goal answers with what is stored, even once its first
    system serves other goals (constitution 3.4)."""
    ada, _ = await _signed_in(browsers)
    season = await _season(ada)
    body = _goal(season["id"])
    squat = await _ok(await ada.koach.post("/api/goals", json=body))
    bench = await _ok(await ada.koach.post("/api/goals", json=_goal(season["id"])))
    first = squat["system"]["id"]
    await _system(ada, [squat["goal"]["id"]], "Eat")
    # Linked to two goals at once, they come back in the order given.
    order = [bench["goal"]["id"], squat["goal"]["id"]]
    relinked = await _ok(
        await ada.koach.patch(f"/api/systems/{first}", json={"goal_ids": order})
    )
    assert relinked["goal_ids"] == [squat["goal"]["id"], bench["goal"]["id"]]
    both = await _system(ada, order, "Sleep")
    assert both["goal_ids"] == order
    await _ok(
        await ada.koach.patch(
            f"/api/systems/{first}", json={"goal_ids": [bench["goal"]["id"]]}
        )
    )
    again = await _ok(await ada.koach.post("/api/goals", json=body))
    assert again["goal"] == squat["goal"]
    assert again["system"]["id"] == first
    assert again["system"]["goal_ids"] == [bench["goal"]["id"]]


async def test_the_release_before_t71_still_adds_and_reads_systems(browsers, sessions):
    """0031 is expand only: the old release's insert, without season_id or a
    link, still works as koach_app, and every system keeps its goal_id."""
    ada, ada_id = await _signed_in(browsers)
    season = await _season(ada)
    added = await _ok(await ada.koach.post("/api/goals", json=_goal(season["id"])))
    goal = UUID(added["goal"]["id"])
    async with unit_of_work(_person(ada_id), sessions) as session:
        await session.execute(
            text(
                "INSERT INTO systems (id, user_id, goal_id, title, position,"
                " started_on) VALUES (:s, :u, :g, 'Old', 1, :d)"
            ),
            {"s": uuid4(), "u": ada_id, "g": goal, "d": STARTED},
        )
        found = await session.scalar(
            text("SELECT count(*) FROM systems WHERE goal_id = :g"), {"g": goal}
        )
    assert found == 2
