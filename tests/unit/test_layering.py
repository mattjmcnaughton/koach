"""domain/ and agents/ import nothing above them (U2, ADR 0003).

Each module is imported in a fresh interpreter that records every import it
attempts, so a transitive import, or one of a package that is not installed,
still counts.
"""

import json
import pkgutil
import subprocess
import sys
from pathlib import Path

import pytest

import koach

FORBIDDEN = (
    "koach.services",
    "koach.repositories",
    "koach.models",
    "koach.routers",
    "koach.db",
    "koach.config",
    "koach.app",
    "fastapi",
    "starlette",
    "sqlalchemy",
    "asyncpg",
    "alembic",
    # Provider SDKs: only services/models.py reaches a provider.
    "openai",
    "anthropic",
    "google.genai",
    "mistralai",
    "groq",
    "cohere",
)

_PROBE = """
import importlib, json, sys

attempted = []

class Recorder:
    def find_spec(self, name, path=None, target=None):
        attempted.append(name)
        return None

sys.meta_path.insert(0, Recorder())
try:
    importlib.import_module(sys.argv[1])
except ImportError:
    pass
print(json.dumps(attempted))
"""

KOACH_DIR = Path(koach.__file__).parent
PACKAGES = ("koach.domain", "koach.agents")


def forbidden_imports(module: str) -> list[str]:
    result = subprocess.run(
        [sys.executable, "-c", _PROBE, module],
        capture_output=True,
        text=True,
        check=True,
    )
    attempted = json.loads(result.stdout)
    return sorted(
        {
            name
            for name in attempted
            for prefix in FORBIDDEN
            if name == prefix or name.startswith(prefix + ".")
        }
    )


def _modules() -> list[str]:
    found = []
    for package in PACKAGES:
        found.append(package)
        directory = KOACH_DIR / package.split(".")[1]
        for info in pkgutil.walk_packages([str(directory)], prefix=package + "."):
            found.append(info.name)
    return found


@pytest.mark.parametrize("module", _modules())
def test_module_imports_nothing_above_it(module):
    assert forbidden_imports(module) == []


@pytest.mark.parametrize("package", PACKAGES)
@pytest.mark.parametrize(
    "statement",
    [
        "import sqlalchemy",
        "from fastapi import FastAPI",
        "import koach.services",
        "import openai",  # not installed: the attempt alone fails the check
    ],
)
def test_a_module_that_imports_a_layer_above_fails(package, statement):
    name = "_layering_probe"
    path = KOACH_DIR / package.split(".")[1] / f"{name}.py"
    path.write_text(statement + "\n")
    try:
        assert f"{package}.{name}" in _modules()
        assert forbidden_imports(f"{package}.{name}") != []
    finally:
        path.unlink()
