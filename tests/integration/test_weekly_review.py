"""The weekly review against a fixture week (T77, core refactor plan 3).

Signs in through the real Keycloak and reads as koach_app with its
production grants; the agent's tool returns the same review. The clock is
Thursday 3 December, noon in New York. All data is synthetic.

The week, Mon 30 Nov to Sun 6 Dec:
- Mon: Upper A (◎ Bench), recorded from the plan with bench set 3 at 4 reps;
  chin-ups were a 4–6 range, left unknown. An unplanned ride marked No goal.
- Tue: a Lower plan with no outcome, and an unplanned ruck (undecided).
- Wed: an off day.
- Thu (today): a run planned, and a lift in progress, which is in nothing.
"""

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from koach.services import seasons
from koach.services.tools import call_tool
from tests.integration import test_auth
from tests.integration.test_goal_links import _season_goals
from tests.integration.test_plan_recording import _upper_a
from tests.integration.test_seasons import _habit
from tests.integration.test_training import _agent, _library, _signed_in, _turn

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions

pytestmark = pytest.mark.anyio

MON, TUE, WED, THU = "2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03"


@pytest.fixture(autouse=True)
def _thursday(monkeypatch):
    monkeypatch.setattr(seasons, "now", lambda: datetime(2026, 12, 3, 17, tzinfo=UTC))


async def _ok(response) -> dict:
    assert response.status_code == 200, response.text
    return response.json()


async def _session(ada, day: str, activity: str) -> str:
    body = {"id": str(uuid4()), "local_date": day, "activity_type": activity}
    return (await _ok(await ada.koach.post("/api/training-sessions", json=body)))["id"]


async def test_the_fixture_week_reads_plan_vs_done_misses_goals_habits_and_to_settle(
    browsers, sessions, owner_engine
):
    ada, user_id = await _signed_in(browsers)
    library = await _library(ada)
    goals = await _season_goals(ada)
    system = str(
        await _scalar(
            owner_engine, "SELECT id FROM systems WHERE user_id = :u LIMIT 1", u=user_id
        )
    )
    creatine = await _habit(
        ada, system, title="Creatine", measure="check_in", matcher=None,
        measurement_kind=None,
    )  # fmt: skip
    lift = await _habit(
        ada, system, title="Lift ≥ 3/week", period="week", measure="count",
        matcher="training", measurement_kind=None, activity_type="strength",
        target={"value": "3", "direction": "at_least", "tolerance": None},
    )  # fmt: skip

    # Mon: Upper A, bench set 3 was 4.
    upper = await _upper_a(ada, library, MON, focus_goal_id=goals["bench"])
    bench = library["Bench press"]["id"]
    recorded = await _ok(
        await ada.koach.post(
            f"/api/planned-workouts/{upper['id']}/record",
            json={
                "id": str(uuid4()),
                "changes": [{"exercise_id": bench, "set": 3, "reps": 4}],
            },
        )
    )
    upper_session = recorded["session"]["id"]
    # A planned tempo replaced by a ride, which the person marked No goal.
    tempo = await _ok(
        await ada.koach.post(
            "/api/planned-workouts",
            json={
                "id": str(uuid4()),
                "local_date": MON,
                "name": "Tempo",
                "activity_type": "run",
            },
        )
    )
    ride = await _session(ada, MON, "ride")
    await _ok(
        await ada.koach.put(
            f"/api/plan-items/{tempo['id']}/outcome",
            json={"outcome": "replaced", "entry_id": ride},
        )
    )
    await _ok(await ada.koach.put(f"/api/entries/{ride}/goals", json={"none": True}))
    # Tue: a plan never recorded, and an unplanned ruck nothing links.
    lower = await _ok(
        await ada.koach.post(
            "/api/planned-workouts",
            json={
                "id": str(uuid4()),
                "local_date": TUE,
                "name": "Lower A",
                "activity_type": "strength",
            },
        )
    )
    ruck = await _session(ada, TUE, "ruck")
    # Wed: off. Thu: a run planned, and a lift still in progress.
    await _ok(
        await ada.koach.put(f"/api/off-days/{WED}", json={"remove_plan_item_ids": []})
    )
    run = await _ok(
        await ada.koach.post(
            "/api/planned-workouts",
            json={
                "id": str(uuid4()),
                "local_date": THU,
                "name": "Easy run",
                "activity_type": "run",
            },
        )
    )
    await _ok(
        await ada.koach.post(
            "/api/training-sessions/start",
            json={"id": str(uuid4()), "local_date": THU, "activity_type": "strength"},
        )
    )
    # Fish oil: Yes on Monday, then ended today, Thursday.
    fish_oil = await _habit(
        ada, system, title="Fish oil", measure="check_in", matcher=None,
        measurement_kind=None,
    )  # fmt: skip
    await _ok(
        await ada.koach.put(
            f"/api/habits/{fish_oil['id']}/check-ins/{MON}",
            json={"id": str(uuid4()), "answer": True},
        )
    )
    await _ok(await ada.koach.delete(f"/api/habits/{fish_oil['id']}"))
    # Creatine: Yes on Monday only.
    await _ok(
        await ada.koach.put(
            f"/api/habits/{creatine['id']}/check-ins/{MON}",
            json={"id": str(uuid4()), "answer": True},
        )
    )

    # Any day of the week reads the same week.
    review = await _ok(await ada.koach.get("/api/weekly-review", params={"week": WED}))
    assert (review["start"], review["end"], review["today"]) == (MON, "2026-12-06", THU)
    days = {d["day"]: d for d in review["days"]}
    assert list(days) == [MON, TUE, WED, THU, "2026-12-04", "2026-12-05", "2026-12-06"]

    # Plan vs done per day; an unrecorded past plan is never skipped.
    states = {p["plan_item_id"]: p["state"] for d in review["days"] for p in d["plans"]}
    assert states == {
        upper["id"]: "partly_done",
        tempo["id"]: "replaced",
        lower["id"]: "unrecorded",
        run["id"]: "planned",
    }
    assert [d["day"] for d in review["days"] if d["off"]] == [WED]
    # The set miss: bench set 3, 5 planned, 4 done. The 4–6 chin-ups decide nothing.
    upper_read, tempo_read = days[MON]["plans"]
    # A replaced plan wasn't done from its sets, so it has no misses.
    assert (tempo_read["entry_id"], tempo_read["misses"]) == (ride, [])
    assert upper_read["entry_id"] == upper_session
    assert [
        (m["exercise_name"], m["working_set"], m["kind"], m["planned"], m["actual"])
        for m in upper_read["misses"]
    ] == [("Bench press", 3, "reps", "5", "4")]
    # The sessions: the in-progress lift is in none of the review.
    sessions_by_day = {
        day: [s["entry_id"] for s in d["sessions"]] for day, d in days.items()
    }
    assert sessions_by_day[MON] == [upper_session, ride]
    assert sessions_by_day[TUE] == [ruck]
    assert sessions_by_day[THU] == []
    upper_s, ride_s = days[MON]["sessions"]
    assert upper_s["plan_item_id"] == upper["id"]
    assert upper_s["focus_goal_id"] == goals["bench"]
    assert ride_s["plan_item_id"] == tempo["id"]

    # Sessions per goal, and the goals nothing served.
    served = {g["goal_id"]: g["session_ids"] for g in review["goals"]}
    assert served[goals["bench"]] == [upper_session]
    assert set(review["unserved_goal_ids"]) == {
        goals["squat"], goals["deadlift"], goals["ten_k"], goals["weight"],
    }  # fmt: skip
    focus = {g["goal_id"]: g["focus_session_ids"] for g in review["goals"]}
    assert focus[goals["bench"]] == [upper_session]

    # To settle: the ruck is undecided; the ride is No goal.
    assert review["undecided"] == [ruck]
    assert review["no_goal"] == [ride]

    # Habit hits by the streak rule: Mon reached, Tue not recorded (a miss,
    # not a failure), Wed off (skipped), Thu today unanswered (in progress).
    habits = {h["habit_id"]: h for h in review["habits"]}
    hits = [p["hit"] for p in habits[creatine["id"]]["periods"]]
    assert hits == [
        "reached", "not_recorded", "off", "in_progress",
        "upcoming", "upcoming", "upcoming",
    ]  # fmt: skip
    assert (habits[creatine["id"]]["hits"], habits[creatine["id"]]["judged"]) == (1, 2)
    # Ended on Thursday, Fish oil keeps its week so far: Mon hit, Tue missed.
    fish = habits[fish_oil["id"]]
    assert [p["hit"] for p in fish["periods"]][:4] == [
        "reached", "not_recorded", "off", None,
    ]  # fmt: skip
    assert (fish["hits"], fish["judged"]) == (1, 2)
    # The week in progress at 1 of 3 lifts isn't judged yet.
    [week] = habits[lift["id"]]["periods"]
    assert week["hit"] == "in_progress"
    assert (habits[lift["id"]]["hits"], habits[lift["id"]]["judged"]) == (0, 0)

    # The agent reads the same review (ADR 0008).
    read = await call_tool(
        sessions,
        _agent(user_id),
        await _turn(sessions, user_id),
        0,
        "read_weekly_review",
        {"week": MON},
    )
    assert read.status == "done", read.result
    assert read.reply["review"] == review
    assert read.result == {"start": MON, "end": "2026-12-06"}


async def test_without_a_season_the_week_still_reads_its_plan(browsers):
    ada, _ = await _signed_in(browsers)
    review = await _ok(await ada.koach.get("/api/weekly-review"))
    assert review["season_id"] is None
    assert (review["goals"], review["habits"], review["unserved_goal_ids"]) == (
        [],
        [],
        [],
    )
    assert len(review["days"]) == 7
