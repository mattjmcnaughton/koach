"""docs/openapi.json is the committed API reference and never drifts (U13)."""

import importlib.util
from pathlib import Path

from koach.app import create_app

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "export_openapi.py"
_spec = importlib.util.spec_from_file_location("export_openapi", _SCRIPT)
assert _spec and _spec.loader
export_openapi = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(export_openapi)


def test_committed_openapi_matches_the_app():
    committed = export_openapi.OPENAPI_PATH.read_text()
    assert committed == export_openapi.render(), "Run `just gen-api` and commit it."


def test_a_route_change_without_regenerating_is_drift():
    app = create_app()

    @app.get("/added")
    async def added() -> dict:
        return {}

    assert export_openapi.render(app) != export_openapi.OPENAPI_PATH.read_text()


def test_every_operation_documents_the_error_envelope():
    document = create_app().openapi()
    envelope = {"$ref": "#/components/schemas/ErrorEnvelope"}
    for path in document["paths"].values():
        for operation in path.values():
            for status, response in operation["responses"].items():
                if status == "default" or status.startswith("4"):
                    schema = response["content"]["application/json"]["schema"]
                    assert schema == envelope
            assert "default" in operation["responses"]
