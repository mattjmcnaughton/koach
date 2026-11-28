# One write path: trigger-written audit log, soft delete, repeat-safe writes

**Status:** accepted (2026-10-23) · **Agreed with:** project owner
**Applies to:** R0 onward · **Constitution:** 1.4, 3.4, 5.1, 6.3, 6.4 · **PRD:** LOG-2, PRIV-8, LOG-1, LOG-5, ACC-7

Several interfaces write: the web app, the built-in agent, and later MCP and a scheduled
job. Agents retry tool calls, phones retry on bad connections, and two machines run
at once during a deploy. Every saved write must be in the audit log, retries must
never write twice, and rules such as one day total per day must hold under concurrent
writes. R1 is built in parallel tickets, so these rules must hold even when a ticket
forgets them.

**One unit of work.** Each service operation is one transaction. Repositories never
commit. At the start, the service records who is acting with `SET LOCAL`:
- the User;
- the source (person, agent or device) and the agent's ID, both taken from the
  credential, never from the request (constitution 1.4);
- the interface (web, agent or mcp);
- the request ID.

**The audit log is written by Postgres.** A trigger on every User-data table appends
a row to `audit_log` for each insert, update and delete, with the row before and
after as JSON, the actor settings, the transaction ID and the time. The trigger
rejects any write made without an actor, so no path can write unaudited. Another
trigger rejects updating or deleting audit rows, except inside "Delete all my data",
which sets its own guarded marker. A unit test fails the build if a User-data table
has no audit trigger.

**Soft delete.** Every User-owned row has `deleted_at`. Repositories exclude deleted
rows by default, so they drop out of every view, total and agent read. Unique indexes
are partial (`WHERE deleted_at IS NULL`). "Delete all my data" deletes the User row,
and `ON DELETE CASCADE` removes everything, including the audit log.

**Repeat-safe writes, last write wins.** There is no idempotency-key table and no
row version:
- a create carries a client-chosen UUID, so repeating it returns the original, and
  reusing that UUID with different input is a conflict;
- setting an outcome, a day total or a check-in answer again sets the same value;
- deleting again changes nothing.

When two writes edit the same thing, the later one wins, and the audit log keeps
both.

**Concurrent rules are database constraints.** One current season per User, one day
total per kind per date, one check-in per habit and period, one current outcome
per plan item, and one off day per date are partial unique indexes. The service turns
a violation into a conflict response.

**Considered options**
- *Services write audit rows:* rejected. A forgotten call leaves a silent gap, and
  parallel tickets make that likely.
- *Services write, triggers only check:* rejected. Two mechanisms to keep in step.
- *An idempotency-key table plus row versions with stale-write rejection:* rejected by
  the owner as more than Koach needs (constitution 3.4, amended 2026-10-23).
- *Hard deletes:* rejected by constitution 6.3.

**Consequences**
- Audit rows are per table row. One operation is read back by grouping on its
  transaction ID. That is acceptable because the audit log is internal and never
  shown.
- Every new User-data table needs its trigger, soft-delete column and User foreign
  key. The R0 TDD provides a migration helper and the test that checks them.
- Each R1 write operation states in the TDD how it is repeat-safe, and has a test
  that repeats it.
- A lost concurrent edit is recoverable only from the audit log, by hand.
