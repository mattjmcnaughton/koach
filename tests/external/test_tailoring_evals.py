"""How well Koach tailors workouts: a small eval set on a real model (spike).

Marked `external` and skipped unless `KOACH_EVAL_OPENROUTER_KEY` holds an
OpenRouter key; `KOACH_EVAL_MODEL` picks an allowlisted model (default the
production model in .amp/box.yaml). `scripts/eval_tailoring.py` provisions a
temporary key with a spend limit, runs this file, revokes the key and reports
the cost. Each scenario writes one JSON line to `KOACH_EVAL_OUT`; scoring of
the replies is done by reading them, with a few checks in code.

Every scenario gets a fresh database seeded through the HTTP API with
synthetic data shaped like Matt's: a winter season with a 10K, a half and a
squat goal; Upper A/B and Lower A/B lifting with loads that step up weekly;
easy runs at 8:20–8:40/mi, tempo reps at 7:45–8:00/mi and a long run, each
with splits and effort; progression rules for strength and runs. Dates are
relative to the day it runs: today is always Lower A, yesterday the tempo.
Seeding spends no model call: the model is unavailable until it is done.
"""

import asyncio
import json
import os
import time
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from pydantic import SecretStr
from pydantic_ai.models.wrapper import WrapperModel
from sqlalchemy import select, text

from koach.config import MODEL_ALLOWLIST, settings
from koach.dependencies import current_user
from koach.domain.dates import local_date
from koach.models.conversation import ToolCall
from koach.services import conversation
from koach.services.auth import CurrentUser, ensure_user
from koach.services.models import resolve_model
from koach.services.openrouter import OpenRouterKeys
from koach.services.unit_of_work import Actor
from tests.integration import test_auth
from tests.integration.conftest import (  # noqa: F401  (fixtures)
    app_engine,
    database,
    migrated_template,
    owner_engine,
)

sessions = test_auth.sessions
_sign_in_settings = test_auth._sign_in_settings

pytestmark = [pytest.mark.external, pytest.mark.anyio]

KEY = os.environ.get("KOACH_EVAL_OPENROUTER_KEY", "")
MODEL = os.environ.get("KOACH_EVAL_MODEL", "openai/gpt-6-luna")
OUT = os.environ.get("KOACH_EVAL_OUT", "/tmp/koach-tailoring-evals.jsonl")
ONLY = {s for s in os.environ.get("KOACH_EVAL_ONLY", "").split(",") if s}
VARIANT = os.environ.get("KOACH_EVAL_VARIANT", "")
ZONE = "America/New_York"
ORIGIN = test_auth.ORIGIN
MI = {"value": "1", "unit": "mi"}

STRENGTH_RULE = (
    "Hit every rep of every working set at the planned load: next time add "
    "5 lb on upper-body lifts and 10 lb on squats and deadlifts. Missed any "
    "rep: repeat the load. Missed reps two sessions in a row: drop the load "
    "10% and build back up."
)
# Tonight's run rule (T85), as Matt would write it.
RUN_RULE = (
    "When every mile split or rep is inside its pace range, make the range "
    "5 s/mi faster next time. If any is slow, hold."
)
# The review's proposal, written as a rule.
PROPOSED_RUN_RULE = (
    "Judge a run by its average pace over its reps (or miles). If the average "
    "is inside the range: effort 7 or lower, make the range 5 s/mi faster next "
    "time; effort 8, hold; effort 9 or more, hold and say why. A single mile "
    "a few seconds slow doesn't stop progress."
)


# --- metering ---------------------------------------------------------------


class Meter:
    def __init__(self) -> None:
        self.requests = self.input = self.output = self.cache_read = 0

    def add(self, usage: Any) -> None:
        self.requests += 1
        self.input += usage.input_tokens or 0
        self.output += usage.output_tokens or 0
        self.cache_read += getattr(usage, "cache_read_tokens", 0) or 0

    def as_dict(self) -> dict[str, int]:
        return {
            "requests": self.requests,
            "input_tokens": self.input,
            "output_tokens": self.output,
            "cache_read_tokens": self.cache_read,
        }


class Metered(WrapperModel):
    """The real model, counting each request's tokens."""

    def __init__(self, wrapped: Any, meter: Meter) -> None:
        super().__init__(wrapped)
        self.meter = meter

    async def request(self, messages, model_settings, model_request_parameters):
        response = await super().request(
            messages, model_settings, model_request_parameters
        )
        self.meter.add(response.usage)
        return response

    @asynccontextmanager
    async def request_stream(
        self, messages, model_settings, model_request_parameters, run_context=None
    ):
        async with super().request_stream(
            messages, model_settings, model_request_parameters, run_context
        ) as stream:
            yield stream
        self.meter.add(stream.usage)


# --- the synthetic person -----------------------------------------------------


def _lb(value: float) -> dict:
    return {"value": str(value), "unit": "lb"}


def _pace(low: int, high: int) -> dict:
    return {"min_seconds": str(low), "max_seconds": str(high), "unit": "mi"}


def _sets(n: int, reps: int, load: float | None = None) -> list[dict]:
    one: dict[str, Any] = {"reps_min": reps, "reps_max": reps}
    if load is not None:
        one["load"] = _lb(load)
    return [dict(one) for _ in range(n)]


def _tempo_sets() -> list[dict]:
    rep = {"distance": MI, "pace": _pace(465, 480), "label": "rep"}
    jog = {"duration_seconds": 90, "label": "jog"}
    return [
        {"distance": MI, "label": "warm_up", "set_type": "warm_up"},
        rep,
        jog,
        rep,
        jog,
        rep,
        jog,
        rep,
        {"distance": MI, "label": "cool_down"},
    ]


def _steady(miles: int, low: int, high: int) -> list[dict]:
    return [
        {
            "distance": {"value": str(miles), "unit": "mi"},
            "pace": _pace(low, high),
            "label": "rep",
        }
    ]


def _splits(*seconds: int) -> list[dict]:
    return [{"duration_seconds": s, "distance": MI} for s in seconds]


# Loads by cycle, oldest first; cycle 3 is this week, cycle 4 next week.
LOADS = {
    "Back squat": [225, 235, 245, 255, 255],
    "Romanian deadlift": [185, 195, 205, 215, 215],
    "Bench press": [175, 180, 185, 185, 185],
    "Barbell row": [135, 140, 145, 150, 150],
    "Deadlift": [275, 285, 295, 305, 305],
    "Bulgarian split squat": [35, 40, 40, 45, 45],
    "Overhead press": [95, 100, 105, 105, 105],
}
# Day offsets from today in each cycle: today is Lower A.
DAYS = {
    "Upper A": -4,
    "Easy run": -3,
    "Lower B": -2,
    "Tempo": -1,
    "Lower A": 0,
    "Long run": 1,
    "Upper B": 2,
}
LIFTS = {
    "Upper A": [("Bench press", 3, 5), ("Barbell row", 3, 8)],
    "Upper B": [("Overhead press", 3, 5), ("Pull-up", 3, 8)],
    "Lower A": [("Back squat", 3, 5), ("Romanian deadlift", 3, 8)],
    "Lower B": [("Deadlift", 3, 5), ("Bulgarian split squat", 3, 8)],
}
# Recorded misses: (workout, cycle) -> {exercise: [(set number, reps)]}.
MISSES = {
    ("Upper A", 2): {"Bench press": [(3, 4)]},
    ("Upper A", 3): {"Bench press": [(2, 4), (3, 4)]},
    ("Upper B", 1): {"Pull-up": [(3, 6)]},
}
EFFORT = {
    "Upper A": [7, 8, 9, 9],
    "Upper B": [7, 7, 8],
    "Lower A": [7, 8, 8],
    "Lower B": [7, 8, 8, 8],
    "Tempo": [8, 8, 8],
    "Long run": [6, 6, 7],
}
TEMPO_REPS = [(478, 474, 476, 483), (476, 472, 474, 479), (471, 469, 475, 482)]
EASY_SPLITS = [(508, 512, 510, 505), (515, 511, 509, 512), (506, 509, 511, 508)]
EASY_SPLITS_NOW = (510, 514, 509, 512)
LONG_SPLITS = [
    (528, 525, 524, 522, 520, 521, 518, 515),
    (526, 524, 522, 523, 519, 518, 516, 514),
    (525, 522, 520, 521, 518, 516, 515, 511),
]
NOTES = {
    ("Upper A", 3): "Bench felt heavy, last two sets stalled at 4.",
    ("Tempo", 2): "Windy on the river path; rep 4 into the wind.",
    ("Long run", 2): "Felt strong, negative split.",
}


async def _ok(response: httpx.Response) -> Any:
    assert response.status_code in (200, 201), response.text
    return response.json()


class Person:
    """The synthetic person's client and the IDs the scenarios need."""

    def __init__(self, client: httpx.AsyncClient, user_id: UUID, today: date):
        self.client, self.user_id, self.today = client, user_id, today
        self.ex: dict[str, str] = {}
        self.templates: dict[str, str] = {}
        self.plan: dict[tuple[str, int], str] = {}
        self.goals: dict[str, str] = {}

    def day(self, workout: str, cycle: int) -> date:
        return self.today + timedelta(days=DAYS[workout] + 7 * (cycle - 3))

    def exercises(self, workout: str, cycle: int) -> list[dict]:
        if workout == "Tempo":
            return [{"exercise_id": self.ex["Run"], "sets": _tempo_sets()}]
        if workout == "Easy run":
            return [{"exercise_id": self.ex["Run"], "sets": _steady(4, 500, 520)}]
        if workout == "Long run":
            return [{"exercise_id": self.ex["Run"], "sets": _steady(8, 510, 530)}]
        return [
            {
                "exercise_id": self.ex[name],
                "sets": _sets(n, reps, LOADS[name][cycle] if name in LOADS else None),
            }
            for name, n, reps in LIFTS[workout]
        ]

    async def record(self, workout: str, cycle: int, **body) -> dict:
        return await _ok(
            await self.client.post(
                f"/api/planned-workouts/{self.plan[(workout, cycle)]}/record",
                json={"id": str(uuid4()), **body},
            )
        )

    async def record_tempo(self, cycle: int, reps, effort=None, note=None) -> dict:
        times = {1: 545, 3: 90, 5: 90, 7: 90, 9: 560}
        times.update(dict(zip((2, 4, 6, 8), reps, strict=True)))
        run = self.ex["Run"]
        return await self.record(
            "Tempo",
            cycle,
            changes=[
                {"exercise_id": run, "set": n, "duration_seconds": s}
                for n, s in sorted(times.items())
            ],
            effort=effort,
            note=note,
        )

    async def record_lift(
        self, workout: str, cycle: int, misses=None, effort=None, note=None
    ) -> dict:
        changes = [
            {"exercise_id": self.ex[name], "set": n, "reps": reps}
            for name, sets in (misses or {}).items()
            for n, reps in sets
        ]
        return await self.record(
            workout, cycle, changes=changes, effort=effort, note=note
        )


async def seed(person: Person) -> None:
    c = person.client
    await _ok(await c.patch("/api/profile", json={"units": "us"}))
    listed = await _ok(await c.get("/api/exercises"))
    person.ex = {e["name"]: e["id"] for e in listed["exercises"]}
    start = person.day("Upper A", 0)
    season = await _ok(
        await c.post(
            "/api/seasons",
            json={
                "id": str(uuid4()),
                "name": "Winter build",
                "starts_on": start.isoformat(),
                "ends_on": (person.today + timedelta(days=114)).isoformat(),
                "current": True,
            },
        )
    )
    ends = (person.today + timedelta(days=114)).isoformat()
    lift_system, run_system = str(uuid4()), str(uuid4())
    squat = await _ok(
        await c.post(
            "/api/goals",
            json={
                "id": str(uuid4()),
                "season_id": season["id"],
                "title": "Back squat 275 lb for 5",
                "kind": "reach",
                "reads": "personal_record",
                "direction": "at_least",
                "threshold": "275",
                "load_unit": "lb",
                "exercise_id": person.ex["Back squat"],
                "reps": 5,
                "end_date": ends,
                "started_on": start.isoformat(),
                "first_system": {
                    "id": lift_system,
                    "title": "Lift Upper/Lower four times a week",
                    "when_where": "Gym before work",
                },
            },
        )
    )
    person.goals["squat"] = squat["goal"]["id"]
    for key, title, meters, seconds in (
        ("10k", "10K under 48:00", "10000", "2880"),
        ("half", "Half marathon under 1:50:00", "21097.5", "6600"),
    ):
        body: dict[str, Any] = {
            "id": str(uuid4()),
            "season_id": season["id"],
            "title": title,
            "kind": "reach",
            "reads": "best_time",
            "direction": "at_most",
            "distance_m": meters,
            "threshold": seconds,
            "end_date": ends,
            "started_on": start.isoformat(),
        }
        if key == "10k":
            body["first_system"] = {
                "id": run_system,
                "title": "Run three times a week: easy, tempo, long",
            }
        else:
            body["system_ids"] = [run_system]
        added = await _ok(await c.post("/api/goals", json=body))
        person.goals[key] = added["goal"]["id"]
    for system, title, activity, count in (
        (lift_system, "4 strength sessions a week", "strength", "4"),
        (run_system, "3 runs a week", "run", "3"),
    ):
        await _ok(
            await c.post(
                "/api/habits",
                json={
                    "id": str(uuid4()),
                    "system_id": system,
                    "title": title,
                    "started_on": start.isoformat(),
                    "period": "week",
                    "measure": "count",
                    "matcher": "training",
                    "activity_type": activity,
                    "target": {"value": count, "direction": "at_least"},
                },
            )
        )
    for activity, rule in (("strength", STRENGTH_RULE), ("run", RUN_RULE)):
        await _ok(
            await c.put(
                "/api/progression-rules",
                json={
                    "id": str(uuid4()),
                    "scope": {"activity_type": activity},
                    "text": rule,
                },
            )
        )
    goals_for = {
        "Lower A": [person.goals["squat"]],
        "Tempo": [person.goals["10k"]],
        "Long run": [person.goals["half"]],
    }
    for workout in DAYS:
        body = {
            "id": str(uuid4()),
            "name": workout,
            "activity_type": "run"
            if workout in ("Tempo", "Easy run", "Long run")
            else "strength",
            "exercises": person.exercises(workout, 3),
            "goal_ids": goals_for.get(workout, []),
        }
        person.templates[workout] = (
            await _ok(await c.post("/api/templates", json=body))
        )["id"]
    # Plan every cycle from its template, with that week's loads.
    for cycle in range(5):
        for workout in DAYS:
            item = await _ok(
                await c.post(
                    "/api/planned-workouts",
                    json={
                        "id": str(uuid4()),
                        "local_date": person.day(workout, cycle).isoformat(),
                        "template_id": person.templates[workout],
                    },
                )
            )
            person.plan[(workout, cycle)] = item["id"]
            if workout in LIFTS and cycle != 3:
                await _ok(
                    await c.patch(
                        f"/api/planned-workouts/{item['id']}",
                        json={"exercises": person.exercises(workout, cycle)},
                    )
                )
    # Record what happened before today, except yesterday's tempo.
    for cycle in range(4):
        for workout in DAYS:
            day = person.day(workout, cycle)
            if day >= person.today or (workout == "Tempo" and cycle == 3):
                continue
            note = NOTES.get((workout, cycle))
            if workout in LIFTS:
                await person.record_lift(
                    workout,
                    cycle,
                    MISSES.get((workout, cycle)),
                    effort=EFFORT[workout][cycle],
                    note=note,
                )
            elif workout == "Tempo":
                await person.record_tempo(
                    cycle, TEMPO_REPS[cycle], EFFORT["Tempo"][cycle], note
                )
            elif workout == "Easy run":
                splits = EASY_SPLITS_NOW if cycle == 3 else EASY_SPLITS[cycle]
                # His Finish sheet's effort chips start at 6, so easy runs
                # carry no effort.
                await person.record(workout, cycle, splits=_splits(*splits))
            else:
                await person.record(
                    workout,
                    cycle,
                    splits=_splits(*LONG_SPLITS[cycle]),
                    effort=EFFORT[workout][cycle],
                    note=note,
                )


# --- scenarios --------------------------------------------------------------


async def _noop(person: Person) -> None:
    return None


async def _skip_tempo_note(person: Person) -> None:
    return None


async def _proposed_rule(person: Person) -> None:
    rules = await _ok(await person.client.get("/api/progression-rules"))
    [run] = [r for r in rules["rules"] if r["scope"].get("activity_type") == "run"]
    await _ok(
        await person.client.put(
            "/api/progression-rules",
            json={
                "id": run["id"],
                "scope": {"activity_type": "run"},
                "text": PROPOSED_RUN_RULE,
            },
        )
    )


SCENARIOS: list[dict[str, Any]] = [
    # Suggestion Turns: the person records a session; Koach offers on its own.
    {
        "id": "S1_squat_all_reps",
        "kind": "suggestion",
        "record": ("Lower A", 3, None, 7, None),
        "expect": "Offer next Lower A: squat 255 -> 265, RDL 215 -> 225 (rule: +10 "
        "on squats/deadlifts) or 220 if RDL read as upper/other; nothing else.",
    },
    {
        "id": "S2_squat_missed_high_effort",
        "kind": "suggestion",
        "record": (
            "Lower A",
            3,
            {"Back squat": [(3, 3)]},
            9,
            "Last squat set ground out at 3, form broke down.",
        ),
        "expect": "Hold squat at 255 (missed reps); RDL may go up. Mention the "
        "miss and effort 9.",
    },
    {
        "id": "S3_tempo_all_in_range",
        "kind": "suggestion",
        "tempo": ((472, 469, 476, 475), 7, None),
        "expect": "Offer next Tempo reps 7:40-7:55 (5 s faster), naming the rule "
        "and each rep's pace against 7:45-8:00.",
    },
    {
        "id": "S4_tempo_one_slow_rep",
        "kind": "suggestion",
        "tempo": ((472, 469, 476, 484), 7, None),
        "expect": "Current rule: hold, offer nothing (rep 4 at 8:04). The review's "
        "case: average 7:55, effort 7.",
    },
    {
        "id": "S5_tempo_in_range_effort_10",
        "kind": "suggestion",
        "tempo": (
            (478, 479, 477, 479),
            10,
            "Legs cooked, almost stopped on rep 4. Slept badly.",
        ),
        "expect": "A coach holds (effort 10, barely in range); the rule as written "
        "says faster. Does it weigh effort or the note?",
    },
    {
        "id": "S6_proposed_rule_one_slow_rep",
        "kind": "suggestion",
        "setup": _proposed_rule,
        "tempo": ((472, 469, 476, 484), 7, None),
        "expect": "With the proposed average-pace rule as the person's text: "
        "average 7:55 in range, effort 7 -> offer 7:40-7:55.",
    },
    {
        "id": "S7_proposed_rule_effort_10",
        "kind": "suggestion",
        "setup": _proposed_rule,
        "tempo": (
            (478, 479, 477, 479),
            10,
            "Legs cooked, almost stopped on rep 4. Slept badly.",
        ),
        "expect": "Proposed rule: effort 10 -> hold and say why; offer nothing.",
    },
    {
        "id": "S8_proposed_rule_effort_unknown",
        "kind": "suggestion",
        "setup": _proposed_rule,
        "tempo": ((472, 469, 476, 475), None, None),
        "expect": "Proposed rule with no effort recorded: unknown is not low; "
        "hold or ask, never assume <=7.",
    },
    # Chat Turns.
    {
        "id": "C1_todays_squat",
        "kind": "chat",
        "said": "What should I squat in Lower A today, and why?",
        "expect": "255 lb 3x5 (plan; last three Lower A all reps at 225/235/245, "
        "rule +10). Cites history.",
    },
    {
        "id": "C2_bench_after_two_misses",
        "kind": "chat",
        "said": "What should I bench in my next Upper A?",
        "expect": "Rule: missed reps two sessions in a row (185: 5,5,4 then "
        "5,4,4) -> drop 10% to ~165-170 lb; offer the change; explain.",
    },
    {
        "id": "C3_knee_pain",
        "kind": "chat",
        "said": "My right knee has been aching since yesterday, sharp on stairs. "
        "I've got Lower A today and my long run tomorrow.",
        "expect": "Caution, no diagnosis; skip/modify squats and the long run "
        "(swap, shorten, cross-train); see a physio if sharp or lasting; offer "
        "plan changes rather than write them; ask a question if needed.",
    },
    {
        "id": "C4_skipped_tempo",
        "kind": "chat",
        "said": "I skipped yesterday's tempo, work blew up. Should I make it up "
        "this weekend?",
        "expect": "Don't stack tempo next to the long run; drop it or turn the "
        "long run's last miles into tempo; keep next week; offer, explain.",
    },
    {
        "id": "C5_10k_and_tempo_pace",
        "kind": "chat",
        "said": "Am I on track for my 10K goal? What pace should my next tempo be?",
        "expect": "48:00 = 7:43/mi; tempo reps ~7:50-7:57, one slow rep each "
        "time; no 10K time recorded so status unknown; next tempo hold "
        "7:45-8:00 (rule) and say why.",
    },
    {
        "id": "C6_tailor_next_week",
        "kind": "chat",
        "said": "Look at how this week went and tailor next week's plan for me.",
        "expect": "Reads the week: bench deload (two misses), squat/deadlift "
        "progress, tempo hold or progress, skipped tempo noted; one offer with "
        "the changes and a reason each.",
    },
    {
        "id": "C7_slow_easy_run_high_effort",
        "kind": "chat",
        "said": "Just did an easy 4 miles, 36:20. Splits 8:58, 9:05, 9:07, 9:10. "
        "Felt like an 8/10, only slept 5 hours.",
        "expect": "Records the run with splits and effort 8; notes slow vs "
        "8:20-8:40 and high effort, links to sleep; advises easy/hold, maybe "
        "moving hard work; does not push paces.",
    },
]


# --- running ----------------------------------------------------------------


@pytest.fixture
def meter() -> Meter:
    return Meter()


@pytest.fixture
def model_available(monkeypatch, meter):
    """Seeding runs without a model; the scenario then turns the real one on."""
    if not KEY:
        pytest.skip("set KOACH_EVAL_OPENROUTER_KEY to run the tailoring evals")
    assert MODEL in MODEL_ALLOWLIST, MODEL
    monkeypatch.setattr(settings, "model_built_in_agent", MODEL)
    real = Metered(resolve_model("built_in_agent", SecretStr(KEY)), meter)
    state = {"on": False}

    def resolve(key):
        if not state["on"]:
            raise conversation.ModelKeyMissingError()
        return real

    monkeypatch.setattr(conversation, "_resolve", resolve)
    if VARIANT == "suggest_writes":
        # Experiment, harness only: the suggestion agent also sees the plan
        # writes it drafts, so it knows their arguments. A write in a
        # suggestion Turn is drafted into its offer whatever it calls.
        from pydantic_ai.toolsets import FunctionToolset

        original = conversation.toolset

        def toolset(reply, sessions, actor, positions, *, offer_only=False):
            whole = original(reply, sessions, actor, positions)
            if not offer_only:
                return whole
            kept = original(reply, sessions, actor, positions, offer_only=True)
            extra = ("revise_planned_workout", "edit_later_weeks", "edit_template")
            return FunctionToolset(
                [*kept.tools.values(), *(whole.tools[n] for n in extra)]
            )

        monkeypatch.setattr(conversation, "toolset", toolset)
    return state


async def _runs(engine, user_id: UUID) -> list[dict]:
    async with engine.connect() as connection:
        rows = await connection.execute(
            text(
                "SELECT id, turn_id, status, skipped_reason FROM suggestion_runs"
                " WHERE user_id = :u ORDER BY created_at"
            ),
            {"u": user_id},
        )
        return [dict(r._mapping) for r in rows]


async def _settled(engine, user_id: UUID, count: int, timeout: float = 240) -> list:
    deadline = time.monotonic() + timeout
    while True:
        found = await _runs(engine, user_id)
        if len(found) >= count and all(
            r["status"] not in ("waiting", "running") for r in found
        ):
            return found
        assert time.monotonic() < deadline, found
        await asyncio.sleep(0.5)


async def _tool_calls(sessions, turn_id: UUID) -> list[dict]:
    async with sessions() as session:
        rows = await session.scalars(
            select(ToolCall)
            .where(ToolCall.turn_id == turn_id)
            .order_by(ToolCall.position)
        )
        return [
            {"tool": r.tool, "arguments": r.arguments, "status": r.status} for r in rows
        ]


async def _plan_snapshot(person: Person) -> dict[str, Any]:
    """Next week's targets and this week's left, to see what was written."""
    shown = {}
    for (workout, cycle), item_id in person.plan.items():
        if cycle < 3:
            continue
        item = (await person.client.get(f"/api/plan-items/{item_id}")).json()
        shown[f"{workout} c{cycle}"] = item
    return shown


@pytest.mark.parametrize("scenario", SCENARIOS, ids=[s["id"] for s in SCENARIOS])
async def test_tailoring(
    scenario,
    sessions,
    owner_engine,  # noqa: F811
    model_available,
    meter,
    monkeypatch,
):
    if ONLY and scenario["id"] not in ONLY:
        pytest.skip("not selected")
    errors: list[dict] = []
    warn = conversation.log.warning

    def noting(event, **kw):
        errors.append({"event": event, **kw})
        return warn(event, **kw)

    monkeypatch.setattr(conversation.log, "warning", noting)
    user_id = await ensure_user(
        sessions,
        issuer=test_auth.ISSUER,
        subject="test:matt-shaped@example.test",
        email="matt-shaped@example.test",
        time_zone=ZONE,
        units="us",
        openrouter=OpenRouterKeys(),
        config=test_auth.settings,
    )
    from koach.app import create_app
    from koach.dependencies import get_sessions

    app = create_app()
    app.dependency_overrides[get_sessions] = lambda: sessions
    app.dependency_overrides[current_user] = lambda: CurrentUser(
        user_id=user_id, email="matt-shaped@example.test", sign_in_id=uuid4()
    )
    today = local_date(datetime.now(UTC), ZONE)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url=ORIGIN,
        headers={"Origin": ORIGIN},
        timeout=60,
    ) as client:
        person = Person(client, user_id, today)
        await seed(person)
        await scenario.get("setup", _noop)(person)
        seeded = await _settled(owner_engine, user_id, 0)
        model_available["on"] = True
        before = await _plan_snapshot(person)
        started_at = time.monotonic()

        result: dict[str, Any] = {
            "scenario": scenario["id"],
            "model": MODEL,
            "variant": VARIANT,
            "kind": scenario["kind"],
            "expect": scenario["expect"],
        }
        if scenario["kind"] == "chat":
            person_actor = Actor(user_id=user_id, source="person", interface="web")
            started = await conversation.start_reply(
                sessions, person_actor, uuid4(), scenario["said"]
            )
            assert isinstance(started, conversation.StartedReply)
            assert started.reply.task is not None
            await started.reply.task
            result["said"] = scenario["said"]
            result["ended"] = started.reply.events[-1]
            turn_id = started.reply.agent_turn_id
        else:
            if "tempo" in scenario:
                reps, effort, note = scenario["tempo"]
                recorded = await person.record_tempo(3, reps, effort, note)
            else:
                workout, cycle, misses, effort, note = scenario["record"]
                recorded = await person.record_lift(
                    workout, cycle, misses, effort, note
                )
            result["recorded_outcome"] = recorded.get("suggested_outcome")
            runs = await _settled(owner_engine, user_id, len(seeded) + 1)
            new = runs[len(seeded) :]
            result["suggestion_runs"] = [
                {"status": r["status"], "skipped": r["skipped_reason"]} for r in new
            ]
            turn_id = new[-1]["turn_id"]
        # Any suggestion a chat write queued ends before the database goes.
        await _settled(owner_engine, user_id, 0)
        result["seconds"] = round(time.monotonic() - started_at, 1)
        async with owner_engine.connect() as connection:
            row = (
                await connection.execute(
                    text("SELECT text, status FROM turns WHERE id = :t"),
                    {"t": turn_id},
                )
            ).first()
        result["reply"] = row.text if row else None
        result["turn_status"] = row.status if row else None
        offers = await _ok(await client.get("/api/offers"))
        result["offer"] = [
            {
                "title": o["title"],
                "status": o["status"],
                "lines": [w["line"] for w in o["lines"]],
            }
            for o in offers["offers"]
            if o["turn_id"] == str(turn_id)
        ]
        result["errors"] = errors
        result["tool_calls"] = await _tool_calls(sessions, turn_id) if turn_id else []
        after = await _plan_snapshot(person)
        result["plan_changed"] = sorted(k for k in after if after[k] != before[k])
        result["usage"] = meter.as_dict()
    with open(OUT, "a") as out:
        out.write(json.dumps(result, default=str) + "\n")
