"""Run the tailoring evals on a temporary OpenRouter key, then revoke it.

    uv run python scripts/eval_tailoring.py openai/gpt-6-luna [more models] \
        [--only S1_squat_all_reps,C3_knee_pain] [--out evals.jsonl]

Needs OPENROUTER_MANAGEMENT_KEY and Postgres for the integration fixtures. The
key gets a $2 limit, is never printed, and is deleted at the end; the spend it
reports is what the run cost.
"""

import argparse
import os
import subprocess
import sys
import time

import httpx

API = "https://openrouter.ai/api/v1"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("models", nargs="+")
    parser.add_argument("--only", default="")
    parser.add_argument("--out", default="/tmp/koach-tailoring-evals.jsonl")
    parser.add_argument("--variant", default="")
    parser.add_argument("--limit", type=float, default=2.0)
    args = parser.parse_args()
    management = os.environ["OPENROUTER_MANAGEMENT_KEY"]
    auth = {"Authorization": f"Bearer {management}"}
    created = httpx.post(
        f"{API}/keys",
        headers=auth,
        json={"name": f"koach-tailoring-eval-{int(time.time())}", "limit": args.limit},
        timeout=30,
    )
    created.raise_for_status()
    body = created.json()
    key, key_hash = body["key"], body["data"]["hash"]
    status = 0
    try:
        for model in args.models:
            env = {
                **os.environ,
                "KOACH_EVAL_OPENROUTER_KEY": key,
                "KOACH_EVAL_MODEL": model,
                "KOACH_EVAL_OUT": args.out,
                "KOACH_EVAL_ONLY": args.only,
                "KOACH_EVAL_VARIANT": args.variant,
            }
            status |= subprocess.call(
                [
                    "uv",
                    "run",
                    "pytest",
                    "-m",
                    "external",
                    "tests/external/test_tailoring_evals.py",
                    "-q",
                ],
                env=env,
            )
        time.sleep(5)
        usage = httpx.get(
            f"{API}/key", headers={"Authorization": f"Bearer {key}"}, timeout=30
        ).json()["data"]
        print(f"spent on the temporary key: ${usage.get('usage', 0):.4f}")
    finally:
        deleted = httpx.delete(f"{API}/keys/{key_hash}", headers=auth, timeout=30)
        print("temporary key revoked" if deleted.is_success else "REVOKE FAILED")
    return status


if __name__ == "__main__":
    sys.exit(main())
