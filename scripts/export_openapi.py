"""Write the app's OpenAPI document to docs/openapi.json (U13).

Run after changing a route: ``just gen-api``. ``--check`` exits 1 when the
committed file is stale instead of writing it.
"""

import json
import sys
from pathlib import Path

from koach.app import create_app

OPENAPI_PATH = Path(__file__).resolve().parent.parent / "docs" / "openapi.json"


def render(app=None) -> str:
    """The OpenAPI document as committed: stable key order, trailing newline."""
    document = (app or create_app()).openapi()
    return json.dumps(document, indent=2, sort_keys=True) + "\n"


def main() -> int:
    current = render()
    if "--check" in sys.argv[1:]:
        committed = OPENAPI_PATH.read_text() if OPENAPI_PATH.exists() else ""
        if committed != current:
            print(f"{OPENAPI_PATH} is stale: run `just gen-api`.", file=sys.stderr)
            return 1
        return 0
    OPENAPI_PATH.write_text(current)
    return 0


if __name__ == "__main__":
    sys.exit(main())
