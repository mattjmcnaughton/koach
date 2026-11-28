"""Create a User with a profile, such as a synthetic demo account (T04).

    python -m koach.seed_user demo@example.test
    python -m koach.seed_user demo@example.test --time-zone Europe/London --units metric
    python -m koach.seed_user ada@example.test --subject <provider subject>

Runs as whatever `DATABASE_URL` names, such as `koach_app` on the Box, and goes
through the same `ensure_user` as the sign-in callback, so the User gets a
profile, `model_keys.provision_account_resources` runs (with OPENROUTER_MANAGEMENT_KEY
set, a new User gets a provisioned model key) and the creation is audited. Repeating it
finds the same User. It prints the User's ID as JSON.

A User is identified by issuer and subject. Without `--subject`, the subject is
`seed:<email>`, which no provider issues: the account owns data but cannot sign
in. To seed data for someone who signs in, pass the subject their provider
reports. The allowlist is not checked here; it still decides who can sign in.
"""

import argparse
import asyncio
import json
from typing import get_args

from koach.config import settings
from koach.db import async_session, engine
from koach.models.profiles import Units
from koach.services.auth import ensure_user, time_zones
from koach.services.openrouter import OpenRouterKeys


async def _seed(args: argparse.Namespace) -> str:
    try:
        user_id = await ensure_user(
            async_session,
            issuer=args.issuer,
            subject=args.subject or f"seed:{args.email.lower()}",
            email=args.email,
            time_zone=args.time_zone,
            units=args.units,
            openrouter=OpenRouterKeys(),
            config=settings,
        )
    finally:
        await engine.dispose()
    return str(user_id)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m koach.seed_user")
    parser.add_argument("email")
    parser.add_argument("--issuer", default=settings.oidc_issuer)
    parser.add_argument("--subject")
    parser.add_argument("--time-zone", default="America/New_York")
    parser.add_argument("--units", choices=get_args(Units), default="us")
    args = parser.parse_args(argv)
    if args.time_zone not in time_zones():
        parser.error(f"unknown time zone: {args.time_zone}")
    print(json.dumps({"user_id": asyncio.run(_seed(args))}))


if __name__ == "__main__":
    main()
