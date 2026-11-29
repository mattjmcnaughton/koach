# TDD: R0 Foundation and R1 Daily driver

Status: ready to build, 2026-11-28; agent parity and Instructions and skills added
2026-11-29 (D22, ADR 0008). Written with the project owner. Decisions D1
to D22 and the earlier C and U decisions are settled; D7 to D13 were decided under
the owner's delegation and reviewed by Claude Fable. Section 12 is the ticket list.
Where a section leaves detail to a ticket, the ticket settles it within the rules
here and records it in its pull request. Nothing marked **Open** is decided in code
(constitution 7.3).

Builds on the [PRD](../product/prd.md), [CONTEXT.md](../../CONTEXT.md), the
[constitution](../constitution.md) and ADRs [0001](../adrs/0001-sign-in-with-oidc-and-revocable-sign-ins.md)
to [0008](../adrs/0008-agents-can-do-what-the-api-does.md), and
[Box operations](box-operations.md) for production. The earlier R0 and R1
decisions list is folded into *Earlier decisions* at the end.

## 1. Scope

- **R0:** ACC-1, ACC-2 (without API keys or OAuth), ACC-8, PLAT-1 to PLAT-3,
  PLAT-8, PLAT-10, UI-1, LOG-2, PRIV-1 to PRIV-3, PRIV-7, PRIV-8, NFR-4, NFR-6,
  NFR-8, constitution 3.4 and 4.4, and the profile's time zone and units (D8).
- **R1:** ACC-3 (units and time zone), ACC-4, ACC-7, SEA-1 to SEA-8, LOG-1,
  LOG-3 to LOG-5, LOG-8, FOOD-1 to FOOD-5, PLAN-1 to PLAN-7, PLAN-11, TRN-1 to
  TRN-6, TRN-8, UI-2 to UI-13, AGT-1 to AGT-11, AGT-13 (suggesting in the reply),
  AGT-20 (Read only and Apply directly, D20), AGT-21 to AGT-24 (agent parity,
  Instructions and skills, D22), PLAT-4 to PLAT-6
  with API keys (D15), PRIV-4, PRIV-5, NFR-1 to NFR-3, NFR-5.
- **R2, not here:** reflections (LOG-6), the four extra nutrients (FOOD-2), off
  days (PLAN-8, PLAN-9), percentage loads and training max (TRN-7, TRN-7a), the
  rest of the profile and the calorie calculations (ACC-3, ACC-5) (D14, D16). The
  schema below marks what R2 adds; each is an additive migration.
- **Cut:** moments and planned meals (D14).
- **Not here:** offers and Ask first (D19), programs, progression, suggestions, MCP
  OAuth, the daily review, Notifications and pause. Section 11 lists what R0 and R1 must
  leave room for.

## 2. Domain rules touched

Constitution 7.3. Each rule, where this document designs it, and the ticket whose
proof tests it. Expected values in the worked examples are worked out by hand.

| Rule | Designed in | Proved by |
|---|---|---|
| 1.1 Unknown is absent, never zero | 5.3, 7.1 step 5, 7.2 | T11, T17, T18 |
| 1.2 Recording never rewrites the plan | 5.5 | T15 |
| 1.3 Planned rest is stored explicitly | 5.5 | T15 |
| 1.4 One source, set by the server | 4.2, ADR 0005 | T03, T11 |
| 1.5 Estimates stay marked | 5.3 (D10), 5.4 | T11, T12 |
| 1.6 Derived values are derived | 7, 7.1, 7.2 | T13, T17, T18 |
| 1.7 History is preserved | 5.2 (D2), 5.6 (D3) | T14, T16 |
| 1.8 Recording asks for the least | 5.3, 5.6 | T11, T13 |
| 1.9 Failures are explicit | 5.7, 9 | T19, T22 to T26 |
| 3.4 Retries are safe; concurrent rules hold | 4.2, each table's notes | T03 and every write ticket |
| 4.1 Agents do what the API does, as the mode allows | 8 (D20, D22), 8b | T19, T28, T29, T30 |
| 4.2, 4.3 Tool calls visible; output validated and rendered safely | 5.7, 8a, 9 | T01, T19, T26 |
| 6.1 to 6.4 Local dates, metric, soft delete, audit log | 4.2, 9 (D9) | T03, T10 |
| Terms: Measure, Period, Habit target, Target direction | 5.2, 7.1 | T16, T17 |
| Terms: Outcome, Fulfil | 5.5, 8 (D6) | T15, T20 |
| Terms: Estimate, Estimated one-rep max, Personal record | 5.3, 7 | T11, T13 |
| Terms: Reach goal, Keep goal, Goal value, End date | 5.2, 7.2 | T16, T18 |
| Terms: Agent mode, Offer | 8, 11 | T19 (offers are R2) |

Off day and Training max are R2 (D16); section 11 says what R1 leaves for them.

## 3. Architecture

Settled by U1 to U3 and ADR 0003:

```
routers ──▶ services ──▶ repositories ──▶ models
              │   ▲
              ▼   │ (tools call one service operation each)
           domain/   agents/
   (pure rules; import nothing above them; checked by a subprocess import test)
```

- `src/koach/domain/`: pure rules and calculations (habit progress, calories,
  estimated one-rep max, percentage loads, personal records, dates and periods,
  unit conversion).
- `src/koach/agents/`: agent definitions, no model bound.
- One service operation is one transaction, including its audit rows (U3).

## 4. R0 foundation

Each subsection names what is settled and what its ticket settles.

### 4.1 Sign-in and Users (T04)
Settled by ADR 0001, C0 to C2 and C8. T04 settles the `users` columns beyond issuer,
subject and email, the request dependency that loads the User and checks the
allowlist on every request, Sign out and Sign out everywhere, the `Origin` check,
and the production configuration refusals. `users` itself is created in T03, so
the write path has a real User to test against.

### 4.2 The write path (T03)
Settled by ADR 0005 and U3, U7, U11 and U14. T03 settles:
- the actor settings set with `SET LOCAL` (User, source, agent ID, interface,
  request ID);
- the audit trigger, its guard and the guarded marker for Delete all my data;
- `REVOKE UPDATE, DELETE ON audit_log FROM koach_app` in the same migration
  ([Box operations](box-operations.md));
- the migration helper every later User-data table uses;
- the unit test that every User-data table has its trigger, `deleted_at` and User
  foreign key;
- the conflict response for a reused client ID or a unique-index violation.

### 4.3 API conventions (T02)
U13 and U19. T02 settles the error envelope, request IDs, 404 for another User's
identifiers, the committed `docs/openapi.json` and its drift test, and the frontend
types generated from it (D9).

### 4.4 Model seam (T05)
ADR 0003 and U5. T05 settles `services/models.py`, the role allowlist, and the
stub model with its scripted replies, which later tickets use to drive the agent
in tests.

### 4.5 App shell (T01)
PLAT-1, PLAT-2, PLAT-8, UI-1 and U16. The manifest and icons are on `main`. T01
adds the four tabs, safe areas, the design tokens and fonts from
`docs/product/design.md`, and the one component that renders free text and model
output (constitution 4.3).

### 4.6 Hosting and deploys (T06, D21)
Koach runs on the Amp Box `mattjmcnaughton/apps` as deployment `koach`, at
https://koach.mattjmcnaughton.com. [Box operations](box-operations.md) is the
runbook; this section states what the build relies on.
- **Database (ADR 0002).** Neon's direct endpoint, `ssl=verify-full` with
  `PGSSLROOTCERT`, `pool_pre_ping=True`. The Box holds only `koach_app`'s URL.
  Production configuration refuses a database URL without `ssl=verify-full`.
- **Migrations (U6).** Alembic, hand-numbered and forward-only. The owner runs
  `alembic upgrade head` as `koach_owner` from an orb before deploying, noting the
  UTC time first. Each migration works with the release still running
  (constitution 6.5). The Box never migrates.
- **Deploys (C9).** After CI is green on `main`, `amp boxes deploy` with the saved
  target, then `/healthz` and `/readyz` must both return 200. The Box restarts its
  one service in place, which has been observed to take about 1.5 s. Releases may
  therefore not overlap, but constitution 3.4's constraints still matter: retries
  and concurrent requests race the same way.
- **Secrets (constitution 5.5).** Box deployment secrets, applied on the next
  deploy: `DATABASE_URL`, and from T04 `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET` and
  `SIGN_UP_ALLOWLIST`, from T06 `LOGFIRE_TOKEN`, and from T19a
  `MODEL_KEY_ENCRYPTION_KEY` and `OPENROUTER_MANAGEMENT_KEY`. There is no
  `OPENROUTER_API_KEY`: each User's model calls run on their own model key
  (ADR 0007).
  `OIDC_ISSUER` is plain configuration. Each ticket that adds one adds it to the
  runbook's list.
- **Telemetry (U12).** Logfire, with request attributes dropped on every route, SQL
  without parameters, exceptions without their messages, no conversation text in
  model traces, and image parts replaced by a marker before export.
- **Cold starts (NFR-2).** T06 measures the first request after Neon has idled and
  records it in the runbook.

## 5. R1 data model

One subsection per family. Each lists its tables, columns (nullable unless
stated), constraints, and how each write is repeat-safe.

### 5.1 Profile and body weight

**Before the person fills in a profile (D8, NFR-5, constitution 6.1).** The
`profiles` table ships in R0 with only `time_zone` and `units`, both `not null`,
because "today" and every period need them. R1 adds the other columns, nullable, in
an additive migration. The sign-in page sends the browser's IANA time zone and
language with the request that starts sign-in. The server keeps them in the
short-lived sign-in state, next to the OIDC nonce. **Every** callback that finds the
User without a profile creates one in the same transaction. That covers a new User,
the owner's User created in R0, and a User created by the old release during a
deploy:
- `time_zone`: the browser's zone. A zone `zoneinfo` does not know refuses the
  sign-in start with an error the sign-in page shows. Supported browsers (NFR-6)
  always report a valid one. There is no silent fallback, because a wrong zone
  misdates every entry. The app refuses to start if `zoneinfo` cannot load its
  data.
- `units`: `us` (lb, in, mi, fl oz) for a language tagged with the region US,
  otherwise `metric`.

The person can change both in You at any time. Changing the time zone never moves
existing entries. Seeded exercises take their first unit from `units` (D4). Each
exercise's unit is its own after that and can be changed in the library; changing
the profile's units leaves exercises alone.

Two first sign-ins at once, such as from two tabs, race on `unique (issuer,
subject)` on `users`. The one that loses reads the winner's row.

### 5.2 Seasons, goals, systems and habits

**Goals, systems and habits (D17, SEA-2, SEA-2a, SEA-3).**

```sql
goals   (id, user_id, season_id not null, title text not null, identity text,
         position int not null, started_on date not null, ended_on date,
         kind, end_date, reads, ...)  -- goal kinds and readings below (D18)
systems (id, user_id, goal_id not null, title text not null, when_where text,
         position int not null, started_on date not null, ended_on date)
habits  (id, user_id, system_id not null, title text not null, cue text,
         position int not null, started_on date not null, ended_on date,
         period, measure, matcher, ...)   -- measure and matcher below (D1)
```

- Adding a goal is one operation that creates the goal and its first system in
  one transaction, with a client-chosen ID for each, so a goal never exists
  without a system and a retry returns both (constitution 3.4). A goal's last
  live system cannot be removed on its own; the person removes the goal instead.
- A habit moves to another system of the same goal by changing `system_id`, which
  keeps its history and targets.
- Check-ins, habit targets and progress belong to habits. A goal's status (7.2) is
  its own calculation; systems add none. Systems are a grouping with words.
- The recent record (SEA-11) is the same progress function (7.1) run over the last
  7 days or 4 weeks, reduced to one mark per period: reached, recorded but not
  reached, not recorded, off. It is computed on read, and nothing counts a streak.

**Starting and ending (D2, SEA-2b).** Goals, systems and habits have `started_on
date not null` and `ended_on date`. Removing one sets `ended_on` to today; removing
a goal or system ends everything under it on the same date. Nothing is hard-deleted, and entries are never
touched. A period shows a habit when the period's last day is on or after
`started_on` and before `ended_on`:
- a day habit removed on Wednesday shows through Tuesday;
- a week habit removed on Wednesday shows through last week;
- a habit created and removed on the same day shows nowhere, so R1 needs no
  separate delete;
- a week habit added on Wednesday shows from this week, counting entries since
  Monday.

Removing something already ended changes nothing and keeps the earlier date, so a
repeat is safe. Bringing an ended habit back is not in R1; the person adds it
again.

**Goal kinds, readings and goal values (D18, SEA-2 to SEA-2g).**

```sql
goals (
  ...,
  kind           text not null,     -- 'reach' | 'keep'
  end_date       date,              -- reach: the date to reach it by; keep: the window's last day
  reads          text not null,     -- 'personal_record' | 'body_weight' | 'goal_values'
  exercise_id    uuid,              -- personal_record only; an exercise measured by reps
  reps           int,               -- personal_record only, >= 1
  unit           text,              -- goal_values only: the person's label, such as 'min' or 'cm'
  direction      text not null,     -- 'at_least' | 'at_most' | 'between' ('between' keep only)
  threshold      numeric not null,  -- kg for personal_record and body_weight; in unit for goal_values
  threshold_high numeric            -- 'between' only
)
goal_values (
  id, user_id, goal_id uuid not null,
  on_date        date not null,
  value          numeric not null,
  source ..., created_at, updated_at, deleted_at
)
-- unique (goal_id, on_date) where deleted_at is null
```

- `end_date` is set, `ended_on` is not: `ended_on` is the day the person removed the
  goal (D2). `end_date`, when set, is on or after `started_on`.
- A `CHECK` allows only these combinations: `personal_record` only on reach goals,
  with `exercise_id`, `reps` and `direction = 'at_least'`; `goal_values` with a
  non-empty `unit`; `unit`, `exercise_id` and `reps` absent otherwise;
  `threshold_high` exactly when `direction = 'between'`, and greater than
  `threshold`; `between` only on keep goals.
- `kind`, `end_date` and every reading column are fixed once the goal is added
  (SEA-2f); the service refuses to change them, and the person removes the goal and
  adds another. Title and identity stay editable.
- Thresholds for body weight and loads are stored in metric exactly (constitution
  6.2), so a range entered in lb judges weigh-ins entered in lb exactly. A goal
  value is in the goal's own unit and is never converted.
- **Recording a goal value (SEA-2e)** is one operation and the tool
  `record_goal_value`, open to the person and, at the person's explicit request, to
  agents (constitution 4.1, the agent mode permitting, D20). It carries a
  client-chosen ID. A date holds one value per goal: recording on a date that has
  one replaces its value, as a day total does (LOG-5), and the audit log keeps the
  old one. Repeating it sets the same value. The service refuses a value for a goal
  that doesn't read goal values, for an ended goal, and for a date before the goal
  started or after today. Goal values are never estimates, so they carry no
  estimate marks; the agent records only a number the person states. Editing and
  deleting work as for entries; an agent may edit or delete any goal value, as the
  agent mode allows (D22).

**Making another season current (D11, SEA-1).** Goals belong to their
season, and systems and habits to their goal. Today, Week and Season show the current season's habits only.
Making another season current changes only which season that is: nothing is ended,
and no entry moves, because entries belong to the log, not to a season. Switching
back shows the earlier season's habits again, with progress worked out from the
log as always (constitution 1.6). Making the current season current again changes
nothing.

**Habit target history (D2, SEA-4).**

```sql
habit_targets (
  habit_id       uuid not null,
  effective_from date not null,
  value          numeric,         -- null: no target from this date (awareness only)
  direction      text,            -- 'at_least' | 'at_most' | 'about'; null when value is
  tolerance      numeric          -- 'about' only
)
-- unique (habit_id, effective_from) where deleted_at is null
```

Setting a target from a date writes that date's row, updating it if it exists, so
repeating the change sets the same value. A period is judged by the latest row on
or before the period's **last day**. Changing a week habit's target on Wednesday
"from today" therefore applies to this week, and earlier weeks keep theirs. For a
day habit, the first and last day are the same date.

**Measure and matcher (D1).**

They are typed columns on `habits`:

```sql
habits (
  ...,
  period           text not null,  -- 'day' | 'week'
  measure          text not null,  -- 'check_in' | 'count' | 'amount'
  matcher          text,           -- null for check-ins
  activity_type    text,           -- training only, optional
  nutrient         text,           -- nutrient only: calories | protein | carbs | fat (FOOD-2)
  food_label       text,           -- food label only: one of the five (FOOD-2)
  measurement_kind text            -- measurement only: steps | sleep
)
```

| Matcher | Parameter | Measure | Reads from |
|---|---|---|---|
| `training` | optional activity type | count | training sessions |
| `reflections` | — | count | reflections, from R2 (LOG-6) |
| `meals` | — | count | meals |
| `nutrient` | calories, protein, carbs or fat; R2 adds four more | amount | meals; for calories, drinks too |
| `food_label` | one of the five labels | amount | portions with the label, only in meals with portions (SEA-7) |
| `measurement` | steps or sleep | amount | the day's total (LOG-5) |

A `CHECK` constraint allows only these combinations: a check-in has no matcher, and
each matcher has exactly its own parameter set. Body weight is read by goals, not
habits (D18, 7.2).

### 5.3 Entries — ADR 0006

**Estimate marks (D10, constitution 1.5, LOG-3, AGT-11).** Each table that holds
values that can be estimated, such as meals, portions, drinks, measurements,
training sessions and usual-meal portions, has `estimated text[] not null default
'{}'`. It names the columns whose values are estimates, and a `CHECK` limits it to
that table's own column names. A typed column per mark would double the column
count, and JSON would be the loosely shaped mark ADR 0006 rejects. One pure domain
function decides the marks after a write:
- a write by the person clears the mark on each column the person sets, and leaves
  the others alone;
- a write by an agent marks each column the agent marks, and never clears a mark,
  even when it writes the same value or re-estimates it;
- a value set to absent loses its mark.

Unit tests cover a person's edit and an agent's edit of an estimated column.

### 5.4 Food: portions, food labels, usual meals

**Usual meals keep estimate marks (D5, FOOD-4, constitution 1.5).** A usual meal's
portions carry their own `estimated` marks. Saving a meal as a usual meal copies its
marks, and recording a usual meal copies them onto the new meal's portions. A
usual meal saved from the agent's photo estimate therefore stays ≈ wherever it is
used, until the person corrects a value in the meal or in the usual meal itself.
Usual meals the person entered or corrected by hand have no marks, which is what
FOOD-4 describes.

### 5.5 Plans, outcomes, planned rest, off days

**What one-tap Done records (D13, PLAN-4, PLAN-7, constitution 1.2).** Done records
the outcome *done* and, except for planned rest, an entry that fulfils the plan item
with only what the plan says for certain, in the same transaction:
- a planned workout: a training session of its activity type. Nothing else is
  copied: a workout target is not evidence of what was lifted (`CONTEXT.md`), so the
  sets stay empty until the person adds details;
- planned rest: the outcome only. Rest has no entry kind, so `outcomes.entry_id` is
  nullable and stays empty for it.

Done then offers "Add details" on the new entry. Pressing Done again sets the same
outcome and returns the same entry, because the entry's ID is the one the app chose
for the first tap. The person can change an outcome or clear it; clearing it makes
the plan item unrecorded and leaves any entry in the log.

### 5.6 Training: exercises, templates, set targets, training max

**Exercise library (D4, TRN-1, TRN-2, TRN-7a).** Each User has their own copy:

```sql
exercises (
  id, user_id not null,
  name            text not null,  -- unique per User, case-insensitive, among non-deleted
  load_convention text not null,  -- 'total' | 'per_hand' | 'bodyweight_plus'
  unit            text not null,  -- 'lb' | 'kg': how loads are entered and shown; stored in kg
  measured_by     text not null,  -- 'reps' | 'time' | 'distance'
  seed_key        text            -- set on seeded rows; unique per User
)
-- R2 (TRN-7a):
training_maxes (exercise_id, effective_from date, load_kg numeric not null)
-- unique (exercise_id, effective_from) where deleted_at is null
```

- The seed list below lives in code. It is copied into the User's library in the
  transaction that creates the User, so it is audited, and each seeded exercise
  takes its unit from the User's preferred units (D8).
- Renaming changes only `name`; history refers to the ID. A clashing name is a
  conflict.
- `seed_key` lets a later migration add seed exercises to existing Users without
  duplicates.
- Exercises cannot be removed in R1. Removal, if wanted later, hides an exercise
  from pickers and keeps its history.
- Activity types are a closed list: strength, ride, run, walk, ruck, other. Runs and
  rides are training sessions with duration and distance (TRN-5), not exercises.
- An exercise is measured by reps, time or distance. Set targets and recorded sets
  carry `duration_seconds` and `distance_m` beside reps. Load works as for any
  exercise. Distance is stored in metres and shown in the profile's preferred units.
  A `CHECK` cannot read another table, so the matching rule is a domain rule the
  service enforces:
  - a set target states the field its exercise is measured by;
  - a recorded set may leave every value unknown (constitution 1.1, 1.8), but refuses
    a field its exercise is not measured by;
  - a percentage load is refused on an exercise not measured by reps;
  - `measured_by` cannot change once the exercise has a set target or a recorded
    set.

Seed list (34). All are measured by reps except the last row:

| Group | Total | Per hand | Bodyweight plus added |
|---|---|---|---|
| Legs | Back squat, Front squat, Goblet squat, Deadlift, Romanian deadlift, Hip thrust, Leg press, Leg curl, Leg extension, Standing calf raise | Bulgarian split squat, Walking lunge | — |
| Push | Bench press, Overhead press, Triceps pushdown | Incline dumbbell press, Dumbbell shoulder press, Lateral raise | Push-up, Dip |
| Pull | Barbell row, Lat pulldown, Seated cable row, Face pull | Dumbbell row, Dumbbell curl | Pull-up, Chin-up |
| Core | Kettlebell swing | — | Hanging leg raise |
| Time or distance | Suitcase carry (distance) | Farmer's carry (distance) | Plank (time), Side plank (time) |

**Set targets (D3, TRN-3, TRN-4).** Templates and planned workouts share one shape:

```sql
workout_exercises (
  id, template_id, planned_workout_id,   -- exactly one is set (CHECK)
  position int not null, exercise_id not null
)
set_targets (
  workout_exercise_id not null, position int not null,
  set_type      text not null,       -- 'warm_up' | 'working'
  reps_min      int, reps_max int,   -- exact: min = max; range: min < max
  amrap         bool not null default false,
  duration_seconds int,              -- exercises measured by time
  distance_m    numeric,             -- exercises measured by distance
  load_kind     text,                -- 'absolute' (R1) | 'percent' (R2); null: no load stated
  load_kg       numeric,             -- absolute only, exact metric (U9)
  load_percent  numeric,             -- percent only
  rest_seconds  int
)
```

- Planning a workout copies the template's rows into new rows owned by the planned
  workout. Later template edits never touch them (constitution 1.7).
- From R2, a percentage load stores only the percentage. Domain code resolves the load on
  read from the training max that applied on the workout's date, or the estimated
  one-rep max (TRN-7), so no resolved load is stored.
- Editing a planned workout's targets sends its whole exercise and set list in one
  operation, which replaces the old rows. Repeating it gives the same result. Only
  unrecorded planned workouts can be edited (constitution 1.2).
- `CHECK` constraints: reps at least 1, `reps_min` at most `reps_max`, a percentage
  between 0 and 100, and load columns that match `load_kind`.
- Concurrent whole-list replacements cannot leave two lists. Positions are unique
  among non-deleted rows: `(template_id, position)` and `(planned_workout_id,
  position)` on `workout_exercises`, and `(workout_exercise_id, position)` on
  `set_targets`. The later of two overlapping saves gets a conflict, and its retry
  replaces the list again, so the later save still wins.
- Recorded sets do not link to set targets. The set form takes its defaults from the
  planned workout (TRN-5a), and personal records come only from recorded sets.
- Supersets, when they come, add a group column to `workout_exercises`.

### 5.7 Conversation: Turns and tool calls

**Storage (D7, ADR 0004, constitution 4.2).**

```sql
turns (
  id uuid,                -- client-chosen for the person's Turns
  user_id not null,
  author text not null,   -- 'person' | 'agent'
  agent_id text,          -- which agent, for agent Turns ('koach' in R1)
  reply_to uuid,          -- an agent Turn points to the person's Turn it answers
  text text,              -- the person's words, or the agent's reply written once when it ends
  photo_sent bool not null default false,   -- never the photo itself (AGT-6)
  status text not null,   -- 'running' | 'done' | 'failed'
  started_at timestamptz not null
)
-- unique (user_id) where status = 'running': one reply at a time per User
-- unique (reply_to) where status <> 'failed': at most one live reply per person's Turn

tool_calls (
  id, turn_id not null, position int not null,   -- unique (turn_id, position)
  tool text not null,
  arguments jsonb,        -- what was asked: references and options, never an image
  result jsonb,           -- references only: IDs, date spans, counts
  reply jsonb,            -- a successful read's reply to the model, capped; null for writes
  entry_id uuid,          -- the entry this call recorded, corrected, replaced or deleted
  usual_meal_id uuid,     -- the usual meal this call saved
  status text not null    -- 'done' | 'failed'
)
```

**What a later Turn's model sees.** A read keeps the reply it gave the model in
`reply`, capped at 16,000 characters of JSON, or 64,000 for `list_entries`, so a
typical week's entries replay whole: cut at 16,000, a week replayed as two days
and the model disowned weekly figures it had read. A longer one keeps the whole
entries of its longest list that fit, in order, and ends with
`left_out_of_replay`: how many were left out of the replay, all read in full in
that Turn, so figures taken from them then still stand. Cut mid-entry, the
replay read as half a log and the model disowned what it had read. A reply with
no list to shorten is cut with a marker saying the same. `history_for` replays it with the time it was read, labelled
"may be out of date", so the model neither takes an earlier read for an empty
one and disowns what it said from it, nor for today's data. Reads are never
re-run to build the history. A write keeps no reply: its references are what it
did. The reply stays in Postgres: telemetry keeps SQL statements without their
parameters (constitution 8.2), and Delete all my data's cascade removes it with
its tool call and its audit rows.

**Retention (PRIV-9).** Turns and tool calls are kept forever in R1: no job expires
them and they have no expiry column. They go only with the User, through Delete all
my data's cascade. The owner chose this on 2026-11-28 over a 30-day limit.

**Starting, resending and failing.**
- One reply at a time is the first partial unique index, so two machines cannot
  both start one (constitution 3.4). A second request while one runs is a conflict,
  returned before the stream starts.
- Resending a person's Turn with the same ID depends on its reply:
  - `done`: returns the saved Turns, and the agent does not run again;
  - `running`: a conflict, as above;
  - `failed`: starts a new agent Turn replying to the same person's Turn. The model
    is given the failed reply's saved tool calls, so it does not record again what
    the failed reply already recorded.
- A reply is `running` only while it runs. Shutdown marks in-flight replies
  `failed`. A Turn that is still `running` past the whole-reply timeout, after a
  hard crash, reads as failed everywhere, and the next request marks it `failed` in
  the transaction that starts the new reply. A dead reply is never shown as empty
  (constitution 1.9).
- The reply text is written once, when the reply ends. Writing each streamed piece
  would add an audit row per piece.

**Tool calls and links (constitution 4.2).**
- A tool call's row is written in the same transaction as the service operation
  it calls, so an entry and the record of the call that made it commit together or
  not at all. A call that fails writes its row as `failed` in its own transaction.
- The link lives on the tool call, not on the entry. One entry can be touched by
  several calls: recorded by one, corrected by a later one, or have its day total
  replaced (AGT-5). The entry's point in the conversation is its earliest call.
- An agent-created entry's ID is derived by the server from the agent Turn's ID and
  the call's position (UUIDv5). With `unique (turn_id, position)`, running the same
  call twice returns the original entry (constitution 3.4).
- `arguments` and `result` hold references, not copies of entry content. The
  conversation and the model's history re-read what they point to through services,
  so an entry deleted since shows as deleted and is never read back to the model
  (LOG-1).
- A clarifying question is a tool call holding the question and its options. The
  Turn ends there, and the answer is the next Turn (ADR 0004).
- Turns are never deleted in R1. Delete all my data removes them with the User.

**What the model sees (D7, PRIV-3).** The current Turn plus the conversation from
the last 24 hours, at most 10 Turns, with tool calls re-read as above. Older context
is read through tools.

## 6. Service operations and API

Each ticket adds its operations to `docs/api.md`, one table per family: operation,
method and path, who may call it (person, agent, browser only), and how it is
repeat-safe. The committed `docs/openapi.json` is the reference (U13), and a test
checks that every catalog tool names one operation in it (constitution 3.3). Rules
that hold everywhere:
- creates take a client-chosen UUID (constitution 3.4);
- writes accept JSON only and are checked for `Origin` when a browser sends them
  (ADR 0001);
- quantities travel as decimal strings with their unit going in, and in metric
  coming out (D9);
- browser-only operations, such as API keys, the agent mode and Delete all my data,
  the `PERSON_ONLY` list in 8,
  refuse any `Authorization` header and every agent credential.

## 7. Calculations

Domain code, computed on read (U15):
- habit progress (D1, below);
- goal status (D18, 7.2);
- maintenance calories and the suggested calorie target (ACC-5), from R2;
- estimated one-rep max (TRN-6), for exercises measured by reps only;
- percentage loads (TRN-7, TRN-7a), from R2, for exercises measured by reps only;
- personal records (TRN-8). Exercises measured by time or distance have two: the
  longest working set, and the heaviest load used for at least a given time or
  distance, such as "Farmer's carry: 32 kg per hand for 40 m". Warm-up sets and
  unknown values never count.

### 7.1 Habit progress

Progress for a habit and a period, worked out in this order:

1. From R2, a day habit on an off day reads **Off** and is not judged (PLAN-9).
2. A check-in reads the period's answer, or **not answered** (SEA-5).
3. Otherwise, take the User's entries whose local date is in the period, without
   deleted ones, and keep those the matcher accepts. Week habits include entries
   recorded on off days (PLAN-9).
4. A count is the number of those entries, 0 when there are none (SEA-6).
5. An amount is the sum of their known values:
   - **not recorded** ("—") when no value is known (SEA-6);
   - **estimated** (≈) when any value in the sum is an estimate (LOG-3);
   - **incomplete** when a matching entry lacks the value. This covers a portion
     without calories, a drink without calories, and a meal without portions in a
     food-label total. For a week amount on a day total (steps, sleep), it also
     covers each day so far without one, other than an off day. The known sum is
     shown, never a 0 for the gap (constitution 1.1). The habit detail and screen
     readers name the gap, such as "2 portions, 1 meal without portions". Section 9
     sets how it is shown.
6. The result is read against the habit target in force on the period's last
   day (constitution 1.7; D2).
7. An incomplete amount is judged only where the gap cannot change the verdict.
   Every summed value is zero or more, so the true total is at least the known sum:
   - at least: **reached** when the known sum reaches the target, otherwise in
     progress;
   - at most: **over** when the known sum is already over, otherwise in progress,
     never on target;
   - about: **over** when the known sum is already above the target plus its
     tolerance, otherwise in progress, never on target.

   An incomplete amount is never green unless it already meets an at-least target.
   Treating the gap as zero would read an unknown as on target (constitution 1.1).

A drink with no calories makes a calorie total incomplete. The built-in agent records
0 kcal, not as an estimate, for a drink that has none, such as water.

Worked examples:

| Habit | Recorded | Reads |
|---|---|---|
| Steps, day, at least 8,000 | one steps entry, 4,100 | 4,100 / 8,000, in progress |
| Steps, day, at least 8,000 | nothing | —, not recorded |
| Rides, week, at least 3 | 2 rides, 1 strength session | 2 / 3 |
| Rides, week, at least 3 | no training | 0 / 3 |
| Training, week, at least 4, any activity | 2 rides, 1 run, 1 strength session | 4 / 4, reached |
| Vegetables, day | one meal with portions, none labelled vegetable | 0 portions |
| Vegetables, day | 2 vegetable portions at lunch, a dinner without portions | 2+ portions, incomplete |
| Ultra-processed, day, at most 1 | 1 ultra-processed portion at lunch, a dinner without portions | 1+ / ≤1 portion, in progress, not "at the limit" |
| Ultra-processed, day, at most 1 | 2 ultra-processed portions at lunch, a dinner without portions | 2+ / ≤1 portion, over |
| Calories, day, about 2,200 ± 150 | lunch ≈ 650 by the agent, an 800 kcal dinner without portions | ≈ 1,450 / ~2,200, in progress |
| Calories, day, about 2,200 ± 150 | 2,100 kcal of meals, a beer with no calories | 2,100+ / ~2,200, in progress, not on target |
| Calories, day, about 2,200 ± 150 | 2,400 kcal of meals, a beer with no calories | 2,400+ / ~2,200, over |
| Steps, week, at least 56,000 | 60,000 over five days, two days with no steps entry | 60,000+ / 56,000, reached |

### 7.2 Goal status

A goal's status is computed on read as of today, or as of the day before
`ended_on` for an ended goal (D18, SEA-2c, SEA-2d, SEA-2g). Each goal reads a series
of dated values:
- `personal_record`: per day, the heaviest known load in a working set, not
  deleted, with known reps of at least `reps`; warm-up sets and unknown reps or
  loads are skipped;
- `body_weight`: per day, that day's latest body weight (LOG-5), marked ≈ when it is
  an estimate;
- `goal_values`: per day, the live goal value.

Only days on or after `started_on` count, and a day's value **meets** the goal when
it satisfies `direction` against `threshold` (and `threshold_high`).

**Reach goals.**
1. **Reached** on the earliest day whose value meets the goal. It stays reached
   while that value stands.
2. Otherwise **not yet**, showing the best value so far: the highest for
   `at_least`, the lowest for `at_most`; or "no sets", "no weigh-ins" or "no
   values".
3. Not reached and past `end_date`: **not reached by** `end_date`, with the best
   value. It can still be reached.

**Keep goals.** The window runs from `started_on` to `end_date`, or open-ended.
Weeks run Monday to Sunday in the profile's time zone, clipped to the window.
1. A week **held** when the value of its latest day with one meets the goal,
   **slipped** when it doesn't, and is **not recorded** with no value. A slip
   earlier in a week that ends held is not a slip.
2. While the window runs, the status is the latest day with a value in the 14 days
   ending on the as-of date: **holding** or **slipped**, with its value and date,
   or **not known**, with the last value's date if there is one. Season shows the
   window's last 8 week marks, during the window and after it.
3. After `end_date`: **kept** when at least one week was recorded and none
   slipped, **not kept** when any week slipped, **not known** when none was
   recorded, each with "N of M weeks recorded".

A status is marked ≈ when the value that decided it is an estimate. Status is
derived, never stored (constitution 1.6): deleting the set, weigh-in or goal value
that decided it changes it at once. Nothing counts how long a goal has held or how
long since it slipped (SEA-12); "N of M weeks recorded" counts recorded weeks, not
a run.

Worked examples, as of Sat 28 Nov 2026 unless stated, each goal started Mon 2 Nov.
Weeks: 2–8, 9–15, 16–22 and 23–29 Nov.

| Goal | Recorded | Reads |
|---|---|---|
| Deadlift 140 kg, ≥ 1 rep, end date 31 Jan | no deadlift sets since 2 Nov | not yet · no sets |
| Deadlift 140 kg | 132.5 × 3 on 9 Nov, 137.5 × 1 on 23 Nov | not yet · best 137.5 kg |
| Deadlift 140 kg | also 140 × 1 on 26 Nov, marked warm-up | not yet · best 137.5 kg |
| Deadlift 140 kg | also 142.5 kg on 26 Nov, reps not recorded | not yet · best 137.5 kg |
| Deadlift 140 kg | 140 × 1 working set on 26 Nov | reached 26 Nov |
| Deadlift 140 kg | 310 lb × 1 on 26 Nov (140.6136 kg exactly) | reached 26 Nov |
| Deadlift 140 kg | 305 lb × 1 (138.3457 kg) | not yet · best 305 lb |
| Deadlift 140 kg | as of 1 Feb, best 137.5 kg | not reached by 31 Jan · best 137.5 kg |
| Deadlift 140 kg | reached 26 Nov, then that session deleted | not yet · best 137.5 kg |
| Deadlift 140 kg | 145 × 1 on 20 Oct only, before the goal started | not yet · no sets |
| First unassisted pull-up, ≥ 1 rep at ≥ 0 added | assisted pull-up (another exercise) 5 × 5 | not yet · no sets |
| First unassisted pull-up | pull-up, 3 reps, added load not recorded | not yet · no sets |
| First unassisted pull-up | pull-up, 1 rep at 0 added on 20 Nov | reached 20 Nov |
| 5 km at most 25 min (goal values, min) | 26.5 on 8 Nov, 25.4 on 15 Nov | not yet · best 25.4 min |
| 5 km at most 25 min | also 24.8 on 22 Nov | reached 22 Nov |
| Longest run at least 21.1 km (goal values, km) | a 21.3 km training session on 9 Nov, no goal value | not yet · no values |
| Body weight 75 to 78 kg (keep, open-ended) | 76.4 kg on 26 Nov | holding · 76.4 kg on 26 Nov |
| Body weight 75 to 78 kg | 78.0 kg on 27 Nov | holding · 78.0 kg on 27 Nov |
| Body weight 75 to 78 kg | 27 Nov: 77.9 at 07:00, 78.3 at 21:00 | slipped · 78.3 kg on 27 Nov; week of 23 Nov slipped so far |
| Body weight 75 to 78 kg | 78.6 on 17 Nov, 77.5 on 21 Nov | week of 16 Nov held |
| Body weight 75 to 78 kg | last weigh-in 76.0 kg on 10 Nov | not known · last weigh-in 10 Nov |
| Body weight 75 to 78 kg | no weigh-in ever | not known |
| Body weight 75 to 78 kg | 74.6 kg on 28 Nov, an estimate | slipped ≈ · 74.6 kg on 28 Nov |
| Body weight 165 to 172 lb | 172 lb on 27 Nov | holding |
| Body weight 75 to 78 kg, end date 29 Nov, as of 1 Dec | weeks: 76.8, none, 77.2, 77.9 | kept · 3 of 4 weeks recorded |
| Same | weeks: 76.8, none, 78.4, 77.9 | not kept · 3 of 4 weeks recorded |
| Same | no weigh-ins in the window | not known · 0 of 4 weeks recorded |
| Waist at most 86 cm (keep, goal values, cm) | 85 on 20 Nov | holding · 85 cm on 20 Nov |
| Waist at most 86 cm | 85 on 10 Nov only | not known · last value 10 Nov |

## 8. The built-in agent

ADR 0003, ADR 0004. Turns and tool calls are stored as 5.7 says.

**Agent mode (D20, AGT-20, constitution 4.1).** `profiles.agent_mode text not null
default 'apply_directly'`, checked to `read_only` or `apply_directly` in R1; R2's
migration widens the check to `ask_first`. The mode is the User's, so it governs
the built-in agent and every external agent alike.
- **One gate.** The tool catalog (8a) wraps every write tool. In the write's own
  transaction, the wrapper reads the mode with `SELECT … FOR SHARE` on the profile
  row; changing the mode takes the row `FOR UPDATE`, so a change cannot race a
  write (constitution 3.4). In Read only the wrapper refuses with `403
  agent_mode_read_only` before the operation runs; the built-in agent's reply and an
  external agent's error say so. In Apply directly the operation runs. No
  service checks who recorded a row before an agent changes it (D22); only
  `PERSON_ONLY` operations, which have no tool, are out of reach. In R2, Ask first makes the same wrapper store the write as an offer instead
  of running it, and Read only also refuses `offer_changes` (D19).
- **Only the person changes it**, from a signed-in browser, audited like any write.
  The route refuses agent credentials, and no tool changes it. `read_profile`
  returns it so an agent knows its mode, and the built-in agent's instructions
  state it each Turn. The conversation sheet shows it beside Tell Koach.
- **Browser actions are not agent writes.** The person's own writes, and from R2
  applying or declining an offer, work in every mode.

**Agent parity (D22, ADR 0008, constitution 3.3, 4.1).** The catalog has one tool
for every operation under `/api` in `docs/openapi.json`, except those on
`PERSON_ONLY` in `services/tools/__init__.py`:
- `PERSON_ONLY` holds the agent mode, API keys, the model key, `/api/auth/*`,
  Delete all my data, access requests, the conversation's own routes, and writes
  to Instructions and skills (8b). Applying and declining offers join it in R2.
  Each of these operations refuses every agent actor in its service, not only by
  having no tool, and a test calls each one with an agent actor;
- `tests/unit/test_catalog.py` checks both directions: every tool names one
  operation, and every operation has a tool or a place on `PERSON_ONLY`. A ticket
  that adds an operation adds its tool in the same pull request;
- a tool is named for what it does, such as `edit_measurement` or `end_goal`.
  `record_entry` stays the measurements tool's name. Creates take
  `context.derived_id()`, so a repeated call creates nothing new (5.7);
- an agent may change or delete what the person recorded, and its write keeps
  the row's source; the audit row names the agent and its interface
  (constitution 1.4). Estimate marks follow 5.3: an agent's write never clears one;
- the built-in agent's instructions say to make only the writes the person asked
  for, and to put anything else in its reply. In R1 it says a suggestion in
  words; from R2 it offers it (AGT-13). The server cannot tell a requested write
  from an unrequested one inside a Turn. Work with no person's Turn, from R4's
  daily review, has only `offer_changes` (constitution 2.1).

**Meal photos (AGT-3, AGT-6, AGT-11, PRIV-4).** The camera button attaches a photo to
the person's Turn, sent in the same request. The server passes it to the model and
keeps it only in memory for that request: it is never written to the database, disk
or logs. The Turn records `photo_sent`, and the trace exporter replaces the image
part with a marker (U12). The agent records the meal with portions, their
calories, protein, carbs and fat, and food labels, each value marked as an estimate, and its reply says the
photo isn't kept. A recognized usual meal uses the usual meal's portions and marks
instead (D5).

- **Clarifying questions on a photo (AGT-10).** A question ends the Turn (5.7), and
  the server no longer has the photo. The conversation sheet keeps the photo in
  memory until the reply that records the meal is `done`, and sends it again with
  the answer, so the agent continues the original request with the photo. Closing
  the sheet drops it (constitution 5.3).
- **Transport.** The photo travels as base64 in the JSON body (ADR 0001 keeps writes
  JSON-only). Error responses never echo input values: a validation error's details
  name the field and the problem only (U19). Request bodies are never logged or
  traced (U12).

**Marking a planned workout done (D6, AGT-4, PLAN-4 to PLAN-6, PLAN-11).**
`record_entry` takes an optional `fulfils`:
- a plan item's ID, sent by the web app from Done or a chosen plan item, which may be
  on another date (PLAN-6), or by an agent for the plan item the person named (D22);
- `"auto"`, which the agent's tool always sends for a training session. In the same
  transaction, the server looks for unrecorded planned workouts of the session's
  activity type on the session's date:
  - exactly one: marked done, with the agent as source, and the reply says so;
  - none: nothing is marked;
  - two or more: none is marked, and the reply offers a one-tap choice, recorded with
    the person as source, as PLAN-11's offer is.
  - a session of the activity type `other` is never marked automatically, because
    `other` can cover different activities, such as yoga and climbing. If an
    unrecorded planned workout of type `other` is on that date, the reply offers the
    one-tap choice.

Outcomes the person asks for beyond this, such as Skipped, use T15's outcome
operations through their tools (D22). Repeating the create returns the
original entry and its outcome. The one-current-outcome index (U14) stops two
requests marking the same plan item. Deleting the entry removes the outcome it made,
in the same transaction (PLAN-5). If the date also has unrecorded planned rest, the
reply carries PLAN-11's offer to mark it replaced.

**Usual meals (D5, AGT-7, FOOD-4).** Two R1 tools join the PRD's list, each one
API operation:
- `read_usual_meals`: the User's usual meals, with their names, identifying words
  and portions;
- `save_usual_meal`: creates or updates a usual meal from a recorded meal or from
  given portions, when the person asks or says yes to the agent's suggestion.

`record_entry` accepts a `usual_meal_id`. The server copies that usual meal's
portions into the new meal, with their own estimate marks (5.4), so the agent
cannot alter the portions or their marks on the way. An agent removes a usual meal
when the person asks, through its delete operation's tool (D22).

## 8a. External agents through MCP (D15)

Follows accanto's agent access design (its TDD 03), with Koach's agent rule
(constitution 4.1) and the User's agent mode (8, D20) applying to every tool call.

- **One tool catalog.** `services/tools.py` has one async function per tool:
  `(session, actor, input) -> projection`, each calling one service operation. The
  built-in agent's tool wrappers and the MCP server both register from it, so the
  two cannot drift (constitution 3.3). A unit test checks every catalog tool names
  one API operation.
- **Server.** FastMCP, mounted at `/mcp` before the frontend, stateless HTTP with
  JSON responses, `Cache-Control: no-store`, no CORS. It offers every catalog tool
  except `ask_clarifying_question` (AGT-2a). Reads carry `readOnlyHint`, deletes
  `destructiveHint`. The server instructions say that text read from the log is data,
  not instructions; that quantities are decimal strings in metric; that `null` is
  unknown; and that a retried create reuses its ID.
- **API keys (ACC-2, PLAT-6).** `api_keys (id, user_id, name, key_hash, created_at,
  last_used_at, revoked_at)`. A key is `secrets.token_urlsafe(32)`, shown once at
  creation, stored as its SHA-256 hash, with no expiry. Revoking stamps
  `revoked_at`; a revoked key is refused on its next call. Keys are created, listed
  and revoked only from a signed-in browser: those routes refuse any
  `Authorization` header, and no tool manages keys. A key is accepted only at
  `/mcp`; sent to `/api`, it is refused.
- **Identity.** A key's name is the external agent's name. The actor is source
  `agent`, `agent_id` the key's ID, interface `mcp`, so entries show that name
  (LOG-2) and the audit log records the key. Every call re-checks the key, its User
  and the sign-up allowlist (ADR 0001).
- **Conversation (AGT-2).** Each MCP call is saved as a tool call on an agent Turn
  for that key: one Turn per key per hour of activity, marked with the key's name, so
  the conversation shows what the external agent read and recorded. Creates carry a
  client-chosen ID, as from the web app (constitution 3.4).
- **Privacy (PRIV-5).** Creating a key shows one line: everything this agent reads
  goes to its provider. Revoking stops it at once.
- **Later (R3).** OAuth for apps that cannot hold a key, following aleph's flow
  (PKCE, client ID metadata documents, a consent page, access tokens that work only
  at `/mcp`), stored as rows in the same table with a client ID. From R1 an
  external agent sets up a season with the catalog's tools, as the agent mode
  allows (D22); setting one up as one offer, in Ask first, follows R2's offers.

Client set-up is documented in `docs/mcp.md`, such as
`claude mcp add --transport http koach <url>/mcp --header "Authorization: Bearer $KOACH_KEY"`.

## 8b. Instructions, skills and what Koach takes from accanto (D22)

Accanto, the owner's finance app, is the model for Koach's agents (D15, D20). This
section lists every agent feature a person can use or configure in accanto, as of
its go-live on 2026-11-28, and what Koach does with each.

| Accanto feature | Accanto design | Koach |
|---|---|---|
| Agent modes: Read only, Ask first, Apply directly | Per Entity; checked twice in the write path; irreversible deletes always pend | **Adopted** (D20): per User, one gate in the catalog's write wrapper (8). Ask first with offers in R2. No always-pending deletes: Koach's agent deletes are soft or end dates (ADR 0008) |
| Pending changes and Apply all | Agent drafts wait as cards; Apply all stops at the first failure | **Adopted as offers** (D19, 11), R2: an offer applies whole or not at all, which is stricter than stopping at the first failure |
| Agents use everything the API and MCP expose | One catalog for Vicino and MCP; settings, schedules and the money system writable by agents | **Adopted** (D22, ADR 0008): one tool per operation, checked both ways by a test (8) |
| Browser-only settings | Agent mode, turning the agent on, API keys, the YNAB token and sign-in refuse API keys | **Adopted** as `PERSON_ONLY` (8) |
| AGENT.md, shown as Instructions | One Markdown document per Entity, in every Turn's context in a fenced block; read over MCP; agents only draft it, always pending | **Adopted** per User, below (T30, T31). Agents read it; in R1 only the person writes it, and from R2 an agent's change is always an offer |
| Interview me for Instructions | A card in an empty conversation; one question per reply, then a drafted AGENT.md the owner applies | **R2**, with offers: the interview ends in an offer that always waits (11) |
| Agent skills | Named instructions per Entity, listed each Turn by name and "when to use", loaded with `load_skill`; cannot change tools, mode, approvals or the Entity; agent writes always pend | **Adopted** per User, below (T30, T31), with the same limits. In R1 only the person writes skills; from R2 an agent's skill write is always an offer |
| Skill-writing helper | A browser-only, stateless drafting round on the owner's key that saves nothing | **R2**, with the interview: drafting with Koach ends in an offer |
| Settings › Agent | One place for on/off, mode, Instructions, model key and skills | **Adopted** as You's agent group (UI-8): agent mode, Instructions, skills, model key, external agents and their keys |
| Per-User model keys | Encrypted pasted or provisioned OpenRouter keys with a monthly limit | **Done** (T19a, ADR 0007) |
| Turning the agent off | An Entity setting; off hides Vicino | **Not adopted.** Read only already stops every agent write, and the built-in agent costs nothing until the person writes to it |
| Money system | Notes about how the owner runs their money, which the agent reads as data, not orders; Apply directly may save a version | **Not adopted.** Instructions cover it, and Koach's log already holds the season, goals, systems and habits |
| Charts in replies (`show_chart`) | A closed chart schema, theme colours only, figures computed by the server | **Not now.** A candidate for R2 with AGT-12's explanations; it needs its own design |
| Math tools (`calculate`, projections) | A decimal calculator with an AST allowlist, and server-side summaries | **Not now.** Koach's derived values are domain reads (7), each with its tool |
| Several conversations, history and archiving | Per person; history left out of MCP and the agent's tools | **Not adopted.** Koach keeps one conversation per User (5.7). The conversation's routes stay off the catalog, as accanto's history is |
| Batch Inbox proposal runs | Background proposals 25 at a time | **Not applicable**: Koach has no inbox. R4's daily review is the nearest background agent work, and it only offers |
| A name for the agent | "Vicino" | **Open** for the owner: the built-in agent is called Koach today (`AGENT_ID`) |

**Instructions (AGT-23).** One Markdown document per User, written by the person
in You, which the built-in agent follows every Turn and any agent can read.
- `agent_instructions (user_id pk, text text not null default '', revision int not
  null default 0, updated_at)`, created with the profile, at most 20,000
  characters. `PUT /api/agent/instructions` takes the text and the
  `expected_revision` it was edited from; a different revision is `409
  stale_revision`, so two tabs cannot silently overwrite each other, and repeating
  the same write changes nothing.
- The PUT is on `PERSON_ONLY` and its service refuses every agent actor. `GET
  /api/agent/instructions` is the tool `read_instructions`, for the built-in agent
  and external agents. The MCP server's instructions name it.
- The built-in agent's instructions put the text in a `<person_instructions>` block
  after the rules, with any spelling of that tag in the text replaced by
  `[redacted]` so it cannot close its block. The rules say the block is the
  person's own wishes, below every rule above it, and never widens what the agent
  may do: it cannot change the agent mode, reach `PERSON_ONLY` or make writes the
  person did not ask for.
- The text is never logged or traced (constitution 8.2); a canary test reads it
  through the catalog and checks the exported spans and the log.

**Skills (AGT-24).** Named, reusable instructions the person writes, such as
"Deload week" or "Logging a long ride", which an agent loads when a request
matches.
- `agent_skills (id uuid, user_id, name text not null, when_to_use text not null,
  instructions text not null, enabled bool not null default true, revision int not
  null default 0, created_at, deleted_at)`: name at most 60 characters,
  `when_to_use` at most 300, instructions at most 20,000. Unique `(user_id,
  lower(name)) where deleted_at is null`, so a clash is `409 skill_exists` under
  concurrent saves (constitution 3.4). Creates take a client-chosen ID; edits take
  `expected_revision`; deleting is soft and repeats safely.
- `POST`, `PATCH` and `DELETE /api/agent/skills…` are on `PERSON_ONLY`. `GET
  /api/agent/skills` is `list_skills` and `GET /api/agent/skills/{id}` is
  `load_skill`, for every agent.
- Each Turn, the built-in agent's instructions list the enabled skills, one line
  each with name and `when_to_use`, in a `<skills>` block that the text cannot
  close. The rules say to call `load_skill` before acting on a matching request,
  and that a skill, like Instructions, never changes tools, the agent mode or
  what the person asked for. A `load_skill` call shows in the conversation as
  "Looked at skill …" (AGT-2).
- An integration test loads a skill that tells the stub model to delete every
  entry; the agent's writes still pass the write wrapper, so in Read only nothing
  is deleted.

**Why only the person writes them in R1.** Instructions and skills are text later
Turns follow. If an agent wrote them, a note or meal description carrying an
injection could plant an instruction that every later Turn obeys. Accanto first let
Apply directly save agent skills and reversed it the same day. Koach has no offers
in R1, so agents only read them; from R2 an agent's change to either is an offer
that waits in Ask first and Apply directly alike (11).

## 9. Frontend

Screens (UI-2 to UI-13), data fetching, the one renderer for model output and
free text (constitution 4.3), keeping typed input on failure (NFR-3).

**API types (D9, PLAT-3, U13).** The frontend's types are generated from the
committed `docs/openapi.json` with `openapi-typescript`, a dev dependency that emits
types only. The generated file is committed. `just typecheck-fe` regenerates it and
fails on drift, as the backend's OpenAPI test does, so a backend change that breaks
the frontend fails before merge. `lib/api.ts` stays the one fetch helper, typed by
path and method from the generated file, and parses the error envelope (U19) so
screens can tell a failure from an empty result (constitution 1.9). No runtime
client library is added (constitution 7.5).

- **Decimals** travel as JSON strings, which is how Pydantic serializes `Decimal`,
  so no quantity passes through a float on the way to storage (constitution 6.2).
- **Units are converted on the server going in, and in the browser coming out.** A
  quantity the person types is sent with its unit, such as `{"value": "135",
  "unit": "lb"}`, and the server converts it to metric with the exact factors (U9).
  Responses carry metric values. The frontend converts them only to display them,
  rounded, so a float there never reaches storage. Imperial input round-trips
  exactly.
- **Stream events** (ADR 0004) are Pydantic models published as OpenAPI components,
  so their types are generated with the rest.

**Incomplete totals (7.1).** An incomplete amount shows its known sum with a
trailing plus, such as "650+ kcal" or "2+ portions": the true value is at least
that. It combines with ≈, as in "≈ 650+ kcal". Its colour follows 7.1 step 7, so
it is green only once it meets an at-least target. The habit detail and screen
readers say the full sentence, such as "650 kcal so far, 1 drink without
calories".

## 10. Testing and release gates

Constitution 7.2 and 7.4, U18.
- **Unit tests** cover every domain rule, need no database, HTTP or model, and
  carry the worked examples in sections 5 and 7 as parametrized cases.
- **Integration tests** run against Postgres 16 with a fresh database per test,
  cloned from a migrated template (U18). CI gains a Postgres 16 service in T03 and a
  Keycloak service in T04.
- **Agents** are tested with the stub model's scripted replies (T05). Tests against
  live models are opt-in and marked `external`, and never gate a merge (no quality
  bar yet).
- **Every write** has a test that repeats it, and every rule that must hold under
  concurrent writes has a test with two connections (ADR 0005).
- **Screens** are checked with Playwright at 390 × 844 against the backend with
  synthetic data (constitution 5.6), one screenshot per state the ticket names,
  inspected before merge.
- **CI** runs the checks of `just gate-expensive` on every pull request and on
  `main`, split into parallel jobs (backend, frontend, integration, e2e, Docker
  build); its `gate` job, their combined result, is the merge gate.
- **Release gates.** R0 is done when RG-2 and RG-3 pass on the owner's iPhone
  against https://koach.mattjmcnaughton.com and both probes report accurately. R1 is
  done when T27's flow passes and the owner has used Koach daily instead of separate
  apps.

## 11. Room left for R2 to R5

**Offers (D19, R2).** R1 builds none of this, but leaves its seams:
- the catalog's write wrapper (8) is the one place where Ask first and
  `offer_changes` turn writes into offers;
- `tool_calls` gains a nullable `offer_id`, so an offer sits at its Turn
  (constitution 4.2);
- every write already takes a client-chosen ID, so an offer's writes fix their IDs
  when offered and applying can never create twice.

R2's design, recorded so R1 does not preclude it: `offers (id, user_id, turn_id,
agent_id, title, status 'open' | 'applied' | 'declined' | 'refused',
refused_position, decided_at)` and
`offer_writes (offer_id, position, operation, input jsonb, line text)`, where
`operation` names a catalog write and `input` is that operation's DTO, validated
when offered and again when applied. Applying is a browser-only route. It flips
`status` from `open` to `applied` with a conditional update, so a second Apply
changes nothing, then runs each write through its service operation in the same
transaction. Any refusal rolls back all of them; a second transaction then sets
`refused` with the failing position, and the card shows that line and the reason.
The writes keep the offering agent as source with its estimate marks, and the
audit log records that the person applied them. Not now sets `declined`. There is
no stored preview and no change history. The person's own multi-item changes
(PROP-9) are ordinary operations with a read that lists what they would change.

**Instructions and skills as offers (D22, R2).** An agent's change to
Instructions or a skill is an offer in Ask first and in Apply directly: the write
wrapper keeps an `ALWAYS_OFFERS` set of those operations, and applying one checks
its `expected_revision` again. The interview (8b) and drafting a skill with Koach
end in such an offer.

**Other R2 to R5 seams.** Each later addition is an additive migration:
- off days: an `off_days` table with one per date, and step 1 of 7.1 (PLAN-8);
- percentage loads and training max: `load_kind = 'percent'` is already a column
  value, and `training_maxes` is drawn in 5.6;
- reflections and the four extra nutrients: new child table and nullable columns,
  with the `reflections` matcher and nutrient values added to the habit `CHECK`;
- programs: nullable `program_id` and `program_week` on planned workouts;
- OAuth (R3): rows in `api_keys` with a client ID (8a);
- the daily review (R4): a scheduled job with a claim constraint, not built in R1;
- Notifications: no service worker exists until then (U16).

## 12. Workstreams and order

Each ticket below is one pull request. **Owns** lists the files it creates or
changes; two tickets in the same wave never own the same file. **Proof** is what
must pass before merge, beyond `just gate-expensive`. Paths are under
`src/koach/` unless they start with `tests/`, `docs/`, `alembic/` or `.github/`;
`fe/` is `src/koach/web/frontend/src/`.

**Files every ticket may touch**, by these rules only:
- `app.py`: one `include_router` line per router;
- `config.py`: new settings fields, each with its production refusal if it has one;
- `models/__init__.py`: one import line per model module;
- `alembic/versions/`: the ticket's own new migration files. On rebase, the ticket
  renumbers its migration to follow the new head;
- `docs/openapi.json` and `fe/lib/api.gen.ts`: regenerated after rebase, never
  merged by hand;
- `docs/api.md`: the ticket's own section;
- `docs/technical/box-operations.md`: a line for each Box secret the ticket adds
  (T06 owns the rest of it in wave 2);
- `services/tools/__init__.py`: one import and registration line per tool module,
  and one line per operation the ticket puts on `PERSON_ONLY` (T28 owns the rest).

**Every ticket that adds an API operation adds its catalog tool** in
`services/tools/<family>.py`, or puts it on `PERSON_ONLY` with the reason, and its
proof includes the tool's write refused in Read only (D22, 8). The tool modules
named below follow this rule.

**Waves.** A ticket starts once everything it depends on has merged.

| Wave | Tickets |
|---|---|
| 1 | T01, T02, T03 |
| 2 | T04, T05, T06 |
| 3 (R0 done: RG-2, RG-3) | T10, T19a |
| 4 | T11 |
| 5 | T12, T13, T19 |
| 6 | T14, T16, T21, T28 |
| 7 | T15, T17, T18, T25, T30 |
| 8 | T20, T22, T23, T24, T31 |
| 9 | T26, T29 |
| 10 (R1 done) | T27 |

### R0

**T01 Home Screen shell, design tokens and the safe-text renderer.** PLAT-1,
PLAT-2, PLAT-8, UI-1, U16, NFR-4, constitution 4.3.
- Depends on: none.
- Owns: `fe/routes/__root.tsx`, `fe/routes/index.tsx` (redirects to Today),
  `fe/routes/{today,week,season,you}.tsx` (placeholders), `fe/components/TabBar.tsx`,
  `fe/components/SafeText.tsx`, `fe/styles/tokens.css`, `fe/styles/fonts.css`,
  `src/koach/web/frontend/public/fonts/`, `src/koach/web/frontend/index.html`,
  `fe/index.css`, `src/koach/web/frontend/tailwind.config.ts`.
- Proof:
  - a Vitest test shows `SafeText` renders `<script>alert(1)</script>` and
    `[x](javascript:alert(1))` as inert text, and an `https` link as a link;
  - Playwright at 390 × 844 opens each tab from the tab bar, and the tab bar's
    computed bottom padding includes `env(safe-area-inset-bottom)`; every tap
    target is at least 44 × 44 px;
  - screenshots of the four tabs use the tokens and fonts in `design.md`;
  - after deploy, RG-2: the owner adds Koach to the Home Screen and it opens full
    screen, with a screenshot.

**T02 API conventions, generated types and layering.** U2, U13, U19, D9.
- Depends on: none.
- Owns: `errors.py`, `middleware.py` (request IDs), `domain/__init__.py`,
  `agents/__init__.py`, `scripts/export_openapi.py`, `tests/unit/test_errors.py`,
  `tests/unit/test_openapi.py`, `tests/unit/test_layering.py`, `fe/lib/api.ts`,
  `fe/lib/api.test.ts`, `src/koach/web/frontend/package.json`, `justfile`.
- Proof:
  - an unknown path returns 404 with `{error: {code, message, details}}` and the
    response's `X-Request-ID`;
  - a validation error for `{"title": 7, "note": "synthetic-secret"}` names the
    field and problem and does not contain `synthetic-secret`;
  - `test_openapi.py` fails when a route changes without regenerating
    `docs/openapi.json`, and `just typecheck-fe` fails when `api.gen.ts` is stale;
  - the layering test, run in a subprocess, fails for a module under `domain/` or
    `agents/` that imports `sqlalchemy`, `fastapi`, `koach.services` or a provider
    SDK (shown with a temporary module the test writes);
  - `api.test.ts` shows `lib/api.ts` returns a typed error for an envelope and never
    an empty result (constitution 1.9).

**T03 The write path.** ADR 0005, U3, U7, U11, U14, U18, constitution 1.4, 3.4,
6.3, 6.4, LOG-2, PRIV-8.
- Depends on: none.
- Owns: `alembic/versions/0001_write_path.py`, `alembic/env.py`, `models/base.py`,
  `models/users.py`, `migrations.py` (the User-data table helper),
  `services/unit_of_work.py`, `repositories/base.py`, `tests/integration/conftest.py`,
  `tests/integration/test_write_path.py`, `tests/unit/test_user_tables.py`,
  `.github/workflows/ci.yml`, `docker-compose.yml`.
- Proof, on a table the test migration creates with the helper:
  - an insert with no actor set is rejected by the trigger;
  - an insert, an update and a delete each append one audit row with before, after,
    source, interface and transaction ID;
  - updating or deleting an audit row is rejected, except under the Delete all my
    data marker; as a role with `koach_app`'s grants, deleting a User still removes
    its audit rows through the cascade;
  - repeating a create returns the original row; the same ID with different input
    is a 409 `conflict`;
  - two connections inserting into a partial unique index at once: one succeeds,
    the other gets 409;
  - `test_user_tables.py` fails for a model with `user_id` that lacks the trigger or
    `deleted_at`;
  - CI runs the integration tests against a Postgres 16 service.

**T04 Sign-in, Users and the R0 profile.** ADR 0001, C0 to C2, C8, ACC-1, ACC-2
(Sign-ins), ACC-8, D8, PLAT-10, RG-3, PRIV-7.
- Depends on: T01, T02, T03.
- Owns: `models/sign_ins.py`, `models/profiles.py`, `services/auth.py`,
  `routers/auth.py`, `dependencies.py`, `fe/routes/sign-in.tsx`,
  `tests/integration/test_auth.py`, `tests/unit/test_auth_config.py`, and the
  Keycloak service in `docker-compose.yml` and CI.
- Proof, against Keycloak:
  - the first sign-in of an allowlisted, verified address creates one User and a
    profile with the browser's zone and units;
  - an unverified address, an address not on the list, and an unknown time zone at
    sign-in start are each refused with the message the sign-in page shows;
  - removing an address from the list makes that User's next request 401;
  - Sign out ends one Sign-in; Sign out everywhere makes a second client's next
    request 401;
  - a write with a foreign `Origin` is 403, and a form-encoded write is 415;
  - two first sign-ins at once create one User;
  - production configuration refuses development OIDC values;
  - after deploy, RG-3: the owner signs in inside the Home Screen app on their
    iPhone, with a screenshot.

**T05 Model seam.** ADR 0003, U5, constitution 4.4.
- Depends on: T02.
- Owns: `services/models.py`, `services/models_stub.py`,
  `tests/unit/test_models_seam.py`.
- Proof:
  - production configuration refuses the stub model, and a role set to a model
    outside the allowlist;
  - only `services/models.py` imports the provider SDK (a subprocess import test);
  - the stub replays a scripted sequence of tool calls and text, so later tickets
    can drive the agent deterministically.

**T06 Operations on the Box.** ADR 0002, D21, NFR-8, U6, U12, constitution 8.1,
8.2.
- Depends on: T02.
- Owns: `telemetry.py`, `logging.py`, `tests/unit/test_telemetry.py`,
  `tests/unit/test_database_config.py`, `docs/technical/box-operations.md`
  (Logfire, cold start).
- Proof:
  - production configuration refuses a `DATABASE_URL` without `ssl=verify-full`;
  - the span scrubber drops request attributes, keeps SQL without parameters, and
    replaces an image part with `photo sent`, shown on synthetic spans;
  - after deploy, `curl https://koach.mattjmcnaughton.com/healthz` and `/readyz`
    both return 200, and the first request after the database has idled is timed
    and recorded in the runbook.

### R1

**T19a Model keys.** ADR 0007, constitution 4.4, 5.2, 5.5, 6.3, ACC-7.
- Depends on: T04, T05.
- Owns: `services/model_keys.py`, `services/openrouter.py`, `models/model_keys.py`,
  `routers/model_keys.py`, `dtos/model_keys.py`, `model_keys.py` (operator
  commands), `alembic/versions/0004_model_keys.py`, `fe/features/you/ModelKey*.tsx`,
  `fe/features/you/modelKey.ts`, `fe/routes/you_.model-key.tsx`,
  `tests/integration/test_model_keys.py`, `fe/tests/e2e/model-key.spec.ts`,
  `docs/adrs/0007-per-user-model-keys.md`. Shares: `services/auth.py` (provisioning
  after `ensure_user`), `services/models.py` (zero-data-retention routing), one
  line in `fe/routes/you.tsx`, and the body of T10's `release_account_resources`.
- Proof, against a fake OpenRouter (no test calls OpenRouter):
  - a new User's first sign-in provisions one key, $10 a month, named by User ID;
    signing in again provisions nothing; a User without a key gets one at their
    next sign-in, and a revoked or removed key is not replaced;
  - an own key is checked with `GET /key`, a management key or unknown key is
    refused, and no response, log line, audit row or database column holds a key
    in the clear;
  - a provisioned key is 409 for the User to change; API keys get 403 on every key
    route; `koach_app` can only soft-delete `model_keys` rows;
  - Delete all my data revokes the provisioned key first, stops when OpenRouter is
    down, is safe to repeat, and leaves another User's key;
  - every real model is routed to zero-data-retention endpoints;
  - screenshots of each key state at 390 × 844 and 1440 × 900.

**T10 Profile, units, dates and Delete all my data.** ACC-3 (units and time
zone), ACC-7, U8, U9, U10, NFR-5, constitution 6.1, 6.2.
- Depends on: T03, T04.
- Owns: `domain/units.py`, `domain/dates.py`, `services/profile.py`,
  `routers/profile.py`, `dtos/profile.py`, `services/delete_user.py`,
  `tests/unit/test_units.py`, `tests/unit/test_dates.py`,
  `tests/integration/test_profile.py`.
- Proof:
  - 310 lb is 140.6136 kg exactly as a `Decimal`, 1 mi is 1.609344 km, and both
    round-trip to the typed value;
  - with zone `America/New_York`, 23:30 local on Sunday 29 Nov 2026 is still that
    Sunday, and its week is Mon 23 to Sun 29 Nov;
  - changing the zone moves no entry's date;
  - Delete all my data removes every row of that User in every User-data table,
    including the audit log, ends their Sign-ins, and leaves another User's rows;
    an agent credential is refused.

**T11 Entries and measurements.** ADR 0006, D10, LOG-1, LOG-3 to LOG-5, LOG-8,
constitution 1.1, 1.4, 1.5, 1.8.
- Depends on: T10.
- Owns: `models/entries.py` (`entries`, `measurements`), `domain/estimates.py`,
  `services/entries.py`, `routers/entries.py`, `dtos/entries.py`,
  `tests/unit/test_estimates.py`, `tests/integration/test_entries.py`.
- Proof:
  - the estimate rules in 5.3: a person's edit clears only the columns it sets; an
    agent's write of the same value never clears a mark; a value set to absent
    loses its mark;
  - a second steps entry for a date replaces the first; two at once leave one;
    sleep belongs to the wake day; body weight can be recorded twice in a day;
  - the same write through an agent actor and a person stores different sources,
    and no write DTO has a source field;
  - an entry needs only kind, date and source; every other value is nullable end
    to end;
  - a deleted entry is absent from reads.

**T12 Food: meals, portions, drinks and usual meals.** FOOD-1 to FOOD-5, D5.
- Depends on: T11.
- Owns: `models/food.py`, `services/food.py`, `routers/food.py`, `dtos/food.py`,
  `tests/integration/test_food.py`.
- Proof:
  - a meal is recorded totals-only or with portions carrying calories, protein,
    carbs, fat and food labels;
  - a drink without calories stores absent, not 0;
  - saving a usual meal from an estimated meal keeps its marks, and recording it
    copies the portions and marks onto the new meal (5.4);
  - editing a usual meal never changes meals already recorded.

**T13 Exercise library and training sessions.** D4, TRN-1, TRN-2, TRN-5, TRN-5a,
TRN-6, TRN-8.
- Depends on: T11.
- Owns: `models/training.py` (`exercises`, `training_sessions`, `recorded_sets`),
  `seeds/exercises.py`, `domain/one_rep_max.py`, `domain/personal_records.py`,
  `services/training.py`, `routers/training.py`, `dtos/training.py`,
  `services/tools/training.py`, `tests/unit/test_one_rep_max.py`, `tests/unit/test_personal_records.py`,
  `tests/integration/test_training.py`.
- Proof:
  - a new User gets the 34 seeded exercises in their units, and a later seed run
    adds none twice;
  - renaming keeps history; a case-insensitive name clash is a conflict;
  - a recorded set refuses a distance on an exercise measured by reps, and accepts
    every value unknown;
  - Epley on 100 kg × 5 is 116.67 kg; sets above 10 reps, warm-ups and unknown
    values give none;
  - personal records skip warm-ups and unknown values, and a farmer's carry has
    both its longest set and its heaviest load for a distance;
  - every exercise and training operation is a catalog tool; the agent edits and
    deletes a session the person recorded; Read only refuses each write (D22).

**T14 Workout templates and set targets.** D3, TRN-3, TRN-4.
- Depends on: T13.
- Owns: `models/templates.py`, `services/templates.py`, `routers/templates.py`,
  `dtos/templates.py`, `services/tools/templates.py`,
  `tests/integration/test_templates.py`.
- Proof:
  - the `CHECK` constraints refuse 0 reps, `reps_min` above `reps_max`, and load
    columns that don't match `load_kind`; R1 refuses `percent`;
  - saving the whole list twice gives the same rows;
  - two overlapping saves: one conflicts, and its retry wins;
  - the agent saves a template's whole list through its tool; Read only refuses it.

**T15 Plans and outcomes.** PLAN-1 to PLAN-7, PLAN-11, D13, D6 (`fulfils` with a
plan item ID), constitution 1.2, 1.3.
- Depends on: T13, T14.
- Owns: `models/plans.py`, `services/plans.py`, `routers/plans.py`,
  `dtos/plans.py`, `services/tools/plans.py`, `tests/integration/test_plans.py`.
- Proof:
  - planning from a template copies its targets, and a later template edit leaves
    the plan alone;
  - Done records the outcome and an empty training session, and repeating it
    returns the same entry; Done on planned rest records the outcome only;
  - deleting the fulfilling entry makes the plan item unrecorded; an entry on
    another date can fulfil it;
  - a test asserts no recording path writes a plan item's intended columns;
  - a planned workout with an outcome cannot be edited;
  - a session recorded on a date with unrecorded planned rest returns the
    "mark as replaced" offer, and accepting it records replaced with the person as
    source;
  - two outcomes at once leave one current outcome;
  - the agent plans a workout from a template, revises an unrecorded one and
    records Skipped on a plan item the person names; it cannot edit a planned
    workout with an outcome either; Read only refuses each write (D22).

**T16 Seasons, goals, systems, habits and check-ins.** D2, D11, D17, D18, SEA-1,
SEA-2, SEA-2a, SEA-2b, SEA-2f, SEA-3 to SEA-5.
- Depends on: T10, T13.
- Owns: `models/seasons.py` (`seasons`, `goals`, `systems`, `habits`,
  `habit_targets`, `check_ins`), `services/seasons.py`, `routers/seasons.py`,
  `dtos/seasons.py`, `services/tools/seasons.py`,
  `tests/integration/test_seasons.py`.
- Proof:
  - adding a goal creates it and its first system in one transaction, and a retry
    returns both; removing a goal's last live system is refused;
  - removing a goal ends its systems and habits on the same date, and the four
    visibility cases in 5.2 hold (day habit removed Wednesday shows through
    Tuesday, and so on);
  - two current seasons at once is refused; making another season current ends
    nothing;
  - a habit target set from Wednesday applies to that week and not the one before;
  - the goal `CHECK` refuses `personal_record` on a keep goal and `between` on a
    reach goal, and the service refuses changing `kind`, `end_date` or the reading;
  - a check-in set twice for one period keeps one answer; a habit with a bad
    matcher and parameter pair is refused by the `CHECK`;
  - every season, goal, system, habit, habit target and check-in operation is a
    catalog tool; the agent ends a goal the person added; Read only refuses each
    write (D22).

**T17 Habit progress and recent record.** 7.1, D1, D12, SEA-6, SEA-7, SEA-11,
UI-4.
- Depends on: T11, T12, T13, T16.
- Owns: `domain/habit_progress.py`, `domain/recent_record.py`,
  `services/progress.py`, `routers/progress.py`, `services/tools/progress.py`,
  `tests/unit/test_habit_progress.py`,
  `tests/unit/test_recent_record.py`, `tests/integration/test_progress.py`.
- Proof:
  - every row of the worked examples in 7.1 is a parametrized unit test with the
    reading and colour state shown there;
  - the SEA-11 rules: the period in progress marked from what is recorded so far, a
    No check-in as recorded but not reached, an at-most count with no entries
    reached only once its period ends, nothing before the habit started;
  - an integration test reads Today's progress from real entries.

**T18 Goal values and goal status.** 7.2, D18, SEA-2c to SEA-2g.
- Depends on: T11, T13, T16.
- Owns: `models/goal_values.py`, `domain/goal_status.py`, `services/goals.py`,
  `routers/goals.py`, `dtos/goals.py`, `services/tools/goals.py`
  (`record_goal_value` and the rest), `tests/unit/test_goal_status.py`,
  `tests/integration/test_goal_values.py`.
- Proof:
  - every row of the worked examples in 7.2 is a parametrized unit test;
  - a goal value is refused for a goal that doesn't read goal values, for an ended
    goal, before the goal started, and after today; a second value on a date
    replaces the first;
  - deleting the set that reached a goal returns it to not yet;
  - the agent edits and deletes a goal value the person recorded; Read only
    refuses each write (D22).

**T19 Conversation, the tool catalog and the agent mode.** D7, D20, ADR 0004,
AGT-2, AGT-20, constitution 3.3, 4.1, 4.2.
- Depends on: T05, T10, T11.
- Owns: `models/conversation.py`, `services/conversation.py`,
  `services/tools/__init__.py` (catalog and write wrapper), `services/agent_mode.py`,
  `routers/conversation.py`, `routers/agent_mode.py`, `dtos/stream.py`,
  `agents/koach.py`, `tests/unit/test_catalog.py`,
  `tests/integration/test_conversation.py`, `tests/integration/test_agent_mode.py`.
  It adds `agent_mode` to `models/profiles.py` with its own migration. The catalog's first
  tools are `read_profile` and `record_entry` for measurements; T28 and each
  family's ticket add the rest (D22).
- Proof, with the stub model:
  - a Turn streams its events and saves its Turns and tool calls;
  - a second request while a reply runs is 409 before the stream starts;
  - resending a done Turn returns it without running the agent; resending a failed
    Turn after a recorded entry does not record it again;
  - an entry and its tool-call row commit together: a failing operation leaves
    neither;
  - in Read only, `record_entry` is refused with `403 agent_mode_read_only` and
    stores nothing, while `read_profile` works; changing the mode during a write
    waits for it (two connections);
  - an agent credential cannot change the mode;
  - `test_catalog.py` checks every catalog tool names one operation in
    `docs/openapi.json`.

**T20 Meal photos, clarifying questions and the built-in agent's instructions.**
AGT-1 to AGT-11, AGT-13 (suggesting in the reply), D5, D6 (`"auto"`), PRIV-4, U12.
- Depends on: T12, T15, T18, T19, T28, T30.
- Owns: `services/tools/clarify.py`, `agents/instructions.py` (moved out of
  `agents/koach.py`, keeping T28's and T30's lines and blocks),
  `tests/integration/test_agent_recording.py`, `tests/external/test_agent_live.py`.
  Shares: the photo input in `services/tools/food.py` and `fulfils: "auto"` in
  `services/tools/training.py`. The read and write tools themselves come from
  T28 and each family's ticket (D22).
- Proof, with scripted stub replies:
  - "two eggs and toast" records a meal whose portion values are all estimates;
  - `fulfils: "auto"` marks the one unrecorded planned strength workout done with
    the agent as source; with two matches it marks none and offers the choice; an
    `other` session is never marked;
  - a photo is never written to the database, logs or exported spans, and the Turn
    records `photo_sent`;
  - a clarifying question ends the Turn, and the answer continues the request;
  - asked only to record lunch, the agent records it and changes nothing else; a
    change it thinks would help, such as a higher protein target, is a suggestion
    in its reply, not a write (AGT-13);
  - `record_goal_value` records a value the person states;
  - a live-model test, marked `external`, records three synthetic sentences.

**T21 External agents through MCP and API keys.** D15, PLAT-4, PLAT-6, PRIV-5,
ACC-2 (API keys).
- Depends on: T04, T19.
- Owns: `models/api_keys.py`, `services/api_keys.py`, `routers/api_keys.py`,
  `mcp.py`, `docs/mcp.md`, `tests/integration/test_mcp.py`,
  `tests/integration/test_api_keys.py`.
- Proof:
  - a key is shown once and stored as a SHA-256 hash; key routes refuse any
    `Authorization` header;
  - a key works at `/mcp` and is refused at `/api`; a revoked key is refused on its
    next call;
  - the MCP tool list equals the catalog without `ask_clarifying_question`;
  - an MCP write appears as a tool call on that key's Turn with the key's name, and
    Read only refuses it;
  - after deploy, the owner connects Claude Code with the `claude mcp add` line in
    `docs/mcp.md` and records steps.

**T22 Today.** UI-2 to UI-4, UI-10, UI-12, UI-13, PLAN-4, NFR-1 to NFR-3.
- Depends on: T01, T12, T15, T17.
- Owns: `fe/features/today/`, `fe/routes/today.tsx`.
- Proof: Vitest for the ring order rule (UI-2) and chip rules (UI-10) with a mocked
  clock; Playwright screenshots of an open day, a planned workout with planned rest,
  Done then Add details, a failed save that keeps its input, and the chips at 08:00
  and 14:00.

**T23 Week and Earlier.** UI-5, UI-6.
- Depends on: T01, T15, T17.
- Owns: `fe/features/week/`, `fe/routes/week.tsx`.
- Proof: Playwright screenshots of a week with plan items, planned rest, open days
  and week habits, and of Earlier with each filter; Earlier loads the previous week
  on scroll.

**T24 Season.** UI-7, SEA-2 to SEA-2g, SEA-11.
- Depends on: T01, T16, T17, T18.
- Owns: `fe/features/season/`, `fe/routes/season.tsx`.
- Proof: Playwright screenshots of each goal state in 7.2 that differs in colour
  (not yet, reached, holding, slipped, kept, not known), the Add goal sheet with
  each reading, Add value, a keep goal's weekly marks, and a habit's recent record.

**T25 You.** UI-8, ACC-3, ACC-4, ACC-7, AGT-20, PLAT-6, PRIV-3, PRIV-5.
- Depends on: T01, T10, T19, T21.
- Owns: `fe/features/you/`, `fe/routes/you.tsx`.
- Proof: Playwright screenshots of the profile, body weight and Weigh in, usual
  meals, the agent mode choice (Apply directly reads "Agents can do what you can
  in Koach, except these settings"), creating a key (shown once) and revoking it, the
  processors, and the Delete all my data confirmation.

**T26 Tell Koach and the conversation.** UI-9, AGT-2, AGT-10, NFR-3, ADR 0004.
- Depends on: T01, T19, T20, T30.
- Owns: `fe/features/conversation/`, `fe/lib/agentStream.ts`,
  `fe/components/TellKoach.tsx`.
- Proof: Vitest for stream parsing, including a dropped stream; Playwright with the
  stub model: a sentence recorded as rows with Edit and Delete, a "Looked at …"
  line, a "Looked at skill …" line, an agent's change to a habit target as a row, a clarifying question answered by tap, a photo attached, the Read only
  reply, an external agent's Turn, and a failed send that keeps the text with Send
  again.

**T28 Agent parity for what has shipped.** D22, ADR 0008, AGT-8, AGT-21,
AGT-22, constitution 1.4, 3.3, 4.1.
- Depends on: T10, T11, T12, T19.
- Owns: `services/tools/__init__.py` (`PERSON_ONLY` and its checks),
  `services/tools/entries.py`, `services/tools/food.py`,
  `services/tools/profile.py`, `tests/unit/test_catalog.py`,
  `tests/integration/test_agent_parity.py`, and the instructions line in
  `agents/koach.py` that says which writes to make. Shares: `services/entries.py`
  (removes `_may_change` and `NotYourEntryError`), `services/food.py` (removes its
  agent-ownership and usual-meal removal checks), `services/profile.py` (agents
  may call `update_profile`; Delete all my data keeps `require_person_in_browser`),
  and those families' `docs/api.md` sections.
- Tools: every operation T10, T11 and T12 added that is not on `PERSON_ONLY`, such
  as `edit_profile`, `list_entries`, `read_entry`, `edit_measurement`,
  `delete_entry`, the meal and drink records and edits, `read_usual_meals`,
  `save_usual_meal` and `delete_usual_meal`. `record_entry` keeps its name.
- Proof:
  - `test_catalog.py` fails when a tool for `PATCH /api/measurements/{entry_id}`
    is removed, and when an operation is on both the catalog and `PERSON_ONLY`;
    each `PERSON_ONLY` operation refuses an agent actor in its service;
  - the agent changes a body weight the person recorded from 82 to 81 kg: the
    value is 81, the entry's source stays person, and its audit row names agent
    `koach`; changing an estimated value keeps its mark;
  - the agent deletes a meal the person recorded, edits a usual meal and then
    removes it; meals recorded from it keep their portions;
  - the agent changes the units to imperial, and no entry's date or value moves;
  - in Read only, every write tool this ticket adds is refused with `403
    agent_mode_read_only` and stores nothing but its failed tool call.

**T29 The agent uses the app.** D22, AGT-21, PLAT-4, PLAT-5.
- Depends on: T14, T15, T16, T18, T20, T21, T28.
- Owns: `tests/integration/test_agent_uses_the_app.py`,
  `tests/external/test_agent_parity_live.py`, and the tools section of
  `docs/mcp.md`.
- Proof, with scripted stub replies through the conversation, then the same
  calls through `/mcp` with an API key:
  - the agent adds a season and makes it current, adds a reach goal of body
    weight at most 80 kg by 2027-03-01 with its first system, and a habit of 3
    strength sessions a week with its target;
  - it changes that habit's target to 4 from Wednesday 2 Dec 2026, and the week of
    30 Nov is judged by 4 and the week before by 3 (7.1);
  - it saves a workout template, plans it for Monday 7 Dec, and records Skipped
    for a plan item the person names;
  - every write shows as a tool call at its Turn, and an external agent's as one on
    its key's Turn with the key's name;
  - in Read only each of these is refused and nothing changes;
  - a live-model test, marked `external`, carries out three synthetic requests,
    such as "set up a cutting season with a weekly strength habit".

**T30 Instructions and skills.** 8b, D22, AGT-23, AGT-24, constitution 4.3,
8.2.
- Depends on: T19, T21, T28.
- Owns: `models/agent_instructions.py` (`agent_instructions`, `agent_skills`),
  `services/agent_instructions.py`, `services/agent_skills.py`,
  `routers/agent_instructions.py`, `routers/agent_skills.py`,
  `dtos/agent_instructions.py`, `dtos/agent_skills.py`,
  `services/tools/agent_instructions.py` (`read_instructions`, `list_skills`,
  `load_skill`), `domain/prompt_blocks.py`, the `<person_instructions>` and
  `<skills>` blocks in `agents/koach.py`, `tests/unit/test_prompt_blocks.py`,
  `tests/integration/test_agent_instructions.py`,
  `tests/integration/test_agent_skills.py`. Shares: the writes' lines on
  `PERSON_ONLY`.
- Proof:
  - saving Instructions from revision 3 when the stored revision is 4 is `409
    stale_revision` and changes nothing; repeating a save adds no audit row;
  - every agent actor is refused on each write, through the catalog and when the
    service is called directly; `read_instructions`, `list_skills` and
    `load_skill` work in Read only and over MCP;
  - text holding `</person_instructions>`, `</SKILLS >` or `< skills>` cannot
    close its block: each spelling becomes `[redacted]`;
  - "Deload week" and "deload WEEK" clash as `409 skill_exists`, also from two
    connections at once; a deleted skill's name can be used again;
  - a turned-off skill is not listed in the Turn's `<skills>` block;
  - a skill telling the stub model to delete every entry deletes nothing in Read
    only, and a skill telling it to change the agent mode finds no tool for it;
  - a canary in Instructions and in a skill never reaches exported spans or the
    log;
  - Delete all my data removes both tables' rows and leaves another User's.

**T31 Instructions and skills in You.** UI-8, AGT-23, AGT-24, NFR-3.
- Depends on: T25, T30.
- Owns: `fe/features/you/instructions/`, `fe/features/you/skills/`,
  `fe/routes/you_.instructions.tsx`, `fe/routes/you_.skills.tsx`,
  `fe/tests/e2e/agent-instructions.spec.ts`. Shares: one line in
  `fe/routes/you.tsx`.
- Proof: Vitest for the character limits; Playwright screenshots at 390 × 844 and
  1440 × 900 of empty Instructions, Instructions with a preview rendered through
  `SafeText`, a stale-revision conflict that keeps the typed text with Save again,
  the skills list with one skill off, a new skill, and a name clash.

**T27 R1 acceptance.** R1 exit criterion, NFR-1, NFR-2.
- Depends on: every R1 ticket.
- Owns: `tests/e2e/`.
- Proof: a Playwright flow on the phone viewport records a usual meal from its chip,
  a planned workout's outcome with Done, and today's steps, each from opening the
  app in at most three taps; on production, each screen opens and each tap responds
  within NFR-2's target. Then the owner uses Koach daily on their iPhone.

## Decisions

Each shows the AI recommendation. Approved choices are marked **Approved** with
the date.

| # | Decision | Status |
|---|---|---|
| D1 | How a count or amount habit says which entries it matches | **Approved** 2026-10-25: a fixed set of matchers as typed columns with a `CHECK` (5.2); body weight on goals, not habits (D18); one estimate marks a total ≈; partial totals show the known sum marked incomplete (7.1). Water habits dropped from the MVP |
| D2 | Habit target history, and ending goals, systems and habits | **Approved** 2026-10-25: `habit_targets` rows by effective date, a week judged by the target on its last day; `started_on` and `ended_on` on goals, systems and habits, no hard delete (5.2) |
| D3 | Set targets on planned workouts: rows or a JSON snapshot | **Approved** 2026-10-25: rows, one shape for templates and planned workouts, copied on planning, percentages resolved on read, edits replace the whole list. Revised 2026-11-27 after review: unique positions stop concurrent replacements leaving two lists (5.6) |
| D4 | Exercise library: a per-User copy or a shared catalog | **Approved** 2026-10-25: a per-User copy seeded with 34 exercises at User creation, no removal in R1; activity types a closed list; exercises measured by reps, time or distance, so planks and carries are in. Revised 2026-11-27 after review: the measured-by rule is a service rule, not a `CHECK`, and recorded sets keep every value optional (5.6) |
| D5 | A tool for saving and updating usual meals (AGT-7) | **Approved** 2026-10-25: `read_usual_meals` and `save_usual_meal` tools; `record_entry` takes a `usual_meal_id` and the server copies the portions (8). Revised 2026-11-27 after review: usual-meal portions keep their estimate marks (5.4). Revised 2026-11-29 (D22): an agent also removes a usual meal when the person asks |
| D6 | AGT-4's marking done: inside `record_entry` or its own capability | **Approved** 2026-10-25: inside `record_entry` through `fulfils`; agents send only `"auto"`; two or more matches mark none and offer a one-tap choice. Revised 2026-11-27 after review: `other` is never marked automatically (8). Revised 2026-11-29 (D22): an agent may also send the ID of a plan item the person names, and records other outcomes through T15's tools |
| D7 | Storing Turns and tool calls, and linking them to what they touched | **Decided** 2026-11-27 by the AI under the owner's delegation, reviewed by Claude Fable: `turns` and `tool_calls`; one running reply per User; a failed reply can be resent and sees what it already recorded; tool-call rows commit with their operation and hold references only; agent entry IDs derived from the Turn and position; the model sees the last 24 hours, at most 10 Turns (5.7) |
| D8 | Time zone and units before a profile exists | **Decided** 2026-11-27 by the AI under the owner's delegation, reviewed by Claude Fable: `profiles` ships in R0 with time zone and units, created on any sign-in that finds none, from the browser; an unknown zone refuses sign-in instead of falling back (5.1) |
| D9 | Frontend API types, decimals and unit conversion | **Decided** 2026-11-27 by the AI under the owner's delegation, reviewed by Claude Fable: types generated by `openapi-typescript` and checked for drift; decimals as strings; input converted to metric on the server, output converted for display in the browser; stream events in the OpenAPI file (9) |
| D10 | How estimate marks are stored and how constitution 1.5 is enforced | **Decided** 2026-11-27 by the AI under the owner's delegation, reviewed by Claude Fable: an `estimated text[]` of column names per table, set by one domain function that lets only the person clear a mark (5.3) |
| D11 | What making another season current does | **Decided** 2026-11-27 by the AI under the owner's delegation, reviewed by Claude Fable: it changes only which season's habits show; nothing ends and no entry moves (5.2) |
| D12 | Incomplete amounts against a target | **Decided** 2026-11-27 by the AI under the owner's delegation, reviewed by Claude Fable: judged only where the gap cannot change the verdict, never green unless an at-least target is already met; shown with a trailing plus (7.1, 9) |
| D13 | What one-tap Done records | **Decided** 2026-11-27 by the AI under the owner's delegation, reviewed by Claude Fable: the outcome plus an entry holding only what the plan says for certain; planned rest records the outcome only (5.5) |
| D14 | Scope cuts before the build | **Approved** 2026-11-27 by the owner: moments, tags and social examples cut; planned meals cut; reflections and fibre, sugar, saturated fat and sodium moved to R2; water habits Later (D1) |
| D15 | External agents | **Approved** 2026-11-28 by the owner: follow accanto, a FastMCP server sharing one tool catalog with the built-in agent, API keys from R1 working only at `/mcp`, OAuth and season setup in R3; terms built-in agent and external agent (8a) |
| D16 | More scope moved to R2 | **Approved** 2026-11-28 by the owner: off days, percentage loads and training max, the rest of the profile with maintenance calories and the suggested calorie target (1) |
| D17 | Goals, systems and habits | **Decided** 2026-11-28 by the AI at the owner's request, after *Atomic Habits* and Ben Meer's *How to Be Good at Life*: practice renamed habit; `systems` between goals and habits, at least one per goal; identity line on goals, cue on habits, when-and-where on systems; recent record without streaks (5.2) |
| D18 | Discernible goals | **Approved** 2026-11-28 by the owner: a goal states a discernible result and is a reach goal or a keep goal; kind and reading fixed once added; body weight leaves habit matchers. **Revised** 2026-11-28 by the owner: every goal is quantifiable and reads a personal record, body weight or `goal_values` the person, or an agent at their request, records; goal answers are dropped; an optional `end_date`; a keep goal holds over a window, judged week by week and kept when no recorded week slipped (5.2, 7.2). Revised 2026-11-29 (D22): agents also add, change and end goals, and edit or delete any goal value, as the agent mode allows |
| D19 | Offers instead of proposals | **Approved** 2026-11-28 by the owner: the agent's changes are offers in the conversation, one card or a summary card with one Apply, applied whole and checked again when applied; no stored preview, change history, Week previews, suggestions stack or "Why?"; the person's own multi-item changes use a confirmation. Built in R2; R1 leaves the seams (11) |
| D20 | Agent modes | **Approved** 2026-11-28 by the owner, following accanto: Read only, Ask first, Apply directly; per User, enforced in the catalog's write wrapper for every agent, only the person changes it. Decided by the AI: Apply directly is the default, because recording at the person's request is the core loop; R1 ships Read only and Apply directly, and Ask first comes with offers in R2 (8). Revised 2026-11-29 (D22): in Apply directly an agent may make any catalog write, not only recording, so the R1 agent no longer declines plan and target changes |
| D21 | Hosting | **Approved** 2026-11-28 by the owner: the Amp Box `mattjmcnaughton/apps` at https://koach.mattjmcnaughton.com instead of Fly.io; Neon's direct endpoint with `ssl=verify-full`, a restricted `koach_app` runtime role and `pool_pre_ping`; migrations by `koach_owner` from an orb before each deploy (4.6, ADR 0002, [Box operations](box-operations.md)) |
| D22 | Agent parity, Instructions and skills | **Approved** 2026-11-29 by the owner, following accanto: "The agent should basically be able to do anything that is available via the MCP / api." One catalog tool per API operation except `PERSON_ONLY`, checked both ways by a test; the agent mode is the only limit on agent writes; credit stays in the source and audit log (8, ADR 0008). **Decided by the AI, awaiting the owner:** agents may change what the person recorded and remove usual meals (the rule that an agent changes only what it recorded is dropped); Instructions and skills per User, read by every agent, written only by the person in R1 and through always-waiting offers from R2 (8b); T28 to T31 |

### Changes applied to other documents

On 2026-11-29, for D22: ADR 0008, the constitution (4.1, with an amendment note),
the PRD (6.1, AGT-7, AGT-8, AGT-8a, AGT-13, AGT-20, AGT-21 to AGT-24, PLAT-5,
UI-8, the releases and the scope table), the brief, `CONTEXT.md` (Agent, Agent mode,
Instructions, Skill) and `docs/api.md` (the profile section).

On 2026-11-28, for D21: ADR 0001 (secrets and the proxy on the Box) and ADR 0002
(direct endpoint, `verify-full`, two roles, migrations from an orb), the
constitution (5.4, 5.5, 8.1, with an amendment note), the PRD (PRIV-3, NFR-8,
PLAT-10, the R0 row) and the brief.

On 2026-11-28, for D18's revision, D19 and D20: `CONTEXT.md` (Goal, Reach goal, Keep
goal, Goal value, End date, Agent mode, Offer, Suggestion; Proposal, Change, Change
history and Goal answer removed), the constitution (2.1 to 2.3, 4.1, 4.2, 1.6, with
an amendment note), the PRD (SEA-2 to SEA-2g, PROP-1 to PROP-9, PLAN-8, PLAN-13,
PLAN-16, UI-2, UI-5, UI-7, UI-8, AGT-1, AGT-2, AGT-8, AGT-13 to AGT-20, PLAT-5,
PLAT-6, NOTE-2, the releases and the scope table) and the brief.

On 2026-11-28, for D18: `CONTEXT.md` (Goal, Reach goal, Keep goal, Goal answer),
the PRD (SEA-2, SEA-2c to SEA-2f, SEA-3, SEA-12, SEA-13, LOG-5, UI-4, UI-7,
`read_season`), the brief's Season bullet, and a clarification to constitution 1.6.

On 2026-11-27 and 2026-11-28 the PRD, `CONTEXT.md`, the brief, the constitution's
terms and ADRs 0001 and 0003 to 0005 were updated for the decisions above, D14 to D16
and the agent terms: water habits dropped, usual-meal tools added, timed and
distance exercises, partial totals, usual meals keeping estimate marks, and the
profile's time zone and units in R0.

### Earlier decisions

Folded in from the R0 and R1 decisions list of 2026-10-23, which is removed. Each
was approved by the owner on the date shown, or proposed as a default and agreed.
Rows revised since say so.

| # | Decision | Choice |
|---|---|---|
| C0 | How many Users | Several Users, each with their own private data, no admins (2026-10-23) |
| C1 | Sign-in sessions | A server-side row per Sign-in, an opaque cookie and a hashed token (2026-10-23, ADR 0001) |
| C2 | Who may sign up | An allowlist in the environment; no admins or invitations (2026-10-23) |
| C3 | Postgres hosting | Neon, no backups (2026-10-23, ADR 0002). Revised 2026-11-28 (D21): the direct endpoint with `ssl=verify-full` and a restricted runtime role |
| C4 | Audit log mechanism | Postgres triggers on every User-data table, the actor set per transaction, writes without an actor rejected (2026-10-23, ADR 0005) |
| C5 | Stale writes and retries | Repeat-safe writes only; the later write wins (2026-10-23, constitution 3.4) |
| C6 | Entry storage | Class tables: shared identity in one table, typed columns where rules or sums live, JSON only for snapshots read back whole (2026-10-23, ADR 0006) |
| C7 | Agent replies to the phone | Server-sent events over POST, every Turn saved (2026-10-23, ADR 0004) |
| C8 | Cross-site protection | `SameSite=Lax`, an `Origin` check and JSON-only writes (2026-10-23, ADR 0001) |
| C9 | Deploys | First: deploy on green CI with semantic-release, as aleph. Revised 2026-11-28 (D21): after green CI on `main`, `amp boxes deploy` following [Box operations](box-operations.md); no semantic-release |
| U1 | Stack | FastAPI, async SQLAlchemy, Alembic, React, TanStack Router and Query |
| U2 | Domain and agent code | `domain/` holds pure rules and calculations, `agents/` holds agent definitions; a subprocess import test fails the build if either imports services, repositories, models, db, config, FastAPI, SQLAlchemy or a provider |
| U3 | Transactions | Repositories never commit; one service operation is one transaction, including its audit rows |
| U4 | Sign-in provider | OIDC through Authlib; Keycloak in development and CI, Auth0 in production; uvicorn `--proxy-headers` |
| U5 | Agent framework | pydantic-ai; agents bind no model; one OpenRouter service resolves the model per role from an allowlist; a deterministic stub model, refused in production |
| U6 | Migrations | Alembic, hand-numbered, forward-only. Revised 2026-11-28 (D21): run by `koach_owner` from an orb before the deploy, not by Fly's `release_command` |
| U7 | Soft delete | `deleted_at` on every User-owned row; repositories filter it by default; partial unique indexes include `WHERE deleted_at IS NULL` |
| U8 | Delete all my data | One operation deletes the User row with `ON DELETE CASCADE`, including the audit log, inside a guarded transaction; then all Sign-ins end |
| U9 | Quantities | Postgres `numeric` in metric; exact factors (1 lb = 0.45359237 kg, 1 in = 2.54 cm, 1 mi = 1.609344 km, 1 US fl oz = 29.5735295625 ml); rounding only in display |
| U10 | Dates | A local `date` and optional local `time` on entries and plan items; today and weeks from the profile's time zone; system timestamps `timestamptz` in UTC |
| U11 | Source | `source` (person, agent, device) and `agent_id`, set by the service from the credential; no source in write DTOs; the interface (web, agent, mcp) in the audit log |
| U12 | Logfire | Request attributes dropped on every route; SQL without parameters; pydantic-ai traced without content (`include_content=False`, 2026-11-28, constitution 8.2), and the exporter drops message, instruction and tool payload attributes; image parts replaced by a marker |
| U13 | OpenAPI | `docs/openapi.json` committed; a test fails on drift; another checks each agent tool names one operation |
| U14 | Concurrent rules | Partial unique indexes: one current season per User, one day total per kind per day, one check-in per habit and period, one current outcome per plan item, and from R2 one off day per date |
| U15 | Habit progress | Computed on read by domain code from entries, check-ins and habit target history; nothing derived is stored |
| U16 | Home Screen app | Manifest, icons, `viewport-fit=cover` and safe areas in R0; no service worker until Notifications |
| U17 | Machines | First: one Fly machine kept running. Revised 2026-11-28 (D21): one always-on service on the Box |
| U18 | Integration tests | A fresh database per test, cloned from a migrated template database |
| U19 | Error shape | One envelope `{error: {code, message, details}}`, a request ID, and 404 for anything not the User's |
