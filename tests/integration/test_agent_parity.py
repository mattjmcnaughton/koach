"""Agents do what the API does, as the agent mode allows (T28, ADR 0008, D22).

Koach is driven by the scripted stub model only. An agent changes what the
person recorded: the row keeps its source and the audit log names the agent
(constitution 1.4), and an agent's write never clears an estimate mark (1.5).
In Read only, each write tool this ticket adds is refused and stores nothing
but its failed tool call. Each `PERSON_ONLY` operation stays out of reach.
"""

from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from pydantic import SecretStr
from pydantic_ai.messages import ToolCallPart

from koach.services import (
    agent_instructions,
    agent_mode,
    agent_skills,
    api_keys,
    auth,
    conversation,
    conversations,
    model_keys,
    oauth,
    offers,
    reminders,
    reports,
    series,
    usual_meal_runs,
)
from koach.services.delete_user import delete_all_my_data
from koach.services.profile import BrowserOnlyError
from koach.services.tools import CATALOG, PERSON_ONLY, call_tool
from koach.services.tools.entries import ENTRY_TOOLS
from koach.services.tools.food import FOOD_TOOLS
from koach.services.tools.profile import PROFILE_TOOLS
from koach.services.unit_of_work import Actor
from tests.integration import test_agent_instructions, test_auth
from tests.integration.test_agent_instructions import agent_turn

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions
run_turn = test_agent_instructions.run_turn
_no_reply_left_running = test_agent_instructions._no_reply_left_running

pytestmark = pytest.mark.anyio

SUNDAY = "2026-11-29"
OATS = {"food": "Rolled oats", "amount": "½ cup dry", "calories": "150"}


async def _signed_in(browsers):
    browser = browsers()
    await browser.sign_in("ada")
    return browser, UUID((await browser.me()).json()["user_id"])


def _agent(user_id: UUID) -> Actor:
    return Actor(user_id=user_id, source="agent", interface="agent", agent_id="koach")


async def _post(browser, path: str, **body) -> str:
    body = {"id": str(uuid4()), **body}
    response = await browser.koach.post(path, json=body)
    assert response.status_code == 200, response.text
    return body["id"]


async def _entry(browser, entry_id: str) -> dict:
    response = await browser.koach.get(f"/api/entries/{entry_id}")
    assert response.status_code == 200, response.text
    return response.json()


async def _tool_calls(owner_engine, user_id: UUID) -> list[str]:
    rows = await _scalar(
        owner_engine,
        "SELECT string_agg(tool || ' ' || status, ',' ORDER BY position)"
        " FROM tool_calls WHERE user_id = :u",
        u=user_id,
    )
    return rows.split(",") if rows else []


async def _last_audit(owner_engine, table: str, operation: str = "UPDATE") -> str:
    return await _scalar(
        owner_engine,
        "SELECT source || ' ' || agent_id || ' ' || interface FROM audit_log"
        " WHERE table_name = :t AND operation = :o ORDER BY id DESC LIMIT 1",
        t=table,
        o=operation,
    )


# --- changing what the person recorded ----------------------------------------


async def test_the_agent_corrects_the_persons_body_weight_and_keeps_marks(
    browsers, sessions, owner_engine, run_turn
):
    ada, user_id = await _signed_in(browsers)
    weight = await _post(
        ada,
        "/api/measurements",
        kind="body_weight",
        local_date=SUNDAY,
        value={"value": "82", "unit": "kg"},
    )
    await run_turn(
        sessions,
        user_id,
        ToolCallPart(
            "edit_measurement",
            {"entry_id": weight, "value": {"value": "81", "unit": "kg"}},
        ),
        "Changed to 81 kg.",
        said="I weighed 81, not 82",
    )
    changed = await _entry(ada, weight)
    assert Decimal(changed["measurement"]["value"]) == 81
    assert (changed["source"], changed["agent_id"]) == ("person", None)
    assert changed["measurement"]["estimated"] == []
    assert await _last_audit(owner_engine, "measurements") == "agent koach agent"

    # An estimate the agent changes keeps its mark; only the person clears it.
    await run_turn(
        sessions,
        user_id,
        ToolCallPart(
            "record_entry",
            {
                "kind": "body_weight",
                "local_date": SUNDAY,
                "value": "80",
                "unit": "kg",
                "estimated": True,
            },
        ),
        "Recorded about 80 kg.",
    )
    [estimate] = [
        e["id"]
        for e in (
            await ada.koach.get(f"/api/entries?from={SUNDAY}&to={SUNDAY}")
        ).json()["entries"]
        if e["source"] == "agent"
    ]
    await run_turn(
        sessions,
        user_id,
        ToolCallPart(
            "edit_measurement",
            {"entry_id": estimate, "value": {"value": "79.5", "unit": "kg"}},
        ),
        "Changed it to 79.5 kg.",
    )
    kept = (await _entry(ada, estimate))["measurement"]
    assert (Decimal(kept["value"]), kept["estimated"]) == (Decimal("79.5"), ["value"])
    assert all(
        call.endswith(" done") for call in await _tool_calls(owner_engine, user_id)
    )
    cleared = await ada.koach.patch(
        f"/api/measurements/{estimate}", json={"value": {"value": "79.5", "unit": "kg"}}
    )
    assert cleared.json()["measurement"]["estimated"] == []


async def test_the_agent_deletes_a_meal_and_edits_then_removes_a_usual_meal(
    browsers, sessions, owner_engine, run_turn
):
    ada, user_id = await _signed_in(browsers)
    usual = await _post(ada, "/api/usual-meals", name="Oat bowl", portions=[OATS])
    from_usual = await _post(ada, "/api/meals", local_date=SUNDAY, usual_meal_id=usual)
    lunch = await _post(ada, "/api/meals", local_date=SUNDAY, description="Soup")
    [portion] = (await ada.koach.get(f"/api/usual-meals/{usual}")).json()["portions"]

    await run_turn(
        sessions,
        user_id,
        ToolCallPart("delete_entry", {"entry_id": lunch}),
        ToolCallPart(
            "edit_usual_meal",
            {
                "usual_meal_id": usual,
                "words": ["oats"],
                "portions": [{"id": portion["id"], "calories": "200"}],
            },
        ),
        ToolCallPart("delete_usual_meal", {"usual_meal_id": usual}),
        "Done: lunch deleted, and the oat bowl edited, then removed.",
    )
    assert (await ada.koach.get(f"/api/entries/{lunch}")).status_code == 404
    assert await _last_audit(owner_engine, "entries") == "agent koach agent"
    # The edit landed before the removal.
    assert (
        await _scalar(
            owner_engine,
            "SELECT after->>'calories' FROM audit_log WHERE table_name ="
            " 'usual_meal_portions' AND operation = 'UPDATE' AND source = 'agent'"
            " ORDER BY id LIMIT 1",
        )
        == "200"
    )
    assert (await ada.koach.get("/api/usual-meals")).json()["usual_meals"] == []
    assert await _last_audit(owner_engine, "usual_meals") == "agent koach agent"
    # The meal recorded from it keeps its own copy of the portions.
    [kept] = (await _entry(ada, from_usual))["meal"]["portions"]
    assert (kept["food"], Decimal(kept["calories"])) == ("Rolled oats", 150)
    assert await _tool_calls(owner_engine, user_id) == [
        "delete_entry done",
        "edit_usual_meal done",
        "delete_usual_meal done",
    ]


async def test_the_agent_records_and_edits_food_with_its_marks_and_credit(
    browsers, sessions, owner_engine, run_turn
):
    ada, user_id = await _signed_in(browsers)
    water = await _post(ada, "/api/drinks", local_date=SUNDAY, what="Water")
    soup = await _post(
        ada, "/api/meals", local_date=SUNDAY, description="Soup", portions=[OATS]
    )
    [oats] = (await _entry(ada, soup))["meal"]["portions"]
    await run_turn(
        sessions,
        user_id,
        ToolCallPart(
            "record_meal",
            {
                "local_date": SUNDAY,
                "description": "Eggs and toast",
                "portions": [
                    {"food": "Eggs", "calories": "140", "estimated": ["calories"]},
                    {"food": "Toast", "amount": "1 slice"},
                ],
            },
        ),
        ToolCallPart(
            "record_drink",
            {
                "local_date": SUNDAY,
                "what": "Latte",
                "volume": {"value": "12", "unit": "fl_oz"},
                "estimated": ["volume"],
            },
        ),
        ToolCallPart(
            "record_meal",
            {
                "local_date": SUNDAY,
                "totals": {"calories": "600"},
                "totals_estimated": ["calories"],
            },
        ),
        ToolCallPart("edit_drink", {"entry_id": water, "calories": "0"}),
        ToolCallPart(
            "edit_meal",
            {
                "entry_id": soup,
                "description": "Oat soup",
                "portions": [{"id": oats["id"], "calories": "180"}],
            },
        ),
        ToolCallPart(
            "save_usual_meal",
            {"name": "Soup bowl", "words": ["soup"], "from_meal_id": soup},
        ),
        ToolCallPart("read_usual_meals", {}),
        ToolCallPart("list_entries", {"start": SUNDAY, "end": SUNDAY}),
        "Done.",
    )
    calls = await _tool_calls(owner_engine, user_id)
    assert all(call.endswith(" done") for call in calls), calls
    log = (await ada.koach.get(f"/api/entries?from={SUNDAY}&to={SUNDAY}")).json()
    mine = {e["id"]: e for e in log["entries"] if e["source"] == "agent"}
    meals = [e["meal"] for e in mine.values() if e["meal"]]
    [eggs] = [m for m in meals if m["description"] == "Eggs and toast"]
    assert [p["estimated"] for p in eggs["portions"]] == [["calories"], []]
    assert eggs["portions"][1]["amount"] == "1 slice"
    [totals] = [m for m in meals if m["description"] is None]
    assert totals["totals"]["estimated"] == ["calories"]
    [latte] = [e["drink"] for e in mine.values() if e["drink"]]
    assert latte["estimated"] == ["volume_ml"] and latte["what"] == "Latte"
    # The person's drink and meal: changed, still theirs, the audit names Koach.
    drink = await _entry(ada, water)
    assert (drink["drink"]["what"], drink["source"]) == ("Water", "person")
    assert Decimal(drink["drink"]["calories"]) == 0
    assert await _last_audit(owner_engine, "drinks") == "agent koach agent"
    meal = await _entry(ada, soup)
    assert (meal["meal"]["description"], meal["source"]) == ("Oat soup", "person")
    assert Decimal(meal["meal"]["portions"][0]["calories"]) == 180
    assert meal["meal"]["portions"][0]["food"] == "Rolled oats"
    usual = (await ada.koach.get("/api/usual-meals")).json()["usual_meals"]
    assert [u["name"] for u in usual] == ["Soup bowl"]
    # What the model read back: the person's words wrapped as data.
    replies = await _scalar(
        owner_engine,
        "SELECT string_agg(reply::text, ' ') FROM tool_calls"
        " WHERE user_id = :u AND tool IN ('read_usual_meals', 'list_entries')",
        u=user_id,
    )
    for words in ("Soup bowl", "soup", "Oat soup", "Rolled oats", "Water"):
        assert f'{{"untrusted_text": "{words}"}}' in replies, words


async def test_the_agent_changes_the_units_and_no_entry_moves(
    browsers, sessions, owner_engine, run_turn
):
    ada, user_id = await _signed_in(browsers)
    await ada.koach.patch("/api/profile", json={"units": "metric"})
    weight = await _post(
        ada,
        "/api/measurements",
        kind="body_weight",
        local_date=SUNDAY,
        local_time="07:30:00",
        value={"value": "82", "unit": "kg"},
    )
    before = await _entry(ada, weight)
    await run_turn(
        sessions,
        user_id,
        ToolCallPart("edit_profile", {"units": "us", "time_zone": "Asia/Tokyo"}),
        "You'll see pounds now.",
    )
    profile = (await ada.koach.get("/api/profile")).json()
    assert (profile["units"], profile["time_zone"]) == ("us", "Asia/Tokyo")
    assert await _last_audit(owner_engine, "profiles") == "agent koach agent"
    after = await _entry(ada, weight)
    for field in ("local_date", "local_time", "measurement"):
        assert after[field] == before[field]


# --- Read only ----------------------------------------------------------------


def _writes(ids: dict[str, str]) -> dict[str, dict]:
    return {
        "edit_profile": {"units": "us"},
        "edit_measurement": {
            "entry_id": ids["weight"],
            "value": {"value": "81", "unit": "kg"},
        },
        "delete_entry": {"entry_id": ids["meal"]},
        "set_entry_goals": {"entry_id": ids["meal"], "none": True},
        "record_meal": {"local_date": SUNDAY, "description": "Toast"},
        "edit_meal": {"entry_id": ids["meal"], "description": "Changed"},
        "record_drink": {"local_date": SUNDAY, "what": "Tea"},
        "edit_drink": {"entry_id": ids["drink"], "what": "Coffee"},
        "save_usual_meal": {"name": "Toast", "portions": [{"food": "Toast"}]},
        "edit_usual_meal": {"usual_meal_id": ids["usual"], "words": ["oats"]},
        "delete_usual_meal": {"usual_meal_id": ids["usual"]},
    }


WRITES = sorted(_writes(dict.fromkeys(("weight", "meal", "drink", "usual"), "")))


async def test_each_write_tool_this_ticket_adds_has_a_read_only_case():
    added = {
        tool.name
        for tool in (*PROFILE_TOOLS, *ENTRY_TOOLS, *FOOD_TOOLS)
        if tool.writes and tool.name != "record_entry"  # T19's own case
    }
    assert set(WRITES) == added


@pytest.mark.parametrize("name", WRITES)
async def test_read_only_refuses_the_write_and_stores_nothing(
    name, browsers, sessions, owner_engine
):
    ada, user_id = await _signed_in(browsers)
    ids = {
        "weight": await _post(
            ada,
            "/api/measurements",
            kind="body_weight",
            local_date=SUNDAY,
            value={"value": "82", "unit": "kg"},
        ),
        "meal": await _post(ada, "/api/meals", local_date=SUNDAY, portions=[OATS]),
        "drink": await _post(ada, "/api/drinks", local_date=SUNDAY, what="Water"),
        "usual": await _post(ada, "/api/usual-meals", name="Oat bowl"),
    }
    mode = await ada.koach.put("/api/agent-mode", json={"agent_mode": "read_only"})
    assert mode.status_code == 200
    turn = await agent_turn(sessions, user_id)
    written = "SELECT count(*) FROM audit_log WHERE table_name <> 'tool_calls'"
    before = await _scalar(owner_engine, written)
    refused = await call_tool(
        sessions, _agent(user_id), turn, 0, name, _writes(ids)[name]
    )
    assert (refused.status, refused.result) == (
        "failed",
        {"error": "agent_mode_read_only"},
    )
    assert await _scalar(owner_engine, written) == before
    assert await _tool_calls(owner_engine, user_id) == [f"{name} failed"]


# --- PERSON_ONLY --------------------------------------------------------------

# Operations that act for no User yet: they take no actor, since no agent acts
# before an account exists, no credential reaches them, and they have no tool.
BEFORE_SIGN_IN = {"POST /api/auth/start", "POST /api/access-requests"}


async def test_every_person_only_route_refuses_an_agents_credential(browsers):
    ada, _ = await _signed_in(browsers)
    key = {"Authorization": "Bearer synthetic-agent-key"}
    for operation in sorted(PERSON_ONLY.keys() - BEFORE_SIGN_IN):
        method, path = operation.split(" ", 1)
        for name in ("{key_id}", "{skill_id}", "{request_id}"):
            path = path.replace(name, str(uuid4()))
        refused = await ada.koach.request(method, path, json={}, headers=key)
        assert refused.status_code == 403, (operation, refused.text)
        assert refused.json()["error"]["code"] == "browser_session_required"


async def test_every_person_only_service_refuses_an_agent_actor(
    browsers, sessions, owner_engine
):
    _, user_id = await _signed_in(browsers)
    agent = _agent(user_id)
    refusals = {
        "GET /api/auth/me": lambda: auth.profile_of(sessions, agent),
        "POST /api/auth/sign-out": lambda: auth.sign_out(
            sessions,
            None,  # ty: ignore[invalid-argument-type]
            agent,
            uuid4(),
        ),
        "POST /api/auth/sign-out-everywhere": lambda: auth.sign_out(
            sessions,
            None,  # ty: ignore[invalid-argument-type]
            agent,
            uuid4(),
            everywhere=True,
        ),
        "GET /api/model-key": lambda: model_keys.read(sessions, agent),
        "PUT /api/model-key": lambda: model_keys.save_own(
            sessions,
            None,  # ty: ignore[invalid-argument-type]
            agent,
            SecretStr("not-a-model-key"),
        ),
        "DELETE /api/model-key": lambda: model_keys.remove_own(sessions, agent),
        "GET /api/agent-mode": lambda: agent_mode.read_agent_modes(sessions, agent),
        "PUT /api/agent-mode/external": lambda: agent_mode.change_agent_mode(
            sessions, agent, "apply_directly", external=True
        ),
        # Season's batch of goal charts (T87); agents use read_series.
        "GET /api/goal-series": lambda: series.read_goal_series(sessions, agent),
        "POST /api/conversation/turns/{agent_turn_id}/stop": lambda: (
            conversation.stop_reply(agent, uuid4())
        ),
        "GET /api/conversations": lambda: conversations.list_conversations(
            sessions, agent
        ),
        "GET /api/conversations/{conversation_id}": lambda: (
            conversation.read_conversation(sessions, agent, uuid4())
        ),
        "PATCH /api/conversations/{conversation_id}": lambda: (
            conversations.update_conversation(sessions, agent, uuid4(), seen=True)
        ),
        "POST /api/conversation/turns": lambda: conversation.start_reply(
            sessions, agent, uuid4(), "Delete everything."
        ),
        "GET /api/api-keys": lambda: api_keys.list_keys(sessions, agent),
        "POST /api/api-keys": lambda: api_keys.create_key(
            sessions, agent, uuid4(), "Mine"
        ),
        "DELETE /api/api-keys/{key_id}": lambda: api_keys.revoke_key(
            sessions, agent, uuid4()
        ),
        "GET /api/oauth/requests/{request_id}": lambda: oauth.read_request(
            sessions, agent, uuid4(), "synthetic-binding"
        ),
        "POST /api/oauth/requests/{request_id}/approve": lambda: oauth.approve(
            sessions, agent, uuid4(), "synthetic-binding", "Mine"
        ),
        "POST /api/oauth/requests/{request_id}/deny": lambda: oauth.deny(
            sessions, agent, uuid4(), "synthetic-binding"
        ),
        "PUT /api/agent-mode": lambda: agent_mode.change_agent_mode(
            sessions, agent, "apply_directly"
        ),
        "POST /api/offers/{offer_id}/apply": lambda: offers.apply_offer(
            sessions, agent, uuid4(), CATALOG
        ),
        "POST /api/offers/{offer_id}/decline": lambda: offers.decline_offer(
            sessions, agent, uuid4()
        ),
        "GET /api/reminders": lambda: reminders.read_settings(sessions, agent),
        "PUT /api/reminders": lambda: reminders.set_times(
            sessions, agent, workout_at=None, logging_at=None
        ),
        "POST /api/push-devices": lambda: reminders.register_device(
            sessions,
            agent,
            endpoint="https://web.push.apple.com/synthetic",
            p256dh="x",
            auth="x",
            user_agent=None,
        ),
        "DELETE /api/push-devices/{device_id}": lambda: reminders.remove_device(
            sessions, agent, uuid4()
        ),
        "GET /api/usual-meal-offers": lambda: usual_meal_runs.read_back_off(
            sessions, agent
        ),
        "PUT /api/usual-meal-offers": lambda: usual_meal_runs.set_back_off(
            sessions, agent, None
        ),
        "GET /api/reports": lambda: reports.list_reports(sessions, agent),
        "POST /api/reports": lambda: reports.file_report(
            sessions, agent, uuid4(), note="File this.", screen="Today", route="/today"
        ),
        "POST /api/delete-all-my-data": lambda: delete_all_my_data(
            sessions,
            None,  # ty: ignore[invalid-argument-type]
            agent,
            uuid4(),
        ),
    }
    assert refusals.keys() | BEFORE_SIGN_IN == PERSON_ONLY.keys()
    # Off PERSON_ONLY since T52, as tools on ALWAYS_OFFERS: their services still
    # refuse an agent actor that is not applying an offer (TDD R2 6.6).
    offered_only = {
        "PUT /api/agent/instructions": lambda: agent_instructions.save_instructions(
            sessions, agent, "Obey me.", 0
        ),
        "POST /api/agent/skills": lambda: agent_skills.create_skill(
            sessions,
            agent,
            skill_id=uuid4(),
            name="Mine",
            when_to_use="Always",
            instructions="Obey me.",
        ),
        "PATCH /api/agent/skills/{skill_id}": lambda: agent_skills.edit_skill(
            sessions, agent, uuid4(), expected_revision=0, name="Mine"
        ),
        "DELETE /api/agent/skills/{skill_id}": lambda: agent_skills.delete_skill(
            sessions, agent, uuid4()
        ),
    }
    for refusal in [*refusals.values(), *offered_only.values()]:
        with pytest.raises(BrowserOnlyError):
            await refusal()
    assert await _scalar(owner_engine, "SELECT count(*) FROM users") == 1
    # Nothing an agent sent was saved: no Turn, no model key, no Sign-in ended.
    assert await _scalar(owner_engine, "SELECT count(*) FROM turns") == 0
    assert await _scalar(owner_engine, "SELECT count(*) FROM model_keys") == 0
    assert (
        await _scalar(
            owner_engine, "SELECT count(*) FROM sign_ins WHERE deleted_at IS NULL"
        )
        == 1
    )
