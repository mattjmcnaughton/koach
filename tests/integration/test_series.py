"""Chart series read from the log (T87, plan 4.6).

Signs in through the real Keycloak and reads as koach_app with its production
grants; the agent's `read_series` returns the same series. The clock is
Saturday 5 December, noon in New York. Every goal and habit starts on Sunday
29 November. All data is synthetic.
"""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from koach.services import seasons
from koach.services.tools import call_tool
from tests.integration import test_auth
from tests.integration.test_seasons import _goal, _habit, _season
from tests.integration.test_training import _agent, _library, _signed_in, _turn

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions

pytestmark = pytest.mark.anyio

START = "2026-11-29"
MON, TUE, WED, THU, FRI, SAT = (f"2026-{d}" for d in ("11-30", *(
    f"12-0{n}" for n in range(1, 6))))  # fmt: skip


@pytest.fixture(autouse=True)
def _saturday(monkeypatch):
    monkeypatch.setattr(seasons, "now", lambda: datetime(2026, 12, 5, 17, tzinfo=UTC))


async def _ok(response) -> dict:
    assert response.status_code == 200, response.text
    return response.json()


async def _session(ada, day: str, activity: str, **body) -> str:
    sent = {"id": str(uuid4()), "local_date": day, "activity_type": activity, **body}
    return (await _ok(await ada.koach.post("/api/training-sessions", json=sent)))["id"]


def _squats(library: dict, kg: str) -> list[dict]:
    squat = library["Back squat"]["id"]
    return [{"exercise_id": squat, "reps": 5, "load": {"value": kg, "unit": "kg"}}]


async def _series(ada, **query) -> dict:
    return await _ok(await ada.koach.get("/api/series", params=query))


async def test_goal_and_habit_series_count_from_their_start_and_skip_off_days(
    browsers, sessions
):
    ada, user_id = await _signed_in(browsers)
    library = await _library(ada)
    sid = (await _season(ada))["id"]
    bodies = {
            "squat": _goal(
                sid, title="Squat 140 kg × 5", kind="reach",
                reads="personal_record", direction="at_least", threshold="140",
                threshold_high=None, exercise_id=library["Back squat"]["id"],
                reps=5, started_on=START,
            ),
            "ten_k": _goal(
                sid, title="10K under 50:00", kind="reach", reads="best_time",
                direction="at_most", threshold="3000", threshold_high=None,
                load_unit=None, distance_m="10000", started_on=START,
            ),
    }  # fmt: skip
    goals = {
        name: (await _ok(await ada.koach.post("/api/goals", json=body)))["goal"]
        for name, body in bodies.items()
    }
    system = bodies["squat"]["first_system"]["id"]
    creatine = await _habit(
        ada, system, title="Creatine", measure="check_in", matcher=None,
        measurement_kind=None, started_on=START,
    )  # fmt: skip
    lift = await _habit(
        ada, system, title="Lift ≥ 3/week", period="week", measure="count",
        matcher="training", measurement_kind=None, activity_type="strength",
        started_on=START,
        target={"value": "3", "direction": "at_least", "tolerance": None},
    )  # fmt: skip

    # 12 Nov's 245 lb × 5 and 28 Nov's 10K are before the goals started.
    await _session(ada, "2026-11-12", "strength", sets=_squats(library, "111.13"))
    await _session(
        ada,
        "2026-11-28",
        "run",
        duration_seconds=2948,
        distance={"value": "10", "unit": "km"},
    )
    await _session(ada, MON, "strength", sets=_squats(library, "100"))
    await _session(ada, TUE, "strength", sets=_squats(library, "105"))
    # A 5 km run on Wednesday is too short to read as a 10K.
    await _session(
        ada, WED, "run", duration_seconds=1500, distance={"value": "5", "unit": "km"}
    )
    # Friday's squat 150 × 5 is still in progress: in no series.
    live = await _ok(
        await ada.koach.post(
            "/api/training-sessions/start",
            json={"id": str(uuid4()), "local_date": FRI, "activity_type": "strength"},
        )
    )
    await _ok(
        await ada.koach.put(
            f"/api/training-sessions/{live['session']['id']}/sets/{uuid4()}",
            json={**_squats(library, "150")[0], "position": 0},
        )
    )
    # Creatine: Mon–Wed yes, Thu off, Fri yes; Saturday (today) unanswered.
    for day in (MON, TUE, WED, FRI):
        await _ok(
            await ada.koach.put(
                f"/api/habits/{creatine['id']}/check-ins/{day}",
                json={"id": str(uuid4()), "answer": True},
            )
        )
    await _ok(await ada.koach.put(f"/api/off-days/{THU}", json={}))

    squat = await _series(ada, kind="goal", goal_id=goals["squat"]["id"])
    assert (squat["start"], squat["end"], squat["unit"]) == (START, SAT, "kg")
    assert [(p["on"], Decimal(p["value"])) for p in squat["points"]] == [
        (MON, 100),
        (TUE, 105),
    ]
    assert Decimal(squat["threshold"]) == 140
    # Season reads every goal's series in one request, the same series.
    batch = await _ok(await ada.koach.get("/api/goal-series"))
    assert {s["goal_id"]: s for s in batch["series"]}[goals["squat"]["id"]] == squat

    ten_k = await _series(ada, kind="goal", goal_id=goals["ten_k"]["id"])
    assert ten_k["points"] == []
    # 50:00 over 10 km is 300 s/km.
    assert (ten_k["unit"], Decimal(ten_k["threshold"])) == ("s_per_km", 300)

    habit = await _series(ada, kind="habit", habit_id=creatine["id"])
    assert habit["streak"] == 4
    lifts = await _series(ada, kind="habit", habit_id=lift["id"])
    # The week holding 29 Nov began before the habit: no bar. This week: 2 of 3.
    assert [(p["on"], Decimal(p["value"]), Decimal(p["target"])) for p in lifts[
        "points"]] == [(MON, 2, 3)]  # fmt: skip
    progress = await _ok(await ada.koach.get("/api/progress", params={"on": SAT}))
    streaks = {h["habit_id"]: h["streak"] for h in progress["habits"]}
    assert streaks[creatine["id"]] == 4

    # Thursday not recorded instead of off: only Friday counts.
    assert (await ada.koach.delete(f"/api/off-days/{THU}")).status_code == 204
    assert (await _series(ada, kind="habit", habit_id=creatine["id"]))["streak"] == 1

    # The agent reads the same series through the catalog (ADR 0008).
    outcome = await call_tool(
        sessions,
        _agent(user_id),
        await _turn(sessions, user_id),
        0,
        "read_series",
        {"kind": "goal", "goal_id": goals["squat"]["id"]},
    )
    assert outcome.status == "done", outcome.result
    assert outcome.reply["series"] == squat


async def test_a_query_missing_what_it_reads_is_refused(browsers):
    ada, _ = await _signed_in(browsers)
    refused = await ada.koach.get("/api/series", params={"kind": "goal"})
    assert refused.status_code == 422, refused.text
    assert refused.json()["error"]["details"][0]["field"] == "goal_id"
    other = await ada.koach.get(
        "/api/series", params={"kind": "goal", "goal_id": str(uuid4())}
    )
    assert other.status_code == 404


async def test_an_old_habit_keeps_its_week_of_marks_and_a_bounded_streak(browsers):
    ada, _ = await _signed_in(browsers)
    goal = _goal((await _season(ada))["id"])
    await _ok(await ada.koach.post("/api/goals", json=goal))
    creatine = await _habit(
        ada, goal["first_system"]["id"], title="Creatine", measure="check_in",
        matcher=None, measurement_kind=None, started_on="2020-01-01",
    )  # fmt: skip
    for day in (THU, FRI):
        await _ok(
            await ada.koach.put(
                f"/api/habits/{creatine['id']}/check-ins/{day}",
                json={"id": str(uuid4()), "answer": True},
            )
        )
    found = await _ok(await ada.koach.get("/api/progress", params={"on": SAT}))
    (habit,) = found["habits"]
    # Season's record is still the last 7 days; the streak reads further back.
    assert [m["period_start"] for m in habit["record"]][0] == "2026-11-29"
    assert len(habit["record"]) == 7
    assert habit["streak"] == 2
    # A far-future day reads no more than a bounded history: it answers at once.
    far = await ada.koach.get("/api/progress", params={"on": "9999-12-20"})
    assert far.status_code == 200, far.text
    bars = await _series(ada, kind="habit", habit_id=creatine["id"])
    assert bars["start"] >= "2025-12-01"
