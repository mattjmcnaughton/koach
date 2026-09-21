import pytest
from sqlalchemy.engine import URL

from tests.e2e import browser_runner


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
