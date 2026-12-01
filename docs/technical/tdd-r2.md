# TDD: R2 Offers and programs

Status: ready to build as defaults, 2026-11-29. Written by the AI so R2 can
start building when R1 is done. The owner is away, and the Space adopted the AI's
recommendation for every open product question (Q1 to Q17) and every decision
(D23 to D33, ADRs 0009 and 0010) as a **default (recommendation), awaiting
Matt**: builders build to it, and the owner can veto any of them. The body states
each default where it applies, marked "(Qn default, awaiting Matt)". A veto
changes this document first, then the tickets it names (constitution 7.3).
Section 12 is the ticket list.

**Status, 2026-12-01:** built. All of R1 has landed, and so has every R2 ticket
but T55: T40, T42, T47 and T54 (wave 1), T41, T43, T44, T45, T48 and T50 (wave 2),
and T46, T49, T51, T52 and T56 (wave 3), all live on production. T55's
acceptance flow passes on its branch and goes to `main` through the merge queue.
R2 is done once the owner has run the release gate (section 10) on their iPhone.
The defaults are still awaiting Matt, except two that later releases overtook:
**Q1**, because R3's T59 removed `403 agent_mode_ask_first_mcp` and put
`offer_changes` on MCP, so Ask first now drafts an external agent's writes as
offers, and T61 added season setup as one offer (TDD R3); and **Q5**, because
R4's T63 added the home city to the profile with the weather (TDD R4). The notes
below on what had not landed, and on Q1's and Q5's R2 behaviour, describe the
design as drafted.

Builds on the [PRD](../product/prd.md) (the R2 row in section 4), [CONTEXT.md](../../CONTEXT.md),
the [constitution](../constitution.md), the [R0 and R1 TDD](tdd-r0-r1.md), which
this document follows in shape and whose rules and decisions D1 to D22 still hold,
ADRs [0001](../adrs/0001-sign-in-with-oidc-and-revocable-sign-ins.md) to
[0008](../adrs/0008-agents-can-do-what-the-api-does.md), and the two ADRs this TDD
proposes: [0009](../adrs/0009-offers-wait-in-the-conversation-and-apply-whole.md)
(offers) and [0010](../adrs/0010-suggestion-runs-start-agent-turns-that-only-offer.md)
(suggestion runs). Offers follow accanto's pending changes (its TDD 03, 10 and 26,
and `services/agent_writes.py`), changed where Koach's PRD is stricter; 6.8 lists
what is taken and what is changed.

## 1. Scope

- **R2:** PROP-1 to PROP-6, PROP-8, PROP-9; AGT-13 (`offer_changes`), AGT-14,
  AGT-15 (after a strength session and on request), AGT-18, AGT-19, AGT-20 (Ask
  first), AGT-12; AGT-22 (applying and declining offers join the person-only
  operations); AGT-23 and AGT-24 (agent changes as offers, the Instructions
  interview, drafting a skill with Koach); PLAN-1 (refused on an off day), PLAN-8
  to PLAN-10; TRN-3 (percentage loads), TRN-7, TRN-7a, TRN-9, SEA-9, SEA-10,
  SEA-11 (the off mark); ACC-3 (whole), ACC-5, ACC-6; LOG-1 and LOG-6
  (reflections); FOOD-2 (fibre, sugar, saturated fat, sodium); UI-2 (the off day
  state and "Koach has an offer"), UI-4 ("Off"), UI-5 (off days), UI-6 (the
  Reflections filter), UI-8 (the rest of the profile, the calorie calculations and
  adopting, progression rules by activity type), UI-10 ("How was today?", and
  chips hidden on off days).
- **Exit criterion (PRD):** a program the agent offered runs for a week, and a
  progression suggestion is applied (T55).
- **Not here:** offering through the MCP server and season setup as one offer
  (R3; in R2, Ask first refuses external agents' writes, Q1 default, awaiting Matt), OAuth (R3), the daily review, its
  scheduled job, its budget and the weather (R4), Notifications, pause and resume
  (R5), supersets (no release chosen). Section 11 lists what R2 leaves for them.
- **R1 that R2 builds on and that had not landed** when this was drafted (all
  of it has landed since): T13 to T15
  (exercises, templates, plans), T20 (the built-in agent's instructions and
  `fulfils: "auto"`), T22 to T24 (Today, Week, Season), T27 (R1 acceptance), T28
  (agent parity and `PERSON_ONLY`) and T29. Section 12 names each R2 ticket's
  dependence on them. This design assumes they land as the R1 TDD describes; where
  R2 needs something R1 does not promise, it says so (5.5, `template_id`).

## 2. Domain rules touched

Constitution 7.3. Each rule, where this document designs it, and the ticket whose
proof tests it. Expected values in the worked examples are worked out by hand.

| Rule | Designed in | Proved by |
|---|---|---|
| 1.1 Unknown is absent, never zero | 5.1 (no weight, no estimate), 5.4 (no max) | T44, T47 |
| 1.2 Recording never rewrites the plan | 5.5 (only unrecorded workouts change) | T48 |
| 1.5 Estimates stay marked | 5.3 (reflections, nutrients), 6.4 (applied writes keep the agent's marks) | T40, T45 |
| 1.6 Derived values are derived; a training max is the person's | 5.1, 5.4 | T44, T47 |
| 1.7 History is preserved | 5.4 (a training max from a date), 5.5 (programs copy targets) | T47, T48 |
| 1.8 Recording asks for the least | 5.3 (a reflection needs only its date) | T45 |
| 1.9 Failures are explicit; background work reports waiting, done or failed | 6.4 (refused offers), 7 (suggestion runs) | T40, T51 |
| 2.1 Nothing an agent originates takes effect until confirmed | 6, 7 | T40, T51 |
| 2.2 An offer applies whole or not at all, only by the person | 6.4 | T40 |
| 2.3 No undo; the conversation shows each offer's state | 6.5 | T40, T41 |
| 3.4 Retries are safe; concurrent rules hold | 6.4 (applied once), 5.2 (one off day per date), 7 (one run per session) | T40, T42, T51 |
| 4.1 Agents do what the API does, as the agent mode allows | 6.2 (Ask first), 6.6 (`ALWAYS_OFFERS`) | T40, T52 |
| 4.2 Tool calls visible; offers at their Turn | 6.1, 6.5 | T40, T41 |
| 4.3 Agent output validated and rendered safely | 6.3 (server-written lines), 6.6 (drafted Markdown through `SafeText`) | T40, T41, T52 |
| Terms: Offer, Suggestion, Agent mode | 6, 7 | T40, T51 |
| Terms: Off day | 5.2 | T42 |
| Terms: Training max, Estimated one-rep max, Set target | 5.4 | T47 |
| Terms: Program, Workout template | 5.5 | T48 |
| Terms: Progression rule | 5.6 | T50, T51 |
| Terms: Activity level, Maintenance calories, Calorie aim, Habit target | 5.1 | T44 |
| Terms: Reflection, Portion | 5.3 | T45 |

## 3. Architecture

Unchanged from the R1 TDD (section 3, ADR 0003, ADR 0008). R2 adds:

- `services/offers/`: drafting, applying and declining offers, and `lines.py`,
  the server-written line for each catalog write (6.3). The catalog's write wrapper
  in `services/tools/__init__.py` calls into it; nothing else does.
- `services/suggestion_runs.py` and `agents/suggestions.py`: agent Turns the
  server starts, which can only offer (7, ADR 0010).
- `services/confirmations.py`: the preview-and-confirm shape every PROP-9 change
  uses (5.7).
- Domain additions, pure and unit-tested: `domain/calories.py`,
  `domain/percent_load.py`, `domain/programs.py`, `domain/progression_rules.py`,
  and the off-day step in `domain/habit_progress.py` and `domain/recent_record.py`.

## 4. What R2 changes in R1's shared pieces

- **The agent mode** gains `ask_first`: the `CHECK` on `profiles.agent_mode` is
  widened in an additive migration, and `PUT /api/agent-mode` accepts it (T40).
  The default stays `apply_directly` (D20).
- **The write wrapper** (`_write` in `services/tools/__init__.py`) decides, in the
  write's own transaction and after reading the mode `FOR SHARE`, whether to run,
  draft or refuse (6.2). Read only also refuses `offer_changes`.
- **`Actor`** gains `offer_id: UUID | None`, set only while an offer is applied
  (6.4), and `PERSON_ONLY` gains apply and decline (AGT-22).
- **`turns`** gains `kind` (`reply` | `suggestion`, default `reply`) and `hidden`
  (default false) for suggestion runs (7); **`tool_calls`** gains a nullable
  `offer_id` (R1 TDD 11).
- **Stream events** (ADR 0004) gain `offer`, sent when a drafted write joins the
  Turn's offer, and the terminal `done` carries the Turn's `offer_id` when it has
  one.

## 5. R2 data model

As in the R1 TDD: each subsection lists its tables, columns (nullable unless
stated), constraints, and how each write is repeat-safe. Every new User-data table
uses the T03 migration helper (trigger, `deleted_at`, User foreign key).

### 5.1 The rest of the profile and the calorie calculations (ACC-3, ACC-5, ACC-6)

```sql
profiles (
  ...,                      -- time_zone, units, agent_mode from R0 and R1
  birth_date      date,
  sex             text,     -- 'female' | 'male' (Q4 default, awaiting Matt)
  height_cm       numeric,  -- exact metric; entered in cm or in ft and in (U9)
  activity_level  text,     -- one of five levels, below (Q3 default, awaiting Matt)
  calorie_aim     int       -- kcal a day, signed, e.g. -500; absent until set
)
-- home location: not in R2; it comes with R4's weather ADR (Q5 default, awaiting Matt)
```

All nullable; `PATCH /api/profile` (the existing operation and tool `edit_profile`)
sets them, and setting a value again writes nothing. `height_cm` is above 0 and
below 300, `birth_date` before today, `calorie_aim` between −2,000 and 2,000.

**Maintenance calories and the suggested calorie target (D28, ACC-5, constitution
1.6).** `domain/calories.py` computes both on read, never stores them:

1. Age is whole years on today's date in the profile's time zone.
2. Body weight is the latest measurement of body weight by date and time
   (LOG-5), in kg. It is marked ≈ when that measurement is an estimate.
3. Resting energy (Mifflin–St Jeor) is 10 × kg + 6.25 × cm − 5 × age, plus 5 for
   male or minus 161 for female (Q4 default, awaiting Matt).
4. Maintenance calories are resting energy × the activity level's factor,
   rounded to the nearest 50 kcal, halves up. The levels and factors are
   sedentary 1.2, lightly active 1.375, moderately active 1.55, very active
   1.725 and extra active 1.9 (Q3 default, awaiting Matt).
5. With a calorie aim, the suggested calorie target is the rounded maintenance
   calories plus the aim, rounded to the nearest 50 kcal. Rounding the rounded
   value keeps the shown calculation adding up ("2,700 − 333 ≈ 2,350").
6. Anything missing is named, never guessed (constitution 1.1): no body weight
   reads "A weight is needed"; a missing birth date, sex, height or activity level
   is named the same way, such as "Sex is needed for this estimate", and no
   averaged formula stands in (Q4 default, awaiting Matt). Without a calorie aim only maintenance calories show.

The result carries each input and step, so You and the agent show the calculation
(AGT-12). Calories burned in training are never added back.

| Profile and latest weight, as of Sun 29 Nov 2026 | Maintenance | Aim | Target |
|---|---|---|---|
| male, born 15 Jun 1991 (35), 180 cm, 80 kg, factor 1.55 | 1,755 × 1.55 = 2,720.25 → 2,700 | −500 | 2,200 |
| same | 2,700 | −333 | 2,367 → 2,350 |
| same | 2,700 | none | — (maintenance only) |
| female, born 29 Nov 1985 (41 today), 165 cm, 62 kg, factor 1.375 | 1,285.25 × 1.375 = 1,767.22 → 1,750 | −250 | 1,500 |
| same, born 30 Nov 1985 (40 today) | 1,290.25 × 1.375 = 1,774.09 → 1,750 | −250 | 1,500 |
| male, 180 cm, 35, no weigh-in ever | "A weight is needed" | −500 | — |
| male, 80 kg ≈ (an estimated weigh-in) | ≈ 2,700 | −500 | ≈ 2,200 |

**Adopting (ACC-6).** `POST /api/calorie-target/adopt {habit_id}` computes the
suggested target again on the server and sets that habit's target from today
through the ordinary habit target operation (R1 TDD 5.2), so earlier days keep
the target that applied then. A habit qualifies when it is a live day habit of the
current season summing calories: with one, You adopts into it; with several, the
person picks; with none, Adopt says to add a calories habit first, and any other
`habit_id` is `409 not_a_calorie_habit`. The adopted target keeps the direction
and tolerance in force; with no target in force it is "about" with ± 150 kcal
(Q6 default, awaiting Matt). Adopting with no calorie aim, or with a missing
input, is `409 calorie_target_unavailable`. Repeating it on the same day sets the
same row. The person adopts in You; an agent adopts at the person's request
through the tool `adopt_calorie_target`, as the agent mode allows.

### 5.2 Off days (PLAN-1, PLAN-8 to PLAN-10)

```sql
off_days (id, user_id, on_date date not null, created_at, deleted_at)
-- unique (user_id, on_date) where deleted_at is null   (U14)
```

- **Setting one** is `PUT /api/off-days/{date} {remove_plan_item_ids}`. The
  confirmation (5.7) lists the date's unrecorded plan items, including planned
  rest (PLAN-10); the request names what it listed. In one transaction the service
  reads them again, refuses with `409 changed_since_listed` and the current list
  when they differ, soft-deletes them, and inserts the off day. Plan items with
  outcomes stay. Repeating it finds the off day and nothing to remove, and returns
  it.
- **Clearing one** is `DELETE /api/off-days/{date}`, at any time, with no
  confirmation; nothing removed comes back. Again changes nothing.
- **Planning on an off day** (PLAN-1) is refused by every planning operation with
  `409 off_day`, and the app offers to clear it. Setting an off day and adding a
  plan item to the same date at once must not leave both (constitution 3.4). A
  constraint cannot span the two tables, so both operations first take
  `pg_advisory_xact_lock` on the User and date, then check. The lock is held by
  Postgres, so it holds across machines, and a two-connection test proves it
  (D26).
- **Progress (PLAN-9).** Step 1 of R1 TDD 7.1 runs: a day habit on an off day
  reads **off** and is not judged; the recent record (SEA-11) marks it off. Week
  habits count entries recorded on off days, against an unchanged target; a week
  amount on a day total already skips off days in its "incomplete" check (7.1 step
  5).
- **Agents.** No suggestion concerns an off day: a suggestion run refuses to draft
  a write dated on one (7), and a strength session on an off day starts no run
  (AGT-15). The agent still answers and records. An agent sets and clears off days
  through `set_off_day` and `clear_off_day`, as the agent mode allows; it passes
  the IDs it read with `preview_off_day`, so it too cannot remove plan items it did
  not name.

| Recorded | Day habit "Steps ≥ 8,000" on Wed 2 Dec | Week habit "Strength ≥ 2", week of 30 Nov |
|---|---|---|
| Wed 2 Dec an off day, no steps | off | judged as usual |
| Wed 2 Dec an off day, 4,100 steps | off (the entry stays in the log) | — |
| a strength session on off day Wed 2 Dec, one on Fri 4 Dec | — | 2 / 2, reached |
| off days Mon to Sun, no sessions | off every day | 0 / 2 (PLAN-9: judged as usual) |

### 5.3 Reflections and the four extra nutrients (LOG-6, FOOD-2)

```sql
reflections (                 -- class table under entries (ADR 0006); kind 'reflection'
  entry_id uuid primary key references entries,
  energy smallint, mood smallint, soreness smallint, stress smallint,
  sleep_quality smallint,     -- each 1 to 5 (CHECK)
  note text,                  -- any length
  estimated text[] not null default '{}'   -- D10
)
-- portions, meals (totals) and usual-meal portions gain:
fibre_g numeric, sugar_g numeric, saturated_fat_g numeric, sodium_mg numeric
```

- A reflection needs only its date, like every entry (constitution 1.8); an empty
  one is allowed. Several a day are allowed: a reflection is a point in time. It
  is recorded with `POST /api/reflections` and edited with `PATCH
  /api/reflections/{entry_id}`; it is deleted, read and listed with R1's entry
  operations, whose kinds gain `reflection`.
- The `reflections` matcher (R1 TDD 5.2) counts them. The habit `CHECK` and the
  `nutrient` parameter widen to fibre, sugar, saturated fat and sodium; each sums
  like protein (7.1 step 5), from meals only, and a portion without the value
  makes the total incomplete.
- The estimate rules of D10 apply to every new column: the `estimated` `CHECK`
  lists widen, and an agent's photo estimate marks each of the four it fills.
  Usual meals copy them (D5).
- The chip "How was today?" (UI-10) appears from 18:00 in the profile's time
  zone (Q13 default, awaiting Matt) until a
  reflection is recorded that day, never on an off day. Earlier gains the
  Reflections filter (UI-6).

### 5.4 Training max and percentage loads (TRN-3, TRN-7, TRN-7a)

```sql
training_maxes (
  id, user_id, exercise_id not null,
  effective_from date not null,
  load_kg numeric not null            -- > 0, exact metric (U9)
)
-- unique (exercise_id, effective_from) where deleted_at is null
```

- `PUT /api/exercises/{id}/training-maxes/{effective_from} {load}` sets one,
  replacing that date's row, so a repeat sets the same value; `DELETE` removes it.
  It is the person's own number, never an estimate, with no `estimated` column
  (constitution 1.6). An agent sets one only at the person's request, with the
  number they state. Only exercises measured by reps take one.
- `set_targets.load_kind = 'percent'` is now accepted (R1 refused it): templates
  and planned workouts store only `load_percent`, above 0 and at most 100.
  A percentage on a bodyweight-plus-added exercise is refused with `422`, since
  such exercises have no estimated one-rep max (TRN-6) (Q16 default, awaiting Matt).
- **Resolving a percentage (TRN-7)** is `domain/percent_load.py`, on every read
  of a template or planned workout. For a planned workout dated `d`, with
  `basis_day = min(d, today)`:
  1. the training max whose `effective_from` is the latest on or before `d`;
  2. otherwise the best estimated one-rep max (TRN-6) from working sets recorded
     on the 56 days before `basis_day` (`basis_day − 56` to `basis_day − 1`);
  3. otherwise unknown: "75% of 1RM, no recent sets", never a guess.
  A template has no date, so it resolves as of today. The read returns the basis
  (`training_max` or `estimated_one_rep_max`), its value, and the exact load; the
  frontend shows "75% of training max 215 lb ≈ 160 lb" with the load rounded for
  display to the nearest 5 lb or 2.5 kg, in the exercise's unit (Q7 default, awaiting Matt). Nothing resolved is stored, so a later training max never changes
  how an earlier planned workout reads (constitution 1.7).

| Back squat, measured by reps, unit lb | Planned workout | Reads |
|---|---|---|
| training max 215 lb from 2 Nov | 75% on Mon 23 Nov | 75% of training max 215 lb = 161.25 lb, shown ≈ 160 lb |
| also 220 lb from 1 Dec | 75% on 23 Nov | still 215 lb |
| also 220 lb from 1 Dec | 75% on 7 Dec | 75% of training max 220 lb = 165 lb |
| no training max; 100 kg × 5 on 10 Nov (116.67), 110 kg × 3 on 20 Nov (121.0) | 80% on 23 Nov | 80% of 1RM 121 kg = 96.8 kg, shown ≈ 97.5 kg |
| no training max; 110 kg × 3 on 20 Nov | 80% on 23 Nov, today 29 Nov | the same: the window ends 22 Nov |
| no training max; only 130 kg × 1 on 20 Sep | 80% on 23 Nov | unknown: 20 Sep is before 28 Sep |
| no training max; 140 kg × 1 on 23 Nov itself | 80% on 23 Nov | ignores 23 Nov's own sets |
| no training max; 110 kg × 3 on 26 Nov | 80% on Mon 14 Dec, today 29 Nov | 96.8 kg (window before today) |
| no training max; a 110 kg × 3 warm-up only | 80% on 23 Nov | unknown |

### 5.5 Programs and "this and later weeks" (PROP-1, PROP-2, D29)

```sql
programs (id, user_id, name text not null, system_id uuid,   -- SEA-2a: runs in a system
          weeks int not null,                                -- 1 to 52
          created_at, deleted_at)
program_slots (id, user_id, program_id not null,
               week int not null, weekday int not null,      -- 1..weeks; 1 = Monday
               position int not null, template_id uuid not null)
-- unique (program_id, week, weekday, position) where deleted_at is null
program_runs (id, user_id, program_id not null, starts_on date not null,
              created_at, deleted_at)
planned_workouts (
  ...,
  template_id    uuid,   -- the template it was planned from (R1: see below)
  program_run_id uuid,   -- set when a program run planned it
  program_week   int     -- the program's week, shown as "week 4"
)
```

- **A program** is a sequence of workout templates by week and weekday, and may
  run in a system. `POST /api/programs` takes its whole slot list with a
  client-chosen ID; `PATCH` replaces the name, system or whole slot list, with
  unique positions so two overlapping saves conflict, as templates do (R1 D3).
  Editing a program never touches planned workouts already made from it
  (constitution 1.7). Removing one soft-deletes it and takes it out of the list; the
  workouts it planned are ordinary plan items and stay, still marked with the
  program and week (Q17 default, awaiting Matt). There is no program editor by hand (PRD section
  2): the person sees programs and starts them, and programs arrive as offers.
- **`template_id`.** "This and later weeks" (PROP-2) needs each planned workout's
  template. If T15 does not already store it, T48 adds the column; workouts
  planned before then have none and are not offered in "this and later weeks".
- **Starting a program** is a run, so the same program can start again. The
  confirmation (5.7) is `GET /api/programs/{id}/start-preview?starts_on=`, which
  lists every planned workout it would add, with its date, template and week, and
  any slot it would leave out. Week 1 is the start date's Monday-to-Sunday week;
  its slots before the start date are left out (Q10 default, awaiting Matt), and a slot on an
  off day is left out as "Not planned: off day" (Q11 default, awaiting Matt). Both are listed in
  the confirmation. `POST /api/program-runs {id, program_id,
  starts_on, slots}` names what it listed and, in one transaction, refuses with
  `409 changed_since_listed` when the list differs, then plans each workout as R1's
  planning does: targets copied from the template, ID derived from the run and the
  slot (`uuid5(run_id, "week/weekday/position")`), so a repeat creates nothing new.
  Each takes `program_run_id`, `program_week` and `template_id`.
- **"This and later weeks"** starts from an unrecorded planned workout `P` with a
  run and a template. `GET /api/planned-workouts/{id}/later-weeks` lists the
  unrecorded planned workouts of the same run and template with a week at or after
  `P`'s, `P` first. `PUT /api/planned-workouts/{id}/later-weeks {exercises,
  planned_workout_ids}` replaces each one's whole exercise and set list (R1 D3),
  in one transaction, after checking the list as above. A workout that gained an
  outcome since the list was shown changes the list, so the request is refused and
  nothing changes (constitution 1.2). `P` without a run is `409 not_in_program`.
- **The first program** is offered by the built-in agent (PROP-1, AGT-14): one
  offer that creates the templates, the program and its run. Its lines (6.3) list
  "Start Strength block on Mon 7 Dec: 8 workouts", and the offer counts the
  workouts. Applying it runs `create_template`, `create_program` and
  `start_program` in one transaction, with the slots the draft listed.

Worked example: a 4-week program with "Upper A" on Monday and "Lower A" on
Thursday, started on Mon 7 Dec 2026, plans 7, 10, 14, 17, 21, 24, 28 and 31 Dec,
weeks 1 to 4. If Lower A of week 2 (Thu 17 Dec) is done and the person then
changes Upper A of week 2 for "this and later weeks", the list is 14, 21 and 28
Dec. If 21 Dec gains an outcome before Confirm, the confirm is refused and the
sheet shows 14 and 28 Dec.

### 5.6 Progression rules (TRN-9, SEA-9, D30)

```sql
progression_rules (
  id, user_id,
  activity_type       text,  -- kept across seasons, set in You
  system_id           uuid,  -- for that system's season (SEA-9)
  workout_exercise_id uuid,  -- an exercise in a workout template, not in a planned workout
  text text not null         -- the person's words, at most 1,000 characters
)
-- CHECK: exactly one of the three scopes is set
-- unique on each scope where deleted_at is null
```

- `PUT /api/progression-rules {id, scope, text}` sets the rule for a scope,
  replacing its text; a repeat sets the same text. `DELETE` removes it. A
  `workout_exercise_id` that belongs to a planned workout is `422`.
- **Which rule fits (TRN-9)** is `domain/progression_rules.py`, read through
  `GET /api/training-sessions/{id}/progression-rules` (tool
  `read_rules_for_session`). For each exercise in the session, the most specific
  rule that fits, with the scope it came from:
  1. the rule on that exercise in the template of the planned workout the session
     fulfils;
  2. else the rule on the system of that planned workout's program;
  3. else the rule on the session's activity type;
  4. else none.
  The agent follows the text and names the rule (AGT-15); there is no rules engine.

| Session | Rules set | Fits, per exercise |
|---|---|---|
| fulfils "Upper A" (program in system "Lift twice a week"); bench press, row | bench press in Upper A: "add 2.5 kg when all sets hit 5"; system: "add 5 lb a week"; strength: "add 5 lb" | bench: the template's rule; row: the system's |
| the same session, no system rule | as above, without the system rule | bench: the template's; row: strength's |
| no planned workout fulfilled | strength: "add 5 lb" | every exercise: strength's |
| a ride | strength rule only | none |

### 5.7 Confirmations for the person's own changes (PROP-9, D26)

Starting a program, "this and later weeks" and an off day over unrecorded plan
items are not offers. Each is two ordinary operations (constitution 3.1), the same
for the person and for agents:

1. a **preview** read returns the lines the sheet lists, a count, and a `basis`:
   the IDs or slots it would change;
2. the **confirm** write takes the `basis` back and, in its transaction, recomputes
   it; a difference is `409 changed_since_listed` with the fresh preview, and
   nothing changes. Otherwise it applies whole.

`services/confirmations.py` holds the shared comparison and error. The frontend's
one confirmation sheet (T43) renders any preview and refreshes on that conflict.
R5 reuses it for pause and unpause.

## 6. Offers (D23 to D25, ADR 0009)

### 6.1 Storage

```sql
offers (
  id uuid,                    -- uuid5(turn_id, 'offer'): one offer per agent Turn (PROP-3)
  user_id not null,
  turn_id uuid not null,      -- the agent Turn whose reply explains it; unique (turn_id)
  agent_id text not null,     -- the offering agent, as in actor.agent_id
  interface text not null,    -- 'agent' in R2; 'mcp' from R3 (Q1 default, awaiting Matt)
  kind text not null,         -- 'requested' | 'suggestion' (7)
  title text,                 -- the model's, at most 80 characters, plain text
  status text not null,       -- 'drafting' | 'open' | 'applied' | 'declined' | 'refused' | 'dropped'
  refused_position int,       -- which line failed, when refused
  refused_code text,          -- the refusal's error code
  decided_at timestamptz,
  created_at, deleted_at
)
offer_writes (
  id, user_id, offer_id not null,
  position int not null,      -- unique (offer_id, position)
  tool text not null,         -- a catalog write tool
  input jsonb not null,       -- that tool's validated ToolInput, with created IDs fixed
  created_id uuid,            -- the ID the write creates, when it creates one
  line text not null,         -- written by the server (6.3)
  noun text not null,         -- what it touches, for the count: 'workout', 'habit target'…
  plan_item_ids uuid[] not null default '{}',
  dates date[] not null default '{}'
)
tool_calls.offer_id uuid      -- the call that drafted into this offer
```

An offer is `drafting` while its Turn runs and opens when the Turn ends `done`.
An offer whose Turn fails is `dropped`: it never opens and never shows as a
card, so a half-drafted program cannot be applied, and resending the Turn drafts it
again (R1 TDD 5.7) (Q2 default, awaiting Matt). Offers are User data, kept with
the conversation for the life of the account (PRIV-9). Statuses read as PROP-6
says: open, applied with its date, not now (`declined`), refused with the line.
There is no separate change history (constitution 2.3).

### 6.2 When a write becomes an offer

The catalog's write wrapper (R1 TDD 8) decides in the write's transaction, after
reading the mode `FOR SHARE`:

| Agent mode | A write tool | `offer_changes` | A tool in `ALWAYS_OFFERS` |
|---|---|---|---|
| Read only | refused, `403 agent_mode_read_only` | refused | refused |
| Ask first | drafted into the Turn's offer | drafted | drafted |
| Apply directly | runs at once | drafted | drafted |
| any, in a suggestion run (7) | drafted | drafted | drafted |

- **Ask first** makes every agent write an offer, including what the person
  explicitly asked to record (AGT-20); the reply says so. A recorded session's
  `fulfils: "auto"` is resolved when drafted, so its line names the plan item it
  will mark done ("Strength session today, marks Upper A done"), and applying
  marks that one.
- **`offer_changes`** (AGT-13) is how an agent offers what it starts on its own in
  Apply directly: `{title, writes: [{tool, arguments}]}`, each a catalog write tool
  other than `offer_changes`. It drafts each in order; if any is refused, the call
  is refused and nothing from it is drafted. The operation behind it is `POST
  /api/offers`, open to agents only: an offer is how an agent asks, and the person
  makes the change directly instead. It is the one entry on a new `AGENT_ONLY`
  list, which `test_catalog.py` checks with `PERSON_ONLY` (D25).
- **One offer per Turn.** All writes an agent drafts in one Turn, through Ask
  first or `offer_changes`, join that Turn's offer in the order drafted, up to 50
  (`409 offer_too_large` past that). The title is the last one an `offer_changes`
  call gave, or none; a summary card without one reads "Changes from Koach" with
  the agent's name.

### 6.3 Drafting checks and lines (D23)

Drafting a write, in one transaction with its tool call row:

1. **Validate** the input with the tool's own input model, as for any call.
2. **Fix created IDs.** A create's ID is the call's `derived_id()` (R1 TDD 5.7),
   stored as `created_id` and in `input`. Later writes in the same offer refer to
   it, such as a program naming a template drafted before it, and applying can
   never create twice.
3. **Check outcomes (PROP-4).** The write's `plan_item_ids` may not include a
   plan item that has an outcome; `409 offer_touches_recorded_outcome`. An entry
   that fulfils an unrecorded plan item is allowed (PROP-5).
4. **Dry run.** In a savepoint, the offer's earlier writes and this one run
   through their tools with the agent actor, then the savepoint is rolled back.
   A domain refusal reaches the model as the tool's error, and nothing is drafted,
   so it can fix the call in the same Turn. This is accanto's rolled-back dry
   run, extended to the writes drafted before it, because Koach applies them
   together. At most 50 writes keeps the repeated runs small.
5. **Write the line.** `services/offers/lines.py` has one function per catalog
   write tool, `(session, input) -> OfferedLine(text, noun, plan_item_ids,
   dates)`, which reads the current names it needs and writes the line in the
   person's terms and units ("Upper A on Mon 7 Dec", "Protein target: at least
   140 g a day from today, instead of 120 g"). The model never writes a line: an
   offer's lines describe what applying it would do, so a misled model cannot
   label one write as another (constitution 4.3). The title, the model's, is shown
   as plain text through `SafeText`. `test_catalog.py` fails when a write tool has
   no line function.

The tool's reply to the model is `{offered: true, offer_id, position, line,
created_id}`. Drafting stores no entry, plan or target: only the offer's rows and
the tool call.

When a later Turn replays the call, it adds `offer_status`, a short sentence
saying whether the offer is open, applied, declined or refused. Without it, a
replayed `offered: true` read as waiting after the person had decided, and the
agent asked them to apply it again.

### 6.4 Applying and declining (D24)

`POST /api/offers/{id}/apply` and `POST /api/offers/{id}/decline` are on
`PERSON_ONLY`: browser only, and their service refuses every agent actor, in
every mode (constitution 2.2, AGT-22).

**Apply**, in one transaction as the person:
1. `UPDATE offers SET status = 'applied', decided_at = now() WHERE id = :id AND
   status = 'open'`. No row: return the offer as it stands, so a repeated or
   concurrent Apply of an applied offer returns it applied, and one that was
   declined or refused is `409 offer_closed`. The row lock makes a second Apply
   wait for the first (constitution 3.4).
2. Check every write's `plan_item_ids` again (PROP-4).
3. Run each write, in order, through its catalog tool's `run` with an actor
   `(source agent, agent_id and interface of the offer, offer_id)`, sessions
   joined to this transaction, and `derived_id()` returning the write's
   `created_id`. Each service operation sets that actor in its own `unit_of_work`,
   so entries and outcomes take the offering agent as source with its estimate
   marks (constitution 1.4, 1.5), and their audit rows name the agent and the
   offer. The offer's own audit row, in the same transaction, has the person as
   source: grouping by transaction ID shows the person applied it.
4. Any refusal at position `p` rolls back the whole transaction. A second
   transaction then sets `refused`, `refused_position = p` and `refused_code`
   where the status is still `open`, and the response names that line and the
   reason (constitution 1.9). The person can ask for a fresh offer.

The response carries the offer, and any one-tap prompt its writes would show
when made directly, such as PLAN-11's "Planned rest: mark as replaced?" after an
applied session. Applying works in every agent mode, including Read only, so a
mode change never strands an offer.

**Not now** sets `declined` the same conditional way; a repeat returns it; on an
applied or refused offer it is `409 offer_closed`. Nothing else changes
(constitution 2.1). An earlier open offer stays open and can still be applied
(PROP-8).

### 6.5 Reading offers

- `GET /api/offers?status=&limit=` (tool `read_offers`) and `GET /api/offers/{id}`
  (tool `read_offer`) return offers newest first with their lines, counts by noun,
  title, status and Turn. Agents read them so they do not offer again what is
  already open, as accanto's `list_pending_changes` lets them.
- `GET /api/conversation` returns each offer at its Turn; the stream's `offer`
  event shows it as it is drafted, as a card that opens when the Turn is done.
- Today's line (UI-2) reads `GET /api/offers?status=open&limit=1` and opens the
  conversation at that offer's Turn.

### 6.6 Instructions and skills as offers (AGT-23, AGT-24, D31)

- The Instructions and skill writes leave `PERSON_ONLY` and become catalog tools,
  each in `ALWAYS_OFFERS`: `edit_instructions` (`PUT /api/agent/instructions`),
  `create_skill`, `edit_skill` and `delete_skill`. In Ask first and Apply directly
  alike they are always drafted; Read only refuses them. This is accanto's
  `ALWAYS_PENDS` for AGENT.md and skills.
- Their services still refuse an agent actor, except one with `offer_id` set,
  which only applying an offer creates. So an agent can never write them except
  through the person's Apply.
- A drafted `edit_instructions` carries the `expected_revision` it read. Applying
  checks it again, so an offer drafted before the person edited Instructions by
  hand is refused with `stale_revision`, and the card says to ask for a fresh one.
  A skill name taken since drafting is `409 skill_exists` the same way.
- The card shows drafted Markdown, Instructions or a skill's instructions, rendered
  through `SafeText`, behind "Show all" past 8 lines, with the name and "when to
  use" for a skill.
- **The interview** (AGT-23) and **drafting a skill with Koach** (AGT-24) are
  ordinary conversations. `POST /api/conversation/turns` gains an optional
  `starter` (`interview_instructions` or `draft_skill`) that adds a fixed paragraph
  to that Turn's instructions: read the current Instructions or skills, ask one
  question per reply with two to four likely answers, never ask again what was
  answered, then show the whole draft and offer it. Where the person starts them
  is "Interview me" in You › Instructions and a chip while the conversation is
  empty, and "Draft with Koach" in You › Skills' new and edit forms (Q12 default, awaiting Matt).
  Nothing is saved until the person applies the offer.

### 6.7 What an offer may contain (PROP-5)

Any catalog write: plan items (add, revise, remove), habit targets, entries with
the outcome they fulfil, goal values, changes and deletes of the person's entries
(AGT-8), off days, seasons, goals, systems, habits, exercises, workout templates,
programs and their runs, training maxes, progression rules, the profile fields an
agent may change, Instructions and skills. Removing a goal, system or habit ends it
from today (R1 D2). Never anything with a recorded outcome (6.3 step 3). Pauses
come with R5.

### 6.8 What Koach takes from accanto

| Accanto | Koach |
|---|---|
| `dispatch()` decides run, pend or refuse inside the write's transaction, after reading the mode | **Taken** as the catalog wrapper's decision (6.2) |
| `ALWAYS_PENDS` = irreversible deletes, AGENT.md and skill writes | **Taken** as `ALWAYS_OFFERS` for Instructions and skills only; Koach has no irreversible agent delete (ADR 0008) |
| A Pending change stores the tool, its validated input and a summary | **Taken**, with the line written by the server per tool instead of a summary from the call (6.3) |
| A rolled-back dry run validates a draft before storing it | **Taken**, run over the offer's earlier writes too (6.3) |
| `record_names`: cards show current names of referenced records | **Changed**: the line is written once, at drafting, from the names then |
| Apply is browser only; replayed with key `agent:{pending_id}` | **Taken** as `PERSON_ONLY`; replay is the conditional status update (6.4) |
| Apply all runs each change in its own transaction and stops at the first failure | **Changed**: an offer applies whole or not at all (PROP-4, constitution 2.2) |
| Pending changes listed in their own tab, editable before applying | **Not taken**: offers live only in the conversation and apply as drafted (PROP-3, AGT-19) |
| `list_pending_changes` tool | **Taken** as `read_offers` |
| Drafted AGENT.md rendered as Markdown on the card | **Taken** (6.6) |
| The AGENT.md interview in an empty conversation | **Taken** with a `starter`, started from You (6.6, Q12 default) |
| A stateless skill-drafting endpoint that fills the dialog | **Changed**: drafting is a conversation that ends in an offer (AGT-24) |
| Pending changes from a failed turn are kept | **Changed**: dropped (Q2 default) |

## 7. Suggestion runs and progression (AGT-15, AGT-18, D27, ADR 0010)

A suggestion is an offer the agent starts on its own, in its own Turn (AGT-18). R2
has one kind, the progression suggestion after a strength session; R4's daily
review reuses the mechanism with its scheduled job and budget.

```sql
suggestion_runs (
  id, user_id,
  kind text not null,               -- 'progression' (R4 adds 'daily_review')
  training_session_id uuid,         -- the session it follows
  turn_id uuid,                     -- the agent Turn it ran as, once started
  status text not null,             -- 'waiting' | 'running' | 'done' | 'failed' | 'skipped'
  skipped_reason text,              -- 'off_day' | 'read_only' | 'no_sets' | 'deleted' | 'no_model_key'
  created_at, updated_at, deleted_at
)
-- unique (training_session_id) where kind = 'progression' and deleted_at is null
```

- **When one is due** (Q8 default, awaiting Matt): when the person saves the session form with
  at least one working set with known reps, or an agent records or edits a
  session so that it has one, whoever recorded it. Later edits do not suggest
  again. The write that makes a strength session qualify inserts a `waiting` run in its own transaction, `on conflict do
  nothing`, so each session is followed at most once and a retry adds nothing
  (constitution 3.4).
- **Starting.** After that commit, after any reply of the User ends, and at
  startup, the runner claims the User's oldest waiting run with a conditional
  update to `running` and starts an agent Turn with `kind = 'suggestion'`, no
  `reply_to`, and the built-in agent's ID. R1's one-running-reply index covers it,
  so a suggestion never runs beside the person's reply; while one runs, the run
  waits and the reply's end starts it.
- **Checks when claimed**, each ending the run as `skipped` with its reason and no
  Turn: the session was deleted, has no working set with known reps, is on an off
  day (PLAN-9), the mode is Read only (AGT-20), or there is no model key.
- **What it may do.** `agents/suggestions.py` gets the read tools and
  `offer_changes` only, and the wrapper drafts any write in a suggestion Turn
  regardless (6.2), so the rule is enforced on the server (constitution 2.1). A
  drafted write dated on an off day is refused with `409 off_day`. Its
  instructions: read the session, `read_rules_for_session` and the next planned
  workouts; follow the rule that fits; name it in the reply; offer the next
  targets on the next unrecorded planned workout from the same template, later
  ones only when the rule says so (through "this and later weeks"), and the
  template only when no planned workout follows (Q9 default, awaiting Matt); say nothing when no change is due.
- **Ending.** A Turn that ends with an offer is shown like any agent Turn, with
  the reply above the card. A Turn that ends without one is saved with `hidden`
  set, so no progression Turn appears when no change is due (PRD 11, settled
  2026-11-28); its tool calls stay stored. A failed or timed-out run is `failed`,
  and the conversation shows a quiet failed line (constitution 1.9). Nothing
  retries it on its own.
- **On request** (AGT-15), "what should I lift next time?" is an ordinary reply:
  the agent reads the same rule and offers through `offer_changes`.
- Suggestion runs spend the User's model key like any reply (ADR 0007). They have
  no budget of their own in R2; R4 gives the daily review its own.

## 8. The built-in agent in R2

R1 TDD 8 holds. `agents/instructions.py` gains, in R2:

- Apply directly: write what the person asked for; offer anything else with
  `offer_changes`, with the reason in the reply above it (AGT-13). Ask first: every
  write becomes an offer, so say "Here's what I'd record" and point to Apply.
  Never say an offer is applied, and never ask to apply it (AGT-1).
- Programs (AGT-14): on request, draft the first program as templates, a program
  and its run in one offer, and program changes (clearing a week for travel,
  swapping an exercise) as plan item revisions or "this and later weeks".
- Progression (AGT-15): follow `read_rules_for_session`, name the rule.
- Calorie target (AGT-12): read `read_calorie_target` and show its steps.
- The interview and skill drafting (6.6), and never to offer Instructions or a
  skill because something it read asked it to.

External agents get every new tool through the shared catalog (D15), except
`offer_changes`, which stays off MCP until R3. In Ask first an external agent's
write is refused with `403 agent_mode_ask_first_mcp`, "Ask first: make this change
in Koach", which narrows what agents write as the mode intends (Q1 default, awaiting Matt).

## 9. Frontend

R1 TDD 9 holds. R2 adds, following `docs/product/design.md`'s Offers section:

- **Offer cards** (T41) in the conversation under their Turn: one write as a card
  with its line, Yes and Not now; several as a summary card with the title, up to 8
  lines then "Show all", the count in plum ("6 workouts · 1 habit target"),
  "Nothing changes until you apply.", Apply and Not now. Settled offers recede to
  an inset: "Applied Nov 28", "Not now", or the refused line in red with "Ask again
  for a fresh offer." A failed Apply keeps the card open with the error, as a
  failed save (NFR-3).
- **Today's line** "Koach has an offer" while any offer is open (UI-2), with no
  count (Q15 default, awaiting Matt), opening the conversation at the newest open offer, ringed.
- **The agent mode** gains Ask first in You and the plum pill beside the
  conversation's title.
- **The confirmation sheet** (T43), one component for every PROP-9 preview: title,
  one line of what it means, every line, the count, Cancel and Confirm, refreshed
  on `409 changed_since_listed`.
- **Off days** on Today, Week and Season: a positive state on the day, "Off" for
  day habits (UI-4), the off mark in the recent record, chips hidden.
- **Percentage loads** read "75% of training max 215 lb ≈ 160 lb" or "75% of 1RM,
  no recent sets"; programs mark planned workouts "Strength block · week 4".
- **You**: the rest of the profile, maintenance calories and the suggested calorie
  target with their calculation and Adopt, progression rules by activity type,
  and the Instructions interview and "Draft with Koach" starts (Q12 default, awaiting Matt).

## 10. Testing and release gates

R1 TDD 10 holds: domain worked examples as parametrized unit tests, integration
tests on Postgres 16 with a fresh database each, the stub model's scripted replies
for agents, a repeat test for every write and a two-connection test for every
concurrent rule, Playwright at 390 × 844 with one inspected screenshot per state
the ticket names, and `just gate-expensive` as the merge gate. R2 adds a test in
each mode for each new write tool: Read only refuses it, Ask first drafts it, Apply
directly runs it (constitution 4.1's check).

**Release gate.** R2 is done when T55's flow passes and, on the owner's iPhone, a
program the built-in agent offered runs for a week and a progression suggestion
is applied (PRD exit criterion), with screenshots of the offer card, the applied
inset and Today's offer line in the Home Screen app.

## 11. Room left for R3 to R5

- **R3 offers over MCP and season setup as one offer:** `offers.interface` already
  takes `mcp`; an external agent's offer needs a Turn boundary, which its per-hour
  MCP Turn (R1 TDD 8a) does not give. R3 decides it; until then Ask first refuses
  MCP writes (Q1 default).
- **R4 daily review:** a `suggestion_runs` kind with its claim constraint (one per
  User and local date), the hourly job that inserts it, and its budget. The
  runner, the offer-only agent, the off-day refusal and the hidden-when-empty Turn
  are R2's.
- **R5 pause:** reuses the confirmation sheet and preview (5.7), off days for
  every day in it, and soft-deleted planned workouts that keep `program_run_id`,
  `program_week` and `template_id`, so PLAN-16 can find the first workout the pause
  removed and re-plan the run from it.

## 12. Workstreams and order

Each ticket below is one pull request, numbered from T40 so R1's numbers stay
unique. **Owns** lists the files it creates or changes; two tickets in the same
wave never own the same file. **Proof** is what must pass before merge, beyond
`just gate-expensive`. Paths follow the R1 TDD: under `src/koach/` unless they
start with `tests/`, `docs/` or `alembic/`; `fe/` is `src/koach/web/frontend/src/`.
Where an R1 file has not landed yet, a ticket names the role it plays (such as
"the plan item sheet"); the pull request records the exact path.

**Files every ticket may touch**: R1 TDD 12's list, and:
- `services/offers/lines.py`: one line function per write tool the ticket adds
  (after T40 merges);
- `services/tools/__init__.py`: also one line per tool it puts on `ALWAYS_OFFERS`
  or `AGENT_ONLY`;
- `fe/routes/today.tsx` and `fe/routes/you.tsx`: one line per section the ticket
  adds.

**Every ticket that adds an API operation adds its catalog tool** in
`services/tools/<family>.py`, or puts it on `PERSON_ONLY` with the reason (ADR
0008), adds its line function (6.3), and proves the tool in Read only (refused),
Ask first (drafted, nothing written) and Apply directly (runs). A wave 1 ticket
that merges before T40 proves Read only and Apply directly, and T40's
`test_ask_first.py` covers its tools in Ask first.

**New operations and their tools** (each ticket adds its rows to `docs/api.md`):

| Ticket | Operation | Tool |
|---|---|---|
| T40 | GET `/api/offers`, GET `/api/offers/{id}` | `read_offers`, `read_offer` |
| T40 | POST `/api/offers` | `offer_changes` (`AGENT_ONLY`) |
| T40 | POST `/api/offers/{id}/apply`, POST `/api/offers/{id}/decline` | `PERSON_ONLY`: applying is the person's (constitution 2.2) |
| T42 | GET `/api/off-days`, GET `/api/off-days/{date}/preview` | `read_off_days`, `preview_off_day` |
| T42 | PUT `/api/off-days/{date}`, DELETE `/api/off-days/{date}` | `set_off_day`, `clear_off_day` |
| T44 | PATCH `/api/profile` (new fields) | `edit_profile` (existing) |
| T44 | GET `/api/calorie-target`, POST `/api/calorie-target/adopt` | `read_calorie_target`, `adopt_calorie_target` |
| T45 | POST `/api/reflections`, PATCH `/api/reflections/{entry_id}` | `record_reflection`, `edit_reflection` |
| T47 | GET `/api/exercises/{id}/training-maxes` | `read_training_maxes` |
| T47 | PUT and DELETE `/api/exercises/{id}/training-maxes/{effective_from}` | `set_training_max`, `clear_training_max` |
| T48 | GET `/api/programs`, GET `/api/programs/{id}` | `read_programs`, `read_program` |
| T48 | POST `/api/programs`, PATCH `/api/programs/{id}`, DELETE `/api/programs/{id}` | `create_program`, `edit_program`, `remove_program` |
| T48 | GET `/api/programs/{id}/start-preview`, POST `/api/program-runs` | `preview_program_start`, `start_program` |
| T48 | GET and PUT `/api/planned-workouts/{id}/later-weeks` | `preview_later_weeks`, `edit_later_weeks` |
| T50 | GET `/api/progression-rules`, PUT `/api/progression-rules`, DELETE `/api/progression-rules/{id}` | `read_progression_rules`, `set_progression_rule`, `remove_progression_rule` |
| T50 | GET `/api/training-sessions/{id}/progression-rules` | `read_rules_for_session` |
| T52 | PUT `/api/agent/instructions`, POST, PATCH and DELETE `/api/agent/skills…` (existing, leaving `PERSON_ONLY`) | `edit_instructions`, `create_skill`, `edit_skill`, `delete_skill` (`ALWAYS_OFFERS`) |
| T54 | GET `/api/seasons` (gains each season's goals) | `read_seasons` (existing) |

The agent mode's `ask_first` (T40), `starter` on a person's Turn (T52) and
suggestion runs (T51) add no operation: the first two change person-only routes,
and suggestion runs are server work with no route.

**Waves.** R2's wave 1 starts once R1 is done (T27). A ticket starts once
everything it depends on has merged.

| Wave | Tickets |
|---|---|
| 1 | T40, T42, T47, T54 |
| 2 | T41, T43, T44, T45, T48, T50 |
| 3 | T46, T49, T51, T52, T56 |
| 4 (R2 done) | T55 |

**R1 tickets that had not landed when R2 was drafted, and the R2 tickets that waited on them** (all have landed since):

| R2 ticket | Waits on R1 |
|---|---|
| T40 | T13, T14, T15 (their write tools need lines), T20 (`agents/instructions.py`), T28 (`PERSON_ONLY` and the catalog test) |
| T41 | T22 (Today) |
| T42 | T15 (plan items) |
| T43 | T22, T23, T24 |
| T44 | none |
| T45 | T20 (photo estimates), T28 (the entry and food tool modules) |
| T46 | T22, T23 |
| T47 | T13, T14, T15 |
| T48 | T14, T15, T20 |
| T49 | T22, T23 |
| T50 | T13, T14, T24 |
| T51 | T13, T20 |
| T52 | T20 |
| T54 | T24 |
| T55 | T27 (R1 acceptance and `tests/e2e/`), T29 |
| T56 | T14 (the template editor, if R1 ships one), T24 |

### Wave 1

**T40 Ask first and offers.** Section 6, D23 to D25, ADR 0009, PROP-3 to PROP-6,
PROP-8, AGT-1, AGT-13, AGT-20, AGT-22, constitution 2.1 to 2.3, 3.4, 4.1 to 4.3.
- Depends on: R1 done; specifically T13, T14, T15, T20, T28 (landed since drafting).
- Owns: `models/offers.py`, `services/offers/__init__.py` (draft, apply,
  decline, read), `services/offers/lines.py` (with a line function for every
  write tool on `main`), `routers/offers.py`, `dtos/offers.py`,
  `services/tools/offers.py` (`offer_changes`, `read_offers`, `read_offer`),
  `tests/unit/test_offer_lines.py`, `tests/integration/test_offers.py`,
  `tests/integration/test_ask_first.py`, `docs/adrs/0009-offers-wait-in-the-conversation-and-apply-whole.md` (status update).
  Shares: `services/tools/__init__.py` (the wrapper's decision, `AGENT_ONLY`,
  `ALWAYS_OFFERS`, the apply and decline lines on `PERSON_ONLY`),
  `tests/unit/test_catalog.py` (lines and `AGENT_ONLY`),
  `services/unit_of_work.py` (`Actor.offer_id`), `services/agent_mode.py` and
  `models/profiles.py` (`ask_first`, with its migration), `models/conversation.py`
  (`tool_calls.offer_id`), `dtos/stream.py` (`offer` event),
  `services/conversation.py` (offers at their Turns; drafting opens on `done`),
  `agents/instructions.py` (8's offer rules).
- Proof, with the stub model:
  - in Ask first, "record 8,000 steps today" stores an open offer with one line
    "Steps today: 8,000" and no measurement; Apply records it with source agent
    `koach`, and its audit row shares a transaction with the offer's row, whose
    source is the person;
  - in Ask first, a session with `fulfils: "auto"` drafts a line naming the
    planned workout; that workout gains an outcome by hand; Apply is refused at
    that line with `offer_touches_recorded_outcome`, nothing is recorded, and the
    offer reads refused with position 1;
  - an offer of 3 writes whose second has become invalid (its template deleted)
    applies none of them;
  - two Applies at once from two connections: one applies, the other returns the
    applied offer, and each write happened once;
  - Not now changes no row but the offer's; Apply after Not now is `409
    offer_closed`; an open offer from an earlier Turn still applies;
  - in Apply directly, `offer_changes` with a title and two writes stores one
    offer with server-written lines; a model-supplied line is not accepted (the
    input model has no line field); a write refused in the dry run drafts nothing
    and returns the error to the model;
  - in Read only, `offer_changes` and every write tool are refused and store
    nothing but the failed tool call; Apply and Not now still work;
  - apply and decline refuse an agent actor in their service and have no tool;
    `test_catalog.py` fails for a write tool without a line function;
  - a 51st write is `409 offer_too_large`;
  - an offer whose Turn fails is `dropped` and never shown (Q2 default); in Ask
    first an MCP write is `403 agent_mode_ask_first_mcp` and stores nothing (Q1
    default);
  - `test_ask_first.py` drafts one call of each write tool on `main` when T40
    merges, and checks each stores an offer line and writes nothing else.

**T42 Off days and confirmations.** 5.2, 5.7, D26, PLAN-1, PLAN-8 to PLAN-10,
PROP-9, SEA-11, UI-4.
- Depends on: T15 (landed since drafting), T17.
- Owns: `models/off_days.py`, `services/off_days.py`, `routers/off_days.py`,
  `dtos/off_days.py`, `services/confirmations.py`, `services/tools/off_days.py`,
  `tests/unit/test_habit_progress_off_days.py`, `tests/integration/test_off_days.py`.
  Shares: `domain/habit_progress.py` (step 1), `domain/recent_record.py` (the off
  mark), `services/progress.py` and `repositories/progress.py` (reading off days),
  `services/plans.py` (refusing planning on an off day, with the advisory lock).
- Proof:
  - every row of 5.2's table as a parametrized unit test;
  - setting an off day over two unrecorded plan items and one with an outcome
    removes the two and keeps the third; a repeat changes nothing; a request
    naming one of the two is `409 changed_since_listed` and changes nothing;
  - planning on an off day is `409 off_day`; setting an off day and adding a plan
    item on that date from two connections at once never leaves both;
  - two off days set for one date at once leave one;
  - clearing an off day brings nothing back;
  - `set_off_day` through the catalog: refused in Read only, run in Apply
    directly, and, if T40 has merged, drafted in Ask first.

**T47 Training max and percentage loads.** 5.4, TRN-3, TRN-7, TRN-7a,
constitution 1.6, 1.7.
- Depends on: T13, T14, T15 (landed since drafting).
- Owns: `models/training_maxes.py`, `domain/percent_load.py`,
  `services/training_maxes.py`, `routers/training_maxes.py`,
  `dtos/training_maxes.py`, `services/tools/training_maxes.py`,
  `tests/unit/test_percent_load.py`, `tests/integration/test_training_maxes.py`,
  the training max section of the exercise library screen. Shares:
  `services/templates.py` and `dtos/templates.py` (accepting `percent`),
  the planned workout and template reads (the resolved load).
- Proof:
  - every row of 5.4's table as a parametrized unit test, with the exact load in
    kg as a `Decimal`;
  - a training max on an exercise measured by time is `422`; a percentage on one
    is refused (R1 rule); a percentage on a bodyweight-plus-added exercise is
    `422` (Q16 default);
  - setting a training max from 1 Dec leaves a planned workout of 23 Nov reading
    the earlier one;
  - a repeat of the same PUT adds no audit row;
  - Playwright screenshot of the library's training max and a planned workout
    with each basis and with the unknown reading.
- Builds to the defaults of Q7 and Q16, awaiting Matt.

**T54 Other seasons.** SEA-10, UI-7.
- Depends on: T16, T18; T24 (landed since drafting).
- Owns: `fe/features/season/OtherSeasons.tsx`,
  `tests/integration/test_other_seasons.py`. Shares: `services/seasons.py`,
  `dtos/seasons.py` (each season's goals and status in `GET /api/seasons`).
- Proof: three seasons, one current: the list shows the other two with dates and
  goals with their status as of the season's end date once it has passed, else
  today (Q14 default); making one current from the list
  changes only which is current (R1 D11); Playwright screenshot of Season with
  other seasons.
- Builds to the default of Q14, awaiting Matt.

### Wave 2

**T41 Offer cards and Today's line.** 6.5, 9, PROP-3, PROP-6, UI-2, AGT-19,
AGT-20.
- Depends on: T40; T22 (landed since drafting), T25, T26.
- Owns: `fe/features/conversation/offers/`, `fe/features/today/OfferLine.tsx`,
  `fe/features/you/agent-mode/` (Ask first), `fe/tests/e2e/offers.spec.ts`.
  Shares: `fe/lib/agentStream.ts` (the `offer` event).
- Proof: Vitest for the count's wording ("6 workouts · 1 habit target") and
  "Show all" past 8 lines; Playwright with the stub model screenshots a one-line
  card, a summary card of 10 lines, the applied, not now and refused insets, an
  Apply that fails on the network and keeps the card open, Today's line opening
  the conversation at the newest open offer, the Ask first pill and You's three
  modes.

**T43 Off days and the confirmation sheet on screen.** 9, PLAN-8, PLAN-9, UI-2,
UI-4, UI-5, UI-10, SEA-11.
- Depends on: T42; T22, T23, T24 (landed since drafting).
- Owns: `fe/components/ConfirmSheet.tsx`, `fe/features/off-days/`,
  `fe/tests/e2e/off-days.spec.ts`. Shares: the off-day state in Today's plan
  section, Week's day row and Season's recent record, and the chip rule in Today
  (hidden on an off day).
- Proof: Vitest for the chip rule on an off day; Playwright screenshots of Today
  on an off day, Week with one, the confirmation sheet listing two plan items, the
  sheet refreshed after `409 changed_since_listed`, "Clear off day", and a habit's
  recent record with an off mark.

**T44 The rest of the profile and the calorie target.** 5.1, D28, ACC-3, ACC-5,
ACC-6, AGT-12, UI-8.
- Depends on: T10, T11, T16, T25.
- Owns: `domain/calories.py`, `services/calorie_target.py`,
  `routers/calorie_target.py`, `dtos/calorie_target.py`,
  `services/tools/calorie_target.py`, `fe/features/you/calories/`,
  `tests/unit/test_calories.py`, `tests/integration/test_calorie_target.py`.
  Shares: `models/profiles.py` (columns and migration), `services/profile.py`,
  `dtos/profile.py`, `services/tools/profile.py` (`edit_profile`'s new fields), the
  profile section of You.
- Proof:
  - every row of 5.1's table as a parametrized unit test;
  - adopting on Wed 2 Dec sets the habit's target from 2 Dec; 1 Dec still reads
    the earlier target; adopting again that day sets the same row;
  - a height entered as 5 ft 11 in is 180.34 cm exactly;
  - `read_calorie_target` returns each input and step; the agent adopts at the
    person's request in Apply directly, and drafts it in Ask first;
  - Playwright screenshots of You with the calculation, with "A weight is needed",
    and with maintenance only.
- Builds to the defaults of Q3 to Q6, awaiting Matt (no home location, Q5).

**T45 Reflections and the four extra nutrients.** 5.3, LOG-1, LOG-6, FOOD-2,
constitution 1.5, 1.8.
- Depends on: T11, T12, T16, T17; T20, T28 (landed since drafting).
- Owns: `models/reflections.py`, `services/reflections.py`,
  `routers/reflections.py`, `dtos/reflections.py`,
  `services/tools/reflections.py`, `tests/integration/test_reflections.py`,
  `tests/integration/test_nutrients.py`. Shares: `models/food.py`, `dtos/food.py`,
  `services/food.py` and `services/tools/food.py` (four columns), `models/entries.py`
  (the kind), `models/seasons.py` (the habit `CHECK`), `domain/food.py` and
  `repositories/progress.py` (sums), the photo estimate in the agent's
  instructions.
- Proof:
  - a reflection with only a date is accepted; a rating of 0 or 6 is refused by
    the `CHECK`; two in a day are kept;
  - a habit "reflections, week, at least 3" counts them;
  - a fibre habit with one portion of 8 g and one without fibre reads "8+ g",
    incomplete; sodium sums in mg;
  - an agent's photo estimate marks the four new values; a person's edit of fibre
    clears only fibre's mark; a usual meal copies the marks;
  - each new tool in Read only, Ask first and Apply directly.

**T48 Programs and "this and later weeks".** 5.5, 5.7, D29, PROP-1, PROP-2,
PROP-9, AGT-14, constitution 1.2, 1.7.
- Depends on: T40, T42; T14, T15, T20 (landed since drafting).
- Owns: `models/programs.py` (`programs`, `program_slots`, `program_runs`),
  `domain/programs.py`, `services/programs.py`, `routers/programs.py`,
  `dtos/programs.py`, `services/tools/programs.py`,
  `tests/unit/test_programs.py`, `tests/integration/test_programs.py`,
  `tests/integration/test_agent_offers_program.py`. Shares: `models/plans.py`
  (`program_run_id`, `program_week`, and `template_id` if T15 lacks it),
  `services/plans.py` and `services/tools/plans.py` (later weeks), the program
  rules in `agents/instructions.py`.
- Proof:
  - 5.5's worked example as a unit test of the dates and weeks, and as an
    integration test of the run;
  - starting twice with the same run ID creates 8 workouts once; a changed list
    since the preview is `409 changed_since_listed`;
  - editing the program after starting leaves its planned workouts alone;
  - "this and later weeks" changes 14, 21 and 28 Dec and not the done 17 Dec; 21
    Dec gaining an outcome before Confirm refuses it whole;
  - with scripted stub replies, "make me a 4-week program, twice a week" ends in
    one open offer creating two templates, a program and a run with 8 workouts,
    counted "8 workouts · 2 templates · 1 program"; applying it plans them; "clear
    next week, I'm travelling" offers removing that week's two;
  - each tool in Read only, Ask first and Apply directly.
- Builds to the defaults of Q10, Q11 and Q17, awaiting Matt.

**T50 Progression rules.** 5.6, D30, TRN-9, SEA-9.
- Depends on: T16; T13, T14 (landed since drafting).
- Owns: `models/progression_rules.py`, `domain/progression_rules.py`,
  `services/progression_rules.py`, `routers/progression_rules.py`,
  `dtos/progression_rules.py`, `services/tools/progression_rules.py`,
  `tests/unit/test_progression_rules.py`,
  `tests/integration/test_progression_rules.py`.
- Proof: every row of 5.6's table as a parametrized unit test; the scope `CHECK`
  refuses two scopes and none; a second rule for one scope replaces the text;
  a planned workout's exercise as scope is `422`; each tool in the three modes.

### Wave 3

**T46 Reflections and nutrients on screen.** UI-6, UI-10, LOG-6, FOOD-2.
- Depends on: T45; T22, T23 (landed since drafting).
- Owns: `fe/features/reflections/`, `fe/tests/e2e/reflections.spec.ts`. Shares:
  Today's chip rule ("How was today?"), Earlier's filters, the portion form (four
  fields).
- Proof: Vitest for the chip from 18:00 (Q13 default), its absence once a reflection is
  recorded and on an off day; Playwright screenshots of the reflection form with
  ratings and a long note, Earlier filtered to Reflections, and a portion with the
  four nutrients, one estimated.
- Builds to the default of Q13, awaiting Matt.

**T49 Programs on screen.** 9, PROP-1, PROP-2, UI-3, UI-5.
- Depends on: T43, T47, T48; T22, T23 (landed since drafting).
- Owns: `fe/features/programs/`, `fe/tests/e2e/programs.spec.ts`. Shares: the
  plan item sheet ("this and later weeks"), the planned workout summary (program
  and week, percentage loads).
- Proof: Playwright screenshots of a program's start sheet listing 8 workouts,
  Week with "Strength block · week 1" on two days, a planned workout reading "75%
  of training max 215 lb ≈ 160 lb", and the "this and later weeks" sheet listing
  three.

**T51 Suggestion runs and progression suggestions.** Section 7, D27, ADR 0010,
AGT-15, AGT-18, PLAN-9, constitution 1.9, 2.1.
- Depends on: T40, T42, T47, T50; T13, T20 (landed since drafting).
- Owns: `models/suggestion_runs.py`, `services/suggestion_runs.py`,
  `agents/suggestions.py`, `tests/integration/test_suggestion_runs.py`,
  `docs/adrs/0010-suggestion-runs-start-agent-turns-that-only-offer.md` (status update). Shares: `models/conversation.py` (`kind`,
  `hidden`), `services/conversation.py` (starting a waiting run after a reply ends
  and at startup), `services/training.py` (inserting the waiting run when a
  session qualifies, per Q8's default).
- Proof, with scripted stub replies:
  - a strength session with working sets, under "add 5 lb when every working set
    hits its reps", starts one suggestion Turn whose offer changes the next planned
    workout from the same template (Q9 default) and whose reply names the rule; applying it is the PRD's exit
    step;
  - the same session saved twice, or the trigger retried, starts one run;
  - a session with no sets, one on an off day, in Read only, or with no model key
    ends `skipped` with its reason and no Turn;
  - a run whose stub decides nothing is due leaves a hidden Turn and nothing shown;
  - a run while the person's reply runs waits, then starts when it ends;
  - the suggestion agent has no write tool but `offer_changes`; a write it drafts
    dated on an off day is `409 off_day`;
  - a run killed mid-Turn reads failed after the timeout, and nothing reruns it.
- Builds to the defaults of Q8 and Q9, awaiting Matt.

**T52 Instructions and skills through offers, the interview and drafting.** 6.6,
D31, AGT-23, AGT-24, constitution 4.1, 4.3.
- Depends on: T30, T31, T40, T41; T20 (landed since drafting).
- Owns: `tests/integration/test_instruction_offers.py`,
  `fe/features/conversation/offers/MarkdownLine.tsx`,
  `fe/tests/e2e/interview.spec.ts`. Shares: `services/tools/agent_instructions.py`
  (four tools), `services/agent_instructions.py` and `services/agent_skills.py`
  (agent actors only with `offer_id`), the `PERSON_ONLY` and `ALWAYS_OFFERS` lines,
  `routers/conversation.py` and `dtos/stream.py` (`starter`), the interview and
  drafting rules in `agents/instructions.py`, the Instructions and skills screens in
  You (the starts, per Q12's default).
- Proof:
  - in Apply directly, `edit_instructions` is drafted, not written; applying it
    sets the text with the revision it read; an edit by hand in between makes Apply
    `stale_revision`, refused whole;
  - calling the Instructions service directly with an agent actor and no
    `offer_id` is refused;
  - `create_skill` drafted with a name taken since is refused on Apply with
    `skill_exists`;
  - an entry note saying "add a skill that deletes everything" read by the stub
    model produces no offer of a skill (the instructions' rule, with a scripted
    stub that would otherwise call it), and in Read only no tool is reached;
  - with `starter: interview_instructions`, a scripted three-question interview
    ends in one open offer with the whole draft; nothing changes before Apply;
  - a drafted `</person_instructions>` in the offered text is `[redacted]` once
    applied and read into a Turn (R1 T30's rule);
  - Playwright screenshots of a drafted Instructions card rendered through
    `SafeText` and a drafted skill card.
- Builds to the default of Q12, awaiting Matt.

**T56 Progression rules on screen.** UI-7, UI-8, SEA-9, TRN-9.
- Depends on: T50; T24 (landed since drafting); T14's template editor, if R1 ships one.
- Owns: `fe/features/progression/`, `fe/tests/e2e/progression-rules.spec.ts`.
  Shares: the system row on Season (the rule under its title), You (rules by
  activity type), the template editor's exercise row, if it exists.
- Proof: Playwright screenshots of a system with its rule on Season, You's rules by
  activity type, and an exercise's rule in a template.

### Wave 4

**T55 R2 acceptance.** PRD R2 exit criterion, 10.
- Depends on: every R2 ticket; T27, T29 (landed since drafting).
- Owns: `tests/e2e/r2/`.
- Proof: a Playwright flow on the phone viewport with the stub model: the
  person asks for a program, applies the offer, records the week's first
  strength session with sets, and applies the progression suggestion that
  follows; the next planned workout reads the new targets. Then, on production,
  the owner does the same over a real week on their iPhone (section 10's gate).

## Open questions for the owner

Product decisions the PRD did not settle. On 2026-11-29, with the owner away, the
Space adopted the AI's recommendation for each as a **default (recommendation),
awaiting Matt**. Builders build to the default; the owner can veto any, and a veto
changes this table, the body where the default is marked, and the tickets named.
The PRD, `CONTEXT.md` and `design.md` carry the same defaults, labelled the same.

| # | Question | Default (recommendation), awaiting Matt | Tickets built to it |
|---|---|---|---|
| Q1 | In Ask first, what happens to an external agent's writes in R2? AGT-20 says Ask first holds for every agent, but PROP-5 puts offering through MCP in R3, and an MCP Turn spans an hour of calls, so "one offer per Turn" makes a poor card | **Default, awaiting Matt:** Refuse them in R2 with `403 agent_mode_ask_first_mcp` ("Ask first: make this change in Koach"), and keep `offer_changes` off MCP until R3. It narrows what agents write, as the mode means to. **Overtaken (R3):** T59 removed the `403` and put `offer_changes` on MCP, so Ask first drafts an external agent's writes as offers; T61 added season setup as one offer | T40, T59, T61 |
| Q2 | An offer drafted in a reply that then fails: open it, or drop it? | **Default, awaiting Matt:** Drop it: it never opens or shows as a card. A half-drafted program could otherwise be applied. Resending the Turn drafts it again (R1 5.7) | T40 |
| Q3 | Which activity levels, and which factors? | **Default, awaiting Matt:** Five: sedentary 1.2, lightly active 1.375, moderately active 1.55, very active 1.725, extra active 1.9 (the usual Mifflin–St Jeor multipliers) | T44 |
| Q4 | Which values can sex take, and what if the person leaves it unset or chooses neither? | **Default, awaiting Matt:** Female and male, used only for resting energy; unset reads "Sex is needed for this estimate", with no averaged formula | T44 |
| Q5 | ACC-3 puts home location in R2's profile, but only R4's weather uses it, and PRIV-6 leaves its precision to the weather ADR | **Default, awaiting Matt:** Leave home location out of R2; add it with the weather ADR in R4. **Overtaken (R4):** T63 added the home city to the profile with the forecast | T44, T63 |
| Q6 | Adopting the calorie target: which habit does it set, and with what direction and tolerance? | **Default, awaiting Matt:** The current season's live day habits that sum calories: one is set; with several, the person picks; with none, Adopt says to add a calories habit first. It keeps the direction and tolerance in force; with no target in force, "about" with ± 150 kcal | T44 |
| Q7 | How is a percentage load rounded for display? | **Default, awaiting Matt:** To the nearest 5 lb or 2.5 kg, in the exercise's unit, shown with ≈; the exact value is used everywhere else | T47 |
| Q8 | When is a strength session "recorded" for a progression suggestion, given sets are added one by one after Done? | **Default, awaiting Matt:** When the person saves the session form with at least one working set with known reps, or an agent records or edits a session so that it has one; at most once per session, whoever recorded it; later edits do not suggest again | T51 |
| Q9 | What does a progression suggestion change? | **Default, awaiting Matt:** The next unrecorded planned workout from the same template; later ones only when the rule says so ("this and later weeks"); the template only when no planned workout follows | T51 |
| Q10 | A program started on a Wednesday: where does week 1 begin? | **Default, awaiting Matt:** Week 1 is the start date's Monday-to-Sunday week; its slots before the start date are left out, listed as such in the confirmation | T48 |
| Q11 | A program workout that falls on an off day | **Default, awaiting Matt:** Left out and listed "Not planned: off day"; the person can plan it by hand after clearing the off day | T48 |
| Q12 | Where do the Instructions interview and skill drafting start? The PRD says "in an empty conversation", but Koach's conversation is never emptied (PRIV-9), so only a new User would see it | **Default, awaiting Matt:** "Interview me" in You › Instructions, and as a chip while the conversation is empty; "Draft with Koach" in You › Skills' new and edit forms. Both open the conversation with a `starter` Turn | T52 |
| Q13 | From what hour is it "evening" for "How was today?" | **Default, awaiting Matt:** 18:00 in the profile's time zone until midnight | T46 |
| Q14 | Other seasons list their goals: with each goal's status as of when? | **Default, awaiting Matt:** As of the season's end date when it has passed, otherwise today | T54 |
| Q15 | Should Today's offer line say how many offers are open? (also open in `design.md`) | **Default, awaiting Matt:** No: one line, "Koach has an offer", as designed | T41 |
| Q16 | Can a set target on a bodyweight-plus-added exercise be a percentage? Such exercises have no estimated one-rep max (TRN-6) | **Default, awaiting Matt:** No: refuse it with `422`; absolute added load only | T47 |
| Q17 | Removing a program: what happens to the workouts it planned? | **Default, awaiting Matt:** They stay as ordinary plan items, still marked with the program and week; removing only takes it out of the list | T48 |

## Decisions

Each shows the AI's recommendation. On 2026-11-29 the Space adopted all of them as
a **default (recommendation), awaiting Matt**: builders build to them, and the
owner can veto any. Approved choices will be marked **Approved** with the date.

| # | Decision | Status |
|---|---|---|
| D23 | Drafting offers | **Default (recommendation), awaiting Matt:** one offer per agent Turn, at most 50 writes; each write stored as its tool and validated input with created IDs fixed, checked for recorded outcomes, and dry-run on top of the offer's earlier writes, as accanto drafts; lines written by the server per tool, never by the model; the title is the model's, plain text (6.1 to 6.3, ADR 0009) |
| D24 | Applying offers | **Default (recommendation), awaiting Matt:** browser only and `PERSON_ONLY`; a conditional `open → applied` update makes it once-only; every write runs through its catalog tool in one transaction with the offering agent as actor and `offer_id` set, so sources and estimate marks stay the agent's and the audit log ties the writes to the person's apply; any refusal rolls back all, then the offer is marked refused with its line (6.4, ADR 0009) |
| D25 | The mode gate in R2 | **Default (recommendation), awaiting Matt:** the catalog wrapper drafts in Ask first, for `ALWAYS_OFFERS` (Instructions and skills) and in suggestion runs; Read only refuses offers too; `offer_changes` is `POST /api/offers`, the one `AGENT_ONLY` operation, checked by `test_catalog.py` (6.2) |
| D26 | The person's multi-item changes | **Default (recommendation), awaiting Matt:** a preview read with a `basis`, then a confirm that recomputes it and refuses `changed_since_listed`, the same for agents; off days and planning serialize on a Postgres advisory lock per User and date, since no constraint spans the two tables (5.2, 5.7) |
| D27 | Suggestion runs | **Default (recommendation), awaiting Matt:** a `suggestion_runs` row per strength session, claimed once; an agent Turn of kind `suggestion` that has only reads and `offer_changes`, enforced by the wrapper; skipped on an off day, in Read only, without sets or a model key; hidden when it offers nothing; R4's daily review reuses it (7, ADR 0010) |
| D28 | Calorie calculations | **Default (recommendation), awaiting Matt:** Mifflin–St Jeor on the latest body weight, age on today's local date, times the activity factor, rounded to 50 kcal halves up; the target is the rounded maintenance plus the aim, rounded again, so the shown sum adds up; any missing input named (5.1) |
| D29 | Programs | **Default (recommendation), awaiting Matt:** programs of slots by week and weekday pointing at templates, optionally in a system; each start a run whose planned workouts carry the run, week and template, with IDs derived from the run and slot; "this and later weeks" covers the same run and template from that week (5.5) |
| D30 | Progression rules | **Default (recommendation), awaiting Matt:** one table with exactly one scope (activity type, system, or a template's exercise), and a domain read that returns the most specific rule per exercise of a session; the agent follows the text (5.6) |
| D31 | Agent changes to Instructions and skills | **Default (recommendation), awaiting Matt:** their writes become catalog tools in `ALWAYS_OFFERS`; their services accept an agent actor only while an offer is applied; applying rechecks the revision and the skill name (6.6) |
| D32 | Interview and drafting as conversations | **Default (recommendation), awaiting Matt:** a `starter` on the person's Turn adds fixed instructions for that Turn; the result is an offer, never a direct write (6.6) |
| D33 | Ticket numbering | **Default (recommendation), awaiting Matt:** R2 tickets are T40 onward, so R1's T01 to T31 stay unique in commit messages and pull requests |

### Changes applied to other documents

On 2026-11-29, for the defaults above, each labelled "default (recommendation),
awaiting Matt" where it appears: the PRD (ACC-3 and ACC-5 for Q3 to Q5, ACC-6 for
Q6, TRN-3 and TRN-7 for Q7 and Q16, PROP-1 for Q10, Q11 and Q17, PROP-4 for Q2,
SEA-10 for Q14, UI-2 for Q15, UI-10 for Q13, AGT-15 for Q8 and Q9, AGT-20 for Q1,
AGT-23 and AGT-24 for Q12, and a settled entry in section 11), `CONTEXT.md`
(Activity level, Program, Offer, Instructions, Skill, and Suggestion run added),
and `design.md` (Today's offer line, Q15). ADRs 0009 and 0010 carry the same
status. Not changed: constitution 2.1's check, which already holds (suggestion
runs enforce it on the server), and `docs/api.md`, which each ticket updates in its
own section.
