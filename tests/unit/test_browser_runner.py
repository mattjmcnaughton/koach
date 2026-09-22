import pytest
from sqlalchemy.engine import URL

from tests.e2e import (
    browser_runner,
    recording_suites,
    run_detailed_recording,
    run_recording,
)


def test_runner_rejects_external_base_url_before_database_creation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def unexpected_create(
        _database_url: URL, *, template: str = "template0"
    ) -> None:
        raise AssertionError(f"database creation attempted with {template}")

    monkeypatch.setenv("BASE_URL", "https://example.invalid")
    monkeypatch.setattr(browser_runner, "create_database", unexpected_create)

    with pytest.raises(SystemExit, match="BASE_URL"):
        browser_runner.run_isolated_projects("test", ())


def test_runner_uses_one_non_utc_playwright_invocation_per_isolated_project(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created: list[URL] = []
    dropped: list[URL] = []
    calls: list[tuple[list[str], dict[str, str]]] = []

    async def create(database_url: URL, *, template: str = "template0") -> None:
        assert template == "template0"
        created.append(database_url)

    async def drop(database_url: URL) -> None:
        dropped.append(database_url)

    def run(command, *, cwd, env, check) -> None:
        assert cwd == browser_runner.FRONTEND
        assert check is True
        calls.append((command, env))

    monkeypatch.delenv("BASE_URL", raising=False)
    monkeypatch.setattr(browser_runner, "create_database", create)
    monkeypatch.setattr(browser_runner, "drop_database", drop)
    monkeypatch.setattr(browser_runner.subprocess, "run", run)

    browser_runner.run_isolated_projects(
        "schedule", ("first.spec.ts", "second.spec.ts")
    )

    assert len(created) == len(dropped) == len(calls) == 2
    assert {url.database.split("_")[3] for url in created if url.database} == {
        "desktop",
        "mobile",
    }
    assert [call[0][4:6] for call in calls] == [
        ["first.spec.ts", "second.spec.ts"],
        ["first.spec.ts", "second.spec.ts"],
    ]
    assert [call[0][-1] for call in calls] == ["--project=desktop", "--project=mobile"]
    assert all(call[1]["TZ"] == "America/Los_Angeles" for call in calls)


def test_recording_runner_isolates_retained_and_recording_suites(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, tuple[str, ...]]] = []

    monkeypatch.setattr(
        recording_suites,
        "run_isolated_projects",
        lambda label, specs: calls.append((label, specs)),
    )
    run_recording.main()

    assert calls == [
        (
            "w7_reg",
            (
                "tests/e2e/auth.spec.ts",
                "tests/e2e/seasons.spec.ts",
                "tests/e2e/templates.spec.ts",
            ),
        ),
        ("w7_sched", ("tests/e2e/schedule.spec.ts",)),
        ("w7_quick", ("tests/e2e/recording.spec.ts",)),
    ]


def test_detailed_runner_isolates_each_retained_and_w8_suite(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, tuple[str, ...]]] = []
    monkeypatch.setattr(
        recording_suites,
        "run_isolated_projects",
        lambda label, specs: calls.append((label, specs)),
    )
    monkeypatch.setattr(
        run_detailed_recording,
        "run_isolated_projects",
        lambda label, specs: calls.append((label, specs)),
    )

    run_detailed_recording.main()

    assert calls == [
        (
            "w8_reg",
            (
                "tests/e2e/auth.spec.ts",
                "tests/e2e/seasons.spec.ts",
                "tests/e2e/templates.spec.ts",
            ),
        ),
        ("w8_sched", ("tests/e2e/schedule.spec.ts",)),
        ("w8_quick", ("tests/e2e/recording.spec.ts",)),
        ("w8_detail", ("tests/e2e/detailed-recording.spec.ts",)),
    ]
