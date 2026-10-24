# Host Postgres on Neon and keep no backups

**Status:** accepted (2026-10-23) · **Agreed with:** project owner
**Applies to:** R0 onward · **Constitution:** 5.4, 6.3, 6.5 · **PRD:** PRIV-3, NFR-7 (Cut), NFR-8, ACC-7

Koach needs a Postgres database that its Fly.io machines can reach, at a cost suited to
a few Users. Aleph already runs on Neon.

Koach's database runs on Neon, as aleph's does. It uses the pooled endpoint, a
`postgresql+asyncpg://` URL with `ssl=require`, and migrations run by Fly's
`release_command` with retries for cold starts. Koach keeps no backups. Neon's restore
history is the only other copy; it lasts up to 6 hours on the Free plan.

**Considered options**
- *Fly Managed Postgres:* rejected. Its smallest plan costs more a month than Koach
  needs.
- *A nightly encrypted `pg_dump` to object storage:* rejected for now. It adds a
  processor and a scheduled job that the owner judged unearned.
- *Neon's paid plans, for a longer restore window:* not chosen now. Moving up a plan
  needs no design change if it is wanted later.

**Consequences**
- Neon is a named processor (constitution 5.4).
- Losing the Neon project or account loses all data. This is an accepted risk.
- Migrations are forward-only, and the way back from a bad one is a forward fix
  (constitution 6.5).
- "Delete all my data" removes everything from the database at once. Its confirmation
  says that copies in Neon's restore history and in Logfire's model traces expire on
  those services' own schedules, with no earlier guarantee (ACC-7).
- A cold database adds latency to the first request after idle. The R0 TDD measures
  this against NFR-2's target.
- Integration tests and CI use local Postgres 16, not Neon.
