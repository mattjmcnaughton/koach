# Sessions link to the goals they served, with one focus

**Status:** accepted (2026-12-02), with the core refactor plan Matt approved · **Builds on:** ADR 0005, ADR 0006, ADR 0008
**Applies to:** T72 onward · **Constitution:** 1.1, 1.7, 3.4 · **Plan:** core refactor 1.2, T72

The weekly review (T77) asks which goals each session served and which goals
nothing served. Until now a session named no goal: the only link from a plan to
a session was its outcome, and a goal's number is read from the whole log.

**Decision.**
- **`entry_goals (entry_id, goal_id, is_focus, source)`** links an entry to the
  goals it served, with at most one focus (a partial unique index). It is
  generic over entries, so a meal can serve a protein goal later. `source` is
  `plan`, `inferred`, `person` or `agent`. Rows are never updated but to
  soft-delete them, so each keeps who made it.
- **`entries.goal_links`** is `undecided` (the default, and every older entry),
  `linked`, or `none`, the person's explicit No goal. Unknown is never no.
- **Templates and planned workouts** name a `focus_goal_id` and the goals they
  count toward (`template_goals`, `planned_workout_goals`). Planning copies the
  template's, as it copies set targets, so a later template edit leaves the
  plan alone.
- **Defaults on record, once:** the fulfilled plan's goals and focus, plus
  achievement goals the session can move (a personal-record goal whose exercise
  has a working set in it; a best-time goal a timed run at least that long
  could time), among goals started by the session's date and not removed. A
  plan the session replaced lends it no goals. **State goals are never
  linked automatically**, the plan's included, because a session never moves a
  held number by itself. Edits never relink.
- **A goal's number never depends on a link.** Best and gap are read live from
  the log (T71); links only say what a session was for.
- `PUT /api/entries/{id}/goals` replaces an entry's links and has the
  `set_entry_goals` tool (ADR 0008).

**Considered options**
- *Infer on read, store nothing:* rejected. The person's and the agent's
  answers, and No goal, must be stored, and the review must not change when a
  goal is added later.
- *A `planned_workout_id` on the session:* rejected in the plan; the outcome
  stays the only link from plan to session.

**Consequences**
- Migration 0032 is expand only and backfills nothing; T76 links Matt's
  recent sessions as `inferred` through the service.
- Finish's Counts toward chips (T73/T74) and the weekly review (T77) read
  these links.
