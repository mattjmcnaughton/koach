"""Session → goal links and focus (T72, core refactor plan 1.2).

Signs in through the real Keycloak and drives agents through the tool catalog,
as tests/integration/test_templates.py does. All data is synthetic.
"""

from datetime import date
from uuid import uuid4

import pytest
from sqlalchemy import text

from koach.services.tools import call_tool
from koach.services.unit_of_work import unit_of_work
from tests.integration import test_auth
from tests.integration.test_seasons import _goal, _person, _season
from tests.integration.test_training import _agent, _library, _signed_in, _turn

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions

pytestmark = pytest.mark.anyio

# A line names a day outside the current year with its year.
_YEAR_2026 = "" if date.today().year == 2026 else " 2026"

DAY = "2026-11-30"


async def _ok(response) -> dict:
    assert response.status_code == 200, response.text
    return response.json()


async def _season_goals(ada) -> dict[str, str]:
    """Squat and Deadlift achievements, a 10K best time, and a body-weight state."""
    library = await _library(ada)
    season = await _season(ada)
    sid = season["id"]

    def record(title: str, exercise: str) -> dict:
        return _goal(
            sid,
            title=title,
            kind="reach",
            reads="personal_record",
            direction="at_least",
            threshold="140",
            threshold_high=None,
            exercise_id=library[exercise]["id"],
            reps=5,
        )

    bodies = {
        "squat": record("Squat 140 kg × 5", "Back squat"),
        "deadlift": record("Deadlift 140 kg × 5", "Deadlift"),
        "bench": record("Bench 140 kg × 5", "Bench press"),
        "ten_k": _goal(
            sid,
            title="10K under 50:00",
            kind="reach",
            reads="best_time",
            direction="at_most",
            threshold="3000",
            threshold_high=None,
            load_unit=None,
            distance_m="10000",
        ),
        # A state goal: never linked by default.
        "weight": _goal(sid),
    }
    return {
        name: (await _ok(await ada.koach.post("/api/goals", json=body)))["goal"]["id"]
        for name, body in bodies.items()
    }


def _sets(library: dict, *names: str) -> list[dict]:
    return [
        {
            "exercise_id": library[name]["id"],
            "reps": 5,
            "load": {"value": "100", "unit": "kg"},
        }
        for name in names
    ]


async def _lower_a(ada, goals: dict[str, str]) -> dict:
    """Lower A: ◎ Squat + Deadlift, and the body-weight state goal too."""
    library = await _library(ada)
    return await _ok(
        await ada.koach.post(
            "/api/templates",
            json={
                "id": str(uuid4()),
                "name": "Lower A",
                "activity_type": "strength",
                "exercises": [
                    {
                        "exercise_id": library[n]["id"],
                        "sets": [{"reps_min": 5, "reps_max": 5}],
                    }
                    for n in ("Back squat", "Deadlift")
                ],
                "focus_goal_id": goals["squat"],
                "goal_ids": [goals["deadlift"], goals["weight"]],
            },
        )
    )


def _links(session: dict) -> list[tuple[str, bool, str]]:
    return [(g["goal_id"], g["is_focus"], g["source"]) for g in session["goals"]]


async def test_lower_a_with_squat_and_deadlift_links_focus_squat_and_deadlift(
    browsers,
):
    ada, _ = await _signed_in(browsers)
    goals = await _season_goals(ada)
    library = await _library(ada)
    template = await _lower_a(ada, goals)
    assert template["focus_goal_id"] == goals["squat"]
    assert template["goal_ids"] == [goals["squat"], goals["deadlift"], goals["weight"]]

    # Planning copies the template's focus and goals, as it copies targets.
    plan = await _ok(
        await ada.koach.post(
            "/api/planned-workouts",
            json={"id": str(uuid4()), "local_date": DAY, "template_id": template["id"]},
        )
    )
    assert plan["workout"]["focus_goal_id"] == goals["squat"]
    assert plan["workout"]["goal_ids"] == template["goal_ids"]

    recorded = await _ok(
        await ada.koach.post(
            "/api/training-sessions",
            json={
                "id": str(uuid4()),
                "local_date": DAY,
                "activity_type": "strength",
                "sets": _sets(library, "Back squat", "Deadlift"),
                "fulfils": plan["id"],
            },
        )
    )
    # ◎ Squat + Deadlift from the plan; the state goal is never linked by
    # default, and bench had no set.
    assert recorded["goal_links"] == "linked"
    assert _links(recorded) == [
        (goals["squat"], True, "plan"),
        (goals["deadlift"], False, "plan"),
    ]
    read = await _ok(await ada.koach.get(f"/api/training-sessions/{recorded['id']}"))
    assert _links(read) == _links(recorded)


async def test_without_a_plan_the_exercises_and_distance_infer_achievements(browsers):
    ada, _ = await _signed_in(browsers)
    goals = await _season_goals(ada)
    library = await _library(ada)
    lifted = await _ok(
        await ada.koach.post(
            "/api/training-sessions",
            json={
                "id": str(uuid4()),
                "local_date": DAY,
                "activity_type": "strength",
                "sets": [
                    # A warm-up of bench moves nothing.
                    {**_sets(library, "Bench press")[0], "set_type": "warm_up"},
                    *_sets(library, "Deadlift", "Back squat"),
                ],
            },
        )
    )
    assert lifted["goal_links"] == "linked"
    assert sorted(_links(lifted)) == sorted(
        [(goals["squat"], False, "inferred"), (goals["deadlift"], False, "inferred")]
    )

    async def run(km: str) -> dict:
        return await _ok(
            await ada.koach.post(
                "/api/training-sessions",
                json={
                    "id": str(uuid4()),
                    "local_date": DAY,
                    "activity_type": "run",
                    "duration_seconds": 3000,
                    "distance": {"value": km, "unit": "km"},
                },
            )
        )

    ten = await run("10")
    assert _links(ten) == [(goals["ten_k"], False, "inferred")]
    # Too short to time 10 km: nothing to move, so undecided.
    five = await run("5")
    assert (five["goal_links"], five["goals"]) == ("undecided", [])


async def test_a_ruck_links_nothing_and_stays_undecided(browsers):
    ada, _ = await _signed_in(browsers)
    await _season_goals(ada)
    ruck = await _ok(
        await ada.koach.post(
            "/api/training-sessions",
            json={
                "id": str(uuid4()),
                "local_date": DAY,
                "activity_type": "ruck",
                "duration_seconds": 3600,
                "distance": {"value": "12", "unit": "km"},
            },
        )
    )
    assert (ruck["goal_links"], ruck["goals"]) == ("undecided", [])


async def test_a_state_goal_is_never_inferred_and_a_goal_counts_from_its_start(
    browsers, owner_engine
):
    ada, _ = await _signed_in(browsers)
    goals = await _season_goals(ada)
    library = await _library(ada)
    # A squat goal created after the session's day can't have been served.
    season_id = await _scalar(
        owner_engine,
        f"SELECT season_id FROM goals WHERE id = '{goals['squat']}'",
    )
    later = await _ok(
        await ada.koach.post(
            "/api/goals",
            json=_goal(
                str(season_id),
                title="Squat 150 kg × 5",
                kind="reach",
                reads="personal_record",
                direction="at_least",
                threshold="150",
                threshold_high=None,
                exercise_id=library["Back squat"]["id"],
                reps=5,
                started_on="2026-12-01",
            ),
        )
    )
    recorded = await _ok(
        await ada.koach.post(
            "/api/training-sessions",
            json={
                "id": str(uuid4()),
                "local_date": DAY,
                "activity_type": "strength",
                "sets": _sets(library, "Back squat"),
            },
        )
    )
    linked = {g for g, _, _ in _links(recorded)}
    assert linked == {goals["squat"]}
    assert goals["weight"] not in linked and later["goal"]["id"] not in linked
    # No body-weight goal anywhere, in any kind of session.
    weight_links = await _scalar(
        owner_engine,
        f"SELECT count(*) FROM entry_goals WHERE goal_id = '{goals['weight']}'",
    )
    assert weight_links == 0


async def test_set_entry_goals_sets_focus_no_goal_and_undecided(browsers, owner_engine):
    ada, _ = await _signed_in(browsers)
    goals = await _season_goals(ada)
    walk = await _ok(
        await ada.koach.post(
            "/api/training-sessions",
            json={"id": str(uuid4()), "local_date": DAY, "activity_type": "walk"},
        )
    )
    url = f"/api/entries/{walk['id']}/goals"
    assert walk["goal_links"] == "undecided"

    # The focus counts toward even when left out of goal_ids, and goes first.
    body = {"goal_ids": [goals["ten_k"]], "focus_goal_id": goals["weight"]}
    linked = await _ok(await ada.koach.put(url, json=body))
    assert linked["goal_links"] == "linked"
    expected = [
        {"goal_id": goals["weight"], "is_focus": True, "source": "person"},
        {"goal_id": goals["ten_k"], "is_focus": False, "source": "person"},
    ]
    assert linked["goals"] == expected
    # The same again changes nothing: no new audit rows.
    audited = "SELECT count(*) FROM audit_log WHERE table_name = 'entry_goals'"
    before = await _scalar(owner_engine, audited)
    assert (await _ok(await ada.koach.put(url, json=body)))["goals"] == expected
    assert await _scalar(owner_engine, audited) == before

    # Moving the focus keeps one focus (the partial unique index holds).
    moved = await _ok(
        await ada.koach.put(
            url,
            json={"goal_ids": [goals["weight"]], "focus_goal_id": goals["ten_k"]},
        )
    )
    assert [(g["goal_id"], g["is_focus"]) for g in moved["goals"]] == [
        (goals["ten_k"], True),
        (goals["weight"], False),
    ]

    # No goal is explicit, and distinct from undecided.
    none = await _ok(await ada.koach.put(url, json={"none": True}))
    assert (none["goal_links"], none["goals"]) == ("none", [])
    refused = await ada.koach.put(
        url, json={"none": True, "goal_ids": [goals["ten_k"]]}
    )
    assert refused.status_code == 422
    cleared = await _ok(await ada.koach.put(url, json={}))
    assert (cleared["goal_links"], cleared["goals"]) == ("undecided", [])

    # Another User's goal, or none at all, is refused.
    unknown = await ada.koach.put(url, json={"goal_ids": [str(uuid4())]})
    assert unknown.status_code == 422, unknown.text
    missing = await ada.koach.put(f"/api/entries/{uuid4()}/goals", json={})
    assert missing.status_code == 404


async def test_the_agent_sets_entry_goals_and_read_only_refuses(
    browsers, sessions, owner_engine
):
    ada, ada_id = await _signed_in(browsers)
    goals = await _season_goals(ada)
    walk = await _ok(
        await ada.koach.post(
            "/api/training-sessions",
            json={"id": str(uuid4()), "local_date": DAY, "activity_type": "walk"},
        )
    )
    agent, turn = _agent(ada_id), await _turn(sessions, ada_id)
    done = await call_tool(
        sessions,
        agent,
        turn,
        0,
        "set_entry_goals",
        {"entry_id": walk["id"], "focus_goal_id": goals["ten_k"]},
    )
    assert done.status == "done", done.result
    assert done.reply["goals"] == [
        {"goal_id": goals["ten_k"], "is_focus": True, "source": "agent"}
    ]
    # The audit names the agent.
    who = await _scalar(
        owner_engine,
        "SELECT string_agg(DISTINCT source || ' ' || agent_id, ',') FROM audit_log"
        " WHERE table_name = 'entry_goals'"
        f" AND user_id = '{ada_id}' AND source = 'agent'",
    )
    assert who == "agent koach"

    template = await _lower_a(ada, goals)
    # In Ask first it is an offer whose line names the session and the goals.
    await ada.koach.put("/api/agent-mode", json={"agent_mode": "ask_first"})
    offered = await call_tool(
        sessions,
        agent,
        turn,
        10,
        "set_entry_goals",
        {
            "entry_id": walk["id"],
            "goal_ids": [goals["deadlift"]],
            "focus_goal_id": goals["squat"],
        },
    )
    assert offered.reply["offered"] is True, offered.reply
    assert offered.reply["line"] == {
        "untrusted_text": f"Walk session on Mon 30 Nov{_YEAR_2026} counts toward"
        " “Squat 140 kg × 5” and “Deadlift 140 kg × 5”, focus “Squat 140 kg × 5”"
    }
    none = await call_tool(
        sessions,
        agent,
        turn,
        11,
        "set_entry_goals",
        {"entry_id": walk["id"], "none": True},
    )
    assert none.reply["line"] == {
        "untrusted_text": f"Walk session on Mon 30 Nov{_YEAR_2026}: No goal"
    }

    await ada.koach.put("/api/agent-mode", json={"agent_mode": "read_only"})
    written = "SELECT count(*) FROM audit_log WHERE table_name <> 'tool_calls'"
    before = await _scalar(owner_engine, written)
    writes = [
        ("set_entry_goals", {"entry_id": walk["id"], "none": True}),
        (
            "create_template",
            {"name": "B", "activity_type": "strength", "goal_ids": [goals["bench"]]},
        ),
        (
            "edit_template",
            {"template_id": template["id"], "focus_goal_id": goals["bench"]},
        ),
        (
            "plan_workout",
            {"local_date": DAY, "template_id": template["id"], "goal_ids": []},
        ),
    ]
    for position, (name, arguments) in enumerate(writes, start=1):
        refused = await call_tool(sessions, agent, turn, position, name, arguments)
        assert refused.result == {"error": "agent_mode_read_only"}, name
    assert await _scalar(owner_engine, written) == before


async def test_tools_set_template_and_plan_goals_and_plans_keep_their_copy(
    browsers, sessions
):
    ada, ada_id = await _signed_in(browsers)
    goals = await _season_goals(ada)
    agent, turn = _agent(ada_id), await _turn(sessions, ada_id)
    made = await call_tool(
        sessions,
        agent,
        turn,
        0,
        "create_template",
        {
            "name": "Upper A",
            "activity_type": "strength",
            "focus_goal_id": goals["bench"],
        },
    )
    assert made.status == "done", made.result
    template_id = made.reply["id"]
    assert (made.reply["focus_goal_id"], made.reply["goal_ids"]) == (
        goals["bench"],
        [goals["bench"]],
    )
    planned = await call_tool(
        sessions,
        agent,
        turn,
        1,
        "plan_workout",
        {"local_date": DAY, "template_id": template_id},
    )
    plan_id = planned.reply["id"]
    assert planned.reply["workout"]["focus_goal_id"] == goals["bench"]

    # A later template edit leaves the plan's copy alone (constitution 1.7).
    edited = await call_tool(
        sessions,
        agent,
        turn,
        2,
        "edit_template",
        {"template_id": template_id, "goal_ids": [goals["ten_k"]]},
    )
    # The list left the focus out, so the focus goes with it.
    assert (edited.reply["focus_goal_id"], edited.reply["goal_ids"]) == (
        None,
        [goals["ten_k"]],
    )
    plan = await _ok(await ada.koach.get(f"/api/plan-items/{plan_id}"))
    assert plan["workout"]["goal_ids"] == [goals["bench"]]

    # Revising the plan sets its focus; null clears it and keeps the goals.
    revised = await call_tool(
        sessions,
        agent,
        turn,
        3,
        "revise_planned_workout",
        {"plan_item_id": plan_id, "focus_goal_id": goals["squat"]},
    )
    assert revised.reply["workout"]["goal_ids"] == [goals["squat"], goals["bench"]]
    cleared = await _ok(
        await ada.koach.patch(
            f"/api/planned-workouts/{plan_id}", json={"focus_goal_id": None}
        )
    )
    assert (cleared["workout"]["focus_goal_id"], cleared["workout"]["goal_ids"]) == (
        None,
        [goals["squat"], goals["bench"]],
    )
    # A goal that isn't the person's is refused by name.
    refused = await ada.koach.patch(
        f"/api/planned-workouts/{plan_id}", json={"focus_goal_id": str(uuid4())}
    )
    assert refused.status_code == 422
    assert "focus_goal_id" in refused.text


async def test_the_release_before_t72_still_records_and_plans(browsers, sessions):
    """0032 is expand only: the old release's inserts, without goal_links or a
    focus, still work as koach_app, and its entries read undecided."""
    ada, ada_id = await _signed_in(browsers)
    entry = uuid4()
    async with unit_of_work(_person(ada_id), sessions) as session:
        await session.execute(
            text(
                "INSERT INTO entries (id, user_id, kind, local_date, source)"
                " VALUES (:e, :u, 'training_session', :d, 'person')"
            ),
            {"e": entry, "u": ada_id, "d": date.fromisoformat(DAY)},
        )
        await session.execute(
            text(
                "INSERT INTO training_sessions (id, user_id, local_date,"
                " activity_type) VALUES (:e, :u, :d, 'walk')"
            ),
            {"e": entry, "u": ada_id, "d": date.fromisoformat(DAY)},
        )
        await session.execute(
            text(
                "INSERT INTO workout_templates (id, user_id, name, activity_type)"
                " VALUES (:t, :u, 'Old', 'strength')"
            ),
            {"t": uuid4(), "u": ada_id},
        )
    read = await _ok(await ada.koach.get(f"/api/training-sessions/{entry}"))
    assert (read["goal_links"], read["goals"]) == ("undecided", [])


async def test_a_removed_goal_is_never_copied_linked_or_accepted(browsers):
    ada, _ = await _signed_in(browsers)
    goals = await _season_goals(ada)
    library = await _library(ada)
    template = await _lower_a(ada, goals)
    # Removing a goal ends it; it is no longer a default or a valid link.
    await _ok_status(await ada.koach.delete(f"/api/goals/{goals['squat']}"))
    plan = await _ok(
        await ada.koach.post(
            "/api/planned-workouts",
            json={"id": str(uuid4()), "local_date": DAY, "template_id": template["id"]},
        )
    )
    assert plan["workout"]["focus_goal_id"] is None
    assert plan["workout"]["goal_ids"] == [goals["deadlift"], goals["weight"]]
    recorded = await _ok(
        await ada.koach.post(
            "/api/training-sessions",
            json={
                "id": str(uuid4()),
                "local_date": DAY,
                "activity_type": "strength",
                "sets": _sets(library, "Back squat", "Deadlift"),
                "fulfils": plan["id"],
            },
        )
    )
    assert _links(recorded) == [(goals["deadlift"], False, "plan")]
    refused = await ada.koach.put(
        f"/api/entries/{recorded['id']}/goals", json={"goal_ids": [goals["squat"]]}
    )
    assert refused.status_code == 422, refused.text


async def _ok_status(response) -> None:
    assert response.status_code in (200, 204), response.text


async def test_a_replaced_plan_and_an_untimed_run_link_nothing_of_their_own(browsers):
    ada, _ = await _signed_in(browsers)
    goals = await _season_goals(ada)
    template = await _lower_a(ada, goals)
    plan = await _ok(
        await ada.koach.post(
            "/api/planned-workouts",
            json={"id": str(uuid4()), "local_date": DAY, "template_id": template["id"]},
        )
    )
    # A 12 km run instead of Lower A, with no time: it served neither the
    # plan's goals nor the 10K, which only a known time can move.
    run = await _ok(
        await ada.koach.post(
            "/api/training-sessions",
            json={
                "id": str(uuid4()),
                "local_date": DAY,
                "activity_type": "run",
                "distance": {"value": "12", "unit": "km"},
                "fulfils": plan["id"],
                "fulfils_outcome": "replaced",
            },
        )
    )
    assert (run["goal_links"], run["goals"]) == ("undecided", [])


async def test_a_kept_link_keeps_its_source_when_the_person_adds_one(browsers):
    ada, _ = await _signed_in(browsers)
    goals = await _season_goals(ada)
    library = await _library(ada)
    lifted = await _ok(
        await ada.koach.post(
            "/api/training-sessions",
            json={
                "id": str(uuid4()),
                "local_date": DAY,
                "activity_type": "strength",
                "sets": _sets(library, "Back squat"),
            },
        )
    )
    assert _links(lifted) == [(goals["squat"], False, "inferred")]
    added = await _ok(
        await ada.koach.put(
            f"/api/entries/{lifted['id']}/goals",
            json={"goal_ids": [goals["squat"], goals["weight"]]},
        )
    )
    assert [(g["goal_id"], g["source"]) for g in added["goals"]] == [
        (goals["squat"], "inferred"),
        (goals["weight"], "person"),
    ]


async def test_another_users_goal_or_entry_is_refused_and_writes_nothing(
    browsers, owner_engine
):
    ada, _ = await _signed_in(browsers)
    grace, _ = await _signed_in(browsers, "grace")
    theirs = await _season_goals(grace)
    walk = await _ok(
        await ada.koach.post(
            "/api/training-sessions",
            json={"id": str(uuid4()), "local_date": DAY, "activity_type": "walk"},
        )
    )
    links = "SELECT count(*) FROM entry_goals"
    before = await _scalar(owner_engine, links)
    url = f"/api/entries/{walk['id']}/goals"
    refused = await ada.koach.put(url, json={"focus_goal_id": theirs["squat"]})
    assert refused.status_code == 422 and "focus_goal_id" in refused.text
    planned = await ada.koach.post(
        "/api/planned-workouts",
        json={
            "id": str(uuid4()),
            "local_date": DAY,
            "name": "Mine",
            "activity_type": "walk",
            "goal_ids": [theirs["bench"]],
        },
    )
    assert planned.status_code == 422
    # Grace can't set goals on Ada's entry, even with her own goal.
    other = await grace.koach.put(url, json={"goal_ids": [theirs["squat"]]})
    assert other.status_code == 404
    assert await _scalar(owner_engine, links) == before
