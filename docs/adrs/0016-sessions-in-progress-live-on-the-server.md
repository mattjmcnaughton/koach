# Sessions in progress live on the server

**Status:** accepted (2026-12-02), with the core refactor plan Matt approved · **Builds on:** ADR 0005, ADR 0006, ADR 0008, ADR 0015
**Applies to:** T74 onward · **Constitution:** 1.1, 1.7, 3.4 · **Plan:** core refactor 1.4, T74

Matt wants to record a workout as he does it, from the UI. A live workout must
survive a reload, a second device and a lost reply, and must not change his
numbers before he says it's done.

**Decision.**
- **A live workout is a training session in progress:** `training_sessions`
  gains `started_at` and `finished_at`; a null `finished_at` means in
  progress. Old rows are backfilled as finished, and `finished_at` defaults to
  `now()`, so every session recorded after the fact is finished when written.
  At most one is in progress per person (a partial unique index); starts are
  serialized per person.
- **Each tick saves** under the client's own set ID (`PUT .../sets/{set_id}`),
  so a retry or a second tick records once and a new value edits the row in
  place. `recorded_sets` keeps meaning "happened": **pre-filled values are
  never stored**, only derived from the plan on read.
- **Every reader of the log excludes a session in progress** — the log list,
  the agent's reads, habit counts, personal records and e1RM, goal readings and
  best time — until Finish. Suggestion runs queue on Finish, not on start.
- **Finish** writes, in one transaction, the end time, the plan item's
  outcome, the goals it counts toward (the defaults unless chosen) and the
  progression suggestion.
- **`started_from_plan_item_id`** remembers the plan item a live workout
  started from, because its outcome waits for Finish. Once finished, the
  outcome stays the only link from plan to session (ADR 0015).
- Every operation has its tool (`start_workout`, `start_unplanned_workout`,
  `read_workout_in_progress`, `record_set`, `remove_set`, `finish_workout`),
  ADR 0008.

**Considered options**
- *Keep the workout in the browser and record it on Finish:* rejected. Matt
  switches devices and a tab can be killed mid-workout; the plan says it lives
  on the server.
- *Write the outcome at start:* rejected. Today and the weekly review would
  call a half-done workout done.
- *A separate draft table:* rejected. It would duplicate sessions and sets,
  and Finish would have to copy them.

**Consequences**
- Migration 0034 is expand only (with the backfill); the release before it
  keeps recording finished sessions through the default.
- koach_app may now update `training_sessions.finished_at` and a recorded
  set's values; the audit log keeps every before and after.
- A rest timer is in the app only: an iPhone web app can't schedule a local
  notification. T79's push could end a rest later.
