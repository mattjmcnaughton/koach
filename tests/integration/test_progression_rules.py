"""Progression rules (T50, TRN-9, SEA-9, TDD R2 5.6, D30).

Signs in through the real Keycloak, as tests/integration/test_programs.py does,
and drives agents through the tool catalog with an agent actor. 5.6's table is
walked end to end: Upper A (bench press, then barbell row) in the program
"Strength block", in the system "Lift twice a week", started Mon 7 Dec 2026.
Expected fits and lines are written by hand. Waits are polls, never fixed
sleeps. All data is synthetic.
"""

import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from koach.services.agent_mode import change_agent_mode
from koach.services.tools import call_tool
from koach.services.unit_of_work import Actor, set_actor
from tests.integration import test_auth
from tests.integration.test_agent_instructions import agent_turn, person
from tests.integration.test_offers import offers_open
from tests.integration.test_templates import _create, _five, _ok
from tests.integration.test_training import _agent, _library, _signed_in

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions

pytestmark = pytest.mark.anyio

START = "2026-12-07"
AUDITED = "SELECT count(*) FROM audit_log WHERE table_name = 'progression_rules'"
TEMPLATE_RULE = "add 2.5 kg when all sets hit 5"
# A write waiting on another transaction's uncommitted row.
WAITING = (
    "SELECT count(*) FROM pg_locks WHERE locktype = 'transactionid' AND NOT granted"
)
SYSTEM_RULE = "add 5 lb a week"
STRENGTH_RULE = "add 5 lb"


async def _set(browser, scope: dict, words: str, rule_id: str | None = None):
    return await browser.koach.put(
        "/api/progression-rules",
        json={"id": rule_id or str(uuid4()), "scope": scope, "text": words},
    )


async def _rules(browser) -> list[dict]:
    return (await _ok(await browser.koach.get("/api/progression-rules")))["rules"]


async def _system(browser) -> str:
    season = await _ok(
        await browser.koach.post(
            "/api/seasons",
            json={
                "id": str(uuid4()),
                "name": "Winter strength",
                "starts_on": "2026-11-02",
                "current": True,
            },
        )
    )
    goal = await _ok(
        await browser.koach.post(
            "/api/goals",
            json={
                "id": str(uuid4()),
                "season_id": season["id"],
                "title": "Bench 100 kg",
                "started_on": "2026-11-02",
                "kind": "reach",
                "reads": "goal_values",
                "unit": "kg",
                "direction": "at_least",
                "threshold": "100",
                "first_system": {"id": str(uuid4()), "title": "Lift twice a week"},
            },
        )
    )
    return goal["system"]["id"]


async def _block(browser) -> dict:
    """Upper A in "Strength block" in "Lift twice a week", started Mon 7 Dec."""
    library = await _library(browser)
    bench, row = library["Bench press"]["id"], library["Barbell row"]["id"]
    system = await _system(browser)
    upper = await _ok(
        await _create(browser, name="Upper A", exercises=[_five(bench), _five(row)])
    )
    program = await _ok(
        await browser.koach.post(
            "/api/programs",
            json={
                "id": str(uuid4()),
                "name": "Strength block",
                "weeks": 1,
                "system_id": system,
                "slots": [{"week": 1, "weekday": 1, "template_id": upper["id"]}],
            },
        )
    )
    preview = await _ok(
        await browser.koach.get(
            f"/api/programs/{program['id']}/start-preview", params={"starts_on": START}
        )
    )
    started = await _ok(
        await browser.koach.post(
            "/api/program-runs",
            json={
                "id": str(uuid4()),
                "program_id": program["id"],
                "starts_on": START,
                "slots": preview["basis"],
            },
        )
    )
    return {
        "bench": bench,
        "row": row,
        "system": system,
        "upper": upper,
        "bench_in_upper": upper["exercises"][0]["id"],
        "workout": started["planned"][0]["id"],
    }


async def _session(browser, ids: dict, fulfils: str | None = None, **body) -> str:
    sets = [{"exercise_id": e, "reps": 5} for e in (ids["bench"], ids["row"])]
    recorded = await _ok(
        await browser.koach.post(
            "/api/training-sessions",
            json={
                "id": str(uuid4()),
                "local_date": START,
                "activity_type": "strength",
                "sets": sets,
                **({"fulfils": fulfils} if fulfils else {}),
                **body,
            },
        )
    )
    return recorded["id"]


async def _fits(browser, session_id: str) -> dict[str, tuple[str, str] | None]:
    found = await _ok(
        await browser.koach.get(
            f"/api/training-sessions/{session_id}/progression-rules"
        )
    )
    return {
        e["exercise_id"]: None
        if e["rule"] is None
        else (e["rule"]["scope"]["kind"], e["rule"]["text"])
        for e in found["exercises"]
    }


async def test_each_exercise_gets_the_most_specific_rule_as_in_the_table(browsers):
    ada, _ = await _signed_in(browsers)
    ids = await _block(ada)
    await _ok(
        await _set(ada, {"workout_exercise_id": ids["bench_in_upper"]}, TEMPLATE_RULE)
    )
    system_rule = await _ok(await _set(ada, {"system_id": ids["system"]}, SYSTEM_RULE))
    await _ok(await _set(ada, {"activity_type": "strength"}, STRENGTH_RULE))
    assert system_rule["scope"] == {
        "kind": "system",
        "activity_type": None,
        "system_id": ids["system"],
        "workout_exercise_id": None,
        "template_id": None,
        "exercise_id": None,
    }

    # Row 1: fulfils Upper A, in the system.
    fulfilling = await _session(ada, ids, fulfils=ids["workout"])
    read = await _ok(
        await ada.koach.get(f"/api/training-sessions/{fulfilling}/progression-rules")
    )
    assert read["planned_workout_id"] == ids["workout"]
    bench_rule = read["exercises"][0]["rule"]
    assert bench_rule["scope"]["template_id"] == ids["upper"]["id"]
    assert bench_rule["scope"]["exercise_id"] == ids["bench"]
    assert await _fits(ada, fulfilling) == {
        ids["bench"]: ("template_exercise", TEMPLATE_RULE),
        ids["row"]: ("system", SYSTEM_RULE),
    }
    # Row 2: the same session, no system rule.
    gone = await ada.koach.delete(f"/api/progression-rules/{system_rule['id']}")
    assert gone.status_code == 204
    assert await _fits(ada, fulfilling) == {
        ids["bench"]: ("template_exercise", TEMPLATE_RULE),
        ids["row"]: ("activity_type", STRENGTH_RULE),
    }
    # Row 3: no planned workout fulfilled.
    alone = await _session(ada, ids)
    assert await _fits(ada, alone) == {
        ids["bench"]: ("activity_type", STRENGTH_RULE),
        ids["row"]: ("activity_type", STRENGTH_RULE),
    }
    # Row 4: a ride, with only a strength rule.
    ride = await _ok(
        await ada.koach.post(
            "/api/training-sessions",
            json={"id": str(uuid4()), "local_date": START, "activity_type": "ride"},
        )
    )
    found = await _ok(
        await ada.koach.get(f"/api/training-sessions/{ride['id']}/progression-rules")
    )
    assert (found["activity_type"], found["exercises"]) == ("ride", [])


async def test_a_second_rule_for_a_scope_replaces_its_text_and_a_repeat_writes_nothing(
    browsers, owner_engine
):
    ada, _ = await _signed_in(browsers)
    first = await _ok(await _set(ada, {"activity_type": "strength"}, STRENGTH_RULE))
    replaced = await _ok(
        await _set(ada, {"activity_type": "strength"}, "  add 10 lb on deadlifts  ")
    )
    # The scope's rule keeps its ID and takes the new text, trimmed.
    assert (replaced["id"], replaced["text"]) == (first["id"], "add 10 lb on deadlifts")
    assert [r["text"] for r in await _rules(ada)] == ["add 10 lb on deadlifts"]
    audited = await _scalar(owner_engine, AUDITED)
    again = await _ok(
        await _set(
            ada, {"activity_type": "strength"}, "add 10 lb on deadlifts", first["id"]
        )
    )
    assert again == replaced
    assert await _scalar(owner_engine, AUDITED) == audited
    # Removing twice changes nothing more than once.
    for _ in range(2):
        gone = await ada.koach.delete(f"/api/progression-rules/{first['id']}")
        assert gone.status_code == 204
    assert await _rules(ada) == []
    # An ID once used names that rule only.
    reused = await _set(ada, {"activity_type": "run"}, "run further", first["id"])
    assert reused.status_code == 409, reused.text


async def test_a_first_rule_racing_another_for_its_scope_replaces_that_ones_text(
    browsers, owner_engine
):
    ada, ada_id = await _signed_in(browsers)
    # Another first rule for strength, inserted and not yet committed.
    holder = await owner_engine.connect()
    await holder.begin()
    held = uuid4()
    holding = AsyncSession(bind=holder)
    await set_actor(holding, Actor(user_id=ada_id, source="person", interface="web"))
    await holding.execute(
        text(
            "INSERT INTO progression_rules (id, user_id, activity_type, text)"
            " VALUES (:i, :u, 'strength', 'add 5 lb')"
        ),
        {"i": held, "u": ada_id},
    )
    put = asyncio.create_task(_set(ada, {"activity_type": "strength"}, "add 10 lb"))
    # Bounded: the PUT waits on the uncommitted row's index entry.
    async with asyncio.timeout(30):
        while await _scalar(owner_engine, WAITING) < 1:
            assert not put.done(), (await put).text
            await asyncio.sleep(0)  # yield, then poll again
    await holder.commit()
    await holder.close()
    written = await _ok(await put)
    # One rule: the one committed first, with the later text.
    assert (written["id"], written["text"]) == (str(held), "add 10 lb")
    assert [r["id"] for r in await _rules(ada)] == [str(held)]


async def test_the_scope_check_refuses_two_scopes_and_none(browsers, owner_engine):
    ada, ada_id = await _signed_in(browsers)
    system = await _system(ada)
    for scope in ({}, {"activity_type": "strength", "system_id": system}):
        refused = await _set(ada, scope, STRENGTH_RULE)
        assert refused.status_code == 422, refused.text
    # The database refuses them too, whatever writes.
    for columns in ("", ", activity_type, system_id"):
        values = "" if not columns else ", 'strength', :s"
        with pytest.raises(IntegrityError, match="progression_rules_one_scope"):
            async with owner_engine.begin() as connection:
                await connection.execute(
                    text(
                        f"INSERT INTO progression_rules (id, user_id, text{columns})"
                        f" VALUES (:i, :u, 'add 5 lb'{values})"
                    ),
                    {"i": uuid4(), "u": ada_id, "s": system},
                )
    assert await _rules(ada) == []


async def test_a_planned_workouts_exercise_or_another_users_is_refused(
    browsers, owner_engine
):
    ada, ada_id = await _signed_in(browsers)
    ids = await _block(ada)
    planned = await _scalar(
        owner_engine,
        "SELECT id FROM workout_exercises WHERE planned_workout_id = :w"
        " ORDER BY position LIMIT 1",
        w=ids["workout"],
    )
    refused = await _set(ada, {"workout_exercise_id": str(planned)}, TEMPLATE_RULE)
    assert refused.status_code == 422, refused.text
    assert refused.json()["error"]["details"][0]["field"] == "scope.workout_exercise_id"

    grace, _ = await _signed_in(browsers, "grace")
    for scope in (
        {"workout_exercise_id": ids["bench_in_upper"]},
        {"system_id": ids["system"]},
    ):
        theirs = await _set(grace, scope, TEMPLATE_RULE)
        assert theirs.status_code == 422, theirs.text
    session = await _session(ada, ids)
    unseen = await grace.koach.get(
        f"/api/training-sessions/{session}/progression-rules"
    )
    assert unseen.status_code == 404
    mine = await _ok(await _set(ada, {"activity_type": "strength"}, STRENGTH_RULE))
    await grace.koach.delete(f"/api/progression-rules/{mine['id']}")
    assert [r["id"] for r in await _rules(ada)] == [mine["id"]]
    assert await _rules(grace) == []


async def test_a_rule_follows_its_exercise_when_the_template_is_saved(browsers):
    ada, _ = await _signed_in(browsers)
    ids = await _block(ada)
    template = ids["upper"]["id"]
    await _ok(
        await _set(ada, {"workout_exercise_id": ids["bench_in_upper"]}, TEMPLATE_RULE)
    )

    # Row first, then bench: the rule moves to bench's new row.
    swapped = await _ok(
        await ada.koach.patch(
            f"/api/templates/{template}",
            json={"exercises": [_five(ids["row"]), _five(ids["bench"])]},
        )
    )
    [rule] = await _rules(ada)
    assert rule["scope"]["workout_exercise_id"] == swapped["exercises"][1]["id"]
    assert rule["scope"]["exercise_id"] == ids["bench"]
    # Bench leaves the list: its rule goes with it.
    await _ok(
        await ada.koach.patch(
            f"/api/templates/{template}", json={"exercises": [_five(ids["row"])]}
        )
    )
    assert await _rules(ada) == []

    # Removing the template removes the rules on its exercises.
    row_in_upper = (await _ok(await ada.koach.get(f"/api/templates/{template}")))[
        "exercises"
    ][0]["id"]
    await _ok(await _set(ada, {"workout_exercise_id": row_in_upper}, TEMPLATE_RULE))
    await _ok(await _set(ada, {"system_id": ids["system"]}, SYSTEM_RULE))
    removed = await ada.koach.delete(f"/api/templates/{template}")
    assert removed.status_code == 204
    assert [r["scope"]["kind"] for r in await _rules(ada)] == ["system"]


async def test_each_tool_in_apply_directly_read_only_and_ask_first(
    browsers, sessions, owner_engine
):
    ada, ada_id = await _signed_in(browsers)
    ids = await _block(ada)
    session = await _session(ada, ids, fulfils=ids["workout"])
    agent = _agent(ada_id)

    # Apply directly: the agent sets the rule the person states.
    turn = await agent_turn(sessions, ada_id)
    strength = {"scope": {"activity_type": "strength"}, "text": STRENGTH_RULE}
    done = await call_tool(sessions, agent, turn, 0, "set_progression_rule", strength)
    assert done.status == "done", done.reply
    rule_id = done.reply["id"]
    assert done.reply["text"] == {"untrusted_text": STRENGTH_RULE}
    assert (
        await _scalar(
            owner_engine,
            "SELECT string_agg(DISTINCT source || ' ' || agent_id, ',') FROM audit_log"
            " WHERE table_name = 'progression_rules'",
        )
        == "agent koach"
    )
    # The same Turn and position again write nothing new.
    audited = await _scalar(owner_engine, AUDITED)
    again = await call_tool(sessions, agent, turn, 0, "set_progression_rule", strength)
    assert again.result == done.result == {"rule_id": rule_id}
    assert await _scalar(owner_engine, AUDITED) == audited
    listed = await call_tool(sessions, agent, turn, 1, "read_progression_rules", {})
    assert [r["id"] for r in listed.reply["rules"]] == [rule_id]
    fits = await call_tool(
        sessions, agent, turn, 2, "read_rules_for_session", {"entry_id": session}
    )
    assert [e["rule"]["id"] for e in fits.reply["exercises"]] == [rule_id, rule_id]

    # Read only: both writes refused, nothing changed; reads still work.
    await change_agent_mode(sessions, person(ada_id), "read_only")
    for position, (name, arguments) in enumerate(
        (
            ("set_progression_rule", strength | {"text": "add 10 lb"}),
            ("remove_progression_rule", {"rule_id": rule_id}),
        ),
        start=3,
    ):
        refused = await call_tool(sessions, agent, turn, position, name, arguments)
        assert refused.result == {"error": "agent_mode_read_only"}, name
    assert await _scalar(owner_engine, AUDITED) == audited
    read = await call_tool(sessions, agent, turn, 5, "read_progression_rules", {})
    assert read.status == "done"

    # Ask first: drafted with the server's line, applied only by the person.
    await change_agent_mode(sessions, person(ada_id), "ask_first")
    asked = await agent_turn(sessions, ada_id)
    drafts = [
        ("set_progression_rule", strength | {"text": "add 10 lb"}),
        (
            "set_progression_rule",
            {"scope": {"system_id": ids["system"]}, "text": SYSTEM_RULE},
        ),
        (
            "set_progression_rule",
            {
                "scope": {"workout_exercise_id": ids["bench_in_upper"]},
                "text": TEMPLATE_RULE,
            },
        ),
    ]
    for position, (name, arguments) in enumerate(drafts):
        offered = await call_tool(sessions, agent, asked, position, name, arguments)
        assert offered.reply["offered"] is True, offered.reply
    assert await _scalar(owner_engine, AUDITED) == audited
    await offers_open(sessions, asked)
    [offer] = (await _ok(await ada.koach.get("/api/offers")))["offers"]
    assert [line["line"] for line in offer["lines"]] == [
        "Progression rule for strength sessions: \u201cadd 10 lb\u201d,"
        " instead of \u201cadd 5 lb\u201d",
        "Progression rule for system \u201cLift twice a week\u201d:"
        " \u201cadd 5 lb a week\u201d",
        "Progression rule for \u201cBench press\u201d in template \u201cUpper A\u201d:"
        " \u201cadd 2.5 kg when all sets hit 5\u201d",
    ]
    applied = await ada.koach.post(f"/api/offers/{offer['id']}/apply")
    assert applied.status_code == 200, applied.text
    assert {(r["scope"]["kind"], r["text"]) for r in await _rules(ada)} == {
        ("activity_type", "add 10 lb"),
        ("system", SYSTEM_RULE),
        ("template_exercise", TEMPLATE_RULE),
    }

    removing = await agent_turn(sessions, ada_id)
    drafted = await call_tool(
        sessions, agent, removing, 0, "remove_progression_rule", {"rule_id": rule_id}
    )
    assert drafted.reply["offered"] is True
    assert drafted.reply["line"] == {
        "untrusted_text": "Remove the progression rule for strength sessions:"
        " \u201cadd 10 lb\u201d"
    }
    assert len(await _rules(ada)) == 3
    await change_agent_mode(sessions, person(ada_id), "apply_directly")
    removed = await call_tool(
        sessions, agent, turn, 6, "remove_progression_rule", {"rule_id": rule_id}
    )
    assert removed.reply == {"rule_id": rule_id, "removed": True}
    assert {r["scope"]["kind"] for r in await _rules(ada)} == {
        "system",
        "template_exercise",
    }
