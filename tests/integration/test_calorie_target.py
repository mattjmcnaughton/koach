"""The rest of the profile, the calorie calculations and Adopt (T44, R2 TDD 5.1).

Signs in through the real Keycloak, as tests/integration/test_seasons.py does,
and drives agents through the tool catalog with an agent actor. The clock is
`koach.services.seasons.now`, set to the day each test needs; the profile's
zone is America/New_York. Expected values are worked out by hand in TDD 5.1.
"""

from datetime import UTC, date, datetime
from uuid import UUID, uuid4

import pytest

from koach.services import seasons
from koach.services.tools import call_tool
from tests.integration import test_auth
from tests.integration.test_seasons import _agent, _ok, _signed_in, _turn

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions

pytestmark = pytest.mark.anyio

STARTED = date(2026, 11, 2)
TUESDAY, WEDNESDAY = date(2026, 12, 1), date(2026, 12, 2)

# The table's first row: male, 35, 180 cm, 80 kg, moderately active, -500.
PROFILE = {
    "birth_date": "1991-06-15",
    "sex": "male",
    "height": {"value": "180", "unit": "cm"},
    "activity_level": "moderately_active",
    "calorie_aim": -500,
}


def _on(day: date):
    """A clock reading 12:00 in New York on `day`."""
    return lambda: datetime(day.year, day.month, day.day, 17, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _wednesday(monkeypatch):
    monkeypatch.setattr(seasons, "now", _on(WEDNESDAY))


async def _weigh_in(browser, day: date, kg: str, at: str | None = None) -> None:
    body = {
        "id": str(uuid4()),
        "kind": "body_weight",
        "local_date": day.isoformat(),
        "local_time": at,
        "value": {"value": kg, "unit": "kg"},
    }
    await _ok(await browser.koach.post("/api/measurements", json=body))


async def _calorie_habit(browser, target: dict | None = None, **overrides) -> str:
    """A current season with a day habit summing calories; its ID."""
    season = await _ok(
        await browser.koach.post(
            "/api/seasons",
            json={
                "id": str(uuid4()),
                "name": "Winter cut",
                "starts_on": STARTED.isoformat(),
                "current": True,
            },
        )
    )
    added = await _ok(
        await browser.koach.post(
            "/api/goals",
            json={
                "id": str(uuid4()),
                "season_id": season["id"],
                "title": "Body weight 75 to 78 kg",
                "started_on": STARTED.isoformat(),
                "kind": "keep",
                "reads": "body_weight",
                "direction": "between",
                "threshold": "75",
                "threshold_high": "78",
                "load_unit": "kg",
                "first_system": {"id": str(uuid4()), "title": "Weekday eating"},
            },
        )
    )
    return await _habit(browser, added["system"]["id"], target, **overrides)


async def _habit(browser, system_id: str, target: dict | None, **overrides) -> str:
    body = {
        "id": str(uuid4()),
        "system_id": system_id,
        "title": "Calories",
        "started_on": STARTED.isoformat(),
        "period": "day",
        "measure": "amount",
        "matcher": "nutrient",
        "nutrient": "calories",
        "target": target,
        **overrides,
    }
    return (await _ok(await browser.koach.post("/api/habits", json=body)))["habit"][
        "id"
    ]


async def _target_on(browser, habit_id: str, day: date) -> dict | None:
    tree = (
        await _ok(
            await browser.koach.get(
                "/api/seasons/current", params={"on": day.isoformat()}
            )
        )
    )["current"]
    for goal in tree["goals"]:
        for system in goal["systems"]:
            for node in system["habits"]:
                if node["habit"]["id"] == habit_id:
                    return node["target"]
    raise AssertionError(f"habit {habit_id} not shown on {day}")


def _rule(target: dict | None) -> tuple | None:
    if target is None:
        return None
    return (target["value"], target["direction"], target["tolerance"])


async def test_you_shows_the_calculation_with_each_input_and_step(browsers):
    ada, _ = await _signed_in(browsers)
    await _ok(await ada.koach.patch("/api/profile", json=PROFILE))
    await _weigh_in(ada, TUESDAY, "81")
    # The latest by date and time: the evening weigh-in after the morning one,
    # and an untimed one after both, as the log orders them (LOG-5).
    await _weigh_in(ada, WEDNESDAY, "80.6", "07:00")
    await _weigh_in(ada, WEDNESDAY, "79", "21:00")
    await _weigh_in(ada, WEDNESDAY, "79.5")
    # Of two untimed weigh-ins, the one recorded later.
    await _weigh_in(ada, WEDNESDAY, "80")
    # A later date is not yet the latest.
    await _weigh_in(ada, date(2026, 12, 3), "70")

    found = await _ok(await ada.koach.get("/api/calorie-target"))
    assert found["inputs"] == {
        "today": "2026-12-02",
        "birth_date": "1991-06-15",
        "age": 35,
        "sex": "male",
        "height_cm": "180",
        "activity_level": "moderately_active",
        "activity_factor": "1.55",
        "weight_kg": "80",
        "weight_on": "2026-12-02",
        "weight_estimated": False,
        "calorie_aim": -500,
    }
    assert found["missing"] == []
    # 800 + 1125 − 175 + 5 = 1,755; × 1.55 = 2,720.25 → 2,700; − 500 = 2,200.
    assert (
        found["resting_kcal"],
        found["maintenance_exact_kcal"],
        found["maintenance_kcal"],
        found["target_kcal"],
        found["estimated"],
    ) == ("1755", "2720.25", 2700, 2200, False)

    # Without a calorie aim only maintenance shows; null clears the aim.
    await _ok(await ada.koach.patch("/api/profile", json={"calorie_aim": None}))
    found = await _ok(await ada.koach.get("/api/calorie-target"))
    assert (found["maintenance_kcal"], found["target_kcal"]) == (2700, None)


async def test_a_missing_input_is_named_and_nothing_is_estimated(browsers):
    ada, _ = await _signed_in(browsers)
    # No weigh-in ever, and no sex: no averaged formula stands in.
    await _ok(await ada.koach.patch("/api/profile", json={**PROFILE, "sex": None}))
    found = await _ok(await ada.koach.get("/api/calorie-target"))
    assert found["missing"] == [
        {"input": "weight", "line": "A weight is needed"},
        {"input": "sex", "line": "Sex is needed for this estimate"},
    ]
    assert (found["resting_kcal"], found["maintenance_kcal"], found["target_kcal"]) == (
        None,
        None,
        None,
    )
    # Known inputs still show.
    assert (found["inputs"]["age"], found["inputs"]["weight_kg"]) == (35, None)


async def test_an_estimated_weigh_in_marks_the_result(browsers, sessions):
    ada, ada_id = await _signed_in(browsers)
    await _ok(await ada.koach.patch("/api/profile", json=PROFILE))
    estimate = await call_tool(
        sessions, _agent(ada_id), await _turn(sessions, ada_id), 0, "record_entry",
        {"kind": "body_weight", "local_date": WEDNESDAY.isoformat(),
         "value": "80", "unit": "kg", "estimated": True},
    )  # fmt: skip
    assert estimate.status == "done", estimate.reply
    found = await _ok(await ada.koach.get("/api/calorie-target"))
    assert found["inputs"]["weight_estimated"] is True
    assert (found["maintenance_kcal"], found["target_kcal"], found["estimated"]) == (
        2700,
        2200,
        True,
    )


async def test_the_profiles_calorie_inputs_are_checked_and_kept_exact(
    browsers, owner_engine
):
    ada, ada_id = await _signed_in(browsers)
    # 5 ft 11 in is 71 in, 180.34 cm exactly; the units are untouched.
    changed = await _ok(
        await ada.koach.patch(
            "/api/profile", json={"height": {"value": "71", "unit": "in"}}
        )
    )
    assert (changed["height_cm"], changed["units"]) == ("180.34", "us")
    assert (await ada.me()).json()["profile"]["height_cm"] == "180.34"
    for body in (
        {"sex": "other"},
        {"activity_level": "athlete"},
        {"calorie_aim": 2001},
        {"calorie_aim": -2001},
        {"height": {"value": "0", "unit": "cm"}},
        {"height": {"value": "300", "unit": "cm"}},
        {"height": {"value": "118.2", "unit": "in"}},  # 300.228 cm
        {"birth_date": WEDNESDAY.isoformat()},  # today is not before today
        {"home_location": "Boston"},  # not in R2 (Q5 default)
    ):
        refused = await ada.koach.patch("/api/profile", json=body)
        assert refused.status_code == 422, body
        assert refused.json()["error"]["code"] == "validation_failed"
    assert (
        await _ok(
            await ada.koach.patch("/api/profile", json={"birth_date": "2026-12-01"})
        )
    )["birth_date"] == "2026-12-01"

    audited = (
        "SELECT count(*) FROM audit_log WHERE user_id = :u AND table_name = 'profiles'"
    )
    await _ok(await ada.koach.patch("/api/profile", json=PROFILE))
    before = await _scalar(owner_engine, audited, u=ada_id)
    # Setting the same values again writes nothing; 180.000 cm is 180 cm.
    again = {**PROFILE, "height": {"value": "180.000", "unit": "cm"}}
    await _ok(await ada.koach.patch("/api/profile", json=again))
    assert await _scalar(owner_engine, audited, u=ada_id) == before
    # A field left out keeps its value; null keeps the zone and units but
    # clears a calorie input.
    kept = await _ok(
        await ada.koach.patch(
            "/api/profile", json={"time_zone": None, "units": None, "sex": None}
        )
    )
    assert (
        kept["sex"],
        kept["activity_level"],
        kept["time_zone"],
        kept["units"],
    ) == (None, "moderately_active", "America/New_York", "us")


async def test_adopting_sets_the_habit_from_today_and_again_sets_the_same_row(
    browsers, owner_engine, monkeypatch
):
    ada, ada_id = await _signed_in(browsers)
    habit = await _calorie_habit(ada, {"value": "2400", "direction": "at_most"})
    await _ok(await ada.koach.patch("/api/profile", json=PROFILE))
    await _weigh_in(ada, STARTED, "80")
    listed = await _ok(await ada.koach.get("/api/calorie-target"))
    assert [h["habit_id"] for h in listed["habits"]] == [habit]

    adopted = await _ok(
        await ada.koach.post("/api/calorie-target/adopt", json={"habit_id": habit})
    )
    # The direction in force is kept.
    assert adopted["target"] == {
        "habit_id": habit,
        "effective_from": "2026-12-02",
        "value": "2200",
        "direction": "at_most",
        "tolerance": None,
    }
    assert adopted["calorie_target"]["target_kcal"] == 2200
    assert _rule(await _target_on(ada, habit, WEDNESDAY)) == ("2200", "at_most", None)
    # 1 Dec still reads the earlier target.
    assert _rule(await _target_on(ada, habit, TUESDAY)) == ("2400", "at_most", None)

    targets = "SELECT count(*) FROM habit_targets WHERE habit_id = :h"
    audited = (
        "SELECT count(*) FROM audit_log WHERE user_id = :u"
        " AND table_name = 'habit_targets'"
    )
    rows, audits = (
        await _scalar(owner_engine, targets, h=UUID(habit)),
        await _scalar(owner_engine, audited, u=ada_id),
    )
    again = await _ok(
        await ada.koach.post("/api/calorie-target/adopt", json={"habit_id": habit})
    )
    assert again["target"] == adopted["target"]
    assert await _scalar(owner_engine, targets, h=UUID(habit)) == rows == 2
    assert await _scalar(owner_engine, audited, u=ada_id) == audits

    # A changed aim adopted the same day updates that day's one row.
    await _ok(await ada.koach.patch("/api/profile", json={"calorie_aim": -333}))
    changed = await _ok(
        await ada.koach.post("/api/calorie-target/adopt", json={"habit_id": habit})
    )
    assert changed["target"]["value"] == "2350"
    assert await _scalar(owner_engine, targets, h=UUID(habit)) == 2


async def test_with_no_target_in_force_adopting_sets_about_150(browsers):
    ada, _ = await _signed_in(browsers)
    habit = await _calorie_habit(ada)
    await _ok(await ada.koach.patch("/api/profile", json=PROFILE))
    await _weigh_in(ada, WEDNESDAY, "80")
    adopted = await _ok(
        await ada.koach.post("/api/calorie-target/adopt", json={"habit_id": habit})
    )
    assert _rule(adopted["target"]) == ("2200", "about", "150")


async def test_over_an_awareness_only_target_adopting_sets_about_150(browsers):
    ada, _ = await _signed_in(browsers)
    habit = await _calorie_habit(ada, {"value": "2400", "direction": "at_most"})
    # From Tuesday the habit has no target: awareness only (SEA-4).
    await _ok(await ada.koach.put(f"/api/habits/{habit}/targets/2026-12-01", json={}))
    await _ok(await ada.koach.patch("/api/profile", json=PROFILE))
    await _weigh_in(ada, WEDNESDAY, "80")
    adopted = await _ok(
        await ada.koach.post("/api/calorie-target/adopt", json={"habit_id": habit})
    )
    assert _rule(adopted["target"]) == ("2200", "about", "150")
    # The reply's view is read after the write.
    assert _rule(adopted["calorie_target"]["habits"][0]["target"]) == (
        "2200",
        "about",
        "150",
    )


async def test_an_about_target_keeps_its_own_tolerance(browsers):
    ada, _ = await _signed_in(browsers)
    habit = await _calorie_habit(
        ada, {"value": "2500", "direction": "about", "tolerance": "100"}
    )
    await _ok(await ada.koach.patch("/api/profile", json=PROFILE))
    await _weigh_in(ada, WEDNESDAY, "80")
    adopted = await _ok(
        await ada.koach.post("/api/calorie-target/adopt", json={"habit_id": habit})
    )
    assert _rule(adopted["target"]) == ("2200", "about", "100")


async def test_adopt_refuses_other_habits_and_a_missing_input(browsers):
    ada, _ = await _signed_in(browsers)
    habit = await _calorie_habit(ada)
    await _ok(await ada.koach.patch("/api/profile", json=PROFILE))

    # No weigh-in: the target can't be worked out.
    refused = await ada.koach.post(
        "/api/calorie-target/adopt", json={"habit_id": habit}
    )
    assert refused.status_code == 409, refused.text
    assert refused.json()["error"]["code"] == "calorie_target_unavailable"
    await _weigh_in(ada, WEDNESDAY, "80")
    # No calorie aim: only maintenance, nothing to adopt.
    await _ok(await ada.koach.patch("/api/profile", json={"calorie_aim": None}))
    refused = await ada.koach.post(
        "/api/calorie-target/adopt", json={"habit_id": habit}
    )
    assert refused.json()["error"]["code"] == "calorie_target_unavailable"
    # A target not above zero is never adopted: a habit target is never negative.
    # Female, 30 kg, 100 cm, born 1936, sedentary: (300 + 625 − 450 − 161) × 1.2
    # = 376.8 → 400; − 2,000 is −1,600.
    tiny = {
        "birth_date": "1936-06-15",
        "sex": "female",
        "height": {"value": "100", "unit": "cm"},
        "activity_level": "sedentary",
        "calorie_aim": -2000,
    }
    await _ok(await ada.koach.patch("/api/profile", json=tiny))
    await _weigh_in(ada, WEDNESDAY, "30")
    assert (await _ok(await ada.koach.get("/api/calorie-target")))["target_kcal"] == (
        -1600
    )
    refused = await ada.koach.post(
        "/api/calorie-target/adopt", json={"habit_id": habit}
    )
    assert refused.json()["error"]["code"] == "calorie_target_unavailable"
    await _ok(await ada.koach.patch("/api/profile", json=PROFILE))
    await _weigh_in(ada, WEDNESDAY, "80")

    # Not a calorie habit, a habit removed today, another User's, or none at all.
    tree = (await _ok(await ada.koach.get("/api/seasons/current")))["current"]
    system = tree["goals"][0]["systems"][0]["system"]["id"]
    steps = await _habit(
        ada,
        system,
        None,
        title="8,000 steps",
        matcher="measurement",
        nutrient=None,
        measurement_kind="steps",
    )
    removed = await _habit(ada, system, None, title="Old calories")
    await _ok(await ada.koach.delete(f"/api/habits/{removed}"))
    grace, _ = await _signed_in(browsers, "grace")
    graces = await _calorie_habit(grace)
    for other in (steps, removed, graces, str(uuid4())):
        refused = await ada.koach.post(
            "/api/calorie-target/adopt", json={"habit_id": other}
        )
        assert refused.status_code == 409, other
        assert refused.json()["error"]["code"] == "not_a_calorie_habit"
    listed = await _ok(await ada.koach.get("/api/calorie-target"))
    assert [h["habit_id"] for h in listed["habits"]] == [habit]


async def test_an_agent_reads_the_calculation_and_adopts_at_the_persons_request(
    browsers, sessions, owner_engine
):
    ada, ada_id = await _signed_in(browsers)
    habit = await _calorie_habit(ada)
    turn = await _turn(sessions, ada_id)
    agent = _agent(ada_id)
    # The agent sets the profile as the person would, height in inches.
    edited = await call_tool(
        sessions, agent, turn, 0, "edit_profile",
        {**PROFILE, "height": {"value": "71", "unit": "in"}},
    )  # fmt: skip
    assert edited.status == "done", edited.reply
    assert edited.reply["height_cm"] == "180.34"
    await _weigh_in(ada, WEDNESDAY, "80")

    read = await call_tool(sessions, agent, turn, 1, "read_calorie_target", {})
    assert read.status == "done", read.reply
    # Every input and step, as You shows them: 1,757.125 × 1.55 → 2,700.
    assert read.reply["inputs"]["height_cm"] == "180.34"
    assert (
        read.reply["resting_kcal"],
        read.reply["maintenance_exact_kcal"],
        read.reply["maintenance_kcal"],
        read.reply["target_kcal"],
    ) == ("1757.125", "2723.54375", 2700, 2200)
    assert [h["habit_id"] for h in read.reply["habits"]] == [habit]

    adopted = await call_tool(
        sessions, agent, turn, 2, "adopt_calorie_target", {"habit_id": habit}
    )
    assert adopted.status == "done", adopted.reply
    assert adopted.result == {"habit_id": habit, "effective_from": "2026-12-02"}
    assert _rule(await _target_on(ada, habit, WEDNESDAY)) == ("2200", "about", "150")
    # The audit log names the agent as the writer of the target.
    writer = await _scalar(
        owner_engine,
        "SELECT source || '/' || agent_id FROM audit_log WHERE user_id = :u"
        " AND table_name = 'habit_targets' ORDER BY id DESC LIMIT 1",
        u=ada_id,
    )
    assert writer == "agent/koach"


async def test_read_only_refuses_the_calorie_writes_and_still_reads(
    browsers, sessions, owner_engine
):
    ada, ada_id = await _signed_in(browsers)
    habit = await _calorie_habit(ada)
    await _ok(await ada.koach.patch("/api/profile", json=PROFILE))
    await _weigh_in(ada, WEDNESDAY, "80")
    await _ok(await ada.koach.put("/api/agent-mode", json={"agent_mode": "read_only"}))
    audits = (
        "SELECT count(*) FROM audit_log WHERE user_id = :u"
        " AND table_name IN ('profiles', 'habit_targets')"
    )
    before = await _scalar(owner_engine, audits, u=ada_id)
    turn = await _turn(sessions, ada_id)
    for position, (name, arguments) in enumerate(
        (
            ("adopt_calorie_target", {"habit_id": habit}),
            ("edit_profile", {"calorie_aim": -250}),
        )
    ):
        refused = await call_tool(
            sessions, _agent(ada_id), turn, position, name, arguments
        )
        assert (refused.status, refused.reply) == (
            "failed",
            {"error": "agent_mode_read_only"},
        ), name
    assert await _scalar(owner_engine, audits, u=ada_id) == before
    read = await call_tool(sessions, _agent(ada_id), turn, 9, "read_calorie_target", {})
    assert (read.status, read.reply["target_kcal"]) == ("done", 2200)
