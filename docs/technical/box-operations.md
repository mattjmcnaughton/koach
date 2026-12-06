# Box operations

Koach runs on the shared Amp Box `mattjmcnaughton/apps` as deployment `koach`,
served at <https://koach.mattjmcnaughton.com/> through the account's
`*.mattjmcnaughton.com` custom domain. This replaces the Fly.io hosting that
ADR 0001 and ADR 0002 describe; Neon stays the database.

| Piece | Where | Notes |
| ----- | ----- | ----- |
| Build | `scripts/box-build.sh` | Relocatable CPython 3.12, locked runtime dependencies and the koach wheel with the built SPA, in `box-release/`. No source tree or credentials. |
| Service | `.amp/box.yaml` | Uvicorn on Amp's `$PORT`, access log off. Use plain `$VAR`: systemd expands `${...}` itself. |
| Deploy target | `.amp/box-deploy.json` | Box, deployment name, branch `main` and domain. |
| Database | Neon project `koach` (`jolly-dust-41283872`), aws-us-east-1, Postgres 16 | Direct endpoint (not the pooler), 7-day restore history. |

## Database roles

- `koach_owner` owns database `koach` and runs migrations from an orb. It never
  reaches the Box.
- `koach_app` is the runtime login in the Box's `DATABASE_URL`: no superuser,
  create-role, create-db or bypass-RLS rights, no role memberships, and no
  `CREATE` on `public`. Default privileges set by `koach_owner` grant it
  `SELECT, INSERT, UPDATE, DELETE` on new tables and `USAGE, SELECT` on new
  sequences, so a migration only needs explicit SQL to *restrict* it further
  (for example `REVOKE UPDATE, DELETE ON audit_table FROM koach_app`).
- On Neon, `koach_app` can only read `alembic_version` and `audit_log`. Migration
  0001 revokes its writes on `audit_log`. The writes on `alembic_version` were
  revoked by hand after 0001 (2026-11-28), because Alembic creates that table
  before any migration runs.

Both URLs use `postgresql+asyncpg://…?ssl=verify-full`. asyncpg then needs
`PGSSLROOTCERT` (the Box and orbs use `/etc/ssl/certs/ca-certificates.crt`);
without it the error is `root certificate file ".../root.crt" does not exist`.
The engine uses `pool_pre_ping=True` because Neon closes idle connections.

## Box secrets

Set with `manage_amp` (topic `secrets`, scope `box`, box `mattjmcnaughton/apps`,
deployment `koach`). Changes apply on the next deploy.

- `DATABASE_URL`: the `koach_app` URL above. With `ENVIRONMENT=production`
  (`.amp/box.yaml`) Koach refuses to start unless it has `ssl=verify-full`, so a
  missing or wrong value fails the deploy's health checks instead of serving.
- `LOGFIRE_TOKEN`: a Logfire project write token. Without it Koach sends no
  telemetry.
- `OIDC_CLIENT_ID` and `OIDC_CLIENT_SECRET`: the Auth0 application `koach` in
  tenant `dev-evqkptxpc4td3ce4.us.auth0.com` (callback
  `https://koach.mattjmcnaughton.com/api/auth/callback`, logout URL
  `https://koach.mattjmcnaughton.com/sign-in`, Google or email and password).
  `OIDC_ISSUER` and `PUBLIC_ORIGIN` are plain values in `.amp/box.yaml`.
  Production refuses to start without these or with the development Keycloak
  values. A password user is refused as `unverified` until they confirm the
  address from Auth0's email. Koach identifies a User by issuer and subject,
  never by email, and Auth0 does not link accounts by itself: signing in with
  Google and with a password for the same address gives two separate Users.
  Each person should keep to one way of signing in.
- `SIGN_UP_ALLOWLIST`: the addresses that may become Users, separated by
  commas, compared case-insensitively. Production refuses to start when it is
  empty. Removing an address ends that User's access on the next deploy.
- `MODEL_KEY_ENCRYPTION_KEY`: the Fernet key that encrypts each User's model key
  (ADR 0007), from `python -c "from cryptography.fernet import Fernet;
  print(Fernet.generate_key().decode())"`. Production refuses to start without a
  valid one. Changing it makes every stored key unreadable: Users paste theirs
  again, and provisioned keys are revoked and provisioned again.
- `OPENROUTER_MANAGEMENT_KEY`: an OpenRouter management key, which provisions a
  key with a $10 monthly limit for each new User and revokes keys. Without it
  Koach provisions nothing and Users paste their own. Anyone who reads the Box's
  environment can mint keys with it, so keep the OpenRouter balance low and auto
  top-up off (ADR 0007).
- `VAPID_PRIVATE_KEY`: the Web Push key reminders are signed with (ADR 0018),
  a P-256 private key in base64url, from `uv run python -c "from
  koach.domain.push import new_private_key; print(new_private_key())"`. Koach
  refuses to start with a value that isn't one. Without it Koach sends no
  reminder and You › Reminders says Notifications aren't set up. Changing it
  invalidates every Device: each browser subscribes again on its next launch,
  so a reminder can be missed until the person opens Koach. Notification links
  use `PUBLIC_ORIGIN`.
- `GITHUB_REPORT_TOKEN`: the token Report files public issues with (ADR 0021),
  a fine-grained GitHub token for `mattjmcnaughton/koach` only, with
  Repository permissions › Issues set to Read and write and nothing else.
  Without it Report answers that reports aren't set up. Anyone who reads the
  Box's environment can open issues with it, so give it no other permission.

## Model keys

Each User's agent runs on their own OpenRouter key (ADR 0007). On the Box, from
`box-release` (see Running a command on the Box):

- `python -m koach.model_keys provision <email>`: a key with the default limit;
  `--limit-usd 1 --reset none` for a one-off allowance. Refused for a User who
  already has a key.
- `python -m koach.model_keys provision --missing`: a key for every User who has
  never had one. Sign-in does this for the User signing in; run it once after
  the release that adds model keys, because a Sign-in lasts 90 days.
- `python -m koach.model_keys revoke <email>`: deletes the key in OpenRouter and
  in Koach. Sign-in does not replace it.

The commands print JSON with the User's ID and the key's last four characters,
never the key.

## Running a command on the Box

The service user can't enter the release outside the service's systemd sandbox,
so run one-off commands as root, with the Box secrets from the deployment's
`environment` file and the plain `env` from `.amp/box.yaml`, and `-B` so root
writes no `__pycache__`:

```sh
amp boxes exec mattjmcnaughton/apps 'D=/home/user/deployments/<deployment-id>
R=$(readlink -f $D/current)/box-release
sudo env -C "$R" HOME=/tmp bash -c "set -a; . $D/environment
  PYTHONPATH=site PYTHONNOUSERSITE=1 PGSSLROOTCERT=/etc/ssl/certs/ca-certificates.crt
  ENVIRONMENT=production; set +a
  python/bin/python3 -B -m koach.model_keys provision --missing"'
```

Add the rest of `box.yaml`'s `env` when the command reads it.

## Telemetry

Traces go to Logfire, a named processor (constitution 5.4), only through
`src/koach/telemetry.py`. Logfire's own exporter is off; every span passes
Logfire's secret scrubbing and then Koach's scrubber, which:

- drops request attributes on every route: FastAPI argument values and errors,
  headers, query strings (also from URLs and the span message), client address
  and user agent;
- keeps SQL statements and drops their parameters;
- drops exception messages and span status text, keeping types and frames;
- drops conversation text from model traces: pydantic-ai's prompt, reply,
  instruction and tool payload attributes (constitution 8.2);
- replaces image parts anywhere else with `photo sent`.

A new span attribute that could carry personal data needs a rule there and a
case in `tests/unit/test_telemetry.py`.

## Cold starts

Neon suspends the compute when idle (`suspend_timeout_seconds: 0`, Neon's
default of 5 minutes), so the first request after a quiet spell waits for it to
wake and for the pre-ping. To measure it, check the endpoint is `idle` with the
Neon API (`GET /projects/jolly-dust-41283872/endpoints`), then time
`curl -w '%{time_total}' https://koach.mattjmcnaughton.com/readyz`.

| Date (UTC) | Neon state before | First `/readyz` | Next `/readyz` |
| ---------- | ----------------- | --------------- | -------------- |
| 2026-11-28 21:35 | idle | 200 in 1.02 s | 200 in 0.30 s, 0.26 s |
| 2026-11-28 (deploy of `e78f0c2`) | idle | 200 in 4.17 s, the first request after the release started | 200 in 0.29 s, 0.31 s |

## Adding a new person

People ask with Request access on the sign-in page. List the requests from a
trusted terminal, such as on the Box (one JSON line each, oldest first; the
emails stay out of logs):

```sh
python -m koach.access_requests
```

To let someone in, add their address to the `SIGN_UP_ALLOWLIST` secret and
redeploy. Their first sign-in creates their User and profile. `koach_app` can
only add requests; clear junk ones as `koach_owner`
(`DELETE FROM access_requests WHERE ...`).

## Releasing a change

Migrations must work with the code that is still running: add columns nullable
or with defaults, and remove or rename only after a release no longer uses them.

1. Push to `main` and wait for CI.
2. As `koach_owner` from an orb, note the UTC time as the restore point, then
   `uv run alembic upgrade head`. Run it only from a clean checkout of the
   `main` commit CI passed: `alembic upgrade head` applies every migration in
   the working tree, so from a ticket branch it applies migrations that have
   not passed the gate or CI.
3. `amp boxes deploy` (uses the saved target). uvicorn waits up to 30 seconds
   (`--timeout-graceful-shutdown`) for open reply streams; a reply still running
   then is saved as failed, and the person can send it again.
4. `curl https://koach.mattjmcnaughton.com/{healthz,readyz}`: both 200.
5. Sign in at <https://koach.mattjmcnaughton.com/sign-in>, reach Today, and sign
   out. The probes pass even when Auth0 or `SIGN_UP_ALLOWLIST` is wrong, and
   then nobody can reach any screen.

`/readyz` also returns 503 `schema behind` while the database is older than
`SCHEMA_REVISION` in `src/koach/routers/health.py`, the oldest migration the code
works with. A change whose code needs a new migration bumps it, so deploying that
code before migrating fails the health check instead of serving errors. A newer
schema is fine, so `/readyz` stays 200 between a migration and its deploy.

Migrations are forward-only: undo a bad one with a forward fix. Restoring the
Neon branch to the noted time is a last resort for a migration that damaged
data, because it also loses every write made since (ADR 0002).

## Credentials

The owner URL comes from the Neon API (`connection_uri` for `koach_owner`) with
`NEON_API_KEY`. If the `koach_app` password is lost, set a new one as the owner
(`ALTER ROLE koach_app PASSWORD …`), update the `DATABASE_URL` secret and
redeploy.
