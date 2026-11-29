"""Startup never loads MCP libraries: the Box gives a deploy 12 s to open its port."""

import json
import subprocess
import sys


def test_creating_the_app_imports_no_mcp_library():
    probe = (
        "import json, sys\n"
        "import koach.app\n"
        "print(json.dumps(sorted(m for m in sys.modules"
        " if m.split('.')[0] in ('fastmcp', 'mcp', 'mcp_types'))))\n"
    )
    out = subprocess.run(
        [sys.executable, "-c", probe], capture_output=True, text=True, check=True
    )
    assert json.loads(out.stdout.strip().splitlines()[-1]) == []
