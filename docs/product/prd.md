# Koach MVP: product requirements

Status: draft, updated 2026-10-24. Builds on the [product brief](brief.md), the domain
language in [CONTEXT.md](../../CONTEXT.md), and the
[clickable prototype](koach-prototype.html). Terms are used exactly as `CONTEXT.md`
defines them. The [constitution](../constitution.md) sets the product and
engineering principles these requirements rely on; where this PRD and the
constitution differ, the constitution wins.

Each requirement has an ID and a release:

- **R0** to **R5** are the MVP's releases, built in that order (see Releases in
  section 4). Together they are the MVP.
- **Later** is outside the MVP: designed for, not built yet. Notifications are the
  one Later slice with a place in the build order, between R4 and R5.
- **Cut** is removed from scope. The ID stays, with the reason, so references
  still resolve.

Where a requirement lands in parts, its text says which part comes in which
release. A rule marked R0 that applies to every screen, write or request holds in
every later release too. A requirement is done when the behaviour it states for
its release can be shown in the running app.

## 1. Problem and goals

### Problem

Health lives in separate apps: one for lifting, one for rides, one for food, none
for water, sleep, mood or time with friends. Each judges a narrow slice, most
treat a missing entry as a failure, and plans are either rigid programs or nothing.
A person working toward a few goals for a phase of life has no single place that
holds the whole picture, keeps what they intended apart from what happened, and is
quick enough to use right after training with one hand.

### Goals

- **G1. One place for a season.** A person can set up a season with a few goals,
  practise them, plan the days, and see honestly how it is going, across training,
  food, movement, sleep, how they feel and time with people.
- **G2. Recording in seconds.** Most entries take a tap, a sentence, or a photo.
- **G3. Plans that bend.** Plans are easy to make, change, and depart from, and a
  departure is recorded as what it was, never as a failure.
- **G4. An agent that helps and never takes over.** Koach's own agent, or one the
  person connects, records what it is asked to and proposes everything else.
- **G5. Lifting and food with real depth.** Structured training with set targets,
  programs, progression and personal records; food broken into portions with
  nutrition and food labels.

### How we will know it works

For each person these are judgements, not dashboards:

- The person uses Koach daily for a full season instead of separate apps.
- Recording a usual meal, a planned workout's outcome, or today's steps takes under
  ten seconds from opening the app.
- After a season, the person can answer "how did it go?" from Week and Earlier
  without exporting anything.

## 2. Non-goals

Out of scope for good: Users seeing or sharing each other's data, admins, shared
coaching, and social features. Koach admits several Users, each private to
themselves (ACC-1).

Notifications are the first slice outside the MVP, built after R4 and before R5.
They are specified now, in 7.3, so the MVP leaves room for them, but no MVP release
sends any.

Later, not now (from the brief). The domain leaves room for each, and each needs its
own decision before it is built:

- Questions Koach asks beyond quick-add chips and the three Notification kinds
  (morning questions, "how did that feel?", a weekly look back), and inspiration.
- A dedicated speak button; the MVP relies on keyboard dictation.
- Device data: a measurement endpoint for phone steps and sleep, then Strava and
  wearables.
- Endurance depth: pace, heart rate, routes, splits.
- Trends and dashboards.
- Food databases and barcode lookup.
- Stored meal photos.
- Offline recording, and any offline caching of pages or data.
- Data export beyond what a connected agent can read.
- A native iOS app; on the phone, the Home Screen app serves instead (PLAT-2).
- A program editor built by hand; programs arrive as proposals.

## 3. The user and the core loop

Each person who uses Koach, on their phone, often one-handed right after training.
Planning the week and looking back also happen on a larger screen.

The core loop:

1. **Season.** Choose a few goals, give them practices with practice targets, and
   optionally start a program.
2. **Today.** Open to the day's plan items and practices.
3. **Record.** Give each plan item an outcome in one tap, add entries by chip, form,
   sentence or photo, and answer check-ins.
4. **Week.** See the week's plan, week practices, and proposals previewed in place.
   Move, skip, or replace plan items as life happens.
5. **Reflect.** Record reflections, look back through Earlier, review suggestions
   from the agent, and adjust practice targets, plans and programs.

## 4. What the prototype settled

The clickable prototype ran in cycles with `CONTEXT.md` until the interactions and
language held. It settled the following, which the requirements below build on:

- Four tabs (Today, Week, Season, You), with the log as "Earlier" in Week and a
  Tell Koach bar above the tabs on every screen.
- Today puts the plan first, with one-tap outcomes and one line for suggestions.
- Summary first, details on tap; compact progress numbers whose colour carries the
  state, never red.
- The conversation shows what the agent looked at, recorded and proposed, with Edit,
  Delete and "Why?".
- The agent records what it is asked and proposes the rest; applying is always the
  person's tap.
- Proposals previewed in the week and applied as one change.
- Off days, progression rules the agent follows, and personal records, added during
  MVP scoping.

The prototype is a reference for shape, not a target. Where it differs from the
constitution, the constitution wins. It is updated to show what the decisions in
this PRD look like: planned rest with outcomes, the offer to mark planned rest
replaced, a pause, the Bodyweight choice for a set, proposal cards that count what
they touch, and a connected agent's turn in the conversation. Three differences
remain: the prototype applies proposals in part, gives outcomes no source, and
offers Undo. The real build follows PROP-4 and PLAN-2 instead, with tests that prove
both, and has no undo (PROP-7).

What the prototype cannot show: real agent quality and latency, estimates from real
photos, real use on a phone over weeks, sign-in, the Home Screen app on a real
iPhone, Notifications, and data at rest. Requirements on those come from the brief,
the constitution, and the decisions recorded here. Sign-in and Notifications from a
Home Screen app on the person's iPhone have since been shown to work in aleph,
another of the person's apps (aleph main), so Koach needs no separate spike for
them (PLAT-10).

### MVP scope decisions

| Decision | Choice |
|---|---|
| Releases | R0 foundation, R1 daily driver, R2 proposals and programs, R3 connected agents, R4 daily review, R5 pause; Notifications follow R4 (see Releases) |
| Agent recording | Any entry kind the person asks for, including marking the planned workout it fulfils (R1) |
| Users | Several Users, each private to themselves; an operator-set sign-up allowlist; no admins (ACC-1) |
| Undo | None; a change or an entry is corrected by hand (PROP-7) |
| Day totals through the agent | The agent replaces a day's total with the value the person states, whoever recorded it; the audit log keeps the old value |
| Agent changes to the person's entries | A proposal, from R2; before then the agent cannot change or delete them |
| Suggestions the agent starts | Progression suggestions (R2); the daily review and the weather (R4). Inferred entries are cut |
| Daily review | 05:30 in the profile's time zone, claimed once by the hourly scheduled job; at most 3 suggestions; its own $10 monthly budget counted from OpenRouter's reported cost; adjustable in You (R4) |
| Meal photos | Attached in Tell Koach, used for the estimate, never stored or traced |
| Speaking | Keyboard dictation; no speak button |
| Steps and sleep | Entered by hand or through the agent |
| Progression | The agent follows progression rules on an activity type, a goal, or an exercise; a suggestion after each strength session (R2) and from the daily review (R4) |
| Programs | Koach's agent drafts the first program as a proposal (R2) |
| Supersets | Deferred out of R1; percentage loads stay in R1 |
| Personal records | In the exercise library |
| Installing | The Home Screen app, added from Safari, full screen, online only; no install card; the first R0 ticket checks sign-in inside it |
| Staying signed in | 90 days since the last visit, renewed on every response |
| API keys | Deferred until a script or non-MCP client needs them; nothing offers direct API access before then |
| Connected agents | Same tools as Koach's agent, plus season setup through one proposal; they ask clarifying questions in their own app; their tool calls appear in the conversation (R3) |
| Agent quality | No quality bar yet, and quality is not measured; NFR-1 and NFR-2 figures are targets, not gates; evals deferred |
| Weigh-in | A morning quick-add chip; an opt-in reminder comes with Notifications |
| Notifications | The first slice outside the MVP, built after R4 and before R5: all three kinds together, through Web Push |
| Training on planned rest | Koach offers to mark the rest replaced; nothing is assumed |
| Off days | Day practices not judged, nothing planned, Koach leaves the day alone; week practices judged as usual. R1 only on dates with no unrecorded plan items; whole in R2 |
| Pause | An open-ended span of off days; starting and ending it each draft a proposal (R5) |
| Outcome labels | Short on buttons ("Partly", "Something else"), full terms wherever read back |

### Releases

R0 to R5 make up the MVP and are built in this order. Each release is usable on
its own, and no personal health data is stored until R0 is done (PRIV-7).

| Release | Contents | Exit criterion | Why in this order |
|---|---|---|---|
| R0 Foundation | Access: sign-in for allowlisted Users, sign out everywhere (ACC-1, ACC-2 without API keys or OAuth, ACC-8). Platform: the Home Screen app shell with manifest, full screen, safe areas and four tabs (PLAT-1 to PLAT-3, PLAT-8, PLAT-10, UI-1). Shared write path: server-set source, audit log, repeat-safe writes, database constraints for concurrent rules (LOG-2, PRIV-8, constitution 3.4). Operations: Fly.io and Neon with health probes (NFR-8). Agent: the OpenRouter seam with the stub model (constitution 4.4). Privacy and accessibility rules (PRIV-1 to PRIV-3, PRIV-7, NFR-4, NFR-6) | RG-2 and RG-3 pass on the person's iPhone, and the probes report accurately | Every later release writes through it, and PRIV-7 forbids storing data without it |
| R1 Daily driver | Profile, weigh-in, maintenance calories and the suggested calorie target, Delete all my data (ACC-3 to ACC-5, ACC-7). Seasons, goals, practices (SEA-1 to SEA-8). Every entry kind (LOG-1, LOG-3 to LOG-8). Food with portions, food labels, usual meals (FOOD-1 to FOOD-5). Plan items with one-tap outcomes, planned rest, off days on dates with no unrecorded plan items (PLAN-1 to PLAN-9, PLAN-11). Exercise library, workout templates without supersets, set-by-set logging, percentage loads, estimated one-rep max, training max, personal records (TRN-1 to TRN-8). Today, Week, Earlier, Season, You, quick-add chips (UI-2 to UI-13). Koach's agent recording from a sentence or photo, with clarifying questions (AGT-1 to AGT-11 except AGT-2a, AGT-13). PRIV-4, NFR-1 to NFR-3, NFR-5 | The person records a usual meal, a planned workout's outcome and today's steps on the phone, and uses Koach daily instead of separate apps | It is the smallest thing that replaces the separate apps for daily recording; everything later is planning help |
| R2 Proposals and programs | The proposal engine and change history (PROP-3 to PROP-6, PROP-8, AGT-13 `draft_proposal`). Full off days (PLAN-8, PLAN-10). Programs and "this and later weeks", with Koach's agent drafting the first program (PROP-1, PROP-2, AGT-14). Progression rules and suggestions (TRN-9, SEA-9, AGT-15). Suggestions with "Why?" (AGT-18, AGT-19). Adopting the suggested calorie target (ACC-6, AGT-12). Agent changes to the person's entries as proposals (AGT-8, PROP-5). Other seasons (SEA-10) | A program started from a proposal runs for a week, and a progression suggestion is applied | Builds the engine with its real consumers, completes plans that bend and lifting depth, and unblocks R3 to R5 |
| R3 Connected agents | The MCP server (FastMCP) with OAuth, season setup through one proposal, data out, connected agents in You, their turns in the conversation (PLAT-4 to PLAT-6, AGT-2 connected turns, AGT-2a, PRIV-5) | Claude, connected through OAuth, reads data out and drafts a season setup that the person applies in Koach | Setup through one proposal needs R2, and data out is worth more once a season of data exists |
| R4 Daily review | The scheduled job, the daily review and its budget, its settings in You, the weather tool after the weather ADR (AGT-16, PRIV-6, `read_weather`) | The review leaves suggestions on schedule for a week within its budget, and stops when the budget is used up | It is the first agent work the person did not ask for, safest once proposals and "Why?" are in use; Notifications reuse its job |
| R5 Pause | Pause and resume (PLAN-12 to PLAN-16) | A pause started and ended mid-program resumes the program as PLAN-16 says | Resume depends on programs and proposals; off days per date cover short absences until then |

Notifications, all three kinds together (7.3), are built after R4 and before R5:
"suggestions ready" needs the daily review, and the reminders reuse its scheduled
job. They stay marked Later because they are outside the MVP's scope, even though
R5 follows them.

What R1 gives up until later releases: programs (workouts are planned from templates
by hand), progression suggestions (loads are adjusted by hand), off days that clear
plan items in one step, adopting the suggested calorie target, agent changes to the person's
entries, Claude through MCP, the daily review, the weather, pauses (off days per date
instead), and supersets. The person may keep a lifting app for program tracking until
R2, so R2 should follow R1 closely.

## 5. Functional requirements

### 5.1 Access and profile

- **ACC-1 (R0).** Koach admits several Users, each private to themselves. Only an
  address on the sign-up allowlist, a setting the operator controls, can become a
  User, and there are no admins. Every screen, API endpoint and MCP tool requires a
  User's credential, except the health probes, and returns only that User's data.
  Removing an address from the allowlist ends that User's access.
- **ACC-2 (R0).** The person stays signed in between uses: a session lasts 90 days
  since the last visit and is renewed on every response. The person can sign out
  everywhere. A revoked credential loses access at once. Connected agents use OAuth
  through the MCP server, from R3 (PLAT-4). API keys are deferred until a script or
  non-MCP client needs them; until then nothing offers direct API access, so
  constitution 5.2 still holds. When they come, they are individually revocable and
  shown once.
- **ACC-8 (R0).** The Home Screen app keeps its own cookies, separate from Safari's,
  so the person signs in once more after adding it. Sign-in completes inside the
  Home Screen app, without escaping to Safari, and lands on Today.
- **ACC-3 (R1).** The profile holds birth date, sex, height, activity level,
  calorie aim, preferred units, time zone and home location. Body weight is not
  part of it.
- **ACC-4 (R1).** You shows body weight measurements newest first and a "Weigh in"
  action.
- **ACC-5 (R1).** You shows maintenance calories and the suggested calorie target,
  each with its calculation: resting energy (Mifflin–St Jeor) from the latest body
  weight, height, age and sex, times the activity level's factor, gives maintenance
  calories; plus the calorie aim gives the suggested calorie target; both rounded to
  the nearest 50 kcal. With no calorie aim set, only maintenance calories show. Calories burned in training are never added back. With no body weight
  recorded, it says a weight is needed instead of guessing.
- **ACC-6 (R2).** The suggested calorie target changes nothing until the person
  adopts it. Adopting it sets the practice target from today; earlier days keep the
  target that applied then.
- **ACC-7 (R1).** "Delete all my data" permanently removes the User and all their
  data after a confirmation. No agent can do it. The confirmation says that copies
  in the database provider's restore history and in Logfire's model traces expire on
  those services' own schedules, with no earlier guarantee.

### 5.2 Seasons, goals and practices

- **SEA-1 (R1).** The person can start a season with a name, a start date and an
  optional end date, and make any season current; Season lists the other seasons by
  name and dates (SEA-10 adds their goals in R2). There is at most one current
  season.
- **SEA-2 (R1).** A goal has a title in the person's words and zero or more
  practices. Removing a goal or practice, by hand or (from R2) through a proposal,
  ends it from today rather than deleting it: earlier days and weeks still show and
  judge it. Removing a goal asks for confirmation when it has practices, and never
  removes entries.
- **SEA-3 (R1).** A practice has a title, a period (day or week), and exactly one
  measure:
  - a check-in;
  - a count of matching entries (for example strength training sessions, or moments
    tagged *friends*);
  - an amount summed from matching entries (water, calories, protein, portions with
    a food label, steps, sleep).
- **SEA-4 (R1).** A practice target is optional and has a target direction:
  at least, at most, or about with a tolerance. Changing it applies from the chosen
  date; each period is judged against the target that applied then.
- **SEA-5 (R1).** An unanswered check-in is unknown, never no.
- **SEA-6 (R1).** An amount with no matching entries is not recorded and shows as
  "—", never 0. A count with no matching entries is 0.
- **SEA-7 (R1).** Food-label amounts count only meals broken into portions. A
  totals-only meal leaves the day's label amount unknown, not zero.
- **SEA-8 (R1).** Only plain water counts toward a water practice.
- **SEA-9 (R2).** A goal can hold a progression rule for the season, shown under
  its title on Season (see TRN-9).
- **SEA-10 (R2).** Season lists other seasons with their dates and goals, and lets
  the person make one current.

### 5.3 The log

- **LOG-1 (R1).** The person can add, edit and delete entries of every kind: training
  session, meal, drink, measurement, reflection and moment. A deleted entry
  disappears from every view, total and agent read.
- **LOG-2 (R0).** Every entry, check-in and outcome has exactly one source: the
  person, an agent, or a device, set by Koach from the credential that made the
  call. An agent's source names the agent, such as Koach or Claude. Entries and
  outcomes show their source when it isn't the person.
- **LOG-3 (R1).** An estimated value shows as an estimate (≈) until the person sets
  it.
- **LOG-4 (R1).** A missing value on an entry is unknown and never treated as zero
  by any total, practice or personal record.
- **LOG-5 (R1).** Steps and sleep are a day's total: a day has at most one of each,
  and entering one again replaces it, through any interface. Sleep belongs to the day
  the person wakes. Body weight can be recorded several times a day; a practice on it
  uses the day's latest.
- **LOG-6 (R1).** A reflection holds optional ratings (energy, mood, soreness,
  stress, sleep quality, each 1 to 5) and an optional note of any length.
- **LOG-7 (R1).** A moment has a name, tags, and an optional duration. Practices
  can count moments by tag.
- **LOG-8 (R1).** One occasion, such as dinner with a friend, can be recorded as one
  entry of each kind involved, and each counts toward its own practices.
- **LOG-9 (Later).** A device endpoint accepts daily measurements (steps, sleep,
  weight) with "device" as the source, using a token that can only write
  measurements. Inferred entries (AGT-17) are reconsidered with it.

### 5.4 Food

- **FOOD-1 (R1).** A meal has a description and either portions or totals only.
  With portions, its calories and nutrients add up from them.
- **FOOD-2 (R1).** A portion has a food, an amount in words, calories, protein,
  carbs, fat, fibre, sugar, saturated fat, sodium, and food labels (vegetable, fruit, whole grain, legume,
  ultra-processed). Each portion can be corrected or entered by hand.
- **FOOD-3 (R1).** Usual meals are listed in You with their portions and the words
  that identify them. The person can edit or remove them, and can save any meal as a
  usual meal.
- **FOOD-4 (R1).** A recognized usual meal is recorded with the person's own
  portions, which are not estimates.
- **FOOD-5 (R1).** A drink has what it was and optionally an amount and calories.
  Drinks have no food labels.

### 5.5 Plans, rest, off days and pauses

- **PLAN-1 (R1).** The person can add a plan item to any date that is not an off
  day: a planned workout, a planned meal, a planned moment (with tags), or planned
  rest. On an off day, Koach says so and offers to clear the off day.
- **PLAN-2 (R1).** A plan item's outcome is done, partly done, skipped (with an
  optional reason), or replaced (linked to the entry that happened instead), and has
  a source. A plan item without an outcome is unrecorded, never skipped.
- **PLAN-3 (R1).** Recording an outcome never changes what the plan item intended.
- **PLAN-4 (R1).** Done in one tap records an entry that fulfils the plan item and
  offers "Add details". Partly, Skipped and Something else open a short form with
  that outcome chosen.
- **PLAN-5 (R1).** Deleting the entry that fulfils a plan item makes the plan item
  unrecorded again.
- **PLAN-6 (R1).** An entry can fulfil a plan item on a different date, and the
  plan item shows when it was done.
- **PLAN-7 (R1).** Planned rest is a plan item. It shows as a positive state,
  distinct from an open day with nothing planned, can share its date with other plan
  items, and takes an outcome like any plan item; training instead means it was
  replaced.
- **PLAN-8 (R1, whole in R2).** The person can make any date an off day. In R1,
  only a date with no unrecorded plan items can become one; on a date that has some,
  Koach says so, and the person records or removes them first. From R2, if the date
  has unrecorded plan items, Koach drafts a proposal that removes them and sets the
  off day; nothing changes until the person applies it. Plan items with outcomes
  stay either way. The person can clear an off day directly at any time.
- **PLAN-9 (R1).** On an off day, day practices show "Off" and aren't judged, the
  weigh-in and reflection chips don't appear, and no suggestion from the agent
  concerns that date. The person can still record entries, and the agent still
  answers. Entries recorded that day stay in the log and count toward week
  practices; a training session recorded on an off day is not followed by a
  progression suggestion (AGT-15). A week with off days is judged as usual,
  against an unchanged practice target.
- **PLAN-10 (R2).** Nothing is planned on an off day, so making a date an off day
  removes unrecorded planned rest along with any other unrecorded plan items
  (PLAN-8).
- **PLAN-11 (R1).** After a training session is recorded on a date with unrecorded
  planned rest, Koach offers "Planned rest: mark as replaced?", which records the
  outcome replaced, linked to that session, in one tap. When the agent records the
  session, its reply shows the same one-tap offer; the person's tap records the
  outcome, with the person as its source. It is not a proposal or a suggestion.
  Nothing is assumed: without that tap the planned rest stays unrecorded.

#### Pause

- **PLAN-12 (R5).** The person can start a pause from a start date. It lasts until
  the person ends it, and every day in it is an off day (PLAN-9). While a pause
  lasts, nothing can be planned: where the person would plan, Koach says "Unpause to
  plan", and program starts and "this and later weeks" proposals are not drafted.
- **PLAN-13 (R5).** Starting a pause drafts one proposal that sets the pause and
  removes every unrecorded plan item from the start date on. Plan items with
  outcomes stay. Nothing changes until the person applies it.
- **PLAN-14 (R5).** While paused, Today shows "Paused since <date>" with Unpause.
  Each day in the pause behaves as PLAN-9 says of an off day: day practices are not
  judged, chips that ask for something don't appear, the agent makes no suggestions
  about those dates, the person can still record entries, and the agent still
  answers.
- **PLAN-15 (R5).** A week entirely inside a pause shows "Paused" for its week
  practices and is not judged. A week partly inside a pause is judged as usual
  (PLAN-9).
- **PLAN-16 (R5).** Unpause ends the pause at once; the unpause date is the first
  day back. Ending a pause is final; the person starts a new pause instead. Unpause also drafts a separate resume proposal, and dismissing it leaves
  the pause ended with nothing put back:
  - each program picks up from the first workout the pause removed, on that
    workout's usual weekday, from the week after the unpause, and its later weeks
    follow in order; unrecorded workouts dated before the pause stay where they are;
  - other plan items the pause removed that are dated after the unpause are offered
    back unchanged; those dated inside the pause are not.
  The person reviews it, can untick items, and applies what remains, which applies
  whole as previewed (PROP-4).
  Example: a person pauses on Wednesday, October 21, during week 4 of a program, with
  Strength A done and Strength B not. They unpause on Thursday, October 29. Strength
  B of week 4 is offered on Thursday, November 5, and week 5 starts on Monday,
  November 9. A lighter week 8 stays week 8, and the program ends about two weeks
  later than first planned.

### 5.6 Training

- **TRN-1 (R1).** The exercise library starts with common exercises. The person can
  add exercises and rename them; renaming keeps history and targets.
- **TRN-2 (R1).** Each exercise has a load convention (total, per hand, or
  bodyweight plus added) and a unit (lb or kg).
- **TRN-3 (R1).** A workout template lists exercises with set targets. Each set
  target has:
  - reps: exact, a range, or as many as possible;
  - load: absolute, or a percentage of the training max when one is set, otherwise
    of the estimated one-rep max;
  - a set type (warm-up or working);
  - optional rest after the set.
  Grouping exercises into supersets is deferred out of R1; its release is not yet
  chosen (section 11). Percentage loads stay in R1.
- **TRN-4 (R1).** Planning a workout from a template copies its targets. Later
  template edits never change existing planned workouts.
- **TRN-5 (R1).** A training session records an activity type, and optionally
  duration, distance, session effort (1 to 10), a note, and recorded sets with reps,
  load and optional effort per set.
- **TRN-5a (R1).** For a bodyweight-plus-added exercise, a set can record
  "Bodyweight" (zero added load). The set form selects it by default when the
  planned set target has no added load; an empty load stays unknown.
- **TRN-6 (R1).** The estimated one-rep max uses the Epley formula,
  load × (1 + reps ÷ 30), on recorded working sets of 1 to 10 reps with both reps and
  load known. Bodyweight-plus-added exercises have no estimate.
- **TRN-7 (R1).** A percentage load uses the exercise's training max that applied
  on the planned workout's date, when one is set. Otherwise it uses the best
  estimated one-rep max from the 8 weeks before the planned workout's date, or
  before today when that date is in the future. The load always shows which max it
  used and its value, such as "75% of training max 215 lb ≈ 160 lb". With neither,
  the load shows as unknown ("75% of 1RM, no recent sets"), never a guess.
- **TRN-7a (R1).** The person can set an exercise's training max from a date, in the
  exercise library. It is their own value, never an estimate, and changing it never
  changes how earlier planned workouts read.
- **TRN-8 (R1).** The exercise library shows each exercise's personal records,
  derived from recorded working sets only:
  - the best estimated one-rep max and its date;
  - the heaviest load lifted for at least 1, 3, 5, 8 and 10 reps (a set counts for
    every rep count it reaches);
  - set records: the heaviest load at which every working set in one session
    reached at least N reps, such as "3 × 5 at 205 lb".
  Warm-up sets and unknown values never make a record. Bodyweight-plus-added
  exercises keep records on the added load. There are no volume records.
- **TRN-9 (R2).** Progression rules can be written in the person's words on an
  activity type (in You, kept across seasons), on a goal (for this season), or on an
  exercise in a workout template. The most specific rule that fits applies.
- **TRN-10 (Later).** Effort refines the estimated one-rep max.
- **TRN-11 (Later).** Endurance detail: pace, heart rate, routes and splits.

### 5.7 Programs, proposals and changes

- **PROP-1 (R2).** A program is a sequence of workout templates by week and day.
  Starting one on a date drafts a proposal that adds ordinary planned workouts, each
  marked with the program and week. The person's first program is drafted by Koach's
  agent (AGT-14); a connected agent can draft one from R3.
- **PROP-2 (R2).** An unrecorded planned workout can be edited by itself, or for
  "this and later weeks", which drafts a proposal covering the later unrecorded
  workouts of that program.
- **PROP-3 (R2).** A proposal previews each of its edits with a reason, in the week
  where it applies, and changes nothing until the person applies it. One short line
  says so: "Nothing changes until you apply."
- **PROP-4 (R2).** A proposal never includes anything with a recorded outcome, and
  applies whole, against what was previewed. If anything it touches has changed or
  gained an outcome since it was drafted, nothing is applied and the person sees the
  updated preview.
- **PROP-5 (R2).** A proposal can add, revise or remove plan items, set a practice
  target, add an entry, change or delete an entry the person recorded (AGT-8), set an
  off day, and create or change seasons, goals, practices, exercises, workout
  templates and programs. It can also remove a goal or practice; removing one ends it
  from today rather than deleting it, so past weeks still show it as it was. Setting
  a pause comes with R5; drafting through the MCP server comes with R3.
- **PROP-6 (R2).** Applying a proposal creates one change. Change history lists every
  change in plain language with its date, who drafted it (Koach from the person's
  choice, or a named agent).
- **PROP-7 (Cut).** Undoing a change. Cut: undo has not earned its place. A change
  is reversed by hand or by another proposal (constitution 2.3), and an entry a
  change added is an ordinary entry, deleted by hand if wrong. It returns only if a
  real need appears.
- **PROP-8 (R2).** A dismissed proposal changes nothing.

### 5.8 Screens

- **UI-1 (R0).** Four tabs: Today, Week, Season, You.
- **UI-2 (R1).** Today shows, top to bottom:
  1. the weekday, the date, and the season and its week;
  2. up to four rings: the first four day practices that exist in the fixed order
     steps, calories, protein, vegetables, water, where a steps practice sums steps,
     a calories practice sums calories, a protein practice sums protein, a
     vegetables practice sums portions labelled vegetable, and a water practice sums
     plain water;
  3. today's plan items, each with Done, Partly, Skipped and Something else, with
     planned rest, an off day, a pause ("Paused since <date>" with Unpause, from
     R5), or an open day each shown as a positive state;
  4. one line, "N suggestions", that opens a stack to review them one at a time,
     from R2;
  5. the remaining practices, one line each, with Yes and No for check-ins;
  6. today's log, newest five with "Show all".
- **UI-3 (R1).** A planned workout shows a one-line summary, such as
  "4 exercises · ~40 min · Back squat 3×5 @ 135", and expands to its set targets on
  tap.
- **UI-4 (R1).** Progress shows as a compact number: "4,100 / 8,000",
  "520 / ~2,200 kcal", "1 / ≤1 portion", "Off" on an off day, and "—" when not
  recorded. Colour carries the state:
  - grey: not recorded;
  - ink: in progress;
  - green: reached or on target;
  - honey: over.
  Red is never used. The full sentence ("1 portion, target at most 1 portion · At
  the limit") appears in the practice detail and to screen readers.
- **UI-5 (R1).** Week shows the week's days with plan items, planned rest, off days
  and open days, a single "+" per day, week practices ("Paused" for a week entirely
  inside a pause, from R5), and, from R2, open proposals as compact cards with their
  edits previewed on the days they touch. A card shows its title, a count of what
  it touches, such as "6 workouts · Review" or "1 practice target · Review", and
  Apply. It never says "N changes"; a change is an applied proposal.
- **UI-6 (R1).** Below the week, Earlier continues the log back in time, a week at a
  time, with filters: Everything, Training, Meals, Drinks, Moments, Reflections,
  Measurements, Plans.
- **UI-7 (R1).** Season shows the current season, its goals and practices with their
  progress, and other seasons.
- **UI-8 (R1).** You shows the profile, body weight, maintenance calories and the
  suggested calorie target (ACC-5), usual meals and the processors (PRIV-3). Later
  releases add adopting the suggested calorie target and progression rules by
  activity type (R2), connected agents (PLAT-6, R3), and the
  daily review's settings (AGT-16, R4).
- **UI-9 (R1).** A Tell Koach bar sits above the tabs on every screen. Typing in it
  opens the conversation as a sheet over the current screen. A camera button beside
  it attaches a meal photo.
- **UI-10 (R1).** Quick-add chips sit above the bar and follow the time of day:
  - today's steps, at any time, opening today's entry once there is one;
  - the usual breakfast, in the morning until a breakfast is recorded; the usual
    breakfast is the usual meal recorded most often before 11:00, and with none
    recorded before 11:00 the chip doesn't appear;
  - "Weigh in", in the morning until a body weight is recorded, showing the last
    weight as a guide but never recording it unless typed;
  - "How was today?", in the evening until a reflection is recorded.
  Chips that ask for something don't appear on an off day.
- **UI-11 (R1).** Explanatory text is kept out. One short line appears only where
  the person commits to something. There are no info buttons.
- **UI-12 (R1).** Missing outcomes and values never appear as failures; skipping and
  changing plans use quiet tints, and nothing counts streaks.
- **UI-13 (R1).** Outcome buttons keep short labels: Done, Partly, Skipped,
  Something else. Wherever an outcome is read back, such as the pill on a plan item,
  Week and Earlier, the full term is used: done, partly done, skipped, replaced.

## 6. Agent requirements

### 6.1 Tools

The agent, Koach's own or a connected one, works only through these tools. They
are the same capabilities the app uses.

| Tool | What it does | Release |
|---|---|---|
| `read_log` | Entries over a span of dates, by kind or exercise | R1 |
| `read_plans` | Plan items, programs, outcomes, planned rest and off days | R1 |
| `read_season` | Seasons, goals, practices, practice targets and progression rules | R1 |
| `read_profile` | The profile | R1 |
| `read_weather` | The forecast for the home location, after the weather ADR (PRIV-6) | R4 |
| `record_entry` | Records an entry at the person's request | R1 |
| `ask_clarifying_question` | Asks one question with tappable options while recording | R1 |
| `draft_proposal` | Drafts a proposal, with a rationale and a reason for each edit | R2 |

- **AGT-1 (R1).** The agent never applies a proposal, even when asked; it shows the
  proposal again for the person to apply.
- **AGT-2 (R1).** Every tool call, by Koach's agent or a connected agent, appears in
  the conversation, linked to what it read, recorded or drafted: reads as one quiet
  "Looked at …" line, each recorded entry as a row with Edit and Delete, and each
  proposal as a compact card (from R2). A connected agent's calls appear as turns
  marked with its name (from R3).
- **AGT-2a (R3).** A connected agent asks its clarifying questions in its own app,
  not through Koach; Koach's conversation shows the tool calls that result.

### 6.2 Recording

- **AGT-3 (R1).** The agent records any entry kind the person asks for, from a
  sentence or a meal photo. Recorded entries take effect at once with the agent as
  source and its name on them.
- **AGT-4 (R1).** When the agent records a training session that fulfils an
  unrecorded planned workout of the same activity type on the session's date, it
  marks the plan done without asking and says so; the request to record the session
  covers it (constitution 4.1). Deleting the entry makes the plan unrecorded again
  (PLAN-5).
- **AGT-5 (R1).** When the person explicitly gives steps or sleep for a day that
  already has them, the agent replaces that day's total with the value the person
  states, at once, even if the person recorded the earlier value. The audit log
  keeps both values; a wrong total is corrected with Edit.
- **AGT-6 (R1).** A meal photo is sent to the model only to make the estimate and is
  not stored. Model traces never include it; a trace records only that a photo was
  sent (constitution 8.2). The reply says the photo isn't kept.
- **AGT-7 (R1).** The agent recognizes usual meals and uses the person's portions for
  them. It saves or updates a usual meal when asked. Otherwise it may offer to save
  one in its reply, and saves it only when the person says yes.
- **AGT-8 (R1, proposals in R2).** At the person's explicit request, the agent may
  also correct or delete entries it recorded, and replace a day's total (AGT-5). In R1
  it cannot change or delete an entry the person recorded; it says so and points to
  Edit. From R2, changing or deleting an entry the person recorded is a proposal
  (PROP-5).
- **AGT-8a (Later).** Answering check-ins and recording outcomes beyond AGT-4 on
  request. The constitution allows check-ins; the MVP leaves them out to keep the
  agent's scope small.

### 6.3 Clarifying questions

- **AGT-9 (R1).** The agent asks a clarifying question only when the answer would
  materially change an estimate, such as the amount of rice or of water.
- **AGT-10 (R1).** A clarifying question offers two to four tappable options and
  accepts a typed answer. The agent then continues with the original request. It
  asks at most one per entry.

### 6.4 Sources and estimates

- **AGT-11 (R1).** Every value the agent approximates is marked as an estimate,
  including each portion's nutrition and any duration or amount it inferred.
- **AGT-12 (R2).** When the agent explains a number, such as the calorie target, it
  reads the data it used and shows the calculation.

### 6.5 Proposals and suggestions

- **AGT-13 (R1, `draft_proposal` in R2).** Anything that changes plans, programs,
  practice targets, seasons, goals, practices, exercises or templates goes through
  `draft_proposal`, whether the person asked for it or the agent started it. In R1,
  before `draft_proposal` exists, the agent declines such requests and says where to
  make the change by hand.
- **AGT-14 (R2).** On request, the agent drafts program changes, such as clearing a
  week for travel or swapping an exercise, and practice target changes.
- **AGT-15 (R2).** Progression is the agent's job; there is no rules engine. After
  each recorded strength session, in the daily review when it finds something (from
  R4), or on request, it suggests the next workout targets by following the most
  specific progression rule that fits, names the rule it followed, and drafts the
  change as a suggestion. Progression suggestions are not batched by week. No
  progression suggestion follows a training session recorded on an off day.
- **AGT-16 (R4).** A scheduled daily review lets Koach's agent read the log, plans,
  season and weather and leave suggestions, such as moving a ride for rain, easing a
  calorie target, or next loads. It never touches an off day. Connected agents
  don't run it. Its starting values, each adjustable in You:
  - it runs once a day at 05:30 in the profile's time zone;
  - it leaves at most 3 suggestions, and none when nothing is worth saying;
  - it has its own monthly budget of $10. When the budget is used up, the review
    stops for the rest of the month and You says so; the conversation keeps working.
  A scheduled job runs hourly and claims the day's review once, at the first run at
  or after the review time in the profile's time zone; a database constraint keeps
  two machines from both claiming it (constitution 3.4). Spending against the budget
  is OpenRouter's reported cost for each call the review makes, and the month is a
  calendar month in the profile's time zone (NFR-5).
- **AGT-17 (Cut).** The agent can suggest an entry it inferred, as a proposal that
  adds the entry with its estimates marked. Cut: with no device data, what the
  person says is recorded directly (AGT-3), so it has no distinct use. It returns for
  decision with the device endpoint (LOG-9).
- **AGT-18 (R2).** Every suggestion links back to the conversation turn that
  explains it ("Why?"), whichever agent drafted it.
- **AGT-19 (R2).** Suggestions appear in "N suggestions" on Today, and those that
  touch plans also appear in Week.

## 7. Platforms

### 7.1 Web app and Home Screen app

- **PLAT-1 (R0).** A responsive web app, designed for a phone first and usable on a
  desktop browser.
- **PLAT-2 (R0).** The person can add Koach to the phone's Home Screen as the Home
  Screen app. Koach ships a web app manifest and Home Screen icons; opened from its
  icon, it runs full screen with no browser bar. It is the same web app, with no
  separate build. It requires a connection; nothing is recorded offline.
- **PLAT-8 (R0).** In the Home Screen app, content clears the notch and the home
  indicator, and every screen, including sheets, the conversation and sign-in
  errors, can be left without a browser back button.
- **PLAT-9 (Cut).** An install card in iPhone Safari: "Add Koach to your Home
  Screen". Cut: the people who use Koach already know how to add it.
- **PLAT-10 (R0).** The first R0 ticket checks, on the person's iPhone, that Koach's
  own sign-in provider completes inside the Home Screen app (ACC-8, RG-3). It is not
  a separate spike or release gate: sign-in and Notifications from a Home Screen app
  have already been shown to work in aleph (section 4).

### 7.2 API and MCP

- **PLAT-3 (R0).** An HTTP API offers every capability the web app uses. The web app
  uses nothing the API doesn't offer.
- **PLAT-4 (R3).** An MCP server, built with FastMCP, offers the agent tools in 6.1,
  except `ask_clarifying_question` (AGT-2a), to connected agents such as Claude or
  ChatGPT, with the same rules as Koach's agent.
- **PLAT-5 (R3).** Through the MCP server, a connected agent can help set up a
  season (goals, practices, exercises, templates, programs) as one proposal the person
  reviews and applies in Koach, and can read data out for the person. Its tool calls
  appear in Koach's conversation (AGT-2).
- **PLAT-6 (R3).** The person creates and revokes connected-agent access in You. Each
  connected agent has a name that appears on what it records and drafts.
- **PLAT-7 (Later).** A native iOS app using the same API.

### 7.3 Notifications

Notifications are the first slice outside the MVP, built after R4 and before R5,
with all three kinds together. They are specified here so the MVP leaves room for
them.

- **NOTE-1 (Later).** Koach sends Notifications through Web Push to Devices. On an
  iPhone they work only from the Home Screen app (iOS 16.4 or later); in desktop
  and Android browsers, wherever the browser supports Web Push. Elsewhere, the
  Notification settings say they are not available in this browser.
- **NOTE-2 (Later).** There are exactly three kinds, and nothing else is ever sent:
  - **Weigh-in reminder.** Opt-in, at an hour the person picks. None when body
    weight is already recorded that day, and none on an off day. Tapping opens
    "Weigh in".
  - **Evening reflection.** Opt-in, at an hour the person picks. None when a
    reflection is already recorded that day, and none on an off day. Tapping opens
    "How was today?".
  - **Suggestions ready.** Sent after the daily review leaves at least one
    suggestion, worded only as a count, such as "2 suggestions from Koach". On once
    Notifications are allowed, and can be turned off. Tapping opens the suggestions
    on Today.
  Each kind is sent at most once a day.
- **NOTE-3 (Later).** Koach never asks for Notification permission at launch. The
  browser's permission request appears only after the person taps Yes on a one-line
  question in Koach, at a natural moment such as turning on a reminder. If the
  person declines the browser's request, Koach respects it and never asks again in
  that browser or Home Screen app; the settings show that Notifications are off and
  how to turn them on in the system settings.
- **NOTE-4 (Later).** Notification settings in You hold each reminder's toggle and
  hour and the suggestions-ready toggle. These preferences are stored on the server
  and shared by all Devices. The settings also show whether this browser or Home
  Screen app receives Notifications, with a way to turn that on.
- **NOTE-5 (Later).** Each Device receives every Notification the preferences
  allow. A Device re-confirms its registration every time Koach opens there; one the
  push service reports gone is removed; signing out removes that Device.
- **NOTE-6 (Later).** A Notification is plain words with a same-origin link back
  into Koach. It never contains personal health data, such as a weight, an entry or
  a suggestion's content, because push services relay it and are not named
  processors.
- **NOTE-7 (Later).** Koach sends only to an allowlist of push services: Apple,
  Google (FCM), Mozilla and Microsoft. A Device registration naming any other host
  is rejected.
- **NOTE-8 (Later).** Koach's service worker exists for Notifications only: it
  shows a Notification and opens its link. It caches nothing and does not intercept
  page loads or requests.
- **NOTE-9 (Later).** The hourly scheduled job that runs the daily review also sends
  the reminders. Reminder hours follow the profile's time zone, not the browser's.

## 8. Privacy

- **PRIV-1 (R0).** Personal health data stays server-side, in Koach's own database.
  The browser holds nothing beyond what the current screen needs and the sign-in.
- **PRIV-2 (R0).** No third-party analytics, advertising or tracking. Logs never
  contain entry content, notes, photos or other personal health data; the one
  exception is model traces in Logfire, which may contain conversation text but never
  images (AGT-6).
- **PRIV-3 (R0).** Personal health data goes only to the named processors: Fly.io
  (hosting), Neon (database), OpenRouter and the model providers it routes to, Logfire,
  and agents the person connects. Koach's agent sends a model only what the current
  request needs. You lists the processors (from R1).
- **PRIV-4 (R1).** Meal photos are not stored by Koach, including in model traces.
- **PRIV-5 (R3).** Before connecting an agent, the person is told that everything the
  agent reads goes to that agent's provider. Revoking access stops it at once.
- **PRIV-6 (R4).** The weather tool sends only the home location, never health data,
  and a city-level location is enough. The weather provider is not yet a named
  processor, so the weather ADR chooses it, and how precise the location sent must
  be, before the tool is built.
- **PRIV-7 (R0).** No personal health data is stored before ACC-1 is in place.
- **PRIV-8 (R0).** Every saved write goes into an internal audit log with its
  before and after, source, interface and time. The audit log is not the change
  history and is never shown as one.

## 9. Non-functional requirements

- **NFR-1 (R1).** Recording ease: a one-tap outcome, a quick-add chip, and a usual
  meal by sentence each take under ten seconds from opening the app, on a phone on a
  mobile connection. This is a target, not a release gate.
- **NFR-2 (R1).** Responsiveness: screens open and taps respond within one second
  on a phone on a mobile connection. Proposed limits for Koach's agent: a reply to a
  text request within 5 seconds, and to a photo within 10 seconds, for 95% of
  requests. These figures are targets, not release gates. Koach's agent has no
  quality bar yet and its quality is not measured; evals are deferred.
- **NFR-3 (R1).** No lost input: if a save or an agent request fails, what the person
  typed stays on screen to retry.
- **NFR-4 (R0).** Accessibility: tap targets at least 44 points; colour is never the
  only carrier of meaning to assistive technology; every compact number has its full
  sentence for screen readers; text meets WCAG AA contrast.
- **NFR-5 (R1).** Dates and days follow the profile's time zone, and a week runs
  Monday to Sunday. Changing the time zone never moves existing entries. Quantities
  are stored in metric and shown in the person's preferred units.
- **NFR-6 (R0).** Supported browsers: current Safari on iOS, in a tab and as the
  Home Screen app, and current Chrome and Safari on desktop.
- **NFR-7 (Cut).** Backups and a rehearsed restore. Cut: Koach keeps no backups
  (constitution 6.3); the database provider's restore history is the only other
  copy, and losing the database loses the data.
- **NFR-8 (R0).** Hosting on Fly.io as one service, with its database on Neon, and
  health probes for liveness and readiness.

## 10. Acceptance constraints

The brief's principles hold for every requirement. A requirement isn't done if it
breaks one of these:

- **AC-1.** Plans and actual events stay distinct; recording reality never rewrites
  the plan.
- **AC-2.** Unknown is not zero, and an unrecorded plan is not a skipped one.
- **AC-3.** Planned rest is a real choice, different from an empty day.
- **AC-4.** Every entry shows where it came from; estimates stay marked as
  estimates.
- **AC-5.** Nothing the agent originates takes effect without the person's agreement.
- **AC-6.** Recording is really easy: a tap, a sentence, or a photo, in seconds on a
  phone. When ease and precision conflict, ease wins and precision comes from the
  agent and later corrections.
- **AC-7.** Personal health data stays private and server-side.

### Release gates

Some behaviour can't be driven from CI, because iOS Safari as a Home Screen app is
not drivable there. Before R0 is done, and again before each later release for the
screens it adds, on the person's iPhone:

- **RG-1 (Cut).** The spike (PLAT-10) has passed and its findings are recorded.
  Cut: the spike is no longer needed (PLAT-10); RG-3 keeps its sign-in check.
- **RG-2 (R0).** Koach, added to the Home Screen, opens full screen from its icon,
  and every screen can be left without a browser back button (PLAT-2, PLAT-8).
- **RG-3 (R0).** Sign-in with Koach's own sign-in provider completes inside the Home
  Screen app and lands on Today (ACC-8, PLAT-10).

## 11. Open questions

### Settled

On 2026-10-24, while designing R0 and R1: Koach admits several Users, each private
to themselves, from an operator-set sign-up allowlist with no admins (ACC-1); undo
is cut (PROP-7, constitution 2.3); backups are cut (NFR-7, constitution 6.3); the
database is on Neon (PRIV-3, NFR-8, constitution 5.4); maintenance calories and the
suggested calorie target show in R1, and adopting it stays in R2 (ACC-5, ACC-6);
portions carry eight nutrients (FOOD-2); protein joins Today's rings (UI-2); a
percentage load can use a training max (TRN-7, TRN-7a); planning on an off day is
refused and an off day can be cleared directly (PLAN-1, PLAN-8); and the agent marks
done the planned workout on the session's own date (AGT-4).

Since the 2026-10-21 draft: the MVP is built as releases R0 to R5 (section 4,
Releases), with Notifications, all three kinds together, after R4 and before R5;
the install card (PLAT-9) and inferred entries (AGT-17) are cut, and inferred
entries return for decision with the device endpoint (LOG-9); API keys wait until
a script or non-MCP client needs them (ACC-2); the spike is replaced by a check in
the first R0 ticket, because aleph already shows sign-in and Notifications working
from a Home Screen app, so "if the spike fails" is moot and the spike's Notification
half is dropped (PLAT-10, RG-1 to RG-3); Koach's agent has no quality bar yet, and
NFR-1 and NFR-2 figures are targets, not gates (NFR-1, NFR-2); supersets are
deferred out of R1 while percentage loads stay (TRN-3); Koach's agent drafts the
first program (PROP-1); the agent changes or deletes an entry the person recorded
only through a proposal, from R2 (AGT-8, PROP-5); undoing a change that created
goals, practices, workout templates or programs ends them from today (PROP-7); a
change that started a pause is settled when the pause ends (PLAN-16, constitution
2.3); recording a training session covers marking done the planned workout it
fulfils (AGT-4, constitution 4.1); model traces never include images (AGT-6,
PRIV-2, constitution 8.2); the daily review is claimed once by an hourly scheduled
job and its budget is counted from OpenRouter's reported cost (AGT-16); which
practices get rings and which usual meal is the usual breakfast (UI-2, UI-10); no
progression suggestion follows a session on an off day (AGT-15, PLAN-9); and the
weather tool waits for its ADR, in R4 (6.1, PRIV-6).

Earlier: training on planned rest is offered as replaced, never assumed (PLAN-11);
undo reverts off days too (PROP-7, constitution 2.3); the agent replaces a day's
total the person states (AGT-5, constitution 4.1); outcome buttons keep short
labels and read-backs use the terms, and proposal cards count what they touch
(UI-5, UI-13); removing a goal or practice, by hand or through a proposal, ends it
from today (SEA-2, PROP-5); the agent's rest-day offer is the same one-tap offer,
recorded by the person (PLAN-11); a pause ends at once when the person unpauses,
can't be undone, allows no planning while it lasts, and resumes programs from the
first workout it removed (PLAN-12, PLAN-16); the daily review's time, suggestion
limit and budget (AGT-16); connected agents ask clarifying questions in their own
app (AGT-2a); progression follows each strength session, without weekly batching
(AGT-15); the weather ADR owns the provider and location precision (PRIV-6); weeks
with off days are judged as usual (PLAN-9); the Home Screen app (PLAT-2, PLAT-8,
ACC-8); the two remaining prototype differences (section 4); bodyweight sets record
zero added load explicitly (TRN-5a); steps and sleep are day totals (LOG-5); the
constitution settles outcome sources, planned rest as a plan item, undo, the model
provider (OpenRouter), and time zones.

### Still open

1. **Weather provider.** The weather ADR chooses the provider and how precise the
   location sent must be (PRIV-6), before R4 builds `read_weather`.
2. **After Notifications.** Which comes next: the device endpoint (LOG-9) or the
   speak button?
3. **Evals.** Deferred: Koach's agent has no quality bar yet, and its quality is
   not measured (NFR-2).
4. **Supersets.** Deferred out of R1 (TRN-3); no release is chosen.
5. ~~**Undo beyond plan items.**~~ Resolved 2026-10-24: undo is cut (PROP-7).
