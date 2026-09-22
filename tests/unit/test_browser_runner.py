import pytest
from sqlalchemy.engine import URL

from tests.e2e import (
    browser_runner,
    recording_suites,
    run_demo,
    run_detailed_recording,
    run_history,
    run_recording,
    run_season_training,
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


def test_runner_failure_drops_only_its_created_database_and_stops(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created: list[URL] = []
    dropped: list[URL] = []
    subprocess_calls = 0

    async def create(database_url: URL, *, template: str = "template0") -> None:
        assert template == "template0"
        created.append(database_url)

    async def drop(database_url: URL) -> None:
        dropped.append(database_url)

    def fail(_command, *, cwd, env, check) -> None:
        nonlocal subprocess_calls
        subprocess_calls += 1
        assert cwd == browser_runner.FRONTEND
        assert check is True
        assert env["DATABASE_URL"].endswith(created[0].database or "")
        raise browser_runner.subprocess.CalledProcessError(1, "playwright")

    monkeypatch.delenv("BASE_URL", raising=False)
    monkeypatch.setattr(browser_runner, "create_database", create)
    monkeypatch.setattr(browser_runner, "drop_database", drop)
    monkeypatch.setattr(browser_runner.subprocess, "run", fail)

    with pytest.raises(browser_runner.subprocess.CalledProcessError):
        browser_runner.run_isolated_projects("history", ("history.spec.ts",))

    assert subprocess_calls == 1
    assert len(created) == 1
    assert dropped == created
    assert created[0].database is not None
    assert created[0].database.startswith("koach_e2e_history_desktop_")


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


def test_history_runner_isolates_every_retained_and_w9_suite(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, tuple[str, ...]]] = []
    monkeypatch.setattr(
        recording_suites,
        "run_isolated_projects",
        lambda label, specs: calls.append((label, specs)),
    )
    monkeypatch.setattr(
        run_history,
        "run_isolated_projects",
        lambda label, specs: calls.append((label, specs)),
    )

    run_history.main()

    assert calls == [
        (
            "w9_reg",
            (
                "tests/e2e/auth.spec.ts",
                "tests/e2e/seasons.spec.ts",
                "tests/e2e/templates.spec.ts",
            ),
        ),
        ("w9_sched", ("tests/e2e/schedule.spec.ts",)),
        ("w9_quick", ("tests/e2e/recording.spec.ts",)),
        ("w9_detail", ("tests/e2e/detailed-recording.spec.ts",)),
        ("w9_history", ("tests/e2e/history-corrections.spec.ts",)),
    ]


def test_assembled_runner_executes_focused_backend_and_all_browser_slices(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    backend_calls: list[list[str]] = []
    browser_calls = 0

    def run(command, *, cwd, env, check) -> None:
        assert cwd == run_season_training.ROOT
        assert env["TZ"] == "America/Los_Angeles"
        assert check is True
        backend_calls.append(command)

    def run_browser() -> None:
        nonlocal browser_calls
        browser_calls += 1

    monkeypatch.setattr(run_season_training.subprocess, "run", run)
    monkeypatch.setattr(run_season_training.run_history, "main", run_browser)

    run_season_training.main()

    assert backend_calls == [
        [
            run_season_training.sys.executable,
            "-m",
            "pytest",
            *run_season_training.FOCUSED_TESTS,
        ]
    ]
    assert browser_calls == 1
    assert run_season_training.FOCUSED_TESTS == (
        "tests/integration/test_restart_persistence.py",
        "tests/integration/test_auth_api.py::test_cookie_authenticated_mutations_require_exact_same_origin",
        "tests/integration/test_auth_api.py::test_csrf_guard_preserves_safe_reads_and_anonymous_api_401",
        "tests/integration/test_auth_api.py::test_authenticated_logout_requires_same_origin",
        "tests/integration/test_schedule_api.py::test_template_and_direct_schedule_round_trip_and_snapshot",
        "tests/integration/test_schedule_api.py::test_today_uses_account_zone_and_keeps_previous_season_commitment",
        "tests/integration/test_recording_api.py::test_all_outcomes_preserve_plan_and_persist_only_explicit_actuals",
        "tests/integration/test_schedule_conflicts_api.py::test_both_midnight_directions_exact_week_and_clock_advance_stay_unrecorded",
        "tests/unit/test_personal_route_inventory.py",
    )
    assert set(run_season_training.ACCEPTANCE_COVERAGE) == {
        f"AC-{number:02}" for number in range(1, 13)
    }
    expected_mapping = {
        "AC-03": (run_season_training.FOCUSED_TESTS[4],),
        "AC-04": (
            run_season_training.FOCUSED_TESTS[5],
            run_season_training.FOCUSED_TESTS[7],
        ),
        "AC-05": (run_season_training.FOCUSED_TESTS[6],),
        "AC-07": (run_season_training.FOCUSED_TESTS[6],),
        "AC-08": (run_season_training.FOCUSED_TESTS[6],),
        "AC-10": (
            run_season_training.FOCUSED_TESTS[5],
            run_season_training.FOCUSED_TESTS[7],
        ),
    }
    for criterion, selectors in expected_mapping.items():
        for selector in selectors:
            assert selector in run_season_training.ACCEPTANCE_COVERAGE[criterion]


def test_demo_runner_uses_one_managed_demo_project(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[tuple, dict]] = []

    def run(*args, **kwargs) -> None:
        calls.append((args, kwargs))

    monkeypatch.setenv("KOACH_DEMO_OUTPUT_DIR", "/tmp/demo-output")
    monkeypatch.setenv("KOACH_DEMO_PAUSE_MS", "50")
    monkeypatch.setattr(run_demo, "run_isolated_project", run)

    run_demo.main()

    assert calls == [
        (
            ("demo", ("tests/e2e/demo.spec.ts",)),
            {
                "project": "demo",
                "config": "playwright.demo.config.ts",
                "extra_env": {
                    "KOACH_DEMO_OUTPUT_DIR": "/tmp/demo-output",
                    "KOACH_SCREENSHOT_DIR": "/tmp/demo-output",
                    "KOACH_DEMO_PAUSE_MS": "50",
                },
            },
        )
    ]
