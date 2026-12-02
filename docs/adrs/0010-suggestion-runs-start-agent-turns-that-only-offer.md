# Suggestion runs start agent Turns that can only offer

**Status:** default (recommendation), awaiting Matt: proposed by the AI 2026-11-29, adopted by the Space as the default R2 builds to, and built in T51 (2026-11-29); the owner may veto it · **Builds on:**
ADR 0004, ADR 0007, ADR 0008, ADR 0009
**Applies to:** R2 onward (R4's daily review reuses it) · **Constitution:** 1.9, 2.1, 3.4 · **PRD:** AGT-15, AGT-16, AGT-18, PLAN-9, AGT-20 · **TDD:** [R2](../technical/tdd-r2.md) 7, D27

In R1 the built-in agent runs only when the person writes to it. R2's progression
suggestion follows a recorded strength session in a Turn of its own (AGT-15,
AGT-18); T85 adds a run timed against planned pace ranges that a rule fits,
whose suggestion offers new paces. R4's daily review runs on a schedule. Both are agent work with no
person's Turn behind them, so nothing the person said can authorize a write
(constitution 2.1, ADR 0008).

**Decision.**
- **A run is a row, claimed once.** `suggestion_runs` holds each run with a
  status: waiting, running, done, failed or skipped. A unique index allows one
  progression run per training session (R4 adds one daily review per User and
  date), so a retried trigger or two machines start it once (constitution 3.4).
- **It runs as an agent Turn of kind `suggestion`,** started by the server after
  the triggering write commits, after a reply ends, or at startup. R1's index of
  one running reply per User keeps it from running beside the person's reply.
- **It can only offer.** Its agent definition has read tools and `offer_changes`
  only, and the write wrapper drafts any write in a suggestion Turn whatever the
  agent mode, so the rule holds on the server. Read only skips the run. A write
  dated on an off day is refused.
- **Quiet when there is nothing to say.** A run that offers nothing leaves a
  hidden Turn; one that fails shows as failed and is not retried on its own
  (constitution 1.9).
- **It spends the User's model key** (ADR 0007). R2 gives it no budget of its
  own; R4 adds the daily review's.

**Considered options**
- *A suggestion inside the reply that recorded the session:* rejected. AGT-18 gives
  a suggestion its own Turn, and a session recorded from Today has no reply.
- *A job queue or worker process:* rejected for R2 (constitution 7.5). Runs are
  few, started in process, and claimed through Postgres; R4's hourly job inserts
  rows the same runner starts.
- *Retrying failed runs automatically:* rejected. A missed suggestion costs
  little, and a retry loop spends the person's key unseen.

**Consequences**
- `turns` gains `kind` and `hidden`.
- A run lost to a crash reads failed after the whole-reply timeout, as a reply
  does (ADR 0004).
- R4 adds a `daily_review` kind, its claim index, the scheduled job and its budget,
  and reuses the runner and the offer-only agent.
