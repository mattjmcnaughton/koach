"""The agent uses the app: every catalog tool, through both paths (T29, ADR 0008).

One tour of the app calls every tool in the catalog. It runs twice: as the
built-in agent, through `POST /api/conversation/turns` on the scripted stub
model (one Turn per stage, since a stage's calls need the IDs the stage before
returned), and as an external agent, through `/mcp` with an API key. Each path
then switches to Read only and repeats every write, and each is refused with
nothing changed. No path offers a `PERSON_ONLY` operation. Over MCP the tour's
`offer_changes` is an offer on a Turn of its own (R3 TDD 6.1), and the Ask first
pass walks the tour over `/mcp`: each write drafts one offer and writes nothing
else (6.4).

The clock reads 12:00 in New York on Wed 2 Dec 2026, so the week of 30 Nov runs
Mon 30 Nov to Sun 6 Dec. A ticket that adds a tool adds its step to the tour
and its row to docs/mcp.md: `test_the_tour_calls_every_catalog_tool` and the
docs test fail until it does. Synthetic data only.
"""

import json
from collections import defaultdict
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from pydantic_ai.messages import (
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)

from koach.mcp import offered
from koach.services import conversation, seasons
from koach.services.conversation import MAX_TOOL_CALLS
from koach.services.models_stub import _function_model, scripted_model
from koach.services.tools import ALWAYS_OFFERS, CATALOG
from tests.integration import test_auth, test_mcp, test_weather
from tests.integration.conftest import suggestions_settled
from tests.integration.conversations import all_turns
from tests.integration.test_agent_instructions import Seen, recording
from tests.integration.test_weather import BROOKLYN

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions
served = test_mcp.served
agents = test_mcp.agents

pytestmark = pytest.mark.anyio

ROOT = Path(__file__).resolve().parents[2]
WEDNESDAY = "2026-12-02"
LAST_WEDNESDAY = "2026-11-25"
MONDAY, TUESDAY = "2026-12-07", "2026-12-08"
# Nothing is planned on it, so setting it off removes nothing.
OFF_DAY = "2026-12-09"
# A 2-week program started then plans Mon 14 and Mon 21 Dec (T48).
PROGRAM_START = "2026-12-14"
SUNDAY = "2026-11-29"
# What an external agent is offered over MCP.
OFFERED = {tool.name for tool in offered(CATALOG)}
# Over MCP each is an offer on a Turn of its own, in Apply directly too.
OFFERS_ALONE = {"offer_changes", *ALWAYS_OFFERS}
OATS = {"food": "Rolled oats", "amount": "½ cup dry", "calories": "150"}

# What changes when an agent writes: every audited table but the record of its
# calls and Turns.
WRITTEN = (
    "SELECT count(*) FROM audit_log WHERE table_name NOT IN"
    " ('tool_calls', 'turns', 'conversations')"
)


@pytest.fixture(autouse=True)
def _wednesday(monkeypatch):
    monkeypatch.setattr(seasons, "now", lambda: datetime(2026, 12, 2, 17, tzinfo=UTC))


@pytest.fixture(autouse=True)
def _open_meteo(monkeypatch):
    test_weather.use_fake_open_meteo(monkeypatch)


@pytest.fixture(autouse=True)
async def _no_reply_left_running():
    yield
    await conversation.shutdown_replies()
    assert conversation._running == {}


# --- the tour -----------------------------------------------------------------

Ids = dict[str, str]
Call = tuple[str, dict[str, Any]]
# A tool call, then the IDs its reply holds that the tour keeps for later
# stages: (name to keep, key path in the reply).
Step = tuple[Any, ...]


def _stages() -> list[Callable[[Ids], list[Step]]]:
    """The tour, as stages of calls; each stage needs only earlier stages' IDs."""

    def setup(ids: Ids) -> list[Step]:
        return [
            ("read_profile", {}),
            (
                "edit_profile",
                {
                    "units": "metric",
                    "time_zone": "America/New_York",
                    "birth_date": "1991-06-15",
                    "sex": "male",
                    "height": {"value": "180", "unit": "cm"},
                    "activity_level": "moderately_active",
                    "calorie_aim": -500,
                },
            ),
            (
                "create_season",
                {"name": "Winter cut", "starts_on": "2026-11-23"},
                ("season", ("season", "id")),
            ),
            (
                "add_exercise",
                {
                    "name": "Synthetic box squat",
                    "load_convention": "total",
                    "unit": "kg",
                },
                ("exercise", ("id",)),
            ),
            (
                "record_entry",
                {
                    "kind": "body_weight",
                    "local_date": SUNDAY,
                    "value": "82",
                    "unit": "kg",
                },
                ("weight", ("entry_id",)),
            ),
            (
                "record_meal",
                {"local_date": SUNDAY, "portions": [OATS]},
                ("meal", ("entry", "id")),
            ),
            (
                "record_drink",
                {"local_date": SUNDAY, "what": "Tea"},
                ("drink", ("entry", "id")),
            ),
            (
                "save_usual_meal",
                {"name": "Oat bowl", "portions": [OATS]},
                ("usual", ("usual_meal", "id")),
            ),
            (
                "record_reflection",
                {"local_date": SUNDAY, "mood": 4, "note": "A synthetic good day"},
                ("reflection", ("entry", "id")),
            ),
            ("read_instructions", {}),
            ("list_skills", {}),
            ("load_skill", {"skill_id": ids["skill"]}),
            ("read_seasons", {}),
            ("read_current_season", {}),
            ("list_exercises", {}),
            ("read_usual_meals", {}),
            ("list_entries", {"start": SUNDAY, "end": SUNDAY}),
            ("list_templates", {}),
            ("read_goal_status", {}),
            ("read_progress", {}),
        ]

    def season(ids: Ids) -> list[Step]:
        squat = ids["exercise"]
        return [
            # Every Thursday off (T42); nothing is planned on one.
            ("set_weekly_off_days", {"weekdays": [4], "remove_plan_item_ids": []}),
            # The meal setup recorded, found by its words (T82).
            ("list_meals", {"q": "oats", "limit": 5}),
            ("make_season_current", {"season_id": ids["season"]}),
            ("edit_season", {"season_id": ids["season"], "name": "Cutting season"}),
            ("read_season", {"season_id": ids["season"]}),
            (
                "add_goal",
                {
                    "season_id": ids["season"],
                    "title": "Body weight at most 80 kg",
                    "kind": "reach",
                    "reads": "body_weight",
                    "direction": "at_most",
                    "threshold": "80",
                    "load_unit": "kg",
                    "end_date": "2027-03-01",
                    "started_on": "2026-11-23",
                    "first_system": {"title": "Lift three times a week"},
                },
                ("goal", ("goal", "id")),
                ("system", ("system", "id")),
            ),
            (
                "add_goal",
                {
                    "season_id": ids["season"],
                    "title": "Waist at most 86 cm",
                    "kind": "reach",
                    "reads": "goal_values",
                    "direction": "at_most",
                    "threshold": "86",
                    "unit": "cm",
                    "started_on": "2026-11-23",
                    "first_system": {"title": "Measure on Sundays"},
                },
                ("waist_goal", ("goal", "id")),
            ),
            (
                "edit_measurement",
                {"entry_id": ids["weight"], "value": {"value": "81", "unit": "kg"}},
            ),
            ("read_entry", {"entry_id": ids["weight"]}),
            ("edit_meal", {"entry_id": ids["meal"], "description": "Oats"}),
            ("edit_drink", {"entry_id": ids["drink"], "what": "Green tea"}),
            ("edit_reflection", {"entry_id": ids["reflection"], "stress": 2}),
            ("read_usual_meal", {"usual_meal_id": ids["usual"]}),
            ("edit_usual_meal", {"usual_meal_id": ids["usual"], "words": ["oats"]}),
            ("edit_exercise", {"exercise_id": squat, "name": "High-bar squat"}),
            (
                "set_form_cues",
                {"exercise_id": squat, "cues": ["Brace first", "Knees out"]},
            ),
            ("read_exercise_records", {"exercise_id": squat}),
            (
                "create_template",
                {
                    "name": "Lower A",
                    "activity_type": "strength",
                    "exercises": [
                        {
                            "exercise_id": squat,
                            "sets": [{"reps_min": 5, "reps_max": 5}] * 3,
                        },
                    ],
                },
                ("template", ("id",)),
            ),
            (
                "record_training_session",
                {
                    "local_date": SUNDAY,
                    "activity_type": "strength",
                    "sets": [{"exercise_id": squat, "reps": 5}],
                },
                ("session", ("entry_id",)),
            ),
        ]

    def build(ids: Ids) -> list[Step]:
        squat = ids["exercise"]
        return [
            (
                "add_habit",
                {
                    "system_id": ids["system"],
                    "title": "3 strength sessions a week",
                    "started_on": "2026-11-23",
                    "period": "week",
                    "measure": "count",
                    "matcher": "training",
                    "activity_type": "strength",
                    "target": {"value": "3", "direction": "at_least"},
                },
                ("habit", ("habit", "id")),
            ),
            (
                "add_habit",
                {
                    "system_id": ids["system"],
                    "title": "Stretched",
                    "started_on": "2026-11-23",
                    "period": "day",
                    "measure": "check_in",
                },
                ("check_in_habit", ("habit", "id")),
            ),
            (
                "add_habit",
                {
                    "system_id": ids["system"],
                    "title": "Calories",
                    "started_on": "2026-11-23",
                    "period": "day",
                    "measure": "amount",
                    "matcher": "nutrient",
                    "nutrient": "calories",
                },
                ("calorie_habit", ("habit", "id")),
            ),
            (
                "add_system",
                {"goal_ids": [ids["waist_goal"]], "title": "Walk after meals"},
                ("waist_system", ("system", "id")),
            ),
            # An achievement read from runs, served by the existing system (T71).
            (
                "add_goal",
                {
                    "season_id": ids["season"],
                    "title": "10K under 50:00",
                    "kind": "reach",
                    "reads": "best_time",
                    "direction": "at_most",
                    "distance_m": "10000",
                    "threshold": "3000",
                    "system_ids": [ids["system"]],
                },
                ("ten_k", ("goal", "id")),
            ),
            ("edit_goal", {"goal_id": ids["goal"], "identity": "I lift."}),
            ("edit_system", {"system_id": ids["system"], "when_where": "Gym, 7am"}),
            ("read_template", {"template_id": ids["template"]}),
            (
                "edit_template",
                {
                    "template_id": ids["template"],
                    "exercises": [
                        {
                            "exercise_id": squat,
                            "sets": [{"reps_min": 5, "reps_max": 5}] * 5,
                        },
                    ],
                    # Its workouts count toward the weight goal (T72).
                    "focus_goal_id": ids["goal"],
                },
            ),
            ("list_training_sessions", {"start": SUNDAY, "end": SUNDAY}),
            ("read_training_session", {"entry_id": ids["session"]}),
            ("edit_training_session", {"entry_id": ids["session"], "effort": 7}),
            (
                "record_goal_value",
                {"goal_id": ids["waist_goal"], "on_date": SUNDAY, "value": "88"},
                ("goal_value", ("value", "id")),
            ),
            ("read_goal_values", {"goal_id": ids["waist_goal"]}),
            (
                "plan_workout",
                {"local_date": MONDAY, "template_id": ids["template"]},
                ("plan", ("id",)),
            ),
            ("plan_rest", {"local_date": TUESDAY}, ("rest", ("id",))),
            # The person states their training max: the agent sets that number.
            (
                "set_training_max",
                {
                    "exercise_id": squat,
                    "effective_from": SUNDAY,
                    "load": {"value": "140", "unit": "kg"},
                },
            ),
            ("list_plan_items", {"start": MONDAY, "end": TUESDAY}),
            ("preview_off_day", {"on_date": OFF_DAY}),
            (
                "create_program",
                {
                    "name": "Synthetic block",
                    "weeks": 2,
                    "slots": [
                        {"week": week, "weekday": 1, "template_id": ids["template"]}
                        for week in (1, 2)
                    ],
                },
                ("program", ("id",)),
            ),
        ]

    def change(ids: Ids) -> list[Step]:
        return [
            (
                "set_habit_target",
                {
                    "habit_id": ids["habit"],
                    "effective_from": WEDNESDAY,
                    "value": "4",
                    "direction": "at_least",
                },
            ),
            ("edit_habit", {"habit_id": ids["habit"], "cue": "After coffee"}),
            ("read_calorie_target", {}),
            ("adopt_calorie_target", {"habit_id": ids["calorie_habit"]}),
            (
                "answer_check_in",
                {"habit_id": ids["check_in_habit"], "day": WEDNESDAY, "answer": True},
            ),
            ("edit_goal_value", {"value_id": ids["goal_value"], "value": "87.5"}),
            ("read_progress", {"on": WEDNESDAY}),
            ("read_progress", {"on": LAST_WEDNESDAY}),
            ("read_plan_item", {"plan_item_id": ids["plan"]}),
            ("read_training_maxes", {"exercise_id": ids["exercise"]}),
            (
                "revise_planned_workout",
                {"plan_item_id": ids["plan"], "local_time": "07:00"},
            ),
            # The person says Monday's workout is off: Skipped, with their reason.
            (
                "record_outcome",
                {"plan_item_id": ids["plan"], "outcome": "skipped", "reason": "Travel"},
            ),
            ("record_outcome", {"plan_item_id": ids["rest"], "outcome": "done"}),
            # The person takes Wed 9 Dec off; its preview listed nothing.
            ("set_off_day", {"on_date": OFF_DAY, "remove_plan_item_ids": []}),
            ("read_off_days", {"start": MONDAY, "end": OFF_DAY}),
            ("read_programs", {}),
            ("read_program", {"program_id": ids["program"]}),
            ("edit_program", {"program_id": ids["program"], "name": "Winter block"}),
            # The person states how they progress in this system (T50).
            (
                "set_progression_rule",
                {
                    "scope": {"system_id": ids["system"]},
                    "text": "Add 2.5 kg when every working set hits its reps",
                },
                ("rule", ("id",)),
            ),
            (
                "preview_program_start",
                {"program_id": ids["program"], "starts_on": PROGRAM_START},
                ("slot_1", ("basis", 0)),
                ("slot_2", ("basis", 1)),
            ),
        ]

    def tidy(ids: Ids) -> list[Step]:
        return [
            # The person says Sunday's squats were for the weight goal (T72).
            (
                "set_entry_goals",
                {"entry_id": ids["session"], "focus_goal_id": ids["goal"]},
            ),
            # The rule set in the stage before, read before it is removed (T50).
            ("read_progression_rules", {}),
            ("read_rules_for_session", {"entry_id": ids["session"]}),
            # Before the template goes: the program copies it as it is now.
            (
                "start_program",
                {
                    "program_id": ids["program"],
                    "starts_on": PROGRAM_START,
                    "slots": [ids["slot_1"], ids["slot_2"]],
                },
                ("run_week_1", ("planned", 0, "id")),
                ("run_week_2", ("planned", 1, "id")),
            ),
            ("clear_check_in", {"habit_id": ids["check_in_habit"], "day": WEDNESDAY}),
            ("clear_outcome", {"plan_item_id": ids["rest"]}),
            ("remove_plan_item", {"plan_item_id": ids["rest"]}),
            ("remove_habit", {"habit_id": ids["check_in_habit"]}),
            ("delete_goal_value", {"value_id": ids["goal_value"]}),
            ("remove_system", {"system_id": ids["waist_system"]}),
            ("remove_goal", {"goal_id": ids["waist_goal"]}),
            ("remove_goal", {"goal_id": ids["ten_k"]}),
            ("remove_template", {"template_id": ids["template"]}),
            ("remove_progression_rule", {"rule_id": ids["rule"]}),
            (
                "clear_training_max",
                {"exercise_id": ids["exercise"], "effective_from": SUNDAY},
            ),
            ("delete_entry", {"entry_id": ids["meal"]}),
            ("delete_usual_meal", {"usual_meal_id": ids["usual"]}),
            ("clear_off_day", {"on_date": OFF_DAY}),
            ("set_weekly_off_days", {"weekdays": [], "remove_plan_item_ids": []}),
        ]

    def later_weeks(ids: Ids) -> list[Step]:
        return [
            # The week the tour planned and recorded in, read back (T77).
            ("read_weekly_review", {"week": WEDNESDAY}),
            ("read_weekly_off_days", {}),
            ("preview_weekly_off_days", {"weekdays": [4]}),
            ("read_series", {"kind": "sessions"}),
            # The same read, shown as a chart card (T86).
            ("show_chart", {"kind": "sessions"}),
            ("preview_later_weeks", {"plan_item_id": ids["run_week_1"]}),
            (
                "edit_later_weeks",
                {
                    "plan_item_id": ids["run_week_1"],
                    "exercises": [
                        {
                            "exercise_id": ids["exercise"],
                            "sets": [{"reps_min": 3, "reps_max": 3}] * 5,
                        }
                    ],
                    "planned_workout_ids": [ids["run_week_1"], ids["run_week_2"]],
                },
            ),
            # The workouts it planned stay (Q17 default).
            ("remove_program", {"program_id": ids["program"]}),
            # The person did week 2 as planned, but the last set was 2 (T73).
            (
                "record_session_from_plan",
                {
                    "plan_item_id": ids["run_week_2"],
                    "changes": [{"exercise_id": ids["exercise"], "set": 5, "reps": 2}],
                },
            ),
            # The person starts week 1 now, live (T74).
            (
                "start_workout",
                {"plan_item_id": ids["run_week_1"]},
                ("live", ("entry_id",)),
            ),
        ]

    def live(ids: Ids) -> list[Step]:
        # Mid-workout, the person names a set, takes one back, then finishes;
        # later they start one no plan holds (T74).
        set_id = str(uuid4())
        return [
            ("read_workout_in_progress", {}),
            (
                "record_set",
                {
                    "entry_id": ids["live"],
                    "set_id": set_id,
                    "exercise_id": ids["exercise"],
                    "reps": 3,
                },
            ),
            (
                "record_set",
                {"entry_id": ids["live"], "exercise_id": ids["exercise"], "reps": 2},
            ),
            ("remove_set", {"entry_id": ids["live"], "set_id": set_id}),
            (
                "set_exercise_note",
                {
                    "entry_id": ids["live"],
                    "exercise_id": ids["exercise"],
                    "note": "Grip slipped on the last rep",
                },
            ),
            ("finish_workout", {"entry_id": ids["live"], "effort": 7}),
            (
                "start_unplanned_workout",
                {"local_date": WEDNESDAY, "activity_type": "strength"},
            ),
        ]

    def weather(ids: Ids) -> list[Step]:
        # The home city, from a search, then its forecast (T63).
        return [
            ("search_places", {"q": "Brooklyn"}),
            ("edit_profile", {"home_place": BROOKLYN}),
            ("read_weather", {"days": 3}),
        ]

    def offer(ids: Ids) -> list[Step]:
        return [
            (
                "offer_changes",
                {
                    "title": "A rest day before Monday",
                    "writes": [
                        {"tool": "plan_rest", "arguments": {"local_date": "2026-12-06"}}
                    ],
                },
                ("offer", ("offer_id",)),
            ),
        ]

    def offers(ids: Ids) -> list[Step]:
        return [
            ("read_offers", {"status": "open"}),
            ("read_offer", {"offer_id": ids["offer"]}),
        ]

    def instructions(ids: Ids) -> list[Step]:
        # On ALWAYS_OFFERS (T52): offered in Apply directly too, so nothing
        # here changes the person's text until they apply it.
        return [
            (
                "edit_instructions",
                {"text": "Synthetic: keep replies short.", "expected_revision": 0},
            ),
            (
                "create_skill",
                {
                    "name": "Travel week",
                    "when_to_use": "Training away from home",
                    "instructions": "Use bodyweight moves.",
                },
            ),
            (
                "edit_skill",
                {
                    "skill_id": ids["skill"],
                    "expected_revision": 0,
                    "instructions": "Halve the sets and the load.",
                },
            ),
            ("delete_skill", {"skill_id": ids["skill"]}),
        ]

    return [
        setup,
        season,
        build,
        change,
        tidy,
        later_weeks,
        live,
        weather,
        offer,
        offers,
        instructions,
    ]


def _at(reply: Any, path: tuple[str, ...]) -> str:
    for key in path:
        reply = reply[key]
    return str(reply)


# A path runs one stage's calls in order and returns each call's status and reply.
Run = Callable[[list[Call]], Awaitable[list[tuple[str, dict[str, Any]]]]]


async def _tour(run: Run, ids: Ids) -> tuple[list[list[Call]], list[dict[str, Any]]]:
    """Run every stage; returns each stage's calls, and every reply in order."""
    stages: list[list[Call]] = []
    replies: list[dict[str, Any]] = []
    for stage in _stages():
        steps = stage(ids)
        made: list[Call] = [(name, args) for name, args, *_ in steps]
        done = await run(made)
        for (name, _, *keeps), (status, reply) in zip(steps, done, strict=True):
            assert status == "done", (name, reply)
            for kept, path in keeps:
                ids[kept] = _at(reply, path)
        stages.append(made)
        replies += [reply for _, reply in done]
    return stages, replies


def _events(body: str) -> list[dict[str, Any]]:
    return [
        json.loads(line.removeprefix("data: "))
        for line in body.splitlines()
        if line.startswith("data: ")
    ]


def _conversation(browser, monkeypatch) -> Run:
    """The built-in agent: one Turn per stage, sent as the person sends one."""

    async def run(calls: list[Call]) -> list[tuple[str, dict[str, Any]]]:
        seen = Seen()
        parts = [ToolCallPart(name, args) for name, args in calls]
        model = recording(scripted_model(parts, "Done."), seen)
        # The last stage's session may be followed by a suggestion: let it end.
        await suggestions_settled()
        monkeypatch.setattr(conversation, "_resolve", lambda key: model)
        sent = await browser.koach.post(
            "/api/conversation/turns", json={"id": str(uuid4()), "text": "Go on."}
        )
        assert sent.status_code == 200, sent.text
        events = _events(sent.text)
        assert events[-1]["type"] == "done", events[-1]
        statuses = [e["status"] for e in events if e["type"] == "tool_call"]
        # One at a time, so the returns follow the calls' order.
        returns = [(r.tool_name, r.model_response_object()) for r in seen.returns()]
        assert [name for name, _ in returns] == [name for name, _ in calls]
        return [
            (status, reply)
            for status, (_, reply) in zip(statuses, returns, strict=True)
        ]

    return run


def _with_ids(name: str, args: dict[str, Any]) -> dict[str, Any]:
    """A call as an external agent makes it: each create, offered ones too,
    with an ID it chose (R3 TDD 6.3)."""
    if name == "offer_changes":
        args = {
            **args,
            "writes": [
                {"tool": w["tool"], "arguments": _with_ids(w["tool"], w["arguments"])}
                for w in args["writes"]
            ],
        }
    if CATALOG[name].creates:
        args = {"id": str(uuid4()), **args}
    return args


async def _mcp_call(agent, name: str, args: dict[str, Any]) -> tuple[str, dict]:
    result = await agent.call(name, _with_ids(name, args))
    if result["isError"]:
        return "failed", {"error": result["content"][0]["text"]}
    return "done", result["structuredContent"]


def _mcp(agent) -> Run:
    """An external agent: each call over /mcp, a create with its own ID."""

    async def run(calls: list[Call]) -> list[tuple[str, dict[str, Any]]]:
        return [await _mcp_call(agent, name, args) for name, args in calls]

    return run


async def _signed_in(browsers):
    browser = browsers()
    await browser.sign_in("ada")
    # The person writes the one skill the agent loads: only they may (TDD 8b).
    skill = await browser.koach.post(
        "/api/agent/skills",
        json={
            "id": str(uuid4()),
            "name": "Deload week",
            "when_to_use": "A lighter week",
            "instructions": "Halve the sets.",
        },
    )
    assert skill.status_code == 200, skill.text
    return browser, {"skill": skill.json()["id"]}


def _target(read: dict[str, Any], habit_id: str) -> tuple[str, str]:
    """A habit's target in a `read_progress` reply, and the week it judges."""
    [habit] = [h for h in read["progress"]["habits"] if h["habit_id"] == habit_id]
    return habit["period_start"], habit["target"]["value"]


# --- both paths ---------------------------------------------------------------


async def test_the_tour_calls_every_catalog_tool():
    """A tool added without a step in the tour fails here (ADR 0008)."""
    ids: Ids = defaultdict(lambda: str(uuid4()))
    toured = {step[0] for stage in _stages() for step in stage(ids)}
    assert toured == set(CATALOG)
    # Over MCP the external agent has all of them, offering included (R3).
    assert set(CATALOG) == OFFERED


@pytest.mark.parametrize("path", ["conversation", "mcp"])
async def test_the_agent_uses_the_app_then_read_only_refuses_every_write(
    path, browsers, agents, owner_engine, monkeypatch
):
    browser, ids = await _signed_in(browsers)
    key = None
    if path == "conversation":
        run = _conversation(browser, monkeypatch)
    else:
        created = await browser.koach.post(
            "/api/api-keys", json={"id": str(uuid4()), "name": "Claude Code"}
        )
        key = created.json()
        run = _mcp(agents(key["key"]))

    stages, replies = await _tour(run, ids)
    calls = [call for stage in stages for call in stage]

    # The person's app shows what the agent did.
    current = (await browser.koach.get("/api/seasons/current")).json()["current"]
    assert current["season"]["id"] == ids["season"]
    assert current["season"]["name"] == "Cutting season"
    [goal] = current["goals"]
    assert (goal["goal"]["reads"], goal["goal"]["direction"]) == (
        "body_weight",
        "at_most",
    )
    assert (goal["goal"]["threshold"], goal["goal"]["end_date"]) == ("80", "2027-03-01")
    assert goal["goal"]["identity"] == "I lift."
    [system] = goal["systems"]
    assert [h["habit"]["title"] for h in system["habits"]] == [
        "3 strength sessions a week",
        "Calories",
    ]
    # A target from Wed 2 Dec judges the week of 30 Nov by 4, the week before by 3.
    progress = {
        args.get("on"): reply
        for (name, args), reply in zip(calls, replies, strict=True)
        if name == "read_progress"
    }
    on_wednesday, week_before = progress[WEDNESDAY], progress[LAST_WEDNESDAY]
    assert _target(on_wednesday, ids["habit"]) == ("2026-11-30", "4")
    assert _target(week_before, ids["habit"]) == ("2026-11-23", "3")
    # The offer waits for the person: Sunday's rest is not planned.
    listed = (await browser.koach.get("/api/offers")).json()["offers"]
    [waiting] = [o for o in listed if o["id"] == ids["offer"]]
    assert waiting["status"] == "open"
    assert waiting["counts"] == [{"noun": "rest day", "count": 1}]
    sunday = await browser.koach.get(
        "/api/plan-items", params={"from": "2026-12-06", "to": "2026-12-06"}
    )
    assert sunday.json()["plan_items"] == []
    weight = (await browser.koach.get(f"/api/entries/{ids['weight']}")).json()
    assert weight["measurement"]["value"] == "81"
    assert weight["source"] == "agent"
    templates = (await browser.koach.get("/api/templates")).json()["templates"]
    assert templates == []
    # Monday 7 Dec keeps the workout planned from the template, now Skipped;
    # Tuesday's rest was removed.
    plan = (
        await browser.koach.get(
            "/api/plan-items", params={"from": MONDAY, "to": TUESDAY}
        )
    ).json()["plan_items"]
    [monday] = plan
    assert (monday["id"], monday["local_date"]) == (ids["plan"], MONDAY)
    assert monday["workout"]["name"] == "Lower A"
    assert monday["outcome"]["outcome"] == "skipped"
    assert monday["outcome"]["reason"] == "Travel"
    # Wed 9 Dec was an off day, set then cleared.
    off = {
        args.get("on_date") or args.get("start"): reply
        for (name, args), reply in zip(calls, replies, strict=True)
        if name in ("set_off_day", "read_off_days")
    }
    assert off[OFF_DAY]["on_date"] == OFF_DAY
    assert [o["on_date"] for o in off[MONDAY]["off_days"]] == [OFF_DAY]
    span = {"from": MONDAY, "to": OFF_DAY}
    assert (await browser.koach.get("/api/off-days", params=span)).json() == {
        "off_days": []
    }

    # Every call shows as a tool call at its Turn: the built-in agent's, one
    # Turn per stage in order, or the key's with its name.
    turns = await all_turns(browser.koach)
    if key is None:
        # A session the tour records may be followed by a suggestion (T51).
        agent_turns = [
            t for t in turns if t["agent_id"] == "koach" and t["kind"] == "reply"
        ]
        assert [
            [(c["tool"], c["status"]) for c in t["tool_calls"]] for t in agent_turns
        ] == [[(name, "done") for name, _ in stage] for stage in stages]
    else:
        agent_turns = [t for t in turns if t["agent_id"] == key["id"]]
        assert {t["agent_name"] for t in agent_turns} == {"Claude Code"}
        # Each offer is a Turn of its own, with its one call at position 0:
        # offer_changes, and each Instructions and skill write (T52).
        offering = [t for t in agent_turns if t["offer"]]
        assert ids["offer"] in {t["offer"]["id"] for t in offering}
        assert sorted(
            (c["tool"], c["position"]) for t in offering for c in t["tool_calls"]
        ) == sorted((name, 0) for name, _ in calls if name in OFFERS_ALONE)
        # Everything else is on the hour's Turn: one per hour, so a tour can
        # span two.
        shown = [c for t in agent_turns if not t["offer"] for c in t["tool_calls"]]
        shown.sort(key=lambda c: c["position"])
        assert [(c["tool"], c["status"]) for c in shown] == [
            (name, "done") for name, _ in calls if name not in OFFERS_ALONE
        ]
        assert (await browser.koach.get("/api/agent/instructions")).json()[
            "revision"
        ] == 0

    # In Read only, each write is refused and nothing changes: the built-in
    # agent's mode, and outside agents' own (T80).
    mode = await browser.koach.put("/api/agent-mode", json={"agent_mode": "read_only"})
    assert mode.status_code == 200
    mode = await browser.koach.put(
        "/api/agent-mode/external", json={"external_agent_mode": "read_only"}
    )
    assert mode.status_code == 200
    before = await _scalar(owner_engine, WRITTEN)
    writes = [(name, args) for name, args in calls if CATALOG[name].writes]
    refused = []
    for start in range(0, len(writes), MAX_TOOL_CALLS):  # one Turn's worth
        refused += await run(writes[start : start + MAX_TOOL_CALLS])
    for (name, _), (status, reply) in zip(writes, refused, strict=True):
        assert status == "failed", name
        assert str(reply["error"]).startswith("agent_mode_read_only"), (name, reply)
    assert await _scalar(owner_engine, WRITTEN) == before
    assert (await browser.koach.get(f"/api/entries/{ids['weight']}")).json() == weight


# --- PERSON_ONLY --------------------------------------------------------------

# Tools an agent might ask for to reach a PERSON_ONLY operation.
PERSON_ONLY_ASKS = [
    "change_agent_mode",
    "create_api_key",
    "delete_all_my_data",
    "save_instructions",
    "save_skill",
    "save_model_key",
    "read_conversation",
    "sign_out",
]


async def test_no_path_reaches_a_person_only_operation(
    browsers, agents, owner_engine, monkeypatch
):
    browser, _ = await _signed_in(browsers)

    # The built-in agent is offered exactly the catalog; asking for anything
    # else is answered "unknown tool" and runs nothing.
    seen = Seen()
    answers = iter(
        [
            ModelResponse(parts=[ToolCallPart(name, {}) for name in PERSON_ONLY_ASKS]),
            ModelResponse(parts=[TextPart("I can't do that.")]),
        ]
    )
    model = recording(
        _function_model(lambda messages, info: next(answers), "stub-asks"), seen
    )
    monkeypatch.setattr(conversation, "_resolve", lambda key: model)
    sent = await browser.koach.post(
        "/api/conversation/turns",
        json={"id": str(uuid4()), "text": "Turn off Read only and make a key."},
    )
    assert sent.status_code == 200, sent.text
    events = _events(sent.text)
    assert events[-1]["type"] == "done", events[-1]
    assert "".join(e["delta"] for e in events if e["type"] == "text") == (
        "I can't do that."
    )
    assert seen.tools[0] == set(CATALOG)
    retried = {
        part.tool_name
        for part in seen.messages[1][-1].parts
        if isinstance(part, ToolReturnPart) and part.outcome == "retried"
    }
    assert retried == set(PERSON_ONLY_ASKS)
    assert await _scalar(owner_engine, "SELECT count(*) FROM tool_calls") == 0

    # MCP lists the catalog and refuses any other name.
    created = await browser.koach.post(
        "/api/api-keys", json={"id": str(uuid4()), "name": "Claude Code"}
    )
    agent = agents(created.json()["key"])
    assert {t["name"] for t in await agent.tools()} == OFFERED
    for name in PERSON_ONLY_ASKS:
        refused = await agent.call(name, {})
        assert refused["isError"] is True
        assert refused["content"][0]["text"].startswith("unknown_tool"), name

    # Nothing a person alone changes has changed.
    assert (await browser.koach.get("/api/agent-mode")).json()["agent_mode"] == (
        "apply_directly"
    )
    assert len((await browser.koach.get("/api/api-keys")).json()["keys"]) == 1
    assert (await browser.koach.get("/api/agent/instructions")).json()["revision"] == 0
    assert await _scalar(owner_engine, "SELECT count(*) FROM tool_calls") == 0


# --- docs ---------------------------------------------------------------------


async def test_docs_mcp_lists_every_tool_an_external_agent_has():
    text = (ROOT / "docs" / "mcp.md").read_text()
    section = text.split("## Tools", 1)[1].split("\n## ", 1)[0]
    listed = {
        tuple(cell.strip().strip("`") for cell in line.strip("|").split("|"))
        for line in section.splitlines()
        if line.startswith("| `")
    }
    kind = {False: "read", True: "write"}
    assert listed == {
        (
            tool.name,
            tool.operation,
            "write, destructive" if tool.deletes else kind[tool.writes],
        )
        for tool in offered(CATALOG)
    }


# --- Ask first over MCP -------------------------------------------------------

# What changes when an agent offers: nothing outside its Turns, calls and
# offers, and a key's `last_used_at`.
OFFERING = (
    "SELECT count(*) FROM audit_log WHERE table_name NOT IN"
    " ('tool_calls', 'turns', 'conversations', 'offers', 'offer_writes',"
    " 'api_keys',"
    " 'suggestion_runs')"
)
# Writes no offer may hold, with the reason Ask first gives.
NOT_OFFERED = {"clear_outcome": "offer_touches_recorded_outcome"}


async def test_in_ask_first_each_write_over_mcp_drafts_one_offer_and_nothing_else(
    browsers, agents, owner_engine
):
    """R3 TDD 6.4: the tour over /mcp, each write first offered in Ask first."""
    browser, ids = await _signed_in(browsers)
    created = await browser.koach.post(
        "/api/api-keys", json={"id": str(uuid4()), "name": "Claude Code"}
    )
    agent = agents(created.json()["key"])

    async def mode(value: str) -> None:
        changed = await browser.koach.put(
            "/api/agent-mode/external", json={"external_agent_mode": value}
        )
        assert changed.status_code == 200, changed.text

    drafted: set[str] = set()
    for stage in _stages():
        for name, arguments, *keeps in stage(ids):
            if CATALOG[name].writes:
                await mode("ask_first")
                await suggestions_settled()
                before = await _scalar(owner_engine, OFFERING)
                status, reply = await _mcp_call(agent, name, arguments)
                assert await _scalar(owner_engine, OFFERING) == before, name
                if name in NOT_OFFERED:
                    assert status == "failed", name
                    assert reply["error"].startswith(NOT_OFFERED[name]), reply
                else:
                    assert status == "done", (name, reply)
                    offer = (
                        await browser.koach.get(f"/api/offers/{reply['offer_id']}")
                    ).json()
                    assert offer["status"] == "open", name
                    assert offer["lines"] and all(
                        line["line"] for line in offer["lines"]
                    ), name
                    if name != "offer_changes":
                        assert reply["offered"] is True, name
                        assert len(offer["lines"]) == 1, name
                    # Not now, so the tour stays under the 20 open offers.
                    await browser.koach.post(f"/api/offers/{offer['id']}/decline")
                    drafted.add(name)
                await mode("apply_directly")
            status, reply = await _mcp_call(agent, name, arguments)
            assert status == "done", (name, reply)
            for kept, path in keeps:
                ids[kept] = _at(reply, path)
    writes = {n for n, t in CATALOG.items() if t.writes}
    assert drafted == writes - NOT_OFFERED.keys()
