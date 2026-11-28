"""Operator only: list the emails left with Request access, oldest first.

    python -m koach.access_requests

Run in a trusted terminal, such as on the Box, so the emails stay out of logs.
Prints one JSON line per request. To let someone in, add their address to the
SIGN_UP_ALLOWLIST Box secret and redeploy (docs/technical/box-operations.md).
"""

import argparse
import asyncio
import json

from koach.db import async_session, engine
from koach.services.access_requests import list_requests


async def _main() -> None:
    try:
        rows = await list_requests(async_session)
    finally:
        await engine.dispose()
    for email, requested_at in rows:
        print(json.dumps({"email": email, "requested_at": requested_at.isoformat()}))


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    asyncio.run(_main())
