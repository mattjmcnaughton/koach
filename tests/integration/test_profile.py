"""The profile's time zone and units, and Delete all my data (T10).

Signs in through the real Keycloak, as tests/integration/test_auth.py does,
and reuses its browser and fixtures.
"""

from datetime import date
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from koach.services.delete_user import delete_all_my_data
from koach.services.profile import BrowserOnlyError
from koach.services.unit_of_work import Actor, unit_of_work
from tests.integration import test_auth
from tests.integration.conversations import koach_conversation

# test_auth's browsers and fixtures, shared here.
_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions

pytestmark = pytest.mark.anyio

UNSET_PROFILE_FIELDS = test_auth.UNSET_PROFILE_FIELDS


async def _signed_in(browsers, username: str):
    browser = browsers()
    await browser.sign_in(username)
    return browser, UUID((await browser.me()).json()["user_id"])


async def test_the_person_changes_time_zone_and_units(browsers, owner_engine):
    ada, user_id = await _signed_in(browsers, "ada")
    assert (await ada.koach.get("/api/profile")).json() == {
        "time_zone": "America/New_York",
        "units": "us",
        "agent_mode": "apply_directly",
        "external_agent_mode": "apply_directly",
        **UNSET_PROFILE_FIELDS,
    }
    changed = await ada.koach.patch(
        "/api/profile", json={"time_zone": "Europe/London", "units": "metric"}
    )
    assert changed.status_code == 200, changed.text
    assert changed.json() == {
        "time_zone": "Europe/London",
        "units": "metric",
        "agent_mode": "apply_directly",
        "external_agent_mode": "apply_directly",
        **UNSET_PROFILE_FIELDS,
    }
    # A field left out keeps its value.
    only_units = await ada.koach.patch("/api/profile", json={"units": "us"})
    assert only_units.json() == {
        "time_zone": "Europe/London",
        "units": "us",
        "agent_mode": "apply_directly",
        "external_agent_mode": "apply_directly",
        **UNSET_PROFILE_FIELDS,
    }
    assert (await ada.me()).json()["profile"] == only_units.json()

    audited = "SELECT count(*) FROM audit_log WHERE table_name = 'profiles'"
    before = await _scalar(owner_engine, audited)
    # Repeating a change sets the same value and writes nothing more.
    again = await ada.koach.patch("/api/profile", json={"units": "us"})
    assert again.json() == only_units.json()
    assert await _scalar(owner_engine, audited) == before


async def test_an_unknown_zone_or_unit_is_refused(browsers):
    ada, _ = await _signed_in(browsers, "ada")
    for body in (
        {"time_zone": "Mars/Olympus_Mons"},
        {"units": "imperial"},
        {"units": "us", "source": "agent"},
    ):
        refused = await ada.koach.patch("/api/profile", json=body)
        assert refused.status_code == 422, body
        assert refused.json()["error"]["code"] == "validation_failed"
    assert (await ada.koach.get("/api/profile")).json()["time_zone"] == (
        "America/New_York"
    )


async def test_changing_the_zone_moves_no_entrys_date(browsers, sessions, owner_engine):
    ada, user_id = await _signed_in(browsers, "ada")
    # An entry recorded late on Sunday in New York keeps its local date.
    entry = uuid4()
    async with unit_of_work(_person(user_id), sessions) as session:
        await session.execute(
            text(
                "INSERT INTO test_day_totals (id, user_id, day, value)"
                " VALUES (:id, :u, :day, 8000)"
            ),
            {"id": entry, "u": user_id, "day": date(2026, 11, 29)},
        )
    await ada.koach.patch("/api/profile", json={"time_zone": "Asia/Tokyo"})
    day = await _scalar(
        owner_engine, "SELECT day FROM test_day_totals WHERE id = :id", id=entry
    )
    assert day == date(2026, 11, 29)


async def test_an_agent_cannot_delete_the_user(browsers, sessions, owner_engine):
    _, user_id = await _signed_in(browsers, "ada")
    agent = Actor(user_id=user_id, source="agent", interface="agent", agent_id="koach")
    with pytest.raises(BrowserOnlyError):
        await delete_all_my_data(sessions, None, agent, uuid4())  # ty: ignore[invalid-argument-type]
    assert await _scalar(owner_engine, "SELECT count(*) FROM users") == 1


async def test_profile_routes_refuse_an_authorization_header(browsers):
    ada, _ = await _signed_in(browsers, "ada")
    headers = {"Authorization": "Bearer synthetic-key"}
    for method, path in (
        ("GET", "/api/profile"),
        ("PATCH", "/api/profile"),
        ("POST", "/api/delete-all-my-data"),
    ):
        response = await ada.koach.request(method, path, headers=headers, json={})
        assert response.status_code == 403, path
        assert response.json()["error"]["code"] == "browser_session_required"
    assert (await ada.me()).status_code == 200


async def _counts(engine: AsyncEngine, user_id: UUID) -> dict[str, int]:
    """Rows of the User in every table with a User column, and their User row."""
    tables = await _user_tables(engine)
    counts = {
        table: await _scalar(
            engine, f"SELECT count(*) FROM {table} WHERE user_id = :u", u=user_id
        )
        for table in tables
    }
    counts["users"] = await _scalar(
        engine, "SELECT count(*) FROM users WHERE id = :u", u=user_id
    )
    return counts


async def _user_tables(engine: AsyncEngine) -> list[str]:
    async with engine.connect() as connection:
        rows = await connection.execute(
            text(
                "SELECT table_name FROM information_schema.columns"
                " WHERE table_schema = 'public' AND column_name = 'user_id'"
                " ORDER BY table_name"
            )
        )
        return list(rows.scalars())


async def test_delete_all_my_data_removes_everything_of_that_user_only(
    browsers, sessions: async_sessionmaker[AsyncSession], owner_engine
):
    ada, ada_id = await _signed_in(browsers, "ada")
    ada_phone, _ = await _signed_in(browsers, "ada")
    grace, grace_id = await _signed_in(browsers, "grace")
    for browser, user_id in ((ada, ada_id), (grace, grace_id)):
        await browser.koach.patch("/api/profile", json={"units": "metric"})
        async with unit_of_work(_person(user_id), sessions) as session:
            await session.execute(
                text(
                    "INSERT INTO test_day_totals (id, user_id, day)"
                    " VALUES (:id, :u, '2026-11-29')"
                ),
                {"id": uuid4(), "u": user_id},
            )
            # An own model key (T19a), so its table is covered too.
            await session.execute(
                text(
                    "INSERT INTO model_keys (id, user_id, source, hint)"
                    " VALUES (:id, :u, 'own', 'abcd')"
                ),
                {"id": uuid4(), "u": user_id},
            )
            # A connect request the User answered (T57), so it is covered.
            await session.execute(
                text(
                    "INSERT INTO oauth_requests (id, client_id, client_name,"
                    " client_host, redirect_uri, loopback, code_challenge,"
                    " binding_digest, user_id, status, expires_at) VALUES (:id,"
                    " 'https://claude.example.test/c.json', 'Claude',"
                    " 'claude.example.test', 'https://claude.example.test/cb',"
                    " false, :challenge, repeat('a', 64), :u, 'denied', now())"
                ),
                {"id": uuid4(), "u": user_id, "challenge": "c" * 43},
            )
            # A Turn, Koach's reply and its tool call (T19), so they are covered.
            person, reply = uuid4(), uuid4()
            await session.execute(
                text(
                    "INSERT INTO turns (id, user_id, conversation_id,"
                    " author, text, status)"
                    " VALUES (:p, :u, :conversation, 'person', 'Synthetic', 'done')"
                ),
                {
                    "conversation": await koach_conversation(session, user_id),
                    "p": person,
                    "u": user_id,
                },
            )
            await session.execute(
                text(
                    "INSERT INTO turns (id, user_id, conversation_id,"
                    " author, agent_id, reply_to,"
                    " status) VALUES (:r, :u, :conversation,"
                    " 'agent', 'koach', :p, 'done')"
                ),
                {
                    "conversation": await koach_conversation(session, user_id),
                    "r": reply,
                    "p": person,
                    "u": user_id,
                },
            )
            await session.execute(
                text(
                    "INSERT INTO tool_calls (id, user_id, turn_id, position, tool,"
                    " status) VALUES (:id, :u, :r, 0, 'read_profile', 'done')"
                ),
                {"id": uuid4(), "u": user_id, "r": reply},
            )
            # An offer the reply drafted, with its one write (T40).
            offer = uuid4()
            await session.execute(
                text(
                    "INSERT INTO offers (id, user_id, turn_id, agent_id, interface,"
                    " kind, status) VALUES (:o, :u, :r, 'koach', 'agent',"
                    " 'requested', 'open')"
                ),
                {"o": offer, "u": user_id, "r": reply},
            )
            await session.execute(
                text(
                    "INSERT INTO offer_writes (id, user_id, offer_id, position, tool,"
                    " input, line, noun) VALUES (:id, :u, :o, 1, 'plan_rest',"
                    " '{\"local_date\": \"2026-12-01\"}', 'Rest day on Tue 1 Dec',"
                    " 'rest day')"
                ),
                {"id": uuid4(), "u": user_id, "o": offer},
            )
            # A reminder sent (T79).
            await session.execute(
                text(
                    "INSERT INTO reminder_sends (user_id, kind, local_date, sent_at,"
                    " outcome) VALUES (:u, 'workout', '2026-11-30', now(),"
                    " 'delivered')"
                ),
                {"u": user_id},
            )
        # This browser's push subscription (T79).
        device = await browser.koach.post(
            "/api/push-devices",
            json={
                "endpoint": f"https://web.push.apple.com/{uuid4()}",
                "keys": {
                    "p256dh": "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcx"
                    "aOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4",
                    "auth": "BTBZMqHH6r4Tts7J_aSIgg",
                },
            },
        )
        assert device.status_code == 200, device.text
        # An entry and its measurement (T11), recorded as the person would.
        recorded = await browser.koach.post(
            "/api/measurements",
            json={"id": str(uuid4()), "kind": "steps", "local_date": "2026-11-29"},
        )
        assert recorded.status_code == 200, recorded.text
        # A meal with a portion, a drink, and a usual meal with a portion (T12).
        portion = {"food": "Rolled oats", "calories": "150"}
        usual = await browser.koach.post(
            "/api/usual-meals",
            json={"id": str(uuid4()), "name": "Oats", "portions": [portion]},
        )
        assert usual.status_code == 200, usual.text
        meal = await browser.koach.post(
            "/api/meals",
            json={
                "id": str(uuid4()),
                "local_date": "2026-11-29",
                "usual_meal_id": usual.json()["id"],
            },
        )
        assert meal.status_code == 200, meal.text
        drink = await browser.koach.post(
            "/api/drinks", json={"id": str(uuid4()), "local_date": "2026-11-29"}
        )
        assert drink.status_code == 200, drink.text
        # A season with a goal, its system, a habit, its target and a check-in (T16).
        goal_id = await _season_with_a_check_in(browser)
        # An API key (T21), so its table is covered too.
        created = await browser.koach.post(
            "/api/api-keys", json={"id": str(uuid4()), "name": "Synthetic agent"}
        )
        assert created.status_code == 200, created.text
        # Instructions and a skill (T30).
        instructions = await browser.koach.put(
            "/api/agent/instructions", json={"text": "Use kg.", "expected_revision": 0}
        )
        assert instructions.status_code == 200, instructions.text
        skill = await browser.koach.post(
            "/api/agent/skills",
            json={
                "id": str(uuid4()),
                "name": "Deload week",
                "when_to_use": "When I say deload",
                "instructions": "Halve the sets.",
            },
        )
        assert skill.status_code == 200, skill.text
        # A training session with a recorded set of a seeded exercise (T13).
        library = (await browser.koach.get("/api/exercises")).json()["exercises"]
        trained = await browser.koach.post(
            "/api/training-sessions",
            json={
                "id": str(uuid4()),
                "local_date": "2026-11-29",
                "activity_type": "strength",
                "sets": [{"exercise_id": library[0]["id"], "reps": 5}],
            },
        )
        assert trained.status_code == 200, trained.text
        # The person's note on that exercise in it.
        noted = await browser.koach.put(
            f"/api/training-sessions/{trained.json()['id']}/exercise-notes/"
            f"{library[0]['id']}",
            json={"note": "Felt heavy"},
        )
        assert noted.status_code == 200, noted.text
        # A run with its mile splits.
        ran = await browser.koach.post(
            "/api/training-sessions",
            json={
                "id": str(uuid4()),
                "local_date": "2026-11-29",
                "activity_type": "run",
                "splits": [
                    {"duration_seconds": 480, "distance": {"value": "1", "unit": "mi"}}
                ],
            },
        )
        assert ran.status_code == 200, ran.text
        # The goal it served (T72).
        linked = await browser.koach.put(
            f"/api/entries/{trained.json()['id']}/goals",
            json={"focus_goal_id": goal_id},
        )
        assert linked.status_code == 200, linked.text
        # A workout template with an exercise, a set target and a focus goal
        # (T14, T72), which the workout planned from it copies.
        template = await browser.koach.post(
            "/api/templates",
            json={
                "id": str(uuid4()),
                "name": "Strength A",
                "activity_type": "strength",
                "exercises": [
                    {
                        "exercise_id": library[0]["id"],
                        "sets": [{"reps_min": 5, "reps_max": 5}],
                    }
                ],
                "focus_goal_id": goal_id,
            },
        )
        assert template.status_code == 200, template.text
        # A training max (T47) on a reps exercise.
        reps = next(e for e in library if e["measured_by"] == "reps")
        maxed = await browser.koach.put(
            f"/api/exercises/{reps['id']}/training-maxes/2026-11-02",
            json={"load": {"value": "100", "unit": "kg"}},
        )
        assert maxed.status_code == 200, maxed.text
        # A workout planned from it, done by that session, and planned rest
        # with an outcome (T15).
        planned = await browser.koach.post(
            "/api/planned-workouts",
            json={
                "id": str(uuid4()),
                "local_date": "2026-11-28",
                "template_id": template.json()["id"],
            },
        )
        assert planned.status_code == 200, planned.text
        done = await browser.koach.put(
            f"/api/plan-items/{planned.json()['id']}/outcome",
            json={"outcome": "done", "entry_id": trained.json()["id"]},
        )
        assert done.status_code == 200, done.text
        rest = await browser.koach.post(
            "/api/planned-rest", json={"id": str(uuid4()), "local_date": "2026-11-27"}
        )
        assert rest.status_code == 200, rest.text
        rested = await browser.koach.put(
            f"/api/plan-items/{rest.json()['id']}/outcome", json={"outcome": "done"}
        )
        assert rested.status_code == 200, rested.text
        # A program of that template, started on Mon 30 Nov (T48).
        program = await browser.koach.post(
            "/api/programs",
            json={
                "id": str(uuid4()),
                "name": "Strength block",
                "weeks": 1,
                "slots": [
                    {"week": 1, "weekday": 1, "template_id": template.json()["id"]}
                ],
            },
        )
        assert program.status_code == 200, program.text
        preview = await browser.koach.get(
            f"/api/programs/{program.json()['id']}/start-preview",
            params={"starts_on": "2026-11-30"},
        )
        started = await browser.koach.post(
            "/api/program-runs",
            json={
                "id": str(uuid4()),
                "program_id": program.json()["id"],
                "starts_on": "2026-11-30",
                "slots": preview.json()["basis"],
            },
        )
        assert started.status_code == 200, started.text
        # And an off day, on a date with nothing planned (T42).
        off = await browser.koach.put(
            "/api/off-days/2026-11-28", json={"remove_plan_item_ids": []}
        )
        assert off.status_code == 200, off.text
        # And weekly off days, every Sunday, removing what the preview lists.
        weekly = await browser.koach.get(
            "/api/off-days/weekly/preview", params={"weekdays": [7]}
        )
        assert weekly.status_code == 200, weekly.text
        set_weekly = await browser.koach.put(
            "/api/off-days/weekly",
            json={"weekdays": [7], "remove_plan_item_ids": weekly.json()["basis"]},
        )
        assert set_weekly.status_code == 200, set_weekly.text
        reflected = await browser.koach.post(
            "/api/reflections",
            json={"id": str(uuid4()), "local_date": "2026-11-28", "mood": 4},
        )
        assert reflected.status_code == 200, reflected.text
        # A progression rule on strength sessions (T50).
        rule = await browser.koach.put(
            "/api/progression-rules",
            json={
                "id": str(uuid4()),
                "scope": {"activity_type": "strength"},
                "text": "Add 5 lb when every working set hits its reps",
            },
        )
        assert rule.status_code == 200, rule.text
        # A Report about Koach itself (issue #34).
        reported = await browser.koach.post(
            "/api/reports",
            json={
                "id": str(uuid4()),
                "note": "Synthetic: the add row jumps",
                "screen": "Today",
                "route": "/today",
            },
        )
        assert reported.status_code == 201, reported.text
    tables = await _user_tables(owner_engine)
    assert {
        "agent_instructions",
        "agent_skills",
        "api_keys",
        "audit_log",
        "check_ins",
        "drinks",
        "exercise_notes",
        "entries",
        "goal_values",
        "goals",
        "habit_targets",
        "habits",
        "meals",
        "exercises",
        "measurements",
        "model_keys",
        "off_days",
        "offer_writes",
        "offers",
        "oauth_requests",
        "outcomes",
        "plan_items",
        "planned_workouts",
        "program_runs",
        "program_slots",
        "programs",
        "progression_rules",
        "portions",
        "profiles",
        "push_devices",
        "recorded_sets",
        "reflections",
        "reminder_sends",
        "reports",
        "run_splits",
        "seasons",
        "set_targets",
        "sign_ins",
        "systems",
        "test_day_totals",
        "tool_calls",
        "training_maxes",
        "training_sessions",
        "turns",
        "usual_meal_portions",
        "usual_meals",
        "weekly_off_days",
        "workout_exercises",
        "workout_templates",
    } <= set(tables)
    ada_before = await _counts(owner_engine, ada_id)
    assert all(ada_before[t] > 0 for t in ada_before), ada_before
    grace_before = await _counts(owner_engine, grace_id)

    deleted = await ada.koach.post("/api/delete-all-my-data")
    assert deleted.status_code == 200, deleted.text
    # The browser is sent on to end Keycloak's session, as when signing out.
    assert deleted.json()["logout_url"].startswith(
        "http://localhost:8180/realms/koach/"
    )
    assert "koach_sign_in=" in deleted.headers["set-cookie"]

    assert set((await _counts(owner_engine, ada_id)).values()) == {0}
    assert await _counts(owner_engine, grace_id) == grace_before
    # Every Sign-in of Ada's has ended, including the other phone's.
    assert (await ada_phone.me()).status_code == 401
    assert (await grace.me()).status_code == 200
    # Doing it again finds no Sign-in, so it changes nothing.
    assert (await ada_phone.koach.post("/api/delete-all-my-data")).status_code == 401
    assert await _counts(owner_engine, grace_id) == grace_before


def _person(user_id: UUID) -> Actor:
    return Actor(user_id=user_id, source="person", interface="web")


async def _season_with_a_check_in(browser) -> str:
    async def post(path: str, body: dict, method: str = "post") -> dict:
        response = await getattr(browser.koach, method)(path, json=body)
        assert response.status_code == 200, response.text
        return response.json()

    season = await post(
        "/api/seasons",
        {
            "id": str(uuid4()),
            "name": "Winter",
            "starts_on": "2026-11-02",
            "current": True,
        },
    )
    goal = await post(
        "/api/goals",
        {
            "id": str(uuid4()),
            "season_id": season["id"],
            "title": "Waist 86 cm",
            "started_on": "2026-11-02",
            "kind": "keep",
            "reads": "goal_values",
            "unit": "cm",
            "direction": "at_most",
            "threshold": "86",
            "first_system": {"id": str(uuid4()), "title": "Weekday eating"},
        },
    )
    # A goal value (T18), so its table is covered too.
    await post(
        "/api/goal-values",
        {
            "id": str(uuid4()),
            "goal_id": goal["goal"]["id"],
            "on_date": "2026-11-03",
            "value": "85",
        },
    )
    for habit in (
        {"measure": "check_in", "title": "Alcohol-free"},
        {
            "measure": "amount",
            "matcher": "measurement",
            "measurement_kind": "steps",
            "title": "Steps",
            "target": {"value": "8000", "direction": "at_least"},
        },
    ):
        added = await post(
            "/api/habits",
            {
                "id": str(uuid4()),
                "system_id": goal["system"]["id"],
                "started_on": "2026-11-02",
                "period": "day",
                **habit,
            },
        )
        if habit["measure"] == "check_in":
            await post(
                f"/api/habits/{added['habit']['id']}/check-ins/2026-11-03",
                {"id": str(uuid4()), "answer": True},
                method="put",
            )

    return goal["goal"]["id"]
