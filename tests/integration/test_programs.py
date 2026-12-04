"""Programs and "this and later weeks" (T48, TDD R2 5.5 and 5.7, PROP-1, PROP-2).

Signs in through the real Keycloak, as tests/integration/test_plans.py does,
and drives agents through the tool catalog with an agent actor. All data is
synthetic. Dates follow 5.5's worked example: a 4-week program with Upper A on
Monday and Lower A on Thursday, started Mon 7 Dec 2026, plans 7, 10, 14, 17,
21, 24, 28 and 31 Dec, worked out by hand from a calendar.
"""

import asyncio
from datetime import date
from uuid import UUID, uuid4, uuid5

import pytest

from koach.errors import AppError
from koach.services import off_days, programs
from koach.services.tools import call_tool
from tests.integration import test_auth
from tests.integration.test_off_days import _held, _released
from tests.integration.test_plans import _done, _outcome, _person, _read, shape
from tests.integration.test_templates import _create, _five, _ok
from tests.integration.test_training import _agent, _library, _signed_in, _turn

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions
_held = _held

pytestmark = pytest.mark.anyio

START = "2026-12-07"
EXAMPLE = [
    ("2026-12-07", "Upper A", 1),
    ("2026-12-10", "Lower A", 1),
    ("2026-12-14", "Upper A", 2),
    ("2026-12-17", "Lower A", 2),
    ("2026-12-21", "Upper A", 3),
    ("2026-12-24", "Lower A", 3),
    ("2026-12-28", "Upper A", 4),
    ("2026-12-31", "Lower A", 4),
]
DECEMBER = {"from": "2026-12-01", "to": "2026-12-31"}
LIVE_WORKOUTS = (
    "SELECT count(*) FROM planned_workouts w JOIN plan_items i ON i.id = w.id"
    " WHERE i.deleted_at IS NULL"
)


async def _block(browser, weeks: int = 4) -> tuple[dict, dict, dict]:
    """Upper A and Lower A, and the program "Strength block" of them."""
    library = await _library(browser)
    upper = await _ok(
        await _create(
            browser, name="Upper A", exercises=[_five(library["Bench press"]["id"])]
        )
    )
    lower = await _ok(
        await _create(
            browser, name="Lower A", exercises=[_five(library["Back squat"]["id"])]
        )
    )
    slots = [
        {"week": week, "weekday": weekday, "template_id": template["id"]}
        for week in range(1, weeks + 1)
        for weekday, template in ((1, upper), (4, lower))
    ]
    program = await _ok(
        await browser.koach.post(
            "/api/programs",
            json={
                "id": str(uuid4()),
                "name": "Strength block",
                "weeks": weeks,
                "slots": slots,
            },
        )
    )
    return upper, lower, program


async def _preview(browser, program_id: str, starts_on: str = START) -> dict:
    return await _ok(
        await browser.koach.get(
            f"/api/programs/{program_id}/start-preview",
            params={"starts_on": starts_on},
        )
    )


async def _start(browser, program_id: str, slots, run_id=None, starts_on=START):
    return await browser.koach.post(
        "/api/program-runs",
        json={
            "id": run_id or str(uuid4()),
            "program_id": program_id,
            "starts_on": starts_on,
            "slots": slots,
        },
    )


async def _december(browser) -> list[dict]:
    found = await _ok(await browser.koach.get("/api/plan-items", params=DECEMBER))
    return found["plan_items"]


def _shown(items: list[dict]) -> list[tuple[str, str, int]]:
    return [
        (i["local_date"], i["workout"]["name"], i["workout"]["program"]["week"])
        for i in items
    ]


async def test_the_worked_example_plans_eight_workouts_once(browsers, owner_engine):
    ada, _ = await _signed_in(browsers)
    upper, _, program = await _block(ada)
    preview = await _preview(ada, program["id"])
    assert preview["count"] == 8
    assert preview["lines"][:2] == [
        "Mon 7 Dec · Upper A · week 1",
        "Thu 10 Dec · Lower A · week 1",
    ]
    assert preview["left_out"] == []

    run_id = str(uuid4())
    started = await _ok(await _start(ada, program["id"], preview["basis"], run_id))
    assert _shown(started["planned"]) == EXAMPLE
    planned = await _december(ada)
    assert _shown(planned) == EXAMPLE
    first = planned[0]["workout"]
    assert first["program"]["name"] == "Strength block"
    assert first["program"]["program_run_id"] == run_id
    # Targets copied from the template (1.7), and the template kept.
    assert first["template_id"] == upper["id"]
    # A template's exercises also carry their own IDs (T50); a copy has new rows.
    assert shape(first["exercises"]) == shape(upper["exercises"])
    # Each workout's ID is derived from the run and its slot.
    assert planned[0]["id"] == str(uuid5(UUID(run_id), "1/1/0"))

    # The same run again plans nothing new.
    again = await _ok(await _start(ada, program["id"], preview["basis"], run_id))
    assert [p["id"] for p in again["planned"]] == [p["id"] for p in planned]
    assert await _scalar(owner_engine, LIVE_WORKOUTS) == 8
    # A second run of the same program is its own start.
    other = await _start(ada, program["id"], preview["basis"])
    assert other.status_code == 200, other.text
    assert await _scalar(owner_engine, LIVE_WORKOUTS) == 16


async def test_a_wednesday_start_and_an_off_day_leave_their_slots_out(browsers):
    # Q10 and Q11 defaults, awaiting Matt.
    ada, _ = await _signed_in(browsers)
    _, _, program = await _block(ada, weeks=2)
    off = await ada.koach.put(
        "/api/off-days/2026-12-17", json={"remove_plan_item_ids": []}
    )
    assert off.status_code == 200, off.text
    preview = await _preview(ada, program["id"], "2026-12-09")
    assert preview["lines"] == [
        "Thu 10 Dec · Lower A · week 1",
        "Mon 14 Dec · Upper A · week 2",
    ]
    assert [(o["on_date"], o["reason"]) for o in preview["left_out"]] == [
        ("2026-12-07", "before_start"),
        ("2026-12-17", "off_day"),
    ]
    await _ok(
        await _start(ada, program["id"], preview["basis"], starts_on="2026-12-09")
    )
    assert [i["local_date"] for i in await _december(ada)] == [
        "2026-12-10",
        "2026-12-14",
    ]


async def test_a_list_changed_since_the_preview_is_refused_whole(
    browsers, owner_engine
):
    ada, _ = await _signed_in(browsers)
    _, _, program = await _block(ada)
    preview = await _preview(ada, program["id"])
    # An off day set since the preview leaves Thu 17 Dec out.
    await _ok(
        await ada.koach.put(
            "/api/off-days/2026-12-17", json={"remove_plan_item_ids": []}
        )
    )
    refused = await _start(ada, program["id"], preview["basis"])
    assert refused.status_code == 409, refused.text
    assert refused.json()["error"]["code"] == "changed_since_listed"
    assert await _scalar(owner_engine, LIVE_WORKOUTS) == 0
    assert await _scalar(owner_engine, "SELECT count(*) FROM program_runs") == 0

    # An edit of the slots since the preview makes new slot IDs: refused too.
    fresh = await _preview(ada, program["id"])
    edited = await ada.koach.patch(
        f"/api/programs/{program['id']}",
        json={"slots": [{"week": 1, "weekday": 1, "template_id": _upper(program)}]},
    )
    assert edited.status_code == 200, edited.text
    stale = await _start(ada, program["id"], fresh["basis"])
    assert stale.json()["error"]["code"] == "changed_since_listed"


def _upper(program: dict) -> str:
    return program["slots"][0]["template_id"]


async def test_editing_or_removing_the_program_leaves_its_workouts_alone(browsers):
    ada, _ = await _signed_in(browsers)
    _, lower, program = await _block(ada)
    preview = await _preview(ada, program["id"])
    await _ok(await _start(ada, program["id"], preview["basis"]))
    before = await _december(ada)

    edited = await _ok(
        await ada.koach.patch(
            f"/api/programs/{program['id']}",
            json={
                "name": "Winter block",
                "weeks": 1,
                "slots": [{"week": 1, "weekday": 3, "template_id": lower["id"]}],
            },
        )
    )
    assert [(s["weekday"], s["template_name"]) for s in edited["slots"]] == [
        (3, "Lower A")
    ]
    after = await _december(ada)
    # Same workouts, dates and targets; the mark reads the program's name now.
    assert [(i["id"], i["local_date"]) for i in after] == [
        (i["id"], i["local_date"]) for i in before
    ]
    assert [i["workout"]["exercises"] for i in after] == [
        i["workout"]["exercises"] for i in before
    ]
    assert after[0]["workout"]["program"]["name"] == "Winter block"

    # Removing takes it out of the list; its workouts stay, still marked (Q17).
    removed = await ada.koach.delete(f"/api/programs/{program['id']}")
    assert removed.status_code == 204
    assert (await _ok(await ada.koach.get("/api/programs")))["programs"] == []
    kept = await _december(ada)
    assert len(kept) == 8
    assert kept[3]["workout"]["program"]["week"] == 2
    again = await ada.koach.delete(f"/api/programs/{program['id']}")
    assert again.status_code == 204


async def test_this_and_later_weeks_skips_the_done_and_refuses_a_new_outcome(
    browsers,
):
    ada, _ = await _signed_in(browsers)
    library = await _library(ada)
    _, _, program = await _block(ada)
    preview = await _preview(ada, program["id"])
    await _ok(await _start(ada, program["id"], preview["basis"]))
    planned = {i["local_date"]: i for i in await _december(ada)}
    # Lower A of week 2 (Thu 17 Dec) is done.
    await _ok(await _done(ada, planned["2026-12-17"]))
    p = planned["2026-12-14"]  # Upper A, week 2

    listed = await _ok(
        await ada.koach.get(f"/api/planned-workouts/{p['id']}/later-weeks")
    )
    assert listed["lines"] == [
        "Mon 14 Dec · Upper A · week 2",
        "Mon 21 Dec · Upper A · week 3",
        "Mon 28 Dec · Upper A · week 4",
    ]
    # 21 Dec gains an outcome before Confirm: refused whole (1.2).
    await _ok(await _outcome(ada, planned["2026-12-21"]["id"], outcome="skipped"))
    heavier = [_five(library["Overhead press"]["id"], load="95")]
    refused = await ada.koach.put(
        f"/api/planned-workouts/{p['id']}/later-weeks",
        json={"exercises": heavier, "planned_workout_ids": listed["basis"]},
    )
    assert refused.status_code == 409, refused.text
    assert refused.json()["error"]["code"] == "changed_since_listed"
    assert (await _read(ada, p["id"]))["workout"]["exercises"] == p["workout"][
        "exercises"
    ]

    fresh = await _ok(
        await ada.koach.get(f"/api/planned-workouts/{p['id']}/later-weeks")
    )
    assert fresh["lines"] == [
        "Mon 14 Dec · Upper A · week 2",
        "Mon 28 Dec · Upper A · week 4",
    ]
    changed = await _ok(
        await ada.koach.put(
            f"/api/planned-workouts/{p['id']}/later-weeks",
            json={"exercises": heavier, "planned_workout_ids": fresh["basis"]},
        )
    )
    assert [i["local_date"] for i in changed["plan_items"]] == [
        "2026-12-14",
        "2026-12-28",
    ]
    press = library["Overhead press"]["id"]
    after = {i["local_date"]: i for i in await _december(ada)}
    for day in ("2026-12-14", "2026-12-28"):
        assert [e["exercise_id"] for e in after[day]["workout"]["exercises"]] == [press]
    # The skipped 21 Dec, Lower A and the done 17 Dec keep what they intended.
    for day in ("2026-12-21", "2026-12-17", "2026-12-24"):
        assert (
            after[day]["workout"]["exercises"] == planned[day]["workout"]["exercises"]
        )


async def test_a_workout_not_planned_by_a_program_has_no_later_weeks(browsers):
    ada, _ = await _signed_in(browsers)
    planned = await _ok(
        await ada.koach.post(
            "/api/planned-workouts",
            json={
                "id": str(uuid4()),
                "local_date": START,
                "name": "Synthetic ride",
                "activity_type": "ride",
            },
        )
    )
    refused = await ada.koach.get(f"/api/planned-workouts/{planned['id']}/later-weeks")
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "not_in_program"


async def test_an_agent_starts_a_program_from_its_preview_and_not_without_one(
    browsers, sessions
):
    ada, ada_id = await _signed_in(browsers)
    _, _, program = await _block(ada)
    agent, turn = _agent(ada_id), await _turn(sessions, ada_id)
    previewed = await call_tool(
        sessions,
        agent,
        turn,
        0,
        "preview_program_start",
        {"program_id": program["id"], "starts_on": START},
    )
    assert previewed.reply["count"] == 8
    # The person's template names reach the model wrapped as data.
    assert previewed.reply["lines"][0] == {
        "untrusted_text": "Mon 7 Dec · Upper A · week 1"
    }
    # Leaving out slots is only for an offer: outside one, the agent previews
    # first.
    listed = await call_tool(
        sessions,
        agent,
        turn,
        1,
        "start_program",
        {"program_id": program["id"], "starts_on": START},
    )
    # The refusal says what to do instead (e411440).
    assert listed.result == {
        "error": "validation_failed",
        "message": "slots is left out only in an offer; call "
        "preview_program_start and pass its basis.",
    }
    started = await call_tool(
        sessions,
        agent,
        turn,
        2,
        "start_program",
        {
            "program_id": program["id"],
            "starts_on": START,
            "slots": previewed.reply["basis"],
        },
    )
    assert started.status == "done", started.reply
    assert started.result["planned"] == 8
    assert _shown(await _december(ada)) == EXAMPLE


async def test_a_start_and_an_off_day_on_one_of_its_dates_never_both_succeed(
    browsers, sessions, owner_engine, _held
):
    ada, ada_id = await _signed_in(browsers)
    _, _, program = await _block(ada, weeks=2)
    preview = await _preview(ada, program["id"])
    holder = await _held(ada_id, "2026-12-17")
    actor = _person(ada_id)

    async def start():
        return await programs.start_program(
            sessions,
            actor,
            run_id=uuid4(),
            program_id=UUID(program["id"]),
            starts_on=date(2026, 12, 7),
            slots=[UUID(s) for s in preview["basis"]],
        )

    async def off():
        return await off_days.set_off_day(
            sessions, actor, date(2026, 12, 17), remove_plan_item_ids=[]
        )

    tasks = [
        asyncio.create_task(_settled(start())),
        asyncio.create_task(_settled(off())),
    ]
    done = await _released(owner_engine, holder, tasks, waiting=2)
    assert sorted(isinstance(d, Exception) for d in done) == [False, True]
    [error] = [d for d in done if isinstance(d, Exception)]
    assert isinstance(error, AppError)
    assert error.code == "changed_since_listed"
    planned_on = await _scalar(
        owner_engine,
        "SELECT count(*) FROM plan_items WHERE local_date = '2026-12-17'"
        " AND deleted_at IS NULL",
    )
    off_on = await _scalar(
        owner_engine,
        "SELECT count(*) FROM off_days WHERE on_date = '2026-12-17'"
        " AND deleted_at IS NULL",
    )
    assert planned_on + off_on == 1


async def _settled(work):
    try:
        return await work
    except Exception as error:  # noqa: BLE001 - the test inspects which failed
        return error


async def test_later_weeks_lists_only_its_own_run(browsers):
    ada, _ = await _signed_in(browsers)
    _, _, program = await _block(ada)
    preview = await _preview(ada, program["id"])
    first = await _ok(await _start(ada, program["id"], preview["basis"]))
    # The same program again, a week later: its Upper A also falls on 14 Dec on.
    later = await _preview(ada, program["id"], "2026-12-14")
    await _ok(await _start(ada, program["id"], later["basis"], starts_on="2026-12-14"))
    p = next(i for i in first["planned"] if i["local_date"] == "2026-12-14")
    listed = await _ok(
        await ada.koach.get(f"/api/planned-workouts/{p['id']}/later-weeks")
    )
    assert listed["lines"] == [
        "Mon 14 Dec · Upper A · week 2",
        "Mon 21 Dec · Upper A · week 3",
        "Mon 28 Dec · Upper A · week 4",
    ]
    ours = {i["id"] for i in first["planned"]}
    assert set(listed["basis"]) <= ours


async def test_an_edit_that_keeps_the_slots_keeps_the_preview_valid(browsers):
    ada, _ = await _signed_in(browsers)
    _, _, program = await _block(ada)
    preview = await _preview(ada, program["id"])
    same = [
        {"week": s["week"], "weekday": s["weekday"], "template_id": s["template_id"]}
        for s in program["slots"]
    ]
    edited = await ada.koach.patch(
        f"/api/programs/{program['id']}",
        json={"name": "Renamed block", "slots": same},
    )
    assert edited.status_code == 200, edited.text
    assert [s["id"] for s in edited.json()["slots"]] == preview["basis"]
    started = await _start(ada, program["id"], preview["basis"])
    assert started.status_code == 200, started.text
