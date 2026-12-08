"""Season setup as one offer (T61, R3 TDD 7, D39, PLAT-5, PROP-1, PROP-4, PROP-9).

R3 TDD 7.3's worked example, over real Streamable HTTP JSON-RPC with a key named
"Claude", in Apply directly. Its dates follow the person's today as 7.3's follow
Sun 29 Nov 2026: Winter base from the next Monday, the program a week later,
and the off day that week's Thursday. Expected lines and counts are written by
hand from the person's terms, never taken from the code. Synthetic data only.
"""

from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from koach.services import seasons
from tests.integration import test_auth, test_mcp
from tests.integration.test_mcp_offers import _ada, _key, _made, _mode, _offers
from tests.integration.test_training import _library

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions
served = test_mcp.served
agents = test_mcp.agents

pytestmark = pytest.mark.anyio

# Sunday 22:30 in New York, already Monday in UTC: the day boundary these tests
# once failed on. Koach's today (`seasons.now`) and the tests' agree.
PINNED = datetime(2026, 12, 7, 3, 30, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _pinned_clock(monkeypatch):
    monkeypatch.setattr(seasons, "now", lambda: PINNED)


# Every audited write but the record of agent Turns, their calls and offers,
# and a key's `last_used_at`.
WRITTEN = (
    "SELECT count(*) FROM audit_log WHERE table_name NOT IN"
    " ('tool_calls', 'turns', 'conversations', 'offers',"
    " 'offer_writes', 'api_keys')"
)
# "1 season · 1 goal · 1 system · 2 habits · 2 habit targets · 2 templates ·
# 1 program · 8 workouts" (R3 TDD 7.3).
COUNTS = [
    {"noun": "season", "count": 1},
    {"noun": "goal", "count": 1},
    {"noun": "system", "count": 1},
    {"noun": "habit", "count": 2},
    {"noun": "habit target", "count": 2},
    {"noun": "template", "count": 2},
    {"noun": "program", "count": 1},
    {"noun": "workout", "count": 8},
]


def _when(day: date, today: date) -> str:
    """A day as Koach's lines say it, worked out here, not by the code."""
    if day == today + timedelta(days=1):
        return "tomorrow"
    shown = f"{day:%a} {day.day} {day:%b}"
    return f"on {shown}" if day.year == today.year else f"on {shown} {day.year}"


class Setup:
    """7.3's offer: its dates, the IDs Claude chose, and its writes."""

    def __init__(self, today: date, library: dict[str, dict]) -> None:
        self.today = today
        self.monday = today + timedelta(days=7 - today.weekday())
        self.start = self.monday + timedelta(days=7)
        self.thursday = self.start + timedelta(days=3)
        self.library = library
        self.season, self.goal, self.system = uuid4(), uuid4(), uuid4()
        self.sessions, self.protein = uuid4(), uuid4()
        self.upper, self.lower, self.program = uuid4(), uuid4(), uuid4()

    @property
    def workout_dates(self) -> list[date]:
        return [
            self.start + timedelta(days=7 * week + day)
            for week in range(4)
            for day in (0, 3)
        ]

    def _five(self, name: str) -> dict:
        return {
            "exercise_id": self.library[name]["id"],
            "sets": [{"reps_min": 5, "reps_max": 5}] * 3,
        }

    def offer(self) -> dict:
        monday = self.monday.isoformat()
        slots = [
            {"week": week, "weekday": day, "template_id": str(t)}
            for week in range(1, 5)
            for day, t in ((1, self.upper), (4, self.lower))
        ]
        writes = [
            (
                "create_season",
                {"id": str(self.season), "name": "Winter base", "starts_on": monday},
            ),
            ("make_season_current", {"season_id": str(self.season)}),
            (
                "add_goal",
                {
                    "id": str(self.goal),
                    "season_id": str(self.season),
                    "title": "Squat 140 kg by March",
                    "kind": "reach",
                    "reads": "personal_record",
                    "exercise_id": self.library["Back squat"]["id"],
                    "reps": 1,
                    "direction": "at_least",
                    "threshold": "140",
                    "load_unit": "kg",
                    "end_date": date(self.today.year + 1, 3, 31).isoformat(),
                    "first_system": {
                        "id": str(self.system),
                        "title": "Lift three times a week",
                    },
                },
            ),
            (
                "add_habit",
                {
                    "id": str(self.sessions),
                    "system_id": str(self.system),
                    "title": "Strength sessions",
                    "period": "week",
                    "measure": "count",
                    "matcher": "training",
                    "activity_type": "strength",
                },
            ),
            (
                "add_habit",
                {
                    "id": str(self.protein),
                    "system_id": str(self.system),
                    "title": "Protein",
                    "period": "day",
                    "measure": "amount",
                    "matcher": "nutrient",
                    "nutrient": "protein",
                },
            ),
            (
                "set_habit_target",
                {
                    "habit_id": str(self.sessions),
                    "effective_from": monday,
                    "value": "3",
                    "direction": "at_least",
                },
            ),
            (
                "set_habit_target",
                {
                    "habit_id": str(self.protein),
                    "effective_from": monday,
                    "value": "140",
                    "direction": "at_least",
                },
            ),
            (
                "create_template",
                {
                    "id": str(self.upper),
                    "name": "Upper A",
                    "activity_type": "strength",
                    "exercises": [self._five("Bench press")],
                },
            ),
            (
                "create_template",
                {
                    "id": str(self.lower),
                    "name": "Lower A",
                    "activity_type": "strength",
                    "exercises": [self._five("Back squat")],
                },
            ),
            (
                "create_program",
                {
                    "id": str(self.program),
                    "name": "Strength block",
                    "weeks": 4,
                    "system_id": str(self.system),
                    "slots": slots,
                },
            ),
            # No slots: there is no preview of a program the offer creates (D39).
            (
                "start_program",
                {
                    "id": str(uuid4()),
                    "program_id": str(self.program),
                    "starts_on": self.start.isoformat(),
                },
            ),
        ]
        return {
            "id": str(uuid4()),
            "title": "Winter base",
            "message": "A strength season, as you asked.",
            "writes": [{"tool": t, "arguments": a} for t, a in writes],
        }

    def lines(self, start_line: str) -> list[str]:
        monday = _when(self.monday, self.today)
        from_day = monday.removeprefix("on ")
        return [
            f"Season \u201cWinter base\u201d, from {from_day}",
            "Make \u201cWinter base\u201d current, instead of \u201cAutumn cut\u201d",
            "Achievement \u201cSquat 140 kg by March\u201d in \u201cWinter base\u201d,"
            " served by the system \u201cLift three times a week\u201d",
            "Habit \u201cStrength sessions\u201d in"
            " \u201cLift three times a week\u201d",
            "Habit \u201cProtein\u201d in \u201cLift three times a week\u201d",
            f"\u201cStrength sessions\u201d target: at least 3 times a week from"
            f" {from_day}",
            f"\u201cProtein\u201d target: at least 140 g a day from {from_day}",
            "Template \u201cUpper A\u201d, 1 exercise",
            "Template \u201cLower A\u201d, 1 exercise",
            "Program \u201cStrength block\u201d: 4 weeks, 8 workouts a run",
            start_line,
        ]

    def start_line(self, workouts: int) -> str:
        return (
            f"Start \u201cStrength block\u201d {_when(self.start, self.today)}:"
            f" {workouts} workouts"
        )


async def _autumn_cut(ada, today: date) -> str:
    """The current season the setup replaces."""
    made = await ada.koach.post(
        "/api/seasons",
        json={
            "id": str(uuid4()),
            "name": "Autumn cut",
            "starts_on": (today - timedelta(days=60)).isoformat(),
            "current": True,
        },
    )
    assert made.status_code == 200, made.text
    return made.json()["id"]


async def _ready(browsers, agents, mode: str = "apply_directly"):
    ada, user_id, today = await _ada(browsers, mode)
    await _autumn_cut(ada, today)
    claude = agents((await _key(ada, "Claude"))["key"])
    return ada, user_id, claude, Setup(today, await _library(ada))


async def _apply(ada, offer_id: str) -> dict:
    applied = await ada.koach.post(f"/api/offers/{offer_id}/apply")
    assert applied.status_code == 200, applied.text
    return applied.json()["offer"]


async def _plan_items(ada, setup: Setup) -> list[dict]:
    """The plan items of the program's four weeks."""
    span = {
        "from": setup.start.isoformat(),
        "to": (setup.start + timedelta(days=27)).isoformat(),
    }
    found = await ada.koach.get("/api/plan-items", params=span)
    assert found.status_code == 200, found.text
    return found.json()["plan_items"]


async def _planned(ada, setup: Setup) -> list[tuple[str, str]]:
    return [
        (i["local_date"], i["workout"]["name"]) for i in await _plan_items(ada, setup)
    ]


async def _seasons(ada) -> list[tuple[str, bool]]:
    listed = await ada.koach.get("/api/seasons")
    assert listed.status_code == 200, listed.text
    return sorted((s["name"], s["current"]) for s in listed.json()["seasons"])


async def test_the_worked_example_is_one_offer_and_applies_in_one_transaction(
    browsers, agents, owner_engine
):
    ada, _, claude, setup = await _ready(browsers, agents)
    before = await _scalar(owner_engine, WRITTEN)

    reply = _made(await claude.call("offer_changes", setup.offer()))
    assert reply["status"] == "open"
    # The reply's count reads as the card's, in its fixed order.
    assert list(reply["count"].items()) == [(c["noun"], c["count"]) for c in COUNTS]
    # Nothing changes until the person applies it (constitution 2.1).
    assert await _scalar(owner_engine, WRITTEN) == before

    [offer] = await _offers(ada, status="open")
    assert offer["id"] == reply["offer_id"]
    assert offer["counts"] == COUNTS
    assert [w["line"] for w in offer["lines"]] == setup.lines(setup.start_line(8))
    # start_program, drafted without slots, stores the 8 it listed and their dates.
    stored = await _scalar(
        owner_engine,
        "SELECT json_build_object('slots', input->'slots', 'dates', dates)"
        " FROM offer_writes WHERE offer_id = :id AND tool = 'start_program'",
        id=UUID(offer["id"]),
    )
    assert len(stored["slots"]) == 8
    assert stored["dates"] == [d.isoformat() for d in setup.workout_dates]

    applied = await _apply(ada, offer["id"])
    assert applied["status"] == "applied"
    # Everything the offer wrote, in one transaction, tied to the offer.
    assert (
        await _scalar(
            owner_engine,
            "SELECT count(DISTINCT transaction_id) FROM audit_log"
            " WHERE offer_id = :id AND table_name <> 'offers'",
            id=UUID(offer["id"]),
        )
        == 1
    )
    # Winter base is current; Autumn cut is listed under Other seasons.
    assert await _seasons(ada) == [("Autumn cut", False), ("Winter base", True)]
    assert await _planned(ada, setup) == [
        (d.isoformat(), name)
        for d, name in zip(setup.workout_dates, ["Upper A", "Lower A"] * 4, strict=True)
    ]
    # Today, from Winter base's first day, shows the new habits.
    current = await ada.koach.get(
        "/api/seasons/current", params={"on": setup.monday.isoformat()}
    )
    tree = current.json()["current"]
    assert tree["season"]["name"] == "Winter base"
    habits = {
        h["habit"]["title"]: h["target"]["value"]
        for g in tree["goals"]
        for s in g["systems"]
        for h in s["habits"]
    }
    assert habits == {"Strength sessions": "3", "Protein": "140"}


async def test_an_off_day_set_after_drafting_refuses_the_setup_whole(
    browsers, agents, owner_engine
):
    ada, _, claude, setup = await _ready(browsers, agents)
    first = _made(await claude.call("offer_changes", setup.offer()))
    # The person makes Thursday of the program's first week an off day.
    off = await ada.koach.put(
        f"/api/off-days/{setup.thursday.isoformat()}",
        json={"remove_plan_item_ids": []},
    )
    assert off.status_code == 200, off.text

    refused = await _apply(ada, first["offer_id"])
    assert (refused["status"], refused["refused_code"]) == (
        "refused",
        "changed_since_listed",
    )
    assert refused["refused_line"] == setup.start_line(8)
    # Nothing in the offer was applied: no season, goal, template or workout.
    for sql in (
        "SELECT count(*) FROM seasons WHERE name = 'Winter base'",
        "SELECT count(*) FROM goals WHERE title = 'Squat 140 kg by March'",
        "SELECT count(*) FROM workout_templates WHERE name IN ('Upper A', 'Lower A')",
        "SELECT count(*) FROM programs",
        "SELECT count(*) FROM planned_workouts",
    ):
        assert await _scalar(owner_engine, sql) == 0, sql
    assert await _seasons(ada) == [("Autumn cut", True)]

    # Asked again, Claude offers it fresh: 7 workouts, and the off day named.
    again = Setup(setup.today, setup.library)
    second = _made(await claude.call("offer_changes", again.offer()))
    [offer] = await _offers(ada, status="open")
    assert offer["id"] == second["offer_id"]
    thursday = _when(again.thursday, again.today).removeprefix("on ")
    start_line = f"{again.start_line(7)}. Not planned: {thursday}, off day"
    assert [w["line"] for w in offer["lines"]] == again.lines(start_line)
    assert offer["counts"][-1] == {"noun": "workout", "count": 7}

    assert (await _apply(ada, offer["id"]))["status"] == "applied"
    planned = await _planned(ada, again)
    assert len(planned) == 7
    # No workout is planned on the off day.
    assert again.thursday.isoformat() not in {d for d, _ in planned}
    assert await _seasons(ada) == [("Autumn cut", False), ("Winter base", True)]


async def test_the_same_setup_in_ask_first_drafts_the_same_offer(browsers, agents):
    ada, _, claude, setup = await _ready(browsers, agents)
    applying = _made(await claude.call("offer_changes", setup.offer()))
    [direct] = await _offers(ada, status="open")
    declined = await ada.koach.post(f"/api/offers/{applying['offer_id']}/decline")
    assert declined.status_code == 200, declined.text

    await _mode(ada, "ask_first")
    asking = Setup(setup.today, setup.library)
    asked = _made(await claude.call("offer_changes", asking.offer()))
    assert asked["status"] == "open"
    [offer] = await _offers(ada, status="open")
    assert offer["counts"] == direct["counts"] == COUNTS
    assert [w["line"] for w in offer["lines"]] == [w["line"] for w in direct["lines"]]
    assert (await _apply(ada, offer["id"]))["status"] == "applied"
    assert len(await _planned(ada, asking)) == 8


def _lighter(setup: Setup, lower_id: str) -> dict:
    """An offer of an off day on the program's first day and lighter Lower As,
    both leaving out their basis."""
    return {
        "id": str(uuid4()),
        "title": "A lighter week",
        "writes": [
            {"tool": "set_off_day", "arguments": {"on_date": setup.start.isoformat()}},
            {
                "tool": "edit_later_weeks",
                "arguments": {
                    "plan_item_id": lower_id,
                    "exercises": [
                        {
                            "exercise_id": setup.library["Back squat"]["id"],
                            "sets": [{"reps_min": 3, "reps_max": 3}] * 5,
                        }
                    ],
                },
            },
        ],
    }


async def _applied_setup(ada, claude, setup: Setup) -> list[dict]:
    _made(await claude.call("offer_changes", setup.offer()))
    [offer] = await _offers(ada, status="open")
    assert (await _apply(ada, offer["id"]))["status"] == "applied"
    return await _plan_items(ada, setup)


async def test_an_off_day_and_later_weeks_in_an_offer_fill_their_basis(
    browsers, agents
):
    """D39 for set_off_day and edit_later_weeks: the basis is the preview's at
    drafting, and Apply checks it again."""
    ada, _, claude, setup = await _ready(browsers, agents)
    planned = await _applied_setup(ada, claude, setup)
    first_lower = next(i for i in planned if i["workout"]["name"] == "Lower A")
    on = _when(setup.start, setup.today)
    lower_line = (
        f"Change \u201cLower A\u201d {_when(setup.thursday, setup.today)} and later"
        " weeks: 4 workouts, 1 exercise"
    )

    _made(await claude.call("offer_changes", _lighter(setup, first_lower["id"])))
    [offer] = await _offers(ada, status="open")
    assert [w["line"] for w in offer["lines"]] == [
        f"Off day {on}, removing 1 plan item",
        lower_line,
    ]
    # The person plans a rest that day too: the off day's list changed.
    rest = await ada.koach.post(
        "/api/planned-rest",
        json={"id": str(uuid4()), "local_date": setup.start.isoformat()},
    )
    assert rest.status_code == 200, rest.text
    refused = await _apply(ada, offer["id"])
    assert (refused["refused_position"], refused["refused_code"]) == (
        1,
        "changed_since_listed",
    )
    assert len(await _plan_items(ada, setup)) == 9

    _made(await claude.call("offer_changes", _lighter(setup, first_lower["id"])))
    [again] = await _offers(ada, status="open")
    assert [w["line"] for w in again["lines"]] == [
        f"Off day {on}, removing 2 plan items",
        lower_line,
    ]
    assert (await _apply(ada, again["id"]))["status"] == "applied"
    left = await _plan_items(ada, setup)
    # The off day removed what it listed; every Lower A is now 5 × 3.
    assert setup.start.isoformat() not in {i["local_date"] for i in left}
    assert len(left) == 7
    assert {
        (i["workout"]["name"], len(e["sets"]), e["sets"][0]["reps_max"])
        for i in left
        for e in i["workout"]["exercises"]
    } == {("Upper A", 3, 5), ("Lower A", 5, 3)}


async def test_a_left_out_basis_is_refused_or_removes_nothing_outside_an_offer(
    browsers, agents
):
    """Outside an offer the basis is the agent's to send (R2 5.7)."""
    ada, _, claude, setup = await _ready(browsers, agents)
    planned = await _applied_setup(ada, claude, setup)
    last_lower = [i for i in planned if i["workout"]["name"] == "Lower A"][-1]

    # Apply directly: an off day without the list removes nothing it wasn't shown.
    off = await claude.call("set_off_day", {"on_date": setup.start.isoformat()})
    assert off["isError"] is True
    assert off["content"][0]["text"].startswith("changed_since_listed"), off
    later = await claude.call(
        "edit_later_weeks", {"plan_item_id": last_lower["id"], "exercises": []}
    )
    assert later["content"][0]["text"].startswith("validation_failed"), later
    assert len(await _plan_items(ada, setup)) == 8

    # In an offer, a preview that lists nothing is refused at drafting, not
    # stored as an offer that could never apply.
    done = await ada.koach.put(
        f"/api/plan-items/{last_lower['id']}/outcome", json={"outcome": "skipped"}
    )
    assert done.status_code == 200, done.text
    empty = await claude.call(
        "offer_changes",
        {
            "id": str(uuid4()),
            "writes": [
                {
                    "tool": "edit_later_weeks",
                    "arguments": {"plan_item_id": last_lower["id"], "exercises": []},
                }
            ],
        },
    )
    assert empty["content"][0]["text"].startswith("validation_failed"), empty
    assert await _offers(ada, status="open") == []


async def test_making_an_existing_season_current_counts_it_and_names_the_one_replaced(
    browsers, agents
):
    ada, _, claude, setup = await _ready(browsers, agents)
    spring = await ada.koach.post(
        "/api/seasons",
        json={"id": str(uuid4()), "name": "Spring base", "starts_on": "2027-03-01"},
    )
    assert spring.status_code == 200, spring.text
    offered = {
        "id": str(uuid4()),
        "writes": [
            {
                "tool": "make_season_current",
                "arguments": {"season_id": spring.json()["id"]},
            },
            {
                "tool": "create_season",
                "arguments": {
                    "id": str(uuid4()),
                    "name": "Summer strength",
                    "starts_on": "2027-06-07",
                    "current": True,
                },
            },
        ],
    }
    _made(await claude.call("offer_changes", offered))
    [offer] = await _offers(ada, status="open")
    # Each line names the season current when it runs, on top of those before.
    june = _when(date(2027, 6, 7), setup.today).removeprefix("on ")
    assert [w["line"] for w in offer["lines"]] == [
        "Make \u201cSpring base\u201d current, instead of \u201cAutumn cut\u201d",
        f"Season \u201cSummer strength\u201d, from {june}, as the current season,"
        " instead of \u201cSpring base\u201d",
    ]
    assert offer["counts"] == [{"noun": "season", "count": 2}]
