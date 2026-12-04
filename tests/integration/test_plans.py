"""Plan items, planned rest and outcomes (T15, PLAN-1 to PLAN-7, PLAN-11, D6, D13).

Signs in through the real Keycloak, as tests/integration/test_templates.py
does, and drives agents through the tool catalog with an agent actor. Waits are
polls of Postgres, never fixed sleeps. All data is synthetic. Dates are fixed:
the week of Mon 23 Nov 2026.
"""

import asyncio
from datetime import date
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from koach.domain.plans import OutcomeKind
from koach.repositories.base import ConflictError
from koach.services import plans
from koach.services.entries import delete_entry
from koach.services.outcomes import set_outcome
from koach.services.tools import CATALOG, call_tool
from koach.services.unit_of_work import Actor, unit_of_work
from tests.integration import test_auth
from tests.integration.conftest import suggestions_settled
from tests.integration.test_progress import _statements
from tests.integration.test_templates import _create, _five, _ok
from tests.integration.test_training import _agent, _library, _signed_in, _turn

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions

pytestmark = pytest.mark.anyio


def shape(exercises: list[dict]) -> list[dict]:
    """Exercises and their targets without row IDs: a plan copies a template's
    targets into rows of its own (T73 gave each target its `id`). `shown`, the
    agent's reads' text in the person's units, is left out too."""
    return [
        {
            "exercise_id": e["exercise_id"],
            "sets": [
                {k: v for k, v in t.items() if k not in ("id", "shown")}
                for t in e["sets"]
            ],
        }
        for e in exercises
    ]


MONDAY, TUESDAY, WEDNESDAY = "2026-11-23", "2026-11-24", "2026-11-25"
SUNDAY = "2026-11-29"
WEEK = {"from": MONDAY, "to": SUNDAY}
LB_135_KG = "61.23496995"

# The tables that hold what a plan item intended.
INTENDED = ("plan_items", "planned_workouts", "workout_exercises", "set_targets")


def _person(user_id: UUID) -> Actor:
    return Actor(user_id=user_id, source="person", interface="web")


async def _plan(browser, **body):
    return await browser.koach.post(
        "/api/planned-workouts",
        json={"id": str(uuid4()), "local_date": MONDAY} | body,
    )


async def _rest(browser, day: str = TUESDAY, plan_id: str | None = None):
    return await browser.koach.post(
        "/api/planned-rest", json={"id": plan_id or str(uuid4()), "local_date": day}
    )


async def _session(browser, day: str = MONDAY, **body):
    return await browser.koach.post(
        "/api/training-sessions",
        json={"id": str(uuid4()), "local_date": day, "activity_type": "strength"}
        | body,
    )


async def _done(browser, plan: dict, entry_id: str | None = None):
    """One-tap Done: a session of the plan's activity type that fulfils it."""
    return await browser.koach.post(
        "/api/training-sessions",
        json={
            "id": entry_id or str(uuid4()),
            "local_date": plan["local_date"],
            "activity_type": plan["workout"]["activity_type"],
            "fulfils": plan["id"],
        },
    )


async def _outcome(browser, plan_id: str, **body):
    return await browser.koach.put(f"/api/plan-items/{plan_id}/outcome", json=body)


async def _read(browser, plan_id: str) -> dict:
    return await _ok(await browser.koach.get(f"/api/plan-items/{plan_id}"))


async def _strength_a(browser) -> tuple[dict, dict]:
    library = await _library(browser)
    template = await _ok(
        await _create(browser, exercises=[_five(library["Back squat"]["id"])])
    )
    return template, library


async def test_planning_from_a_template_copies_it_and_a_later_edit_leaves_the_plan(
    browsers,
):
    ada, _ = await _signed_in(browsers)
    template, library = await _strength_a(ada)
    planned = await _ok(await _plan(ada, template_id=template["id"]))
    assert planned["kind"] == "workout" and planned["outcome"] is None
    workout = planned["workout"]
    assert (workout["name"], workout["activity_type"]) == ("Strength A", "strength")
    assert workout["template_id"] == template["id"]
    # A template's exercises also carry their own IDs (T50); a copy has new rows.
    assert shape(workout["exercises"]) == shape(template["exercises"])
    assert workout["exercises"][0]["sets"][1]["load_kg"] == LB_135_KG

    bench = library["Bench press"]["id"]
    await _ok(
        await ada.koach.patch(
            f"/api/templates/{template['id']}",
            json={"name": "Strength A2", "exercises": [_five(bench, "95")]},
        )
    )
    assert (await _read(ada, planned["id"]))["workout"] == workout
    # Removing the template leaves the plan and its copy too.
    await ada.koach.delete(f"/api/templates/{template['id']}")
    assert (await _read(ada, planned["id"]))["workout"] == workout

    # Planning again with the same ID returns it, even after the template changed.
    again = await ada.koach.post(
        "/api/planned-workouts",
        json={"id": planned["id"], "local_date": MONDAY, "template_id": template["id"]},
    )
    assert (await _ok(again)) == planned
    # From a template, the activity and targets come from it.
    mixed = await _plan(ada, template_id=template["id"], activity_type="run")
    assert mixed.status_code == 422, mixed.text


async def test_a_workout_planned_without_a_template_and_one_of_another_user(browsers):
    ada, _ = await _signed_in(browsers, "ada")
    grace, _ = await _signed_in(browsers, "grace")
    ride = await _ok(await _plan(ada, name="Long ride", activity_type="ride"))
    assert ride["workout"]["exercises"] == [] and ride["workout"]["template_id"] is None
    assert (await _plan(ada, name="No activity")).status_code == 422
    assert (await _plan(ada, name="  ", activity_type="ride")).status_code == 422
    template, _ = await _strength_a(ada)
    # Another User's template and plan items are not theirs to use or see.
    assert (await _plan(grace, template_id=template["id"])).status_code == 422
    assert (await grace.koach.get(f"/api/plan-items/{ride['id']}")).status_code == 404
    assert (await _outcome(grace, ride["id"], outcome="skipped")).status_code == 404
    assert (
        await grace.koach.delete(f"/api/plan-items/{ride['id']}")
    ).status_code == 204
    assert (await _read(ada, ride["id"]))["outcome"] is None


async def test_done_records_the_outcome_and_an_empty_session_once(browsers):
    ada, _ = await _signed_in(browsers)
    template, _ = await _strength_a(ada)
    planned = await _ok(await _plan(ada, template_id=template["id"]))
    entry_id = str(uuid4())
    done = await _ok(await _done(ada, planned, entry_id))
    # Only what the plan says for certain: the activity type. Its targets are
    # not evidence of what was lifted (D13).
    assert done["id"] == entry_id and done["activity_type"] == "strength"
    assert done["sets"] == [] and done["duration_seconds"] is None
    recorded = await _read(ada, planned["id"])
    assert recorded["outcome"]["outcome"] == "done"
    assert recorded["outcome"]["entry_id"] == entry_id
    assert recorded["outcome"]["source"] == "person"
    # Pressing Done again returns the same entry and the same outcome.
    again = await _ok(await _done(ada, planned, entry_id))
    assert again["id"] == entry_id
    assert await _read(ada, planned["id"]) == recorded
    sessions = await _ok(await ada.koach.get("/api/training-sessions", params=WEEK))
    assert [s["id"] for s in sessions["training_sessions"]] == [entry_id]
    # A second tap from another device, with a new ID, makes no second session.
    other = await _done(ada, planned)
    assert other.status_code == 409, other.text
    assert other.json()["error"]["code"] == "plan_item_recorded"
    sessions = await _ok(await ada.koach.get("/api/training-sessions", params=WEEK))
    assert len(sessions["training_sessions"]) == 1


async def test_done_on_planned_rest_records_the_outcome_only(browsers, owner_engine):
    ada, ada_id = await _signed_in(browsers)
    rest = await _ok(await _rest(ada))
    assert rest["kind"] == "rest" and rest["workout"] is None
    entries = "SELECT count(*) FROM entries WHERE user_id = :u"
    before = await _scalar(owner_engine, entries, u=ada_id)
    done = await _ok(await _outcome(ada, rest["id"], outcome="done"))
    assert done["outcome"]["outcome"] == "done"
    assert done["outcome"]["entry_id"] is None
    assert await _scalar(owner_engine, entries, u=ada_id) == before
    # Rest is done, skipped or replaced; it has no entry to be done with.
    session = await _ok(await _session(ada, TUESDAY))
    for refused in (
        {"outcome": "partly_done"},
        {"outcome": "done", "entry_id": session["id"]},
    ):
        response = await _outcome(ada, rest["id"], **refused)
        assert response.status_code == 422, (refused, response.text)
    # A date has one planned rest: a second Rest day returns the first.
    assert (await _ok(await _rest(ada)))["id"] == rest["id"]


async def test_outcomes_take_only_what_fits_them(browsers):
    ada, _ = await _signed_in(browsers)
    planned = await _ok(await _plan(ada, name="Run", activity_type="run"))
    session = await _ok(await _session(ada, activity_type="run"))
    meal = await _ok(
        await ada.koach.post(
            "/api/meals", json={"id": str(uuid4()), "local_date": MONDAY}
        )
    )
    for refused in (
        {"outcome": "replaced"},  # replaced names what happened instead
        {"outcome": "skipped", "entry_id": session["id"]},
        {"outcome": "done", "reason": "felt good"},  # only a skip has a reason
        {"outcome": "done", "entry_id": meal["id"]},  # not a training session
        {"outcome": "done", "entry_id": str(uuid4())},
    ):
        response = await _outcome(ada, planned["id"], **refused)
        assert response.status_code == 422, (refused, response.text)
    skipped = await _ok(
        await _outcome(ada, planned["id"], outcome="skipped", reason=" Sore knee ")
    )
    assert skipped["outcome"]["reason"] == "Sore knee"
    # Setting it again changes nothing; changing it replaces it.
    again = await _ok(
        await _outcome(ada, planned["id"], outcome="skipped", reason="Sore knee")
    )
    assert again["outcome"] == skipped["outcome"]
    partly = await _ok(
        await _outcome(
            ada, planned["id"], outcome="partly_done", entry_id=session["id"]
        )
    )
    assert partly["outcome"]["outcome"] == "partly_done"
    cleared = await _ok(
        await ada.koach.delete(f"/api/plan-items/{planned['id']}/outcome")
    )
    assert cleared["outcome"] is None
    # Clearing leaves the session in the log.
    assert (
        await ada.koach.get(f"/api/training-sessions/{session['id']}")
    ).status_code == 200


async def test_deleting_the_fulfilling_entry_makes_the_plan_item_unrecorded(browsers):
    ada, _ = await _signed_in(browsers)
    planned = await _ok(await _plan(ada, name="Strength", activity_type="strength"))
    done = await _ok(await _done(ada, planned))
    deleted = await ada.koach.delete(f"/api/entries/{done['id']}")
    assert deleted.status_code == 204, deleted.text
    assert (await _read(ada, planned["id"]))["outcome"] is None
    # Unrecorded again, so it can be done again.
    assert (await _done(ada, planned)).status_code == 200


async def test_an_entry_on_another_date_fulfils_it_and_says_when(browsers):
    ada, _ = await _signed_in(browsers)
    planned = await _ok(await _plan(ada, name="Strength", activity_type="strength"))
    wednesday = await _ok(await _session(ada, WEDNESDAY, fulfils=planned["id"]))
    recorded = await _read(ada, planned["id"])
    assert recorded["local_date"] == MONDAY
    assert recorded["outcome"]["entry_id"] == wednesday["id"]
    assert recorded["outcome"]["entry_local_date"] == WEDNESDAY
    # Moving the session moves when it was done, not the plan.
    await _ok(
        await ada.koach.patch(
            f"/api/training-sessions/{wednesday['id']}", json={"local_date": TUESDAY}
        )
    )
    moved = await _read(ada, planned["id"])
    assert (moved["local_date"], moved["outcome"]["entry_local_date"]) == (
        MONDAY,
        TUESDAY,
    )
    # A session can fulfil only a plan item of the User's.
    unknown = await _session(ada, fulfils=str(uuid4()))
    assert unknown.status_code == 422, unknown.text
    assert unknown.json()["error"]["details"][0]["field"] == "fulfils"


async def test_no_recording_path_writes_what_a_plan_item_intended(
    browsers, sessions, owner_engine
):
    ada, ada_id = await _signed_in(browsers)
    template, _ = await _strength_a(ada)
    planned = await _ok(await _plan(ada, template_id=template["id"]))
    rest = await _ok(await _rest(ada))
    other = await _ok(await _plan(ada, name="Ride", activity_type="ride"))
    intended = (
        "SELECT count(*) FROM audit_log WHERE table_name IN"
        " ('plan_items', 'planned_workouts', 'workout_exercises', 'set_targets')"
        " AND user_id = :u"
    )
    before = await _scalar(owner_engine, intended, u=ada_id)
    snapshot = await _intended_rows(owner_engine, ada_id)
    agent = _agent(ada_id)
    turn = await _turn(sessions, ada_id)

    # Every way an outcome is recorded, changed, cleared or undone.
    done = await _ok(await _done(ada, planned))
    await _ok(await _outcome(ada, planned["id"], outcome="partly_done"))
    await _ok(await _outcome(ada, planned["id"], outcome="skipped", reason="Busy"))
    await _ok(await ada.koach.delete(f"/api/plan-items/{planned['id']}/outcome"))
    await _ok(
        await _outcome(ada, planned["id"], outcome="replaced", entry_id=done["id"])
    )
    await ada.koach.delete(f"/api/entries/{done['id']}")
    session = await _ok(await _session(ada, TUESDAY))
    await _ok(
        await _outcome(ada, rest["id"], outcome="replaced", entry_id=session["id"])
    )
    await _ok(await _outcome(ada, rest["id"], outcome="done"))
    for position, (tool, arguments) in enumerate(
        (
            ("record_outcome", {"plan_item_id": other["id"], "outcome": "skipped"}),
            ("clear_outcome", {"plan_item_id": other["id"]}),
            (
                "record_training_session",
                {
                    "local_date": WEDNESDAY,
                    "activity_type": "ride",
                    "fulfils": other["id"],
                },
            ),
        )
    ):
        called = await call_tool(sessions, agent, turn, position, tool, arguments)
        assert called.status == "done", (tool, called.result)

    assert await _scalar(owner_engine, intended, u=ada_id) == before
    assert await _intended_rows(owner_engine, ada_id) == snapshot


async def _intended_rows(owner_engine, user_id: UUID) -> dict[str, list]:
    found = {}
    async with owner_engine.connect() as connection:
        for table in INTENDED:
            rows = await connection.execute(
                text(f"SELECT * FROM {table} WHERE user_id = :u ORDER BY id"),
                {"u": user_id},
            )
            found[table] = [tuple(row) for row in rows]
    return found


async def test_a_plan_item_with_an_outcome_keeps_what_it_intended(browsers):
    ada, _ = await _signed_in(browsers)
    template, library = await _strength_a(ada)
    planned = await _ok(await _plan(ada, template_id=template["id"]))
    path = f"/api/planned-workouts/{planned['id']}"
    # Unrecorded, it can be moved, renamed and given a new list.
    bench = library["Bench press"]["id"]
    revised = await _ok(
        await ada.koach.patch(
            path,
            json={
                "local_date": WEDNESDAY,
                "name": "Heavy day",
                "exercises": [_five(bench, "115")],
            },
        )
    )
    assert revised["local_date"] == WEDNESDAY
    assert revised["workout"]["name"] == "Heavy day"
    assert [e["exercise_id"] for e in revised["workout"]["exercises"]] == [bench]
    assert await _ok(await ada.koach.patch(path, json={"name": "Heavy day"})) == revised

    await _ok(await _outcome(ada, planned["id"], outcome="skipped"))
    for body in ({"name": "Other"}, {"local_date": MONDAY}, {"exercises": []}):
        refused = await ada.koach.patch(path, json=body)
        assert refused.status_code == 409, (body, refused.text)
        assert refused.json()["error"]["code"] == "plan_item_recorded"
    removed = await ada.koach.delete(f"/api/plan-items/{planned['id']}")
    assert removed.status_code == 409
    assert (await _read(ada, planned["id"]))["workout"] == revised["workout"]
    # Cleared, it can be removed, and removing again changes nothing.
    await ada.koach.delete(f"/api/plan-items/{planned['id']}/outcome")
    assert (
        await ada.koach.delete(f"/api/plan-items/{planned['id']}")
    ).status_code == 204
    assert (
        await ada.koach.delete(f"/api/plan-items/{planned['id']}")
    ).status_code == 204
    assert (await ada.koach.get(f"/api/plan-items/{planned['id']}")).status_code == 404
    # Rest is not a planned workout to revise.
    rest = await _ok(await _rest(ada))
    rest_edit = await ada.koach.patch(
        f"/api/planned-workouts/{rest['id']}", json={"name": "x"}
    )
    assert rest_edit.status_code == 409
    assert rest_edit.json()["error"]["code"] == "not_a_planned_workout"


async def test_training_on_planned_rest_is_offered_as_replaced_never_assumed(
    browsers, sessions
):
    ada, ada_id = await _signed_in(browsers)
    rest = await _ok(await _rest(ada))
    session = await _ok(await _session(ada, TUESDAY))
    assert session["replace_rest_offer"] == rest["id"]
    # Nothing is assumed: without the tap the rest stays unrecorded.
    assert (await _read(ada, rest["id"]))["outcome"] is None
    accepted = await _ok(
        await _outcome(ada, rest["id"], outcome="replaced", entry_id=session["id"])
    )
    assert accepted["outcome"]["outcome"] == "replaced"
    assert accepted["outcome"]["entry_id"] == session["id"]
    assert accepted["outcome"]["source"] == "person"
    # Once recorded, a later session that day offers nothing.
    later = await _ok(await _session(ada, TUESDAY))
    assert later["replace_rest_offer"] is None

    # The agent's session carries the same offer; the person's tap records it.
    thursday = "2026-11-26"
    other_rest = await _ok(await _rest(ada, thursday))
    turn = await _turn(sessions, ada_id)
    by_agent = await call_tool(
        sessions,
        _agent(ada_id),
        turn,
        0,
        "record_training_session",
        {"local_date": thursday, "activity_type": "run"},
    )
    assert by_agent.reply["replace_rest_offer"] == other_rest["id"]
    assert by_agent.result["replace_rest_offer"] == other_rest["id"]
    assert (await _read(ada, other_rest["id"]))["outcome"] is None
    tapped = await _ok(
        await _outcome(
            ada,
            other_rest["id"],
            outcome="replaced",
            entry_id=by_agent.result["entry_id"],
        )
    )
    assert tapped["outcome"]["source"] == "person"
    assert tapped["outcome"]["agent_id"] is None


async def test_two_outcomes_at_once_leave_one_current_outcome(
    browsers, sessions, owner_engine
):
    ada, ada_id = await _signed_in(browsers)
    planned = await _ok(await _plan(ada, name="Run", activity_type="run"))
    plan_id = UUID(planned["id"])

    async def record(outcome: OutcomeKind):
        return await plans.record_outcome(
            sessions, _person(ada_id), plan_id, outcome=outcome
        )

    # Hold the plan item, so both writes start and wait on it together.
    async with owner_engine.connect() as holder:
        await holder.execute(
            text("SELECT id FROM plan_items WHERE id = :p FOR UPDATE"), {"p": plan_id}
        )
        tasks = [asyncio.create_task(record(o)) for o in ("skipped", "partly_done")]
        waiting = "SELECT count(*) FROM pg_locks WHERE NOT granted"
        while await _scalar(owner_engine, waiting) < 2:
            await asyncio.sleep(0)  # yield, then poll again
        await holder.rollback()
    results = await asyncio.gather(*tasks)
    live = await _scalar(
        owner_engine,
        "SELECT count(*) FROM outcomes WHERE plan_item_id = :p AND deleted_at IS NULL",
        p=plan_id,
    )
    assert live == 1
    # The later of the two is the current one, and both are in the history.
    current = (await _read(ada, planned["id"]))["outcome"]["outcome"]
    assert current in {"skipped", "partly_done"}
    assert {r.outcome.outcome for r in results} == {"skipped", "partly_done"}
    assert (
        await _scalar(
            owner_engine,
            "SELECT count(*) FROM outcomes WHERE plan_item_id = :p",
            p=plan_id,
        )
        == 2
    )


async def test_two_done_taps_with_one_entry_id_at_once_make_one_session(
    browsers, owner_engine
):
    ada, _ = await _signed_in(browsers)
    planned = await _ok(await _plan(ada, name="Run", activity_type="run"))
    entry_id = str(uuid4())
    # Hold the plan item, so the retry starts before the first tap commits.
    async with owner_engine.connect() as holder:
        await holder.execute(
            text("SELECT id FROM plan_items WHERE id = :p FOR UPDATE"),
            {"p": planned["id"]},
        )
        taps = [asyncio.create_task(_done(ada, planned, entry_id)) for _ in range(2)]
        waiting = "SELECT count(*) FROM pg_locks WHERE NOT granted"
        while await _scalar(owner_engine, waiting) < 2:
            await asyncio.sleep(0)  # yield, then poll again
        await holder.rollback()
    answers = await asyncio.gather(*taps)
    assert {a.status_code for a in answers} <= {200, 201}, [a.text for a in answers]
    assert {a.json()["id"] for a in answers} == {entry_id}
    outcome = (await _read(ada, planned["id"]))["outcome"]
    assert (outcome["outcome"], outcome["entry_id"]) == ("done", entry_id)


async def test_deleting_an_entry_while_an_outcome_links_it_clears_that_outcome(
    browsers, sessions, owner_engine
):
    ada, ada_id = await _signed_in(browsers)
    planned = await _ok(await _plan(ada, name="Run", activity_type="run"))
    logged = await _ok(await _session(ada, activity_type="run"))
    person = _person(ada_id)
    async with unit_of_work(person, sessions) as session:
        await set_outcome(
            session,
            person,
            UUID(planned["id"]),
            outcome="done",
            entry_id=UUID(logged["id"]),
        )
        # The delete starts before the outcome commits, and waits for it.
        deleting = asyncio.create_task(
            delete_entry(sessions, person, UUID(logged["id"]))
        )
        waiting = "SELECT count(*) FROM pg_locks WHERE NOT granted"
        while not deleting.done() and await _scalar(owner_engine, waiting) < 1:
            await asyncio.sleep(0)  # yield, then poll again
    await deleting
    assert (await _read(ada, planned["id"]))["outcome"] is None


@pytest.mark.parametrize(
    "other",
    [
        {"local_date": TUESDAY},
        {"name": "Ride"},
        {"activity_type": "ride"},
        {"exercises": "other"},
    ],
    ids=["date", "name", "activity", "targets"],
)
async def test_planning_an_id_again_with_other_input_is_a_conflict(browsers, other):
    ada, _ = await _signed_in(browsers)
    library = await _library(ada)
    body = {
        "id": str(uuid4()),
        "name": "Run",
        "activity_type": "run",
        "exercises": [_five(library["Back squat"]["id"])],
    }
    await _ok(await _plan(ada, **body))
    if other.get("exercises") == "other":
        other = {"exercises": [_five(library["Back squat"]["id"], load="185")]}
    again = await _plan(ada, **(body | other))
    assert again.status_code == 409, again.text
    assert (await _ok(await _plan(ada, **body)))["id"] == body["id"]


async def test_a_date_lists_its_planned_rest_before_its_workouts(browsers):
    ada, _ = await _signed_in(browsers)
    workout = await _ok(await _plan(ada, name="Run", activity_type="run"))
    rest = await _ok(await _rest(ada, day=MONDAY))
    listed = await _ok(await ada.koach.get("/api/plan-items", params=WEEK))
    assert [p["id"] for p in listed["plan_items"]] == [rest["id"], workout["id"]]


async def test_the_database_keeps_one_live_outcome_and_one_rest_a_date(
    browsers, sessions
):
    ada, ada_id = await _signed_in(browsers)
    planned = await _ok(await _plan(ada, name="Run", activity_type="run"))
    await _ok(await _outcome(ada, planned["id"], outcome="skipped"))
    rest = await _ok(await _rest(ada))
    for name, statement, params in (
        (
            "uq_outcomes_plan_item",
            "INSERT INTO outcomes (id, user_id, plan_item_id, outcome, source)"
            " VALUES (:id, :u, :p, 'done', 'person')",
            {"p": planned["id"]},
        ),
        (
            "uq_plan_items_rest_date",
            "INSERT INTO plan_items (id, user_id, kind, local_date)"
            " VALUES (:id, :u, 'rest', :d)",
            {"d": rest["local_date"]},
        ),
        (
            "outcomes_replaced_has_entry",
            "INSERT INTO outcomes (id, user_id, plan_item_id, outcome, source)"
            " VALUES (:id, :u, :p, 'replaced', 'person')",
            {"p": rest["id"]},
        ),
    ):
        # A unique index's violation reaches the caller as a conflict (409).
        refused = ConflictError if name.startswith("uq_") else DBAPIError
        with pytest.raises(refused) as raised:
            async with unit_of_work(_person(ada_id), sessions) as session:
                await session.execute(
                    text(statement),
                    {"id": uuid4(), "u": ada_id}
                    | {
                        k: date.fromisoformat(v) if k == "d" else v
                        for k, v in params.items()
                    },
                )
        if refused is DBAPIError:
            assert name in str(raised.value)


async def test_koach_app_cannot_rewrite_a_plan_or_delete_its_rows(browsers, app_engine):
    ada, ada_id = await _signed_in(browsers)
    template, _ = await _strength_a(ada)
    await _ok(await _plan(ada, template_id=template["id"]))
    actor = (
        "SELECT set_config('koach.user_id', :u, true),"
        " set_config('koach.source', 'person', true),"
        " set_config('koach.interface', 'web', true)"
    )
    for statement in (
        "DELETE FROM plan_items",
        "DELETE FROM planned_workouts",
        "DELETE FROM outcomes",
        "UPDATE plan_items SET kind = 'rest'",
        "UPDATE planned_workouts SET template_id = NULL",
        "UPDATE outcomes SET outcome = 'done'",
        "UPDATE outcomes SET entry_id = NULL",
    ):
        with pytest.raises(DBAPIError, match="permission denied"):
            async with app_engine.begin() as connection:
                await connection.execute(text(actor), {"u": str(ada_id)})
                await connection.execute(text(statement))


async def test_a_week_of_plan_items_takes_the_same_queries_however_full(
    browsers, sessions, app_engine
):
    """No N+1: each statement is a round trip to Neon."""
    ada, ada_id = await _signed_in(browsers)
    template, library = await _strength_a(ada)

    async def count() -> int:
        await suggestions_settled()
        with _statements(app_engine) as seen:
            found = await plans.list_plan_items(
                sessions, ada_id, date(2026, 11, 23), date(2026, 11, 29)
            )
        assert found
        return len(seen)

    first = await _ok(await _plan(ada, template_id=template["id"]))
    await _ok(await _done(ada, first))
    few = await count()
    bench = library["Bench press"]["id"]
    big = await _ok(
        await _create(ada, name="Big", exercises=[_five(bench), _five(bench, "95")])
    )
    for day in ("2026-11-24", "2026-11-25", "2026-11-26", "2026-11-27"):
        planned = await _ok(await _plan(ada, local_date=day, template_id=big["id"]))
        await _ok(await _outcome(ada, planned["id"], outcome="skipped"))
        await _ok(await _rest(ada, day))
    assert await count() == few
    # Plan items, workouts, their exercises, set targets, outcomes with entries,
    # and the workouts' goals (T72).
    assert few <= 6, few


async def test_every_plan_operation_is_an_agent_tool():
    operations = {tool.operation: tool for tool in CATALOG.values()}
    for operation, writes in (
        ("GET /api/plan-items", False),
        ("GET /api/plan-items/{plan_item_id}", False),
        ("POST /api/planned-workouts", True),
        ("PATCH /api/planned-workouts/{plan_item_id}", True),
        ("POST /api/planned-rest", True),
        ("DELETE /api/plan-items/{plan_item_id}", True),
        ("PUT /api/plan-items/{plan_item_id}/outcome", True),
        ("DELETE /api/plan-items/{plan_item_id}/outcome", True),
    ):
        assert operations[operation].writes is writes, operation


async def test_the_agent_plans_revises_and_records_what_the_person_names(
    browsers, sessions, owner_engine
):
    ada, ada_id = await _signed_in(browsers)
    agent = _agent(ada_id)
    template, library = await _strength_a(ada)
    turn = await _turn(sessions, ada_id)
    arguments = {"local_date": MONDAY, "template_id": template["id"]}
    planned = await call_tool(sessions, agent, turn, 0, "plan_workout", arguments)
    assert planned.status == "done", planned.result
    plan_id = planned.reply["id"]
    assert shape(planned.reply["workout"]["exercises"]) == shape(template["exercises"])
    again = await call_tool(sessions, agent, turn, 0, "plan_workout", arguments)
    assert (
        again.result
        == planned.result
        == {"plan_item_id": plan_id, "local_date": MONDAY}
    )

    # The agent revises an unrecorded plan, the person's or its own.
    mine = await _ok(await _plan(ada, name="Ride", activity_type="ride"))
    bench = library["Bench press"]["id"]
    revised = await call_tool(
        sessions,
        agent,
        turn,
        1,
        "revise_planned_workout",
        {
            "plan_item_id": mine["id"],
            "activity_type": "strength",
            "exercises": [_five(bench)],
        },
    )
    assert revised.status == "done", revised.result
    read = await _read(ada, mine["id"])
    assert read["workout"]["activity_type"] == "strength"
    assert [e["exercise_id"] for e in read["workout"]["exercises"]] == [bench]

    # Skipped on the plan item the person names, with the agent as source.
    skipped = await call_tool(
        sessions,
        agent,
        turn,
        2,
        "record_outcome",
        {"plan_item_id": plan_id, "outcome": "skipped", "reason": "Travelling"},
    )
    assert skipped.status == "done", skipped.result
    outcome = (await _read(ada, plan_id))["outcome"]
    assert (outcome["outcome"], outcome["source"], outcome["agent_id"]) == (
        "skipped",
        "agent",
        "koach",
    )
    assert skipped.reply["outcome"]["reason"] == {"untrusted_text": "Travelling"}
    # It cannot edit a planned workout with an outcome either.
    refused = await call_tool(
        sessions,
        agent,
        turn,
        3,
        "revise_planned_workout",
        {"plan_item_id": plan_id, "name": "Other"},
    )
    assert refused.status == "failed"
    assert refused.result == {"error": "plan_item_recorded"}

    # The agent marks the person's named plan done with a new session.
    rest = await call_tool(
        sessions, agent, turn, 4, "plan_rest", {"local_date": TUESDAY}
    )
    assert rest.status == "done", rest.result
    done = await call_tool(
        sessions,
        agent,
        turn,
        5,
        "record_training_session",
        {
            "local_date": MONDAY,
            "activity_type": "strength",
            "duration_seconds": 3000,
            "estimated": ["duration_seconds"],
            "fulfils": mine["id"],
        },
    )
    assert done.status == "done", done.result
    outcome = (await _read(ada, mine["id"]))["outcome"]
    assert (outcome["entry_id"], outcome["source"]) == (
        done.result["entry_id"],
        "agent",
    )
    # An agent's later outcome write never clears the session's estimate mark.
    await call_tool(
        sessions,
        agent,
        turn,
        6,
        "record_outcome",
        {
            "plan_item_id": mine["id"],
            "outcome": "partly_done",
            "entry_id": done.result["entry_id"],
        },
    )
    # Nor does its edit of the marked value on the session that fulfilled it.
    edited = await call_tool(
        sessions,
        agent,
        turn,
        7,
        "edit_training_session",
        {"entry_id": done.result["entry_id"], "duration_seconds": 3300},
    )
    assert edited.status == "done", edited.result
    session = await _ok(
        await ada.koach.get(f"/api/training-sessions/{done.result['entry_id']}")
    )
    assert (session["duration_seconds"], session["estimated"]) == (
        3300,
        ["duration_seconds"],
    )
    # The audit log credits the agent with its outcomes and plans.
    audited = await _scalar(
        owner_engine,
        "SELECT count(DISTINCT table_name) FROM audit_log WHERE user_id = :u"
        " AND source = 'agent' AND agent_id = 'koach' AND interface = 'agent'"
        " AND table_name IN ('outcomes', 'plan_items', 'planned_workouts')",
        u=ada_id,
    )
    assert audited == 3
    listed = await call_tool(
        sessions, agent, turn, 8, "list_plan_items", {"start": MONDAY, "end": SUNDAY}
    )
    assert [p["id"] for p in listed.reply["plan_items"]] == [
        plan_id,
        mine["id"],
        rest.reply["id"],
    ]
    assert listed.reply["plan_items"][1]["workout"]["name"] == {
        "untrusted_text": "Ride"
    }


async def test_an_agent_session_fulfils_the_one_matching_planned_workout(
    browsers, sessions
):
    """`fulfils: "auto"` (D6, AGT-4): one match is marked done; two, or a
    session of type `other`, mark none and are offered; none marks nothing."""
    ada, ada_id = await _signed_in(browsers)
    agent = _agent(ada_id)
    turn = await _turn(sessions, ada_id)
    strength = await _ok(await _plan(ada, name="Strength A", activity_type="strength"))
    run = await _ok(await _plan(ada, name="Easy run", activity_type="run"))
    two = [
        await _ok(await _plan(ada, local_date=TUESDAY, name=n, activity_type="ride"))
        for n in ("Ride", "Long ride")
    ]
    other = await _ok(
        await _plan(ada, local_date=WEDNESDAY, name="Yoga", activity_type="other")
    )

    async def record(position: int, day: str, activity_type: str):
        called = await call_tool(
            sessions,
            agent,
            turn,
            position,
            "record_training_session",
            {"local_date": day, "activity_type": activity_type},
        )
        assert called.status == "done", called.result
        return called

    # One unrecorded strength workout that day: marked done by the agent.
    marked = await record(1, MONDAY, "strength")
    assert marked.result["fulfilled"] == strength["id"]
    outcome = (await _read(ada, strength["id"]))["outcome"]
    assert (outcome["outcome"], outcome["entry_id"], outcome["source"]) == (
        "done",
        marked.result["entry_id"],
        "agent",
    )
    assert (await _read(ada, run["id"]))["outcome"] is None
    # Now that it is recorded, a second strength session matches nothing.
    again = await record(2, MONDAY, "strength")
    assert "fulfilled" not in again.result and "fulfil_choices" not in again.result
    # Two matches: neither is marked, and both are offered.
    choice = await record(3, TUESDAY, "ride")
    assert "fulfilled" not in choice.result
    assert sorted(choice.result["fulfil_choices"]) == sorted(p["id"] for p in two)
    assert all([(await _read(ada, p["id"]))["outcome"] is None for p in two])
    # `other` is never marked, even with one match; it is offered.
    yoga = await record(4, WEDNESDAY, "other")
    assert "fulfilled" not in yoga.result
    assert yoga.result["fulfil_choices"] == [other["id"]]
    assert (await _read(ada, other["id"]))["outcome"] is None
    # Deleting the session it marked makes the plan unrecorded again (PLAN-5).
    await ada.koach.delete(f"/api/entries/{marked.result['entry_id']}")
    assert (await _read(ada, strength["id"]))["outcome"] is None


async def test_read_only_refuses_every_plan_write_and_stores_nothing(
    browsers, sessions, owner_engine
):
    ada, ada_id = await _signed_in(browsers)
    agent = _agent(ada_id)
    template, _ = await _strength_a(ada)
    mine = await _ok(await _plan(ada, name="Run", activity_type="run"))
    rest = await _ok(await _rest(ada))
    session = await _ok(await _session(ada))
    await ada.koach.put("/api/agent-mode", json={"agent_mode": "read_only"})
    turn = await _turn(sessions, ada_id)
    writes = [
        ("plan_workout", {"local_date": MONDAY, "template_id": template["id"]}),
        ("revise_planned_workout", {"plan_item_id": mine["id"], "name": "Renamed"}),
        ("plan_rest", {"local_date": WEDNESDAY}),
        ("remove_plan_item", {"plan_item_id": rest["id"]}),
        ("record_outcome", {"plan_item_id": mine["id"], "outcome": "skipped"}),
        ("clear_outcome", {"plan_item_id": mine["id"]}),
        ("record_session_from_plan", {"plan_item_id": mine["id"]}),
        ("start_workout", {"plan_item_id": mine["id"]}),
        (
            "record_training_session",
            {"local_date": MONDAY, "activity_type": "run", "fulfils": mine["id"]},
        ),
        (
            "edit_later_weeks",
            {
                "plan_item_id": mine["id"],
                "exercises": [],
                "planned_workout_ids": [mine["id"]],
            },
        ),
    ]
    assert {name for name, _ in writes} >= {
        t.name
        for t in CATALOG.values()
        if t.writes and t.operation.split()[1].startswith(("/api/plan", "/api/planned"))
    }
    written = "SELECT count(*) FROM audit_log WHERE table_name <> 'tool_calls'"
    before = await _scalar(owner_engine, written)
    for position, (name, arguments) in enumerate(writes):
        refused = await call_tool(sessions, agent, turn, position, name, arguments)
        assert refused.status == "failed"
        assert refused.result == {"error": "agent_mode_read_only"}, name
    assert await _scalar(owner_engine, written) == before
    assert await _read(ada, mine["id"]) == mine
    assert session["replace_rest_offer"] is None
    listed = await call_tool(
        sessions,
        agent,
        turn,
        len(writes),
        "list_plan_items",
        {"start": MONDAY, "end": SUNDAY},
    )
    assert listed.status == "done" and len(listed.reply["plan_items"]) == 2
