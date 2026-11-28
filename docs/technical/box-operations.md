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

Both URLs use `postgresql+asyncpg://…?ssl=verify-full`. asyncpg then needs
`PGSSLROOTCERT` (the Box and orbs use `/etc/ssl/certs/ca-certificates.crt`);
without it the error is `root certificate file ".../root.crt" does not exist`.
The engine uses `pool_pre_ping=True` because Neon closes idle connections.

## Box secrets

Set with `manage_amp` (topic `secrets`, scope `box`, box `mattjmcnaughton/apps`,
deployment `koach`). Changes apply on the next deploy.

- `DATABASE_URL`: the `koach_app` URL above.

## Releasing a change

Migrations must work with the code that is still running: add columns nullable
or with defaults, and remove or rename only after a release no longer uses them.

1. Push to `main` and wait for CI.
2. As `koach_owner` from an orb, note the UTC time as the restore point, then
   `uv run alembic upgrade head`.
3. `amp boxes deploy` (uses the saved target).
4. `curl https://koach.mattjmcnaughton.com/{healthz,readyz}`: both 200.

Migrations are forward-only: undo a bad one with a forward fix. Restoring the
Neon branch to the noted time is a last resort for a migration that damaged
data, because it also loses every write made since (ADR 0002).

## Credentials

The owner URL comes from the Neon API (`connection_uri` for `koach_owner`) with
`NEON_API_KEY`. If the `koach_app` password is lost, set a new one as the owner
(`ALTER ROLE koach_app PASSWORD …`), update the `DATABASE_URL` secret and
redeploy.
