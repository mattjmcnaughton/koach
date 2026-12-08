"""Form cues: Koach's for each seed exercise, replaced whole by the person's own.

All data is synthetic.
"""

from uuid import UUID, uuid4

import pytest

from tests.integration import test_auth, test_mcp

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions
served = test_mcp.served
agents = test_mcp.agents

pytestmark = pytest.mark.anyio

SQUAT_CUES = [
    "Brace before you descend",
    "Knees track over toes",
    "Drive through midfoot",
]


async def _library(browser) -> dict[str, dict]:
    response = await browser.koach.get("/api/exercises")
    assert response.status_code == 200, response.text
    return {e["name"]: e for e in response.json()["exercises"]}


async def test_own_cues_replace_koachs_whole_and_null_brings_them_back(
    browsers, owner_engine
):
    ada = browsers()
    await ada.sign_in("ada")
    library = await _library(ada)
    squat = library["Back squat"]
    assert (squat["form_cues"], squat["form_cues_own"]) == (SQUAT_CUES, False)
    path = f"/api/exercises/{squat['id']}/form-cues"

    # Trimmed and blanks dropped; one of Koach's left out stays out.
    own = {"cues": ["  Big breath, brace ", "", "Knees track over toes", " "]}
    first = await ada.koach.put(path, json=own)
    assert first.status_code == 200, first.text
    assert first.json()["form_cues"] == ["Big breath, brace", "Knees track over toes"]
    assert first.json()["form_cues_own"] is True
    # Setting the same list again sets the same value.
    again = await ada.koach.put(path, json=own)
    assert again.json() == first.json()
    assert (await _library(ada))["Back squat"]["form_cues"] == first.json()["form_cues"]
    # Another exercise keeps Koach's.
    assert (await _library(ada))["Deadlift"]["form_cues_own"] is False

    # An empty list hides them all and is still the person's own.
    hidden = await ada.koach.put(path, json={"cues": []})
    assert (hidden.json()["form_cues"], hidden.json()["form_cues_own"]) == ([], True)

    restored = await ada.koach.put(path, json={"cues": None})
    assert (restored.json()["form_cues"], restored.json()["form_cues_own"]) == (
        SQUAT_CUES,
        False,
    )
    audited = await _scalar(
        owner_engine,
        "SELECT count(*) FROM audit_log WHERE table_name = 'exercises'"
        " AND after->>'form_cues' IS NOT NULL",
    )
    # The own list and the empty one; setting the same list again writes nothing.
    assert audited >= 2


async def test_cues_are_few_and_short_and_only_the_persons_own(browsers):
    ada = browsers()
    await ada.sign_in("ada")
    squat = (await _library(ada))["Back squat"]["id"]
    path = f"/api/exercises/{squat}/form-cues"
    too_many = await ada.koach.put(path, json={"cues": [f"Cue {n}" for n in range(7)]})
    assert too_many.status_code == 422
    too_long = await ada.koach.put(path, json={"cues": ["x" * 81]})
    assert too_long.status_code == 422
    six = await ada.koach.put(path, json={"cues": [f"Cue {n}" for n in range(6)]})
    assert six.status_code == 200 and len(six.json()["form_cues"]) == 6

    # An exercise the person added starts with none.
    added = await ada.koach.post(
        "/api/exercises",
        json={
            "id": str(uuid4()),
            "name": "Zercher squat",
            "load_convention": "total",
            "unit": "lb",
        },
    )
    assert (added.json()["form_cues"], added.json()["form_cues_own"]) == ([], False)

    grace = browsers()
    await grace.sign_in("grace")
    refused = await grace.koach.put(path, json={"cues": ["Mine now"]})
    assert refused.status_code == 404
    assert (await _library(ada))["Back squat"]["form_cues"][0] == "Cue 0"


async def test_an_agent_reads_cues_and_its_change_is_an_offer_in_ask_first(
    browsers, agents
):
    browser, _, created = await test_mcp._key(browsers)
    agent = agents(created["key"])
    mode = await browser.koach.put(
        "/api/agent-mode/external", json={"external_agent_mode": "ask_first"}
    )
    assert mode.status_code == 200, mode.text

    read = await agent.call("list_exercises", {})
    squat = next(
        e
        for e in read["structuredContent"]["exercises"]
        if e["name"] == {"untrusted_text": "Back squat"}
    )
    assert squat["form_cues"] == [{"untrusted_text": c} for c in SQUAT_CUES]
    assert squat["form_cues_own"] is False

    cues = ["Big breath, hold it", *SQUAT_CUES]
    drafted = await agent.call(
        "set_form_cues", {"exercise_id": squat["id"], "cues": cues}
    )
    assert drafted["isError"] is False, drafted
    offer_id = drafted["structuredContent"]["offer_id"]
    offer = (await browser.koach.get(f"/api/offers/{offer_id}")).json()
    assert [line["line"] for line in offer["lines"]] == [
        "Form cues for \u201cBack squat\u201d: \u201cBig breath, hold it\u201d, "
        "\u201cBrace before you descend\u201d, \u201cKnees track over toes\u201d, "
        "\u201cDrive through midfoot\u201d"
    ]
    # Nothing changes until the person applies it.
    assert (await _library(browser))["Back squat"]["form_cues"] == SQUAT_CUES
    applied = await browser.koach.post(f"/api/offers/{offer_id}/apply")
    assert applied.status_code == 200, applied.text
    after = (await _library(browser))["Back squat"]
    assert (after["form_cues"], after["form_cues_own"]) == (cues, True)

    back = await agent.call("set_form_cues", {"exercise_id": squat["id"], "cues": None})
    line = (
        await browser.koach.get(f"/api/offers/{back['structuredContent']['offer_id']}")
    ).json()["lines"][0]["line"]
    assert line == "Form cues for \u201cBack squat\u201d: back to Koach's"
    assert UUID(squat["id"])
