"""Seed a synthetic demo User with weeks of data (local development only).

Creates `demo@example.test` in the development Keycloak realm, signs in through
Keycloak's real form, erases the User's data with Delete all my data, then
records an earlier season and a current one with reach and keep goals (one a
personal record), systems, habits, a target change, check-ins, goal values,
strength sessions with sets, runs and walks, a workout template, training
maxes and percentage workouts, progression rules (on strength and running,
the lifting system and the template's deadlift), Instructions and skills, an
off day two days ago, planned rest and an easy run tomorrow (for the off day's
confirmation sheet), and several weeks of steps, sleep, body weight, meals (with fibre,
sugar, saturated fat and sodium for some foods), drinks, usual meals and evening
reflections (yesterday's with a long note) through Koach's own API. Koach's
estimate of one portion's sodium yesterday and the conversation history are
written to the database with past times, so it reads as weeks of real use,
ending in Ask first with Koach's open offer and then Claude's, offered over /mcp
with an API key named "Claude". Every value is made up (constitution 5.6).

    uv run python scripts/seed_demo.py --origin http://127.0.0.1:8765

The server must list demo@example.test on SIGN_UP_ALLOWLIST.
"""

import argparse
import asyncio
import html
import json
import random
import re
import uuid
from datetime import UTC, date, datetime, time, timedelta
from http.cookies import SimpleCookie
from typing import Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from koach.services.offers.lines import day_phrase

PASSWORD = "synthetic-password"
ZONE = "America/New_York"
_LOGIN_FORM = re.compile(r'<form id="kc-form-login"[^>]*action="([^"]+)"')


class Session:
    """One browser: Koach's cookies, and Keycloak's held by hand (they are Secure)."""

    def __init__(self, origin: str) -> None:
        self.origin = origin
        self.koach = httpx.AsyncClient(
            base_url=origin, headers={"Origin": origin}, timeout=30
        )
        self.kc_cookies: dict[str, str] = {}
        self.keycloak = httpx.AsyncClient(
            timeout=30,
            event_hooks={"request": [self._send], "response": [self._keep]},
        )

    async def _send(self, request: httpx.Request) -> None:
        request.headers["Cookie"] = "; ".join(
            f"{k}={v}" for k, v in self.kc_cookies.items()
        )

    async def _keep(self, response: httpx.Response) -> None:
        for header in response.headers.get_list("set-cookie"):
            for name, morsel in SimpleCookie(header).items():
                self.kc_cookies[name] = morsel.value

    async def sign_in(self, username: str) -> None:
        started = await self.koach.post(
            "/api/auth/start", json={"time_zone": ZONE, "language": "en-US"}
        )
        started.raise_for_status()
        page = await self.keycloak.get(started.json()["url"])
        if page.status_code == 200:
            form = _LOGIN_FORM.search(page.text)
            assert form, page.text[:300]
            page = await self.keycloak.post(
                html.unescape(form.group(1)),
                data={"username": username, "password": PASSWORD},
            )
        location = page.headers.get("location", "")
        assert location.startswith(f"{self.origin}/api/auth/callback?"), location
        landed = await self.koach.get(location.removeprefix(self.origin))
        assert landed.headers.get("location") == "/today", landed.text[:300]

    async def call(self, method: str, path: str, body: Any = None) -> Any:
        response = await self.koach.request(method, path, json=body)
        if response.is_error:
            raise RuntimeError(
                f"{method} {path}: {response.status_code} {response.text}"
            )
        return response.json() if response.content else None

    async def close(self) -> None:
        await self.koach.aclose()
        await self.keycloak.aclose()


async def ensure_keycloak_user(issuer: str, username: str, email: str) -> None:
    """Add the demo User to the development realm; refuse any other provider."""
    parts = urlsplit(issuer)
    if parts.hostname not in ("localhost", "127.0.0.1"):
        raise SystemExit(f"refusing to add Users to {issuer}: not local Keycloak")
    base = f"{parts.scheme}://{parts.netloc}"
    realm = parts.path.rstrip("/").rsplit("/", 1)[-1]
    async with httpx.AsyncClient(base_url=base, timeout=30) as kc:
        token = await kc.post(
            "/realms/master/protocol/openid-connect/token",
            data={
                "grant_type": "password",
                "client_id": "admin-cli",
                "username": "admin",
                "password": "admin",
            },
        )
        token.raise_for_status()
        headers = {"Authorization": f"Bearer {token.json()['access_token']}"}
        created = await kc.post(
            f"/admin/realms/{realm}/users",
            headers=headers,
            json={
                "username": username,
                "email": email,
                "emailVerified": True,
                "enabled": True,
                "firstName": "Demo",
                "lastName": "Person",
                "credentials": [
                    {"type": "password", "value": PASSWORD, "temporary": False}
                ],
            },
        )
        if created.status_code not in (201, 409):
            created.raise_for_status()


def new_id() -> str:
    return str(uuid.uuid4())


async def seed_season(
    s: Session, start: date, today: date
) -> tuple[dict[str, str], dict[str, str]]:
    """The season tree; the habit IDs and goal-values goal IDs by short name."""
    # An earlier season, so Season lists other seasons.
    summer = date(start.year if start.month > 8 else start.year - 1, 6, 1)
    earlier = await s.call(
        "POST",
        "/api/seasons",
        {
            "id": new_id(),
            "name": "Summer base",
            "starts_on": summer.isoformat(),
            "ends_on": (summer + timedelta(days=91)).isoformat(),
            "current": False,
        },
    )
    # Its goal, so other seasons show a goal and its status as of its end (SEA-10).
    summer_run = await s.call(
        "POST",
        "/api/goals",
        {
            "id": new_id(),
            "season_id": earlier["id"],
            "started_on": summer.isoformat(),
            "title": "5 km in 25 minutes",
            "kind": "reach",
            "reads": "goal_values",
            "unit": "min",
            "direction": "at_most",
            "threshold": "25",
            "first_system": {"id": new_id(), "title": "Run three times a week"},
        },
    )
    for days, minutes in ((20, "27.5"), (75, "24.8")):
        await s.call(
            "POST",
            "/api/goal-values",
            {
                "id": new_id(),
                "goal_id": summer_run["goal"]["id"],
                "on_date": (summer + timedelta(days=days)).isoformat(),
                "value": minutes,
            },
        )
    season = await s.call(
        "POST",
        "/api/seasons",
        {
            "id": new_id(),
            "name": "Autumn rebuild",
            "starts_on": start.isoformat(),
            "ends_on": (start + timedelta(days=90)).isoformat(),
            "current": True,
        },
    )
    habits: dict[str, str] = {}

    async def goal(
        body: dict[str, Any], system: str, when_where: str
    ) -> tuple[str, str]:
        system_id = new_id()
        added = await s.call(
            "POST",
            "/api/goals",
            {
                "id": new_id(),
                "season_id": season["id"],
                "started_on": start.isoformat(),
                "first_system": {
                    "id": system_id,
                    "title": system,
                    "when_where": when_where,
                },
                **body,
            },
        )
        return added["goal"]["id"], system_id

    async def habit(name: str, system_id: str, **body: Any) -> None:
        habit_id = new_id()
        await s.call(
            "POST",
            "/api/habits",
            {
                "id": habit_id,
                "system_id": system_id,
                "started_on": start.isoformat(),
                **body,
            },
        )
        habits[name] = habit_id

    weight_goal, food = await goal(
        {
            "title": "Reach 80 kg",
            "identity": "I'm someone who fuels well and moves every day.",
            "kind": "reach",
            "reads": "body_weight",
            "direction": "at_most",
            "threshold": "80",
            "load_unit": "kg",
        },
        "Eat mostly whole foods",
        "Plan the week's meals on Sunday at the kitchen table",
    )
    await habit(
        "protein",
        food,
        title="Protein every day",
        period="day",
        measure="amount",
        matcher="nutrient",
        nutrient="protein",
        target={"value": "140", "direction": "at_least"},
    )
    # Fibre (T45): some foods give none, so most days read "+" (incomplete).
    await habit(
        "fibre",
        food,
        title="Fibre 30 g",
        period="day",
        measure="amount",
        matcher="nutrient",
        nutrient="fibre_g",
        target={"value": "30", "direction": "at_least"},
    )
    # A day calorie habit with no target yet, so You's Adopt has somewhere to go.
    await habit(
        "calories",
        food,
        title="Calories",
        period="day",
        measure="amount",
        matcher="nutrient",
        nutrient="calories",
    )
    await habit(
        "vegetables",
        food,
        title="Vegetables with most meals",
        cue="Half the plate first",
        period="week",
        measure="amount",
        matcher="food_label",
        food_label="vegetable",
        target={"value": "14", "direction": "at_least"},
    )
    await habit(
        "processed",
        food,
        title="Few ultra-processed foods",
        period="week",
        measure="amount",
        matcher="food_label",
        food_label="ultra_processed",
        target={"value": "4", "direction": "at_most"},
    )
    await habit(
        "meals",
        food,
        title="Three meals a day",
        period="day",
        measure="count",
        matcher="meals",
        target={"value": "3", "direction": "about", "tolerance": "1"},
    )
    move = new_id()
    await s.call(
        "POST",
        "/api/systems",
        {
            "id": move,
            "goal_ids": [weight_goal],
            "title": "Move every day",
            "when_where": "A walk after lunch, around the park",
            "started_on": start.isoformat(),
        },
    )
    await habit(
        "steps",
        move,
        title="Daily steps",
        period="day",
        measure="amount",
        matcher="measurement",
        measurement_kind="steps",
        target={"value": "8000", "direction": "at_least"},
    )
    # The target went up two weeks ago, so the record shows two targets (D2).
    raised = (today - timedelta(days=14)).isoformat()
    await s.call(
        "PUT",
        f"/api/habits/{habits['steps']}/targets/{raised}",
        {"value": "9000", "direction": "at_least"},
    )

    exercises = await s.call("GET", "/api/exercises")
    deadlift = next(e["id"] for e in exercises["exercises"] if e["name"] == "Deadlift")
    _, lift = await goal(
        {
            "title": "Deadlift 140 kg for 3",
            "identity": "Someone who trains, whatever the week brings.",
            "kind": "reach",
            "reads": "personal_record",
            "direction": "at_least",
            "threshold": "140",
            "load_unit": "kg",
            "exercise_id": deadlift,
            "reps": 3,
            "end_date": (start + timedelta(days=90)).isoformat(),
        },
        "Lift three times a week",
        "Mon, Wed and Fri at 7, the gym on the way to work",
    )
    await habit(
        "strength",
        lift,
        title="Strength sessions",
        period="week",
        measure="count",
        matcher="training",
        activity_type="strength",
        target={"value": "3", "direction": "at_least"},
    )

    heart_goal, recover = await goal(
        {
            "title": "Resting heart rate 52 to 60",
            "identity": "I recover as hard as I train.",
            "kind": "keep",
            "reads": "goal_values",
            "direction": "between",
            "threshold": "52",
            "threshold_high": "60",
            "unit": "bpm",
        },
        "Sleep and recover",
        "In bed by 10:30, phone charging in the hall",
    )
    await habit(
        "sleep",
        recover,
        title="Sleep 7.5 hours",
        period="day",
        measure="amount",
        matcher="measurement",
        measurement_kind="sleep",
        target={"value": "7.5", "direction": "at_least"},
    )
    await habit(
        "screens",
        recover,
        title="Screens off by 10pm",
        cue="When the dishwasher starts",
        period="day",
        measure="check_in",
    )
    await habit(
        "reflect",
        recover,
        title="Reflect three evenings a week",
        period="week",
        measure="count",
        matcher="reflections",
        target={"value": "3", "direction": "at_least"},
    )
    await habit(
        "stretch",
        recover,
        title="Stretch 10 minutes",
        cue="After brushing teeth",
        period="day",
        measure="check_in",
    )

    run_goal, run = await goal(
        {
            "title": "Run 5k under 25 minutes",
            "kind": "reach",
            "reads": "goal_values",
            "direction": "at_most",
            "threshold": "25",
            "unit": "min",
            "end_date": (start + timedelta(days=90)).isoformat(),
        },
        "Run three times a week",
        "Tuesday and Thursday before work, Saturday long run",
    )
    await habit(
        "long_run",
        run,
        title="Saturday long run",
        period="week",
        measure="check_in",
    )
    await habit(
        "runs",
        run,
        title="Runs",
        period="week",
        measure="count",
        matcher="training",
        activity_type="run",
        target={"value": "3", "direction": "at_least"},
    )
    return habits, {"heart": heart_goal, "run": run_goal}


# (food, amount, calories, protein, carbs, fat, labels)
Portion = tuple[str, str, int, int, int, int, list[str]]
BREAKFASTS: list[list[Portion]] = [
    [
        ("Rolled oats", "60 g", 230, 8, 40, 4, ["whole_grain"]),
        ("Blueberries", "1 cup", 85, 1, 21, 0, ["fruit"]),
        ("Greek yogurt", "170 g", 100, 17, 6, 0, []),
    ],
    [
        ("Eggs, scrambled", "3 eggs", 270, 19, 2, 20, []),
        ("Whole-wheat toast", "2 slices", 160, 8, 28, 2, ["whole_grain"]),
        ("Spinach", "1 cup", 10, 1, 1, 0, ["vegetable"]),
    ],
    [
        ("Protein pancakes", "3 small", 320, 24, 38, 7, []),
        ("Banana", "1 medium", 105, 1, 27, 0, ["fruit"]),
    ],
]
LUNCHES: list[list[Portion]] = [
    [
        ("Grilled chicken", "150 g", 250, 46, 0, 6, []),
        ("Brown rice", "1 cup", 215, 5, 45, 2, ["whole_grain"]),
        ("Roasted broccoli", "1 cup", 55, 4, 11, 1, ["vegetable"]),
    ],
    [
        ("Lentil soup", "2 cups", 320, 18, 50, 4, ["legume", "vegetable"]),
        ("Sourdough", "1 slice", 120, 4, 23, 1, []),
    ],
    [
        ("Turkey sandwich", "1", 420, 32, 40, 12, ["whole_grain"]),
        ("Apple", "1 medium", 95, 0, 25, 0, ["fruit"]),
    ],
    [
        ("Burrito bowl", "1 bowl", 640, 38, 70, 20, ["legume", "vegetable"]),
    ],
]
DINNERS: list[list[Portion]] = [
    [
        ("Salmon", "170 g", 350, 38, 0, 20, []),
        ("Quinoa", "1 cup", 220, 8, 39, 4, ["whole_grain"]),
        ("Green salad", "2 cups", 40, 2, 7, 0, ["vegetable"]),
    ],
    [
        ("Beef chili", "2 cups", 520, 36, 40, 22, ["legume", "vegetable"]),
    ],
    [
        ("Frozen pizza", "half", 640, 26, 70, 28, ["ultra_processed"]),
    ],
    [
        ("Tofu stir-fry", "1 plate", 430, 26, 35, 18, ["vegetable"]),
        ("Jasmine rice", "1 cup", 205, 4, 45, 0, []),
    ],
]
SNACKS: list[list[Portion]] = [
    [("Protein bar", "1 bar", 210, 20, 23, 7, ["ultra_processed"])],
    [("Almonds", "30 g", 170, 6, 6, 15, [])],
    [("Cottage cheese", "1 cup", 180, 25, 8, 5, [])],
]
USUAL_MEALS: list[tuple[str, list[str], list[Portion]]] = [
    ("Overnight oats", ["oats", "overnight"], BREAKFASTS[0]),
    ("Chicken rice bowl", ["chicken bowl", "rice bowl"], LUNCHES[0]),
]


# Fibre, sugar and saturated fat in g and sodium in mg, for the foods that give
# them (FOOD-2, T45); the rest leave them unknown.
EXTRAS: dict[str, tuple[float, float, float, int]] = {
    "Rolled oats": (6, 1, 0.7, 5),
    "Blueberries": (3.6, 15, 0, 1),
    "Greek yogurt": (0, 6, 0, 60),
    "Whole-wheat toast": (4, 4, 0.4, 290),
    "Spinach": (0.7, 0.1, 0, 24),
    "Banana": (3.1, 14, 0.1, 1),
    "Brown rice": (3.5, 0.7, 0.4, 10),
    "Roasted broccoli": (5, 2, 0.1, 30),
    "Lentil soup": (16, 6, 0.6, 1100),
    "Apple": (4.4, 19, 0, 2),
    "Burrito bowl": (14, 6, 7, 1800),
    "Quinoa": (5, 1.6, 0.4, 13),
    "Green salad": (2, 2, 0, 20),
    "Beef chili": (11, 9, 8, 1400),
    "Frozen pizza": (4, 9, 12, 1500),
    "Protein bar": (5, 6, 3.5, 200),
    "Almonds": (3.5, 1.2, 1.1, 0),
}


def portions(items: list[Portion]) -> list[dict[str, Any]]:
    extras = ("fibre_g", "sugar_g", "saturated_fat_g", "sodium_mg")
    return [
        {
            "food": food,
            "amount": amount,
            "calories": cal,
            "protein": p,
            "carbs": c,
            "fat": f,
            "labels": labels,
            **dict(zip(extras, EXTRAS.get(food, ()), strict=False)),
        }
        for food, amount, cal, p, c, f, labels in items
    ]


NOTES = [
    "Legs heavy after the run; skipped the second coffee.",
    "Good focus at work. Dinner was late.",
    "Slept badly, kids up twice. Took the stairs anyway.",
    "Felt strong on the squats. A quiet evening.",
]


LONG_NOTE = (
    "Slow start after a short night, but the lunchtime walk by the river helped. "
    "Legs still heavy from the squats; stretching before bed eased them. Work was "
    "busy in the afternoon and my shoulders crept up, so I stepped away for ten "
    "minutes and made tea. Tomorrow: lights out by ten thirty, and an easy run if "
    "the knee is happy in the morning."
)


async def seed_reflections(s: Session, start: date, today: date) -> int:
    """Evening reflections on most days but today, which "How was today?" asks for.

    Yesterday's always has a long note, for the reflection form (T46).
    """
    rng = random.Random(45)
    count = 0
    day = start
    while day < today:
        if day == today - timedelta(days=1):
            await s.call(
                "POST",
                "/api/reflections",
                {
                    "id": new_id(),
                    "local_date": day.isoformat(),
                    "local_time": "21:40",
                    "energy": 3,
                    "mood": 4,
                    "soreness": 3,
                    "stress": 3,
                    "sleep_quality": 2,
                    "note": LONG_NOTE,
                },
            )
            count += 1
        elif rng.random() < 0.6:
            body: dict[str, Any] = {
                "id": new_id(),
                "local_date": day.isoformat(),
                "local_time": time(21, rng.randint(0, 50)).isoformat("minutes"),
                "energy": rng.randint(2, 5),
                "mood": rng.randint(2, 5),
                "soreness": rng.randint(1, 4),
                "stress": rng.randint(1, 4),
            }
            if rng.random() < 0.7:
                body["sleep_quality"] = rng.randint(2, 5)
            if rng.random() < 0.4:
                body["note"] = rng.choice(NOTES)
            await s.call("POST", "/api/reflections", body)
            count += 1
        day += timedelta(days=1)
    return count


async def seed_estimate(database_url: str, user_id: str, today: date) -> None:
    """Koach's estimate on yesterday's lunch: its first portion's sodium (T46).

    An agent's edit marks what it estimated (D10); the person's routes clear
    marks, so it is written here as Koach, as the conversation is.
    """
    yesterday = today - timedelta(days=1)
    engine = create_async_engine(database_url)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "SELECT set_config('koach.user_id', :u, true),"
                    " set_config('koach.source', 'agent', true),"
                    " set_config('koach.interface', 'agent', true),"
                    " set_config('koach.agent_id', 'koach', true)"
                ),
                {"u": user_id},
            )
            await conn.execute(
                text(
                    "UPDATE portions"
                    " SET estimated = array_append(estimated, 'sodium_mg')"
                    " WHERE id = (SELECT p.id FROM portions p"
                    " JOIN meals m ON m.id = p.meal_id"
                    " JOIN entries e ON e.id = m.id"
                    " WHERE p.user_id = :u AND m.local_date = :d"
                    " AND e.local_time >= '12:00' AND e.local_time < '13:00'"
                    " AND p.sodium_mg IS NOT NULL"
                    " ORDER BY p.position LIMIT 1)"
                ),
                {"u": user_id, "d": yesterday},
            )
    finally:
        await engine.dispose()


async def seed_goal_values(
    s: Session, rng: random.Random, start: date, today: date, goals: dict[str, str]
) -> int:
    """Weekly resting heart rate, and a timed 5k every other Saturday."""
    count = 0
    day = start
    while day < today:
        weeks = (day - start).days / 7
        await s.call(
            "POST",
            "/api/goal-values",
            {
                "id": new_id(),
                "goal_id": goals["heart"],
                "on_date": day.isoformat(),
                "value": str(round(61 - weeks * 0.8 + rng.uniform(-1, 1))),
            },
        )
        count += 1
        day += timedelta(days=3 if day.weekday() < 4 else 4)
    saturday = start + timedelta(days=(5 - start.weekday()) % 7)
    while saturday < today:
        weeks = (saturday - start).days / 7
        await s.call(
            "POST",
            "/api/goal-values",
            {
                "id": new_id(),
                "goal_id": goals["run"],
                "on_date": saturday.isoformat(),
                "value": f"{27.6 - weeks * 0.3 + rng.uniform(-0.3, 0.3):.1f}",
            },
        )
        count += 1
        saturday += timedelta(days=14)
    return count


async def seed_training(s: Session, start: date, today: date) -> int:
    """Strength on Mon, Wed and Fri, most weeks, with deadlifts climbing toward
    140 kg for 3 but not there yet, and a warm-up set that never counts; runs on
    Tue, Thu and Sat, a walk every other Sunday, and a Strength A template."""
    exercises = await s.call("GET", "/api/exercises")
    by_name = {e["name"]: e["id"] for e in exercises["exercises"]}

    def lift(name: str, kg: float, reps: int, set_type: str = "working") -> dict:
        return {
            "exercise_id": by_name[name],
            "set_type": set_type,
            "reps": reps,
            "load": {"value": f"{kg:g}", "unit": "kg"},
        }

    count = 0
    day = start
    while day < today:
        weeks = (day - start).days // 7
        # One missed session in each odd week, so the record is not all filled.
        if day.weekday() in (0, 2, 4) and not (weeks % 2 and day.weekday() == 4):
            top = min(120 + weeks * 2.5, 137.5)
            sets = [lift("Deadlift", 60, 5, "warm_up")]
            sets += [lift("Deadlift", top, 3) for _ in range(3)]
            sets += [lift("Back squat", 100 + weeks * 2.5, 5) for _ in range(3)]
            await s.call(
                "POST",
                "/api/training-sessions",
                {
                    "id": new_id(),
                    "local_date": day.isoformat(),
                    "local_time": "07:00",
                    "activity_type": "strength",
                    "duration_seconds": 3600,
                    "sets": sets,
                },
            )
            count += 1
        elif day.weekday() in (1, 3, 5) and not (weeks % 3 == 2 and day.weekday() == 3):
            # Runs, the Saturday one long, getting a little faster each week.
            km = 10.0 if day.weekday() == 5 else 5.0
            pace = 5.6 - weeks * 0.05
            await s.call(
                "POST",
                "/api/training-sessions",
                {
                    "id": new_id(),
                    "local_date": day.isoformat(),
                    "local_time": "08:30" if day.weekday() == 5 else "18:00",
                    "activity_type": "run",
                    "distance": {"value": f"{km:g}", "unit": "km"},
                    "duration_seconds": int(km * pace * 60),
                    "effort": 7 if day.weekday() == 5 else 5,
                    "note": "Long run by the river" if day.weekday() == 5 else None,
                },
            )
            count += 1
        elif day.weekday() == 6 and weeks % 2 == 0:
            await s.call(
                "POST",
                "/api/training-sessions",
                {
                    "id": new_id(),
                    "local_date": day.isoformat(),
                    "local_time": "10:00",
                    "activity_type": "walk",
                    "distance": {"value": "4", "unit": "km"},
                    "duration_seconds": 45 * 60,
                },
            )
            count += 1
        day += timedelta(days=1)

    # A workout template, as the person would plan their usual session.
    def target(reps: int, kg: float | None, set_type: str = "working") -> dict:
        planned: dict[str, Any] = {
            "set_type": set_type,
            "reps_min": reps,
            "reps_max": reps,
        }
        if kg is not None:
            planned["load"] = {"value": f"{kg:g}", "unit": "kg"}
            planned["rest_seconds"] = 180
        return planned

    await s.call(
        "POST",
        "/api/templates",
        {
            "id": new_id(),
            "name": "Strength A",
            "activity_type": "strength",
            "exercises": [
                {
                    "exercise_id": by_name["Deadlift"],
                    "sets": [target(5, None, "warm_up")]
                    + [target(3, 135) for _ in range(3)],
                },
                {
                    "exercise_id": by_name["Back squat"],
                    "sets": [target(5, 110) for _ in range(3)],
                },
            ],
        },
    )
    await seed_training_maxes(s, by_name, start, today)
    return count


async def seed_training_maxes(
    s: Session, by_name: dict[str, str], start: date, today: date
) -> None:
    """A squat training max raised once (TRN-7a), and a week of percentage
    workouts: squat reads it, deadlift reads its estimate, bench has neither."""
    squat = by_name["Back squat"]
    for day, kg in ((start, "105"), (today - timedelta(days=7), "110")):
        await s.call(
            "PUT",
            f"/api/exercises/{squat}/training-maxes/{day.isoformat()}",
            {"load": {"value": kg, "unit": "kg"}},
        )

    def fives(name: str, percent: str) -> dict:
        sets = [{"reps_min": 5, "reps_max": 5, "load_percent": percent}] * 3
        return {"exercise_id": by_name[name], "sets": sets}

    template = await s.call(
        "POST",
        "/api/templates",
        {
            "id": new_id(),
            "name": "Percent day",
            "activity_type": "strength",
            "exercises": [
                fives("Back squat", "75"),
                fives("Deadlift", "80"),
                fives("Bench press", "70"),
            ],
        },
    )
    for ahead in (1, 3, 5):
        await s.call(
            "POST",
            "/api/planned-workouts",
            {
                "id": new_id(),
                "local_date": (today + timedelta(days=ahead)).isoformat(),
                "template_id": template["id"],
            },
        )


async def seed_progression_rules(s: Session) -> int:
    """A rule on strength and on running (You), on the lifting system (Season),
    and on Strength A's deadlift (the template), so each level shows one (T56)."""
    current = (await s.call("GET", "/api/seasons/current"))["current"]
    lift = next(
        n["system"]["id"]
        for g in current["goals"]
        for n in g["systems"]
        if n["system"]["title"] == "Lift three times a week"
    )
    exercises = await s.call("GET", "/api/exercises")
    deadlift = next(e["id"] for e in exercises["exercises"] if e["name"] == "Deadlift")
    templates = (await s.call("GET", "/api/templates"))["templates"]
    strength_a = next(t for t in templates if t["name"] == "Strength A")
    row = next(e["id"] for e in strength_a["exercises"] if e["exercise_id"] == deadlift)
    rules: list[tuple[dict[str, str], str]] = [
        (
            {"activity_type": "strength"},
            "Add 2.5 kg when every working set hits its reps; "
            "repeat the load otherwise.",
        ),
        (
            {"activity_type": "run"},
            "Add 5 minutes to the long run each week; "
            "every fourth week, drop back by a third.",
        ),
        (
            {"system_id": lift},
            "Keep squat and deadlift moving first; "
            "hold bench if a set falls short twice.",
        ),
        (
            {"workout_exercise_id": row},
            "Add 5 kg when all three sets of 3 move well; after two misses, drop 10%.",
        ),
    ]
    for scope, words in rules:
        await s.call(
            "PUT",
            "/api/progression-rules",
            {"id": new_id(), "scope": scope, "text": words},
        )
    return len(rules)


async def seed_instructions(s: Session) -> int:
    """The person's Instructions and two skills, one turned off."""
    await s.call(
        "PUT",
        "/api/agent/instructions",
        {
            "text": "Call me Demo. Keep replies to two sentences. I train before "
            "work, so mornings are busy: never suggest early workouts.",
            "expected_revision": 0,
        },
    )
    skills = [
        (
            "Weekly review",
            "When I ask how my week went",
            "Summarise steps, sleep and protein against my habit targets, then "
            "name one thing to keep and one to change.",
            True,
        ),
        (
            "Race prep",
            "When I mention an upcoming race",
            "Remind me to taper: halve the long run the week before.",
            False,
        ),
    ]
    for name, when, instructions, enabled in skills:
        await s.call(
            "POST",
            "/api/agent/skills",
            {
                "id": new_id(),
                "name": name,
                "when_to_use": when,
                "instructions": instructions,
                "enabled": enabled,
            },
        )
    return len(skills)


async def seed_log(
    s: Session, rng: random.Random, start: date, today: date, habits: dict[str, str]
) -> int:
    usual: dict[str, str] = {}
    for name, words, items in USUAL_MEALS:
        made = await s.call(
            "POST",
            "/api/usual-meals",
            {"id": new_id(), "name": name, "words": words, "portions": portions(items)},
        )
        usual[name] = made["id"]

    count = 0
    days = (today - start).days
    for offset in range(days + 1):
        day = start + timedelta(days=offset)
        weekend = day.weekday() >= 5
        is_today = day == today

        async def entry(
            path: str, body: dict[str, Any], at: time | None, day: date = day
        ) -> None:
            nonlocal count
            payload = {"id": new_id(), "local_date": day.isoformat(), **body}
            if at is not None:
                payload["local_time"] = at.isoformat(timespec="minutes")
            await s.call("POST", path, payload)
            count += 1

        # Day totals; today's steps and sleep are left for the tour to record.
        if not is_today and rng.random() > 0.05:
            steps = (
                rng.randint(9_000, 15_000) if weekend else rng.randint(4_500, 11_500)
            )
            await entry(
                "/api/measurements",
                {"kind": "steps", "value": {"value": str(steps), "unit": "count"}},
                None,
            )
        if not is_today and rng.random() > 0.08:
            sleep = round(rng.uniform(6.0, 8.6), 1)
            await entry(
                "/api/measurements",
                {"kind": "sleep", "value": {"value": str(sleep), "unit": "h"}},
                None,
            )
        # Body weight trends from about 84 kg toward the 80 kg goal.
        if offset % 2 == 0 or rng.random() < 0.3:
            weight = 84.2 - offset * 0.07 + rng.uniform(-0.5, 0.5)
            await entry(
                "/api/measurements",
                {
                    "kind": "body_weight",
                    "value": {"value": f"{weight:.1f}", "unit": "kg"},
                },
                time(7, rng.randint(0, 40)),
            )

        if is_today:
            # Only breakfast and a coffee so far today.
            await entry(
                "/api/meals",
                {
                    "description": "Overnight oats",
                    "usual_meal_id": usual["Overnight oats"],
                },
                time(7, 45),
            )
            await entry(
                "/api/drinks",
                {
                    "what": "Coffee",
                    "volume": {"value": "240", "unit": "ml"},
                    "calories": 5,
                },
                time(8, 0),
            )
            break

        if rng.random() < 0.4:
            await entry(
                "/api/meals",
                {
                    "description": "Overnight oats",
                    "usual_meal_id": usual["Overnight oats"],
                },
                time(7, 30),
            )
        else:
            await entry(
                "/api/meals",
                {"portions": portions(rng.choice(BREAKFASTS))},
                time(7, rng.randint(15, 59)),
            )
        if not weekend and rng.random() < 0.35:
            await entry(
                "/api/meals",
                {
                    "description": "Chicken rice bowl",
                    "usual_meal_id": usual["Chicken rice bowl"],
                },
                time(12, 30),
            )
        else:
            await entry(
                "/api/meals",
                {"portions": portions(rng.choice(LUNCHES))},
                time(12, rng.randint(0, 59)),
            )
        if rng.random() < 0.08:
            # A meal remembered only roughly: a description and totals, no portions.
            await entry(
                "/api/meals",
                {
                    "description": "Dinner out with friends: pasta and a side salad",
                    "totals": {"calories": 900, "protein": 30},
                },
                time(19, 30),
            )
        else:
            await entry(
                "/api/meals",
                {"portions": portions(rng.choice(DINNERS))},
                time(18, rng.randint(15, 59)),
            )
        if rng.random() < 0.5:
            await entry(
                "/api/meals",
                {"portions": portions(rng.choice(SNACKS))},
                time(15, rng.randint(0, 59)),
            )

        await entry(
            "/api/drinks",
            {"what": "Coffee", "volume": {"value": "240", "unit": "ml"}, "calories": 5},
            time(7, 50),
        )
        for hour in rng.sample([10, 13, 16, 20], k=rng.randint(2, 4)):
            await entry(
                "/api/drinks",
                {
                    "what": "Water",
                    "volume": {"value": "500", "unit": "ml"},
                    "calories": 0,
                },
                time(hour, 0),
            )
        if weekend and rng.random() < 0.5:
            await entry(
                "/api/drinks",
                {
                    "what": "IPA",
                    "volume": {"value": "12", "unit": "fl_oz"},
                    "calories": 200,
                },
                time(20, 30),
            )

        for name, chance in (("screens", 0.65), ("stretch", 0.75)):
            if rng.random() < 0.9:
                await s.call(
                    "PUT",
                    f"/api/habits/{habits[name]}/check-ins/{day.isoformat()}",
                    {"id": new_id(), "answer": rng.random() < chance},
                )
        if day.weekday() == 5:
            await s.call(
                "PUT",
                f"/api/habits/{habits['long_run']}/check-ins/{day.isoformat()}",
                {"id": new_id(), "answer": rng.random() < 0.8},
            )
    return count


CONVERSATION = [
    (
        35,
        "I want to get back to around 80 kg by the new year without feeling "
        "hungry all the time.",
        "That's a good season goal. I've drafted it as a reach goal on body weight, "
        "with protein and vegetables as the habits that keep you full. Want me to add "
        "a daily step target too?",
    ),
    (
        34,
        "Yes, 8000 steps a day to start.",
        "Added: Daily steps, at least 8000 a day, under Move every day.",
    ),
    (
        21,
        "How did last week go?",
        "Steps beat 8000 on five of seven days and protein averaged about 130 g, a bit "
        "under 140. Sleep was the weak spot: under 7 hours three nights.",
    ),
    (
        14,
        "Let's bump steps to 9000 from today.",
        "Done. Your steps target is now at least 9000 a day from today; earlier days "
        "still read against 8000.",
    ),
    (
        6,
        "Had a big dinner out with friends, pasta and a salad. Not sure of the "
        "numbers.",
        "I recorded it as a dinner with an estimated 900 kcal and 30 g protein. "
        "Edit it any time if you remember more.",
    ),
    (
        2,
        "Weight is trending down nicely. Anything I should change?",
        "You're down about 2.5 kg this season. The one pattern I see is frozen pizza "
        "on busy nights; a usual meal you can log in one tap might make the easy "
        "choice the better one.",
    ),
]


async def seed_off_days(s: Session, today: date) -> list[date]:
    """Two days ago off, set as the person does: its preview, then its basis.

    Tomorrow gets planned rest and an easy run, unrecorded, so making it an off
    day lists two plan items in the confirmation sheet (T43).
    """
    day = (today - timedelta(days=2)).isoformat()
    preview = await s.call("GET", f"/api/off-days/{day}/preview")
    await s.call(
        "PUT", f"/api/off-days/{day}", {"remove_plan_item_ids": preview["basis"]}
    )
    tomorrow = (today + timedelta(days=1)).isoformat()
    await s.call("POST", "/api/planned-rest", {"id": new_id(), "local_date": tomorrow})
    await s.call(
        "POST",
        "/api/planned-workouts",
        {
            "id": new_id(),
            "local_date": tomorrow,
            "name": "Easy run",
            "activity_type": "run",
        },
    )
    return [today - timedelta(days=2)]


async def seed_program(s: Session, today: date) -> int:
    """A 4-week "Strength block", Upper A on Monday and Lower A on Thursday,
    started next Monday as the person does: its preview, then its basis (T48)."""
    library = await s.call("GET", "/api/exercises")
    by_name = {e["name"]: e["id"] for e in library["exercises"]}

    def fives(name: str, percent: str) -> dict:
        sets = [{"reps_min": 5, "reps_max": 5, "load_percent": percent}] * 3
        return {"exercise_id": by_name[name], "sets": sets}

    made = {}
    for name, lifts in (
        ("Upper A", [fives("Bench press", "75"), fives("Barbell row", "70")]),
        ("Lower A", [fives("Back squat", "75"), fives("Deadlift", "70")]),
    ):
        template = await s.call(
            "POST",
            "/api/templates",
            {
                "id": new_id(),
                "name": name,
                "activity_type": "strength",
                "exercises": lifts,
            },
        )
        made[name] = template["id"]
    program = await s.call(
        "POST",
        "/api/programs",
        {
            "id": new_id(),
            "name": "Strength block",
            "weeks": 4,
            "slots": [
                {"week": week, "weekday": weekday, "template_id": made[name]}
                for week in range(1, 5)
                for weekday, name in ((1, "Upper A"), (4, "Lower A"))
            ],
        },
    )
    monday = today + timedelta(days=7 - today.weekday())
    preview = await s.call(
        "GET",
        f"/api/programs/{program['id']}/start-preview?starts_on={monday.isoformat()}",
    )
    await s.call(
        "POST",
        "/api/program-runs",
        {
            "id": new_id(),
            "program_id": program["id"],
            "starts_on": monday.isoformat(),
            "slots": preview["basis"],
        },
    )
    return preview["count"]


async def _koach_conversation(conn: AsyncConnection, user_id: str) -> uuid.UUID:
    """The person's first conversation, "Koach", which every seeded Turn is in."""
    conversation = uuid.uuid5(uuid.UUID(user_id), "koach")
    await conn.execute(
        text(
            "SELECT set_config('koach.user_id', :u, true),"
            " set_config('koach.source', 'person', true),"
            " set_config('koach.interface', 'web', true),"
            " set_config('koach.agent_id', '', true)"
        ),
        {"u": user_id},
    )
    await conn.execute(
        text(
            "INSERT INTO conversations (id, user_id, title, started_by)"
            " VALUES (:c, :u, 'Koach', 'person') ON CONFLICT (id) DO NOTHING"
        ),
        {"c": conversation, "u": user_id},
    )
    return conversation


async def seed_conversation(database_url: str, user_id: str, now: datetime) -> None:
    """Weeks of Turns, written as the person and Koach's agent, at past times."""
    engine = create_async_engine(database_url)
    try:
        async with engine.begin() as conn:
            conversation = await _koach_conversation(conn, user_id)
            for days_ago, said, reply in CONVERSATION:
                at = now - timedelta(days=days_ago, hours=3)
                person_id = uuid.uuid4()
                for author, turn_id, words, reply_to, when, source, interface in (
                    ("person", person_id, said, None, at, "person", "web"),
                    (
                        "agent",
                        uuid.uuid4(),
                        reply,
                        person_id,
                        at + timedelta(seconds=8),
                        "agent",
                        "agent",
                    ),
                ):
                    await conn.execute(
                        text(
                            "SELECT set_config('koach.user_id', :u, true),"
                            " set_config('koach.source', :s, true),"
                            " set_config('koach.interface', :i, true),"
                            " set_config('koach.agent_id', :a, true)"
                        ),
                        {
                            "u": user_id,
                            "s": source,
                            "i": interface,
                            "a": "koach" if author == "agent" else "",
                        },
                    )
                    await conn.execute(
                        text(
                            "INSERT INTO turns (id, user_id, conversation_id,"
                            " author, agent_id, reply_to, text, status,"
                            " started_at) VALUES (:id, :user_id, :c, :author,"
                            " :agent_id, :reply_to, :text, 'done', :at)"
                        ),
                        {
                            "id": turn_id,
                            "c": conversation,
                            "user_id": user_id,
                            "author": author,
                            "agent_id": "koach" if author == "agent" else None,
                            "reply_to": reply_to,
                            "text": words,
                            "at": when,
                        },
                    )
    finally:
        await engine.dispose()


async def seed_offer(database_url: str, user_id: str, now: datetime) -> None:
    """Two recent exchanges in Ask first (T40, T41): an earlier summary offer of
    next week's runs the person said Not now to, then one open offer.

    Written as the server would draft them: each write's tool and input, the
    line `services/offers/lines.py` writes for it, and the tool call that
    drafted it.
    """
    today = now.astimezone(ZoneInfo(ZONE)).date()
    tomorrow = today + timedelta(days=1)
    runs = [today + timedelta(days=d) for d in (2, 4, 6)]
    engine = create_async_engine(database_url)
    try:
        async with engine.begin() as conn:
            conversation = await _koach_conversation(conn, user_id)
            await _offer_exchange(
                conn,
                user_id,
                conversation,
                at=now - timedelta(hours=3),
                said="Plan three easy runs next week?",
                reply="Here's what I'd plan: three easy runs. Apply them if they"
                " suit you.",
                title="Three easy runs",
                status="declined",
                writes=[
                    (
                        "plan_workout",
                        {
                            "local_date": day.isoformat(),
                            "name": "Easy run",
                            "activity_type": "run",
                        },
                        f"\u201cEasy run\u201d {day_phrase(day, today)}",
                        "workout",
                        day,
                    )
                    for day in runs
                ],
            )
            await _offer_exchange(
                conn,
                user_id,
                conversation,
                at=now - timedelta(minutes=20),
                said="I'm wiped. Rest tomorrow?",
                reply="Here's what I'd record: a rest day tomorrow. Apply it if"
                " it suits you.",
                title=None,
                status="open",
                writes=[
                    (
                        "plan_rest",
                        {"local_date": tomorrow.isoformat()},
                        "Rest day tomorrow",
                        "rest day",
                        tomorrow,
                    )
                ],
            )
    finally:
        await engine.dispose()


async def seed_claude_offer(s: Session, today: date) -> None:
    """Claude's offer, the newest open one, as an external agent makes it (T60):
    an API key named "Claude" calls `offer_changes` over /mcp, so Today reads
    "Claude has an offer" and the conversation shows its message over the card.
    """
    key = await s.call("POST", "/api/api-keys", {"id": new_id(), "name": "Claude"})
    walks = [today + timedelta(days=d) for d in (2, 3)]
    # An agent, not a browser: no Origin header, which /mcp refuses.
    async with httpx.AsyncClient(base_url=s.origin, timeout=30) as agent:
        response = await agent.post(
            "/mcp",
            headers={
                "Authorization": f"Bearer {key['key']}",
                "Accept": "application/json, text/event-stream",
                "MCP-Protocol-Version": "2025-06-18",
            },
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "offer_changes",
                    "arguments": {
                        "id": new_id(),
                        "title": "Two easy walks",
                        "message": "You said this week felt heavy. Two easy walks keep"
                        " you moving without adding load before the strength block.",
                        "writes": [
                            {
                                "tool": "plan_workout",
                                "arguments": {
                                    "id": new_id(),
                                    "local_date": day.isoformat(),
                                    "name": "Easy walk",
                                    "activity_type": "walk",
                                },
                            }
                            for day in walks
                        ],
                    },
                },
            },
        )
    result = response.json().get("result", {}) if response.is_success else {}
    if result.get("isError", True):
        raise RuntimeError(f"POST /mcp offer_changes: {response.text}")


async def _offer_exchange(
    conn: AsyncConnection,
    user_id: str,
    conversation: uuid.UUID,
    *,
    at: datetime,
    said: str,
    reply: str,
    title: str | None,
    status: str,
    writes: list[tuple[str, dict[str, str], str, str, date]],
) -> None:
    """The person's Turn, Koach's reply, its offer, the writes and their calls."""
    person_id, reply_id = uuid.uuid4(), uuid.uuid4()
    offer_id = uuid.uuid5(reply_id, "offer")
    actor = (
        "SELECT set_config('koach.user_id', :u, true),"
        " set_config('koach.source', :s, true),"
        " set_config('koach.interface', :s2, true),"
        " set_config('koach.agent_id', :a, true)"
    )
    await conn.execute(text(actor), {"u": user_id, "s": "person", "s2": "web", "a": ""})
    await conn.execute(
        text(
            "INSERT INTO turns (id, user_id, conversation_id, author, text,"
            " status, started_at) VALUES (:id, :u, :c, 'person', :t, 'done',"
            " :at)"
        ),
        {"id": person_id, "u": user_id, "c": conversation, "t": said, "at": at},
    )
    await conn.execute(
        text(actor), {"u": user_id, "s": "agent", "s2": "agent", "a": "koach"}
    )
    await conn.execute(
        text(
            "INSERT INTO turns (id, user_id, conversation_id, author, agent_id,"
            " reply_to, text, status, started_at) VALUES (:id, :u, :c, 'agent',"
            " 'koach', :p, :t, 'done', :at)"
        ),
        {
            "id": reply_id,
            "u": user_id,
            "c": conversation,
            "p": person_id,
            "t": reply,
            "at": at + timedelta(seconds=6),
        },
    )
    await conn.execute(
        text(
            "INSERT INTO offers (id, user_id, turn_id, agent_id, interface,"
            " kind, title, status, decided_at) VALUES (:o, :u, :r, 'koach',"
            " 'agent', 'requested', :title, :status, :decided)"
        ),
        {
            "o": offer_id,
            "u": user_id,
            "r": reply_id,
            "title": title,
            "status": status,
            "decided": None if status == "open" else at + timedelta(minutes=2),
        },
    )
    for index, (tool, args, line, noun, day) in enumerate(writes):
        position = index + 1
        created = uuid.uuid5(reply_id, str(index))
        await conn.execute(
            text(
                "INSERT INTO offer_writes (id, user_id, offer_id, position, tool,"
                " input, created_id, line, noun, dates) VALUES (:id, :u, :o, :pos,"
                " :tool, CAST(:input AS jsonb), :created, :line, :noun,"
                " ARRAY[CAST(:day AS date)])"
            ),
            {
                "id": uuid.uuid5(offer_id, str(position)),
                "u": user_id,
                "o": offer_id,
                "pos": position,
                "tool": tool,
                "input": json.dumps(args),
                "created": created,
                "line": line,
                "noun": noun,
                "day": day,
            },
        )
        await conn.execute(
            text(
                "INSERT INTO tool_calls (id, user_id, turn_id, position, tool,"
                " arguments, result, status, offer_id) VALUES (:id, :u, :r, :pos,"
                " :tool, CAST(:args AS jsonb), CAST(:result AS jsonb),"
                " 'done', :o)"
            ),
            {
                "id": uuid.uuid5(reply_id, f"tool-call/{index}"),
                "u": user_id,
                "r": reply_id,
                "pos": index,
                "tool": tool,
                "args": json.dumps(args),
                "result": json.dumps(
                    {"offered": True, "offer_id": str(offer_id), "position": position}
                ),
                "o": offer_id,
            },
        )


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--origin", default="http://127.0.0.1:8765")
    parser.add_argument("--issuer", default="http://localhost:8180/realms/koach")
    parser.add_argument("--username", default="demo")
    parser.add_argument("--weeks", type=int, default=6)
    parser.add_argument(
        "--database-url",
        default="postgresql+asyncpg://postgres:postgres@localhost:5432/koach",
        help="A role that may write turns, for the conversation history",
    )
    args = parser.parse_args()
    email = f"{args.username}@example.test"
    await ensure_keycloak_user(args.issuer, args.username, email)

    # Erase what an earlier run seeded, then sign in again as a new User.
    first = Session(args.origin)
    await first.sign_in(args.username)
    await first.call("POST", "/api/delete-all-my-data")
    await first.close()

    s = Session(args.origin)
    try:
        await s.sign_in(args.username)
        me = await s.call("GET", "/api/auth/me")
        # The calorie inputs (T44): a made-up 35-year-old, 180 cm, moderately active.
        await s.call(
            "PATCH",
            "/api/profile",
            {
                "time_zone": ZONE,
                "units": "metric",
                "birth_date": "1991-06-15",
                "sex": "male",
                "height": {"value": "180", "unit": "cm"},
                "activity_level": "moderately_active",
                "calorie_aim": -500,
            },
        )
        now = datetime.now(UTC)
        today = now.astimezone(ZoneInfo(ZONE)).date()
        start = today - timedelta(weeks=args.weeks)
        rng = random.Random(7)
        habits, goals = await seed_season(s, start, today)
        entries = await seed_log(s, rng, start, today, habits)
        entries += await seed_reflections(s, start, today)
        values = await seed_goal_values(s, rng, start, today, goals)
        sessions = await seed_training(s, start, today)
        rules = await seed_progression_rules(s)
        skills = await seed_instructions(s)
        off = await seed_off_days(s, today)
        program = await seed_program(s, today)
        await seed_conversation(args.database_url, me["user_id"], now)
        await seed_offer(args.database_url, me["user_id"], now)
        await seed_estimate(args.database_url, me["user_id"], today)
        await s.call("PUT", "/api/agent-mode", {"agent_mode": "ask_first"})
        await seed_claude_offer(s, today)
        print(
            f"Seeded {email}: 2 seasons, 5 goals, {len(habits)} habits, "
            f"{entries} entries, {values} goal values, {sessions} training "
            f"sessions, {rules} progression rules, {skills} skills, "
            f"{len(off)} off day, a program of {program} workouts, "
            f"{len(CONVERSATION) * 2 + 5} Turns, 2 open offers (Koach's and"
            " Claude's) and 1 not now, in Ask first."
        )
    finally:
        await s.close()


if __name__ == "__main__":
    asyncio.run(main())
