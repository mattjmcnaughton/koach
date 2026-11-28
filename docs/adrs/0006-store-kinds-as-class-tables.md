# Store entry kinds and plan item kinds as class tables

**Status:** accepted (2026-10-23) · **Agreed with:** project owner
**Applies to:** R1 onward · **Constitution:** 1.1, 1.2, 1.6, 3.4, 6.2 · **PRD:** LOG-1, LOG-4, LOG-5, FOOD-1, FOOD-2, TRN-5, PLAN-1, PLAN-2

The log holds six entry kinds: training session, meal, drink, measurement, reflection
and moment. Plans hold four plan item kinds: planned workout, planned meal, planned
moment and planned rest. Each family shares identity, dates, source and soft delete.
The kinds differ in structure, and some nest: a meal has portions, and a training
session has recorded sets.

Koach stores each family as a **class table**. A shared parent table (`entries`,
`plan_items`) holds what every kind has, and one child table per kind holds what only
that kind has, keyed by the parent's ID. Nested parts get their own tables, such as
`portions` and `recorded_sets`. An outcome links to an entry through a real foreign
key on `entries`.

The general rule for Koach's schema:

> Shared identity in one table, typed columns where rules or sums live, JSON only for
> snapshots read back whole.

So nutrients, quantities, ratings, reps and loads are typed, nullable columns:
- exact decimals in metric units (constitution 6.2);
- absent rather than zero when unknown (constitution 1.1).

JSON is kept for records read back whole, such as the audit log's before and after,
and the writes in R2's offers.

**Considered options**
- *Single table with every kind's columns:* rejected. Most columns are empty on any
  row, and rules like "calories only on meals" are weak.
- *One table per kind, with no parent:* rejected. The log becomes a six-way union, and
  "the entry that fulfilled this plan item" cannot be a foreign key.
- *Shared columns plus a JSON payload per kind:* rejected. The database cannot check or
  easily sum the details, and estimate marks become loosely shaped.
- *Entity, attribute, value rows:* rejected for the same reasons, more strongly.

**Consequences**
- Reading an entry in full joins its kind's table. Repositories hide the join.
- Database rules can be exact, such as one steps total per day (LOG-5), ratings from 1
  to 5 (LOG-6), and a check that a planned workout's child row exists.
- Each child table needs its own audit trigger and is soft-deleted with its parent
  (ADR 0005).
- A new kind, or a new field such as a ninth nutrient, is an ordinary additive
  migration (constitution 6.5).
- Whether a planned workout's set targets are rows or a JSON snapshot is decided in
  the R1 TDD. The rule above favours rows, because percentage loads are resolved from
  them.
