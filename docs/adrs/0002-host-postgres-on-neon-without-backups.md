# Host Postgres on Neon and keep no backups

**Status:** accepted (2026-10-23), revised 2026-11-28 for the Amp Box · **Agreed with:** project owner
**Applies to:** R0 onward · **Constitution:** 5.4, 6.3, 6.5 · **PRD:** PRIV-3, NFR-7 (Cut), NFR-8, ACC-7

Koach needs a Postgres database that its server can reach, at a cost suited to a few
Users. Aleph and accanto already run on Neon. Koach runs on the Amp Box
`mattjmcnaughton/apps` as deployment `koach`, at https://koach.mattjmcnaughton.com
([Box operations](../technical/box-operations.md)); the owner moved it there from the
Fly.io hosting first planned.

Koach's database runs on Neon, project `koach`, as accanto's does:
- **Direct endpoint, not the pooler**, following accanto, whose reason is that
  Neon's PgBouncer pooler can break asyncpg's prepared statements. Koach has not
  tested the pooler itself.
- **`postgresql+asyncpg://…?ssl=verify-full`**, with `PGSSLROOTCERT` pointing at the
  system bundle, so the client checks Neon's certificate and host name.
- **`pool_pre_ping=True`**, because Neon closes idle connections.
- **Two roles.** `koach_owner` owns the database and runs migrations from an orb; it
  never reaches the Box. `koach_app` is the only credential on the Box: no
  superuser, role or database rights and no `CREATE`, with default privileges for
  reading and writing the owner's new tables. A migration restricts it further
  where a rule needs it, such as the audit log (ADR 0005).
- **Migrations before the deploy.** The owner runs `alembic upgrade head` as
  `koach_owner`, noting the UTC time first, and then deploys. A migration must work
  with the release still running: add columns nullable or with defaults, and remove
  or rename only once no release uses them.

Koach keeps no backups. Neon's restore history is the only other copy; it is kept
for 7 days.

**Considered options**
- *Fly Managed Postgres:* rejected. Its smallest plan costs more a month than Koach
  needs, and Koach no longer runs on Fly.
- *Neon's pooled endpoint with `ssl=require`, as first decided:* replaced. The pooler
  for the reason above, and `require` because it does not verify the server.
- *Running migrations from the Box:* rejected. It would put the owner credential
  on the Box.
- *A nightly encrypted `pg_dump` to object storage:* rejected for now. It adds a
  processor and a scheduled job that the owner judged unearned.
- *Neon's paid plans, for a longer restore window:* not chosen now. Moving up a plan
  needs no design change if it is wanted later.

**Consequences**
- Neon is a named processor (constitution 5.4).
- Losing the Neon project or account loses all data. This is an accepted risk.
- Migrations are forward-only, and the way back from a bad one is a forward fix
  (constitution 6.5). Restoring the Neon branch to the time noted before the
  migration is a last resort for a migration that damaged data, because it also
  loses every write made since.
- "Delete all my data" removes everything from the database at once. Its confirmation
  says that copies in Neon's restore history and in Logfire's model traces expire on
  those services' own schedules, with no earlier guarantee (ACC-7).
- Integration tests and CI use local Postgres 16, not Neon. A test checks that
  production configuration refuses a database URL without `ssl=verify-full`.
- The first request after the database idles waits for Neon to wake and for the
  pre-ping. The R0 TDD measures this against NFR-2's target.
