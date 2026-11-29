"""Workout templates and set targets (T14, D3, TRN-3, TRN-4, TDD 5.6).

Signs in through the real Keycloak, as tests/integration/test_training.py does,
and drives agents through the tool catalog with an agent actor. Waits are
polls of Postgres, never fixed sleeps. All data is synthetic.
"""

import asyncio
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from koach.repositories.base import ConflictError
from koach.services import templates
from koach.services.tools import CATALOG, call_tool
from koach.services.unit_of_work import Actor, unit_of_work
from tests.integration import test_auth
from tests.integration.test_progress import _statements
from tests.integration.test_training import _agent, _library, _signed_in, _turn

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions

pytestmark = pytest.mark.anyio

LB_135_KG = "61.23496995"


def _person(user_id: UUID) -> Actor:
    return Actor(user_id=user_id, source="person", interface="web")


def _five(exercise_id: str, load: str = "135") -> dict:
    """3 × 5 at `load` lb, with a warm-up first."""
    working = {"reps_min": 5, "reps_max": 5, "load": {"value": load, "unit": "lb"}}
    return {
        "exercise_id": exercise_id,
        "sets": [
            {"set_type": "warm_up", "reps_min": 5, "reps_max": 5, "rest_seconds": 60},
            *[working | {"rest_seconds": 180} for _ in range(3)],
        ],
    }


async def _create(browser, **body):
    return await browser.koach.post(
        "/api/templates",
        json={"id": str(uuid4()), "name": "Strength A", "activity_type": "strength"}
        | body,
    )


async def _ok(response) -> dict:
    assert response.status_code == 200, response.text
    return response.json()


async def _live_rows(owner_engine, template_id: str) -> list[tuple]:
    """The template's live set target rows, with their IDs, in order."""
    async with owner_engine.connect() as connection:
        rows = await connection.execute(
            text(
                "SELECT w.id, w.position, s.id, s.position FROM workout_exercises w"
                " JOIN set_targets s ON s.workout_exercise_id = w.id"
                " WHERE w.template_id = :t AND w.deleted_at IS NULL"
                " AND s.deleted_at IS NULL ORDER BY w.position, s.position"
            ),
            {"t": template_id},
        )
        return [tuple(row) for row in rows]


async def test_a_template_keeps_its_exercises_and_set_targets_in_metric(browsers):
    ada, _ = await _signed_in(browsers)
    library = await _library(ada)
    squat, plank = library["Back squat"]["id"], library["Plank"]["id"]
    carry = library["Farmer's carry"]["id"]
    created = await _ok(
        await _create(
            ada,
            exercises=[
                _five(squat),
                {
                    "exercise_id": library["Bench press"]["id"],
                    "sets": [
                        {"reps_min": 8, "reps_max": 12},
                        {"amrap": True, "reps_min": 5},
                    ],
                },
                {"exercise_id": plank, "sets": [{"duration_seconds": 45}]},
                {
                    "exercise_id": carry,
                    "sets": [
                        {
                            "distance": {"value": "40", "unit": "m"},
                            "load": {"value": "32", "unit": "kg"},
                        }
                    ],
                },
            ],
        )
    )
    squat_sets = created["exercises"][0]["sets"]
    assert [s["set_type"] for s in squat_sets] == ["warm_up"] + ["working"] * 3
    assert squat_sets[1]["load_kind"] == "absolute"
    assert squat_sets[1]["load_kg"] == LB_135_KG
    # The warm-up states no load: unknown, not 0.
    assert squat_sets[0]["load_kind"] is None and squat_sets[0]["load_kg"] is None
    bench = created["exercises"][1]["sets"]
    assert (bench[0]["reps_min"], bench[0]["reps_max"], bench[0]["amrap"]) == (
        8,
        12,
        False,
    )
    assert (bench[1]["reps_min"], bench[1]["reps_max"], bench[1]["amrap"]) == (
        5,
        None,
        True,
    )
    assert created["exercises"][2]["sets"][0]["duration_seconds"] == 45
    assert created["exercises"][3]["sets"][0]["distance_m"] == "40"
    read = await _ok(await ada.koach.get(f"/api/templates/{created['id']}"))
    assert read == created
    listed = await _ok(await ada.koach.get("/api/templates"))
    assert listed["templates"] == [created]


async def test_a_target_must_fit_how_its_exercise_is_measured(browsers):
    ada, _ = await _signed_in(browsers)
    library = await _library(ada)
    plank, squat = library["Plank"]["id"], library["Back squat"]["id"]
    for exercise, target in (
        (plank, {"reps_min": 5, "reps_max": 5}),  # a plank is held for time
        (plank, {}),  # a target states its amount
        (squat, {"duration_seconds": 30}),
        (squat, {"reps_min": 8, "reps_max": 5}),
        (squat, {"reps_min": 5}),  # neither exact nor a range
        (squat, {"amrap": True, "reps_max": 5}),
        # R1 refuses percentage loads (TRN-7 is R2's).
        (squat, {"reps_min": 5, "reps_max": 5, "load_percent": "75"}),
        (str(uuid4()), {"reps_min": 5, "reps_max": 5}),
    ):
        refused = await _create(
            ada, exercises=[{"exercise_id": exercise, "sets": [target]}]
        )
        assert refused.status_code == 422, (target, refused.text)
    # Pydantic refuses 0 reps before the service sees it.
    zero = await _create(
        ada, exercises=[{"exercise_id": squat, "sets": [{"reps_min": 0}]}]
    )
    assert zero.status_code == 422
    assert (await ada.koach.get("/api/templates")).json()["templates"] == []


async def test_the_checks_refuse_bad_rows_written_past_the_service(browsers, sessions):
    ada, ada_id = await _signed_in(browsers)
    squat = (await _library(ada))["Back squat"]["id"]
    template = await _ok(await _create(ada, exercises=[_five(squat)]))
    workout_exercise = await _scalar_in(
        sessions,
        ada_id,
        "SELECT id FROM workout_exercises WHERE template_id = :t",
        t=template["id"],
    )
    insert = (
        "INSERT INTO set_targets (id, user_id, workout_exercise_id, position,"
        " set_type, reps_min, reps_max, load_kind, load_kg, load_percent)"
        " VALUES (:id, :u, :w, 9, 'working', :rmin, :rmax, :kind, :kg, :pct)"
    )
    for name, values in (
        ("set_targets_reps", {"rmin": 0, "rmax": 0}),
        ("set_targets_reps_order", {"rmin": 6, "rmax": 5}),
        ("set_targets_load_matches_kind", {"kind": "absolute"}),
        ("set_targets_load_matches_kind", {"kg": "60"}),
        ("set_targets_load_matches_kind", {"kind": "absolute", "pct": "75"}),
        ("set_targets_load_matches_kind", {"kind": "percent", "kg": "60"}),
        ("set_targets_load_percent", {"kind": "percent", "pct": "101"}),
        ("set_targets_load_kind", {"kind": "relative", "kg": "60"}),
    ):
        params: dict[str, object] = {"rmin": 5, "rmax": 5, "kind": None, "kg": None}
        params["pct"] = None
        params |= values | {"id": uuid4(), "u": ada_id, "w": workout_exercise}
        with pytest.raises(DBAPIError, match=name):
            async with unit_of_work(_person(ada_id), sessions) as session:
                await session.execute(text(insert), params)
    # A workout exercise belongs to exactly one template or planned workout.
    with pytest.raises(DBAPIError, match="workout_exercises_one_owner"):
        async with unit_of_work(_person(ada_id), sessions) as session:
            await session.execute(
                text(
                    "INSERT INTO workout_exercises (id, user_id, position,"
                    " exercise_id) VALUES (:id, :u, 0, :x)"
                ),
                {"id": uuid4(), "u": ada_id, "x": squat},
            )


async def _scalar_in(sessions, user_id: UUID, sql: str, **params):
    async with unit_of_work(_person(user_id), sessions) as session:
        return await session.scalar(text(sql), params)


async def test_saving_the_whole_list_twice_gives_the_same_rows(browsers, owner_engine):
    ada, _ = await _signed_in(browsers)
    library = await _library(ada)
    squat, bench = library["Back squat"]["id"], library["Bench press"]["id"]
    template = await _ok(await _create(ada, exercises=[_five(squat)]))
    path = f"/api/templates/{template['id']}"
    body = {"exercises": [_five(bench, "115"), _five(squat, "140")]}
    first = await _ok(await ada.koach.patch(path, json=body))
    rows = await _live_rows(owner_engine, template["id"])
    audited = "SELECT count(*) FROM audit_log WHERE table_name = 'set_targets'"
    before = await _scalar(owner_engine, audited)
    again = await _ok(await ada.koach.patch(path, json=body))
    assert again == first
    # The same rows, not a fresh copy, and nothing written.
    assert await _live_rows(owner_engine, template["id"]) == rows
    assert await _scalar(owner_engine, audited) == before
    assert [e["exercise_id"] for e in first["exercises"]] == [bench, squat]
    # Creating again with the same ID and input returns it; other input conflicts.
    create = {
        "id": str(uuid4()),
        "name": "Strength B",
        "activity_type": "strength",
        "exercises": [_five(squat)],
    }
    made = await _ok(await ada.koach.post("/api/templates", json=create))
    assert await _ok(await ada.koach.post("/api/templates", json=create)) == made
    other = create | {"exercises": [_five(bench)]}
    clash = await ada.koach.post("/api/templates", json=other)
    assert clash.status_code == 409, clash.text


async def test_two_overlapping_saves_one_conflicts_and_its_retry_wins(
    browsers, sessions, owner_engine
):
    ada, ada_id = await _signed_in(browsers)
    library = await _library(ada)
    squat, bench = library["Back squat"]["id"], library["Bench press"]["id"]
    template_id = UUID((await _ok(await _create(ada, exercises=[_five(squat)])))["id"])
    lists = {
        "bench": [templates.ExerciseTargets(UUID(bench), [templates.target_in(
            reps_min=5, reps_max=5)])],
        # An empty list meets no live position, so it must still conflict.
        "empty": [],
    }  # fmt: skip

    async def save(name: str):
        return await templates.edit_template(
            sessions, _person(ada_id), template_id, exercises=lists[name]
        )

    # Hold the old rows, so both saves start and wait on them together.
    async with owner_engine.connect() as holder:
        await holder.execute(
            text(
                "SELECT id FROM workout_exercises WHERE template_id = :t"
                " AND deleted_at IS NULL FOR UPDATE"
            ),
            {"t": template_id},
        )
        tasks = {name: asyncio.create_task(save(name)) for name in lists}
        waiting = "SELECT count(*) FROM pg_locks WHERE NOT granted"
        while await _scalar(owner_engine, waiting) < 2:
            await asyncio.sleep(0)  # yield, then poll again
        await holder.rollback()
    results = await asyncio.gather(*tasks.values(), return_exceptions=True)
    outcome = dict(zip(tasks, results, strict=True))
    conflicted = [n for n, r in outcome.items() if isinstance(r, ConflictError)]
    assert len(conflicted) == 1, outcome
    # Its retry replaces the list again, so the later save still wins.
    (later,) = conflicted
    retried = await save(later)
    final = await templates.get_template(sessions, ada_id, template_id)
    assert [e.row.exercise_id for e in final.exercises] == [
        e.exercise_id for e in lists[later]
    ]
    assert len(retried.exercises) == len(lists[later])
    # One live list: never two.
    live = await _live_rows(owner_engine, str(template_id))
    assert len(live) == len(lists[later])


async def test_a_set_target_fixes_how_its_exercise_is_measured(browsers):
    ada, _ = await _signed_in(browsers)
    lunge = (await _library(ada))["Walking lunge"]["id"]
    await _ok(await _create(ada, exercises=[_five(lunge)]))
    fixed = await ada.koach.patch(
        f"/api/exercises/{lunge}", json={"measured_by": "distance"}
    )
    assert fixed.status_code == 409
    assert fixed.json()["error"]["code"] == "exercise_measured_by_fixed"


async def test_removing_the_template_frees_how_its_exercise_is_measured(browsers):
    ada, _ = await _signed_in(browsers)
    lunge = (await _library(ada))["Walking lunge"]["id"]
    template = await _ok(await _create(ada, exercises=[_five(lunge)]))
    removed = await ada.koach.delete(f"/api/templates/{template['id']}")
    assert removed.status_code == 204
    freed = await ada.koach.patch(
        f"/api/exercises/{lunge}", json={"measured_by": "distance"}
    )
    assert freed.status_code == 200, freed.text


async def test_a_blank_name_is_refused(browsers):
    ada, _ = await _signed_in(browsers)
    refused = await _create(ada, name="   ")
    assert refused.status_code == 422, refused.text
    assert refused.json()["error"]["details"][0]["field"] == "name"


async def test_removing_a_template_repeats_safely_and_hides_it(browsers):
    ada, _ = await _signed_in(browsers)
    squat = (await _library(ada))["Back squat"]["id"]
    template = await _ok(await _create(ada, exercises=[_five(squat)]))
    path = f"/api/templates/{template['id']}"
    assert (await ada.koach.delete(path)).status_code == 204
    assert (await ada.koach.delete(path)).status_code == 204
    assert (await ada.koach.get(path)).status_code == 404
    assert (await ada.koach.patch(path, json={"name": "B"})).status_code == 404
    assert (await ada.koach.get("/api/templates")).json()["templates"] == []


async def test_another_users_template_and_exercise_are_refused(browsers):
    ada, _ = await _signed_in(browsers, "ada")
    grace, _ = await _signed_in(browsers, "grace")
    ada_squat = (await _library(ada))["Back squat"]["id"]
    template = await _ok(await _create(ada, exercises=[_five(ada_squat)]))
    path = f"/api/templates/{template['id']}"
    assert (await grace.koach.get(path)).status_code == 404
    assert (await grace.koach.delete(path)).status_code == 204  # changes nothing
    assert (await ada.koach.get(path)).status_code == 200
    refused = await _create(grace, exercises=[_five(ada_squat)])
    assert refused.status_code == 422


async def test_listing_templates_takes_the_same_queries_for_any_number(
    browsers, sessions, app_engine
):
    """No N+1: each query is a round trip to Neon."""
    ada, ada_id = await _signed_in(browsers)
    library = await _library(ada)
    squat, bench = library["Back squat"]["id"], library["Bench press"]["id"]

    async def count() -> int:
        with _statements(app_engine) as seen:
            found = await templates.list_templates(sessions, ada_id)
        assert found
        return len(seen)

    await _ok(await _create(ada, name="A", exercises=[_five(squat)]))
    few = await count()
    for n in range(6):
        await _ok(
            await _create(ada, name=f"T{n}", exercises=[_five(squat), _five(bench)])
        )
    assert await count() == few
    # Templates, their exercises and their set targets: three reads.
    assert few <= 3, few


async def test_every_template_operation_is_an_agent_tool():
    operations = {tool.operation: tool for tool in CATALOG.values()}
    for operation, writes in (
        ("GET /api/templates", False),
        ("GET /api/templates/{template_id}", False),
        ("POST /api/templates", True),
        ("PATCH /api/templates/{template_id}", True),
        ("DELETE /api/templates/{template_id}", True),
    ):
        assert operations[operation].writes is writes, operation


async def test_the_agent_saves_a_templates_whole_list_through_its_tool(
    browsers, sessions, owner_engine
):
    ada, ada_id = await _signed_in(browsers)
    agent = _agent(ada_id)
    library = await _library(ada)
    squat, bench = library["Back squat"]["id"], library["Bench press"]["id"]
    turn = await _turn(sessions, ada_id)
    arguments = {
        "name": "Strength A",
        "activity_type": "strength",
        "exercises": [_five(squat)],
    }
    created = await call_tool(sessions, agent, turn, 0, "create_template", arguments)
    assert created.status == "done", created.result
    template_id = created.reply["id"]
    # The same Turn and position again creates nothing new.
    again = await call_tool(sessions, agent, turn, 0, "create_template", arguments)
    assert again.result == {"template_id": template_id}
    assert created.result == {"template_id": template_id}

    # The person's own template: the agent replaces its whole list too.
    mine = await _ok(await _create(ada, name="Mine", exercises=[_five(squat)]))
    edited = await call_tool(
        sessions,
        agent,
        turn,
        1,
        "edit_template",
        {"template_id": mine["id"], "exercises": [_five(bench, "115")]},
    )
    assert edited.status == "done", edited.result
    read = await _ok(await ada.koach.get(f"/api/templates/{mine['id']}"))
    assert [e["exercise_id"] for e in read["exercises"]] == [bench]
    # The audit log credits the agent with the new rows.
    assert (
        await _scalar(
            owner_engine,
            "SELECT DISTINCT source || ' ' || agent_id FROM audit_log"
            " WHERE table_name = 'set_targets' AND operation = 'INSERT'"
            " AND (after->>'id')::uuid IN (SELECT s.id FROM set_targets s"
            " JOIN workout_exercises w ON w.id = s.workout_exercise_id"
            " WHERE w.template_id = :t AND s.deleted_at IS NULL)",
            t=mine["id"],
        )
        == "agent koach"
    )
    listed = await call_tool(sessions, agent, turn, 2, "list_templates", {})
    assert {t["name"]["untrusted_text"] for t in listed.reply["templates"]} == {
        "Strength A",
        "Mine",
    }
    removed = await call_tool(
        sessions, agent, turn, 3, "remove_template", {"template_id": mine["id"]}
    )
    assert removed.status == "done", removed.result
    assert (await ada.koach.get(f"/api/templates/{mine['id']}")).status_code == 404


async def test_read_only_refuses_every_template_write_and_stores_nothing(
    browsers, sessions, owner_engine
):
    ada, ada_id = await _signed_in(browsers)
    agent = _agent(ada_id)
    squat = (await _library(ada))["Back squat"]["id"]
    mine = await _ok(await _create(ada, exercises=[_five(squat)]))
    await ada.koach.put("/api/agent-mode", json={"agent_mode": "read_only"})
    turn = await _turn(sessions, ada_id)
    writes = [
        (
            "create_template",
            {"name": "B", "activity_type": "strength", "exercises": [_five(squat)]},
        ),
        ("edit_template", {"template_id": mine["id"], "exercises": []}),
        ("edit_template", {"template_id": mine["id"], "name": "Renamed"}),
        ("remove_template", {"template_id": mine["id"]}),
    ]
    written = "SELECT count(*) FROM audit_log WHERE table_name <> 'tool_calls'"
    before = await _scalar(owner_engine, written)
    for position, (name, arguments) in enumerate(writes):
        refused = await call_tool(sessions, agent, turn, position, name, arguments)
        assert refused.status == "failed"
        assert refused.result == {"error": "agent_mode_read_only"}, name
    assert await _scalar(owner_engine, written) == before
    assert await _ok(await ada.koach.get(f"/api/templates/{mine['id']}")) == mine
    # Reads still work in Read only.
    listed = await call_tool(sessions, agent, turn, 9, "list_templates", {})
    assert listed.status == "done" and len(listed.reply["templates"]) == 1


async def test_koach_app_cannot_delete_template_rows_or_edit_a_list_in_place(
    browsers, app_engine
):
    ada, ada_id = await _signed_in(browsers)
    squat = (await _library(ada))["Back squat"]["id"]
    await _ok(await _create(ada, exercises=[_five(squat)]))
    actor = (
        "SELECT set_config('koach.user_id', :u, true),"
        " set_config('koach.source', 'person', true),"
        " set_config('koach.interface', 'web', true)"
    )
    for statement in (
        "DELETE FROM set_targets",
        "DELETE FROM workout_exercises",
        "DELETE FROM workout_templates",
        # Lists are replaced, never rewritten in place.
        "UPDATE set_targets SET load_kg = 1",
        "UPDATE workout_exercises SET exercise_id = exercise_id",
        "UPDATE workout_templates SET user_id = user_id",
    ):
        with pytest.raises(DBAPIError, match="permission denied"):
            async with app_engine.begin() as connection:
                await connection.execute(text(actor), {"u": str(ada_id)})
                await connection.execute(text(statement))
