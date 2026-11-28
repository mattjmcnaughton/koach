"""Operator commands for provisioned model keys (T19a, ADR 0007). Run on the Box:

    python -m koach.model_keys provision ada@example.test
    python -m koach.model_keys provision ada@example.test --limit-usd 1 --reset none
    python -m koach.model_keys provision --missing
    python -m koach.model_keys revoke ada@example.test

`provision` creates a key in OpenRouter with OPENROUTER_MANAGEMENT_KEY that may
spend that many US dollars per reset period ($10 a month by default; `--reset
none` for a one-off amount) and gives it to the User with that email. It is
refused for a User who already has a key. `--missing` gives a key with the
default limit to every User on SIGN_UP_ALLOWLIST who has never had one, as
sign-in does.

`revoke` deletes the User's provisioned key in OpenRouter and in Koach. They
then have no key until they paste their own or the operator provisions
another; signing in does not replace it.

The key itself is stored encrypted and never printed. Like `koach.seed_user`,
the commands run as `DATABASE_URL` names, such as `koach_app` on the Box, and
write as the User they act on, so the audit log keeps each change.
"""

import argparse
import asyncio
import json
import sys
from decimal import Decimal, InvalidOperation

from koach.db import async_session, engine
from koach.errors import AppError
from koach.services import model_keys
from koach.services.openrouter import OpenRouterKeys


async def run(args: argparse.Namespace) -> int:
    openrouter = OpenRouterKeys()
    reset = getattr(args, "reset", None)
    reset = None if reset == "none" else reset
    try:
        if args.command == "provision" and args.missing:
            provisioned = await model_keys.provision_missing(async_session, openrouter)
            result = {"provisioned": [str(user_id) for user_id in provisioned]}
        elif args.command == "provision":
            user_id, row = await model_keys.provision(
                async_session, openrouter, args.email, args.limit_usd, reset
            )
            result = {
                "user_id": str(user_id),
                "hint": row.hint,
                "limit_usd": str(row.limit_usd),
                "limit_reset": row.limit_reset,
            }
        else:
            user_id = await model_keys.revoke(async_session, openrouter, args.email)
            result = {"user_id": str(user_id), "revoked": True}
    except AppError as error:
        print(json.dumps({"error": error.code, "message": error.message}))
        return 1
    finally:
        await engine.dispose()
    print(json.dumps(result))
    return 0


def _usd(value: str) -> Decimal:
    try:
        return Decimal(value)
    except InvalidOperation:
        raise argparse.ArgumentTypeError(f"not an amount: {value!r}") from None


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="python -m koach.model_keys",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    commands = parser.add_subparsers(dest="command", required=True)
    provision = commands.add_parser("provision", help="Create and give a User a key")
    provision.add_argument("email", nargs="?")
    provision.add_argument(
        "--missing", action="store_true", help="Every User who never had a key"
    )
    provision.add_argument(
        "--limit-usd", type=_usd, default=model_keys.DEFAULT_LIMIT_USD
    )
    provision.add_argument(
        "--reset",
        choices=["daily", "weekly", "monthly", "none"],
        default=model_keys.DEFAULT_RESET,
    )
    revoke = commands.add_parser("revoke", help="Delete a User's provisioned key")
    revoke.add_argument("email")
    args = parser.parse_args(argv)
    if args.command == "provision" and bool(args.email) == args.missing:
        parser.error("provision takes an email or --missing, not both")
    sys.exit(asyncio.run(run(args)))


if __name__ == "__main__":
    main()
