# Koach MVP: product requirements

Status: draft, updated 2026-10-21. Builds on the [product brief](brief.md), the domain
language in [CONTEXT.md](../../CONTEXT.md), and the
[clickable prototype](koach-prototype.html). Terms are used exactly as `CONTEXT.md`
defines them. The [constitution](../constitution.md) sets the product and
engineering principles these requirements rely on; where this PRD and the
constitution differ, the constitution wins.

Each requirement has an ID and a phase: **MVP** (in the first release) or **Later**
(designed for, not built yet). An MVP requirement is done when the behaviour it
states can be shown in the running app.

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

For one person these are judgements, not dashboards:

- The person uses Koach daily for a full season instead of separate apps.
- Recording a usual meal, a planned workout's outcome, or today's steps takes under
  ten seconds from opening the app.
- After a season, the person can answer "how did it go?" from Week and Earlier
  without exporting anything.

## 2. Non-goals

Out of scope for good: multiple users, shared coaching, and social features.

Notifications are the first slice after the MVP. They are specified now, in 7.3, so
the MVP leaves room for them, but the first release sends none.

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

One person, on their phone, often one-handed right after training.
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
  Undo and "Why?".
- The agent records what it is asked and proposes the rest; applying is always the
  person's tap.
- Proposals previewed in the week, applied as one change, undone until anything they
  touched has an outcome.
- Off days, progression rules the agent follows, and personal records, added during
  MVP scoping.

The prototype is a reference for shape, not a target. Where it differs from the
constitution, the constitution wins. It is updated to show what the decisions in
this PRD look like: planned rest with outcomes, the offer to mark planned rest
replaced, a pause, the Bodyweight choice for a set, proposal cards that count what
they touch, and a connected agent's turn in the conversation. Two differences
remain: the prototype applies proposals in part and gives outcomes no source. The
real build follows PROP-4 and PLAN-2 instead, and tests in the real build prove
both.

What the prototype cannot show: real agent quality and latency, estimates from real
photos, real use on a phone over weeks, sign-in, the Home Screen app on a real
iPhone, Notifications, and data at rest. Requirements on those come from the brief,
the constitution, and the decisions recorded here.

### MVP scope decisions

| Decision | Choice |
|---|---|
| Agent recording | Any entry kind the person asks for, including marking the planned workout it fulfils |
| Day totals through the agent | The agent replaces a day's total with the value the person states, whoever recorded it; Undo restores the old value |
| Suggestions the agent starts | Yes: a scheduled daily review, the weather, and inferred entries |
| Daily review | 05:30 in the profile's time zone, at most 3 suggestions, its own $10 monthly budget; adjustable in You |
| Meal photos | Attached in Tell Koach, used for the estimate, not stored |
| Speaking | Keyboard dictation; no speak button |
| Steps and sleep | Entered by hand or through the agent |
| Progression | The agent follows progression rules on an activity type, a goal, or an exercise; a suggestion after each strength session and from the daily review |
| Personal records | In the exercise library |
| Installing | The Home Screen app, added from Safari, full screen, online only; a spike proves sign-in inside it first |
| Staying signed in | 90 days since the last visit, renewed on every response |
| Connected agents | Same tools as Koach's agent, plus season setup through one proposal; they ask clarifying questions in their own app; their tool calls appear in the conversation |
| Weigh-in | A morning quick-add chip; an opt-in reminder comes with Notifications |
| Notifications | The first slice after the MVP: three kinds, through Web Push |
| Training on planned rest | Koach offers to mark the rest replaced; nothing is assumed |
| Off days | Day practices not judged, nothing planned, Koach leaves the day alone; week practices judged as usual |
| Pause | An open-ended span of off days; starting and ending it each draft a proposal |
| Outcome labels | Short on buttons ("Partly", "Something else"), full terms wherever read back |

## 5. Functional requirements

### 5.1 Access and profile

- **ACC-1 (MVP).** Koach admits one User, and only the User can use it. Every
  screen, API endpoint and MCP tool requires the User's credential, except the
  health probes.
- **ACC-2 (MVP).** The person stays signed in between uses: a session lasts 90 days
  since the last visit and is renewed on every response. The person can sign out
  everywhere. Direct API access uses individually revocable API keys, shown once;
  connected agents use OAuth through the MCP server. A revoked credential loses
  access at once.
- **ACC-8 (MVP).** The Home Screen app keeps its own cookies, separate from Safari's,
  so the person signs in once more after adding it. Sign-in completes inside the
  Home Screen app, without escaping to Safari, and lands on Today.
- **ACC-3 (MVP).** The profile holds birth date, sex, height, activity level,
  calorie aim, preferred units, time zone and home location. Body weight is not
  part of it.
- **ACC-4 (MVP).** You shows body weight measurements newest first and a "Weigh in"
  action.
- **ACC-5 (MVP).** You shows a suggested calorie target with the calculation:
  resting energy (Mifflin–St Jeor) from the latest body weight, height, age and sex;
  times the activity level's factor; plus the calorie aim; rounded to the nearest
  50 kcal. Calories burned in training are never added back. With no body weight
  recorded, it says a weight is needed instead of guessing.
- **ACC-6 (MVP).** The suggested calorie target changes nothing until the person
  adopts it. Adopting it sets the practice target from today; earlier days keep the
  target that applied then.
- **ACC-7 (MVP).** "Delete all my data" permanently removes the User and all their
  data after a confirmation. No agent can do it.

### 5.2 Seasons, goals and practices

- **SEA-1 (MVP).** The person can start a season with a name, a start date and an
  optional end date, and make any season current. There is at most one current
  season.
- **SEA-2 (MVP).** A goal has a title in the person's words and zero or more
  practices. Removing a goal asks for confirmation when it has practices, and never
  removes entries.
- **SEA-3 (MVP).** A practice has a title, a period (day or week), and exactly one
  measure:
  - a check-in;
  - a count of matching entries (for example strength training sessions, or moments
    tagged *friends*);
  - an amount summed from matching entries (water, calories, protein, portions with
    a food label, steps, sleep).
- **SEA-4 (MVP).** A practice target is optional and has a target direction:
  at least, at most, or about with a tolerance. Changing it applies from the chosen
  date; each period is judged against the target that applied then.
- **SEA-5 (MVP).** An unanswered check-in is unknown, never no.
- **SEA-6 (MVP).** An amount with no matching entries is not recorded and shows as
  "—", never 0. A count with no matching entries is 0.
- **SEA-7 (MVP).** Food-label amounts count only meals broken into portions. A
  totals-only meal leaves the day's label amount unknown, not zero.
- **SEA-8 (MVP).** Only plain water counts toward a water practice.
- **SEA-9 (MVP).** A goal can hold a progression rule for the season, shown under
  its title on Season (see TRN-9).
- **SEA-10 (MVP).** Season lists other seasons with their dates and goals, and lets
  the person make one current.

### 5.3 The log

- **LOG-1 (MVP).** The person can add, edit and delete entries of every kind: training
  session, meal, drink, measurement, reflection and moment. A deleted entry
  disappears from every view, total and agent read.
- **LOG-2 (MVP).** Every entry, check-in and outcome has exactly one source: the
  person, an agent, or a device, set by Koach from the credential that made the
  call. An agent's source names the agent, such as Koach or Claude. Entries and
  outcomes show their source when it isn't the person.
- **LOG-3 (MVP).** An estimated value shows as an estimate (≈) until the person sets
  it.
- **LOG-4 (MVP).** A missing value on an entry is unknown and never treated as zero
  by any total, practice or personal record.
- **LOG-5 (MVP).** Steps and sleep are a day's total: a day has at most one of each,
  and entering one again replaces it, through any interface. Sleep belongs to the day
  the person wakes. Body weight can be recorded several times a day; a practice on it
  uses the day's latest.
- **LOG-6 (MVP).** A reflection holds optional ratings (energy, mood, soreness,
  stress, sleep quality, each 1 to 5) and an optional note of any length.
- **LOG-7 (MVP).** A moment has a name, tags, and an optional duration. Practices
  can count moments by tag.
- **LOG-8 (MVP).** One occasion, such as dinner with a friend, can be recorded as one
  entry of each kind involved, and each counts toward its own practices.
- **LOG-9 (Later).** A device endpoint accepts daily measurements (steps, sleep,
  weight) with "device" as the source, using a token that can only write
  measurements.

### 5.4 Food

- **FOOD-1 (MVP).** A meal has a description and either portions or totals only.
  With portions, its calories and nutrients add up from them.
- **FOOD-2 (MVP).** A portion has a food, an amount in words, calories, protein,
  carbs, fat, and food labels (vegetable, fruit, whole grain, legume,
  ultra-processed). Each portion can be corrected or entered by hand.
- **FOOD-3 (MVP).** Usual meals are listed in You with their portions and the words
  that identify them. The person can edit or remove them, and can save any meal as a
  usual meal.
- **FOOD-4 (MVP).** A recognized usual meal is recorded with the person's own
  portions, which are not estimates.
- **FOOD-5 (MVP).** A drink has what it was and optionally an amount and calories.
  Drinks have no food labels.

### 5.5 Plans, rest, off days and pauses

- **PLAN-1 (MVP).** The person can add a plan item to any date: a planned workout, a
  planned meal, a planned moment (with tags), or planned rest.
- **PLAN-2 (MVP).** A plan item's outcome is done, partly done, skipped (with an
  optional reason), or replaced (linked to the entry that happened instead), and has
  a source. A plan item without an outcome is unrecorded, never skipped.
- **PLAN-3 (MVP).** Recording an outcome never changes what the plan item intended.
- **PLAN-4 (MVP).** Done in one tap records an entry that fulfils the plan item and
  offers "Add details". Partly, Skipped and Something else open a short form with
  that outcome chosen.
- **PLAN-5 (MVP).** Deleting the entry that fulfils a plan item makes the plan item
  unrecorded again.
- **PLAN-6 (MVP).** An entry can fulfil a plan item on a different date, and the
  plan item shows when it was done.
- **PLAN-7 (MVP).** Planned rest is a plan item. It shows as a positive state,
  distinct from an open day with nothing planned, can share its date with other plan
  items, and takes an outcome like any plan item; training instead means it was
  replaced.
- **PLAN-8 (MVP).** The person can make any date an off day. If the date has
  unrecorded plan items, Koach drafts a proposal that removes them and sets the off
  day; nothing changes until the person applies it. Plan items with outcomes stay.
- **PLAN-9 (MVP).** On an off day, day practices show "Off" and aren't judged, the
  weigh-in and reflection chips don't appear, and no suggestion from the agent
  concerns that date. The person can still record entries, and the agent still
  answers. Entries recorded that day stay in the log and count toward week
  practices. A week with off days is judged as usual, against an unchanged practice
  target.
- **PLAN-10 (MVP).** Nothing is planned on an off day, so making a date an off day
  removes unrecorded planned rest along with any other unrecorded plan items
  (PLAN-8). Undoing that change restores the removed plan items and clears the off
  day together (PROP-7).
- **PLAN-11 (MVP).** After a training session is recorded on a date with unrecorded
  planned rest, Koach offers "Planned rest: mark as replaced?", which records the
  outcome replaced, linked to that session, in one tap. When the agent records the
  session, its reply offers the same as a suggestion the person can apply. Nothing
  is assumed: without that tap the planned rest stays unrecorded.

#### Pause

- **PLAN-12 (MVP).** The person can start a pause from a start date. It lasts until
  the person ends it, and every day in it is an off day (PLAN-9).
- **PLAN-13 (MVP).** Starting a pause drafts one proposal that sets the pause and
  removes every unrecorded plan item from the start date on. Plan items with
  outcomes stay. Nothing changes until the person applies it.
- **PLAN-14 (MVP).** While paused, Today shows "Paused since <date>" with Unpause.
  Each day in the pause behaves as PLAN-9 says of an off day: day practices are not
  judged, chips that ask for something don't appear, the agent makes no suggestions
  about those dates, the person can still record entries, and the agent still
  answers.
- **PLAN-15 (MVP).** A week entirely inside a pause shows "Paused" for its week
  practices and is not judged. A week partly inside a pause is judged as usual
  (PLAN-9).
- **PLAN-16 (MVP).** Unpause ends the pause and drafts a resume proposal:
  - each program picks up from its first workout not done, on that workout's usual
    weekday, from the week after the unpause, and its later weeks follow in order;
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

- **TRN-1 (MVP).** The exercise library starts with common exercises. The person can
  add exercises and rename them; renaming keeps history and targets.
- **TRN-2 (MVP).** Each exercise has a load convention (total, per hand, or
  bodyweight plus added) and a unit (lb or kg).
- **TRN-3 (MVP).** A workout template lists exercises with set targets. Each set
  target has:
  - reps: exact, a range, or as many as possible;
  - load: absolute, or a percentage of the estimated one-rep max;
  - a set type (warm-up or working);
  - optional rest after the set.
  Exercises can be grouped into supersets.
- **TRN-4 (MVP).** Planning a workout from a template copies its targets. Later
  template edits never change existing planned workouts.
- **TRN-5 (MVP).** A training session records an activity type, and optionally
  duration, distance, session effort (1 to 10), a note, and recorded sets with reps,
  load and optional effort per set.
- **TRN-5a (MVP).** For a bodyweight-plus-added exercise, a set can record
  "Bodyweight" (zero added load). The set form selects it by default when the
  planned set target has no added load; an empty load stays unknown.
- **TRN-6 (MVP).** The estimated one-rep max uses the Epley formula,
  load × (1 + reps ÷ 30), on recorded working sets of 1 to 10 reps with both reps and
  load known. Bodyweight-plus-added exercises have no estimate.
- **TRN-7 (MVP).** Percentage loads use the best estimate from the last 8 weeks.
  With no recent sets, the load shows as unknown ("75% of 1RM, no recent sets"),
  never a guess.
- **TRN-8 (MVP).** The exercise library shows each exercise's personal records,
  derived from recorded working sets only:
  - the best estimated one-rep max and its date;
  - the heaviest load lifted for at least 1, 3, 5, 8 and 10 reps (a set counts for
    every rep count it reaches);
  - set records: the heaviest load at which every working set in one session
    reached at least N reps, such as "3 × 5 at 205 lb".
  Warm-up sets and unknown values never make a record. Bodyweight-plus-added
  exercises keep records on the added load. There are no volume records.
- **TRN-9 (MVP).** Progression rules can be written in the person's words on an
  activity type (in You, kept across seasons), on a goal (for this season), or on an
  exercise in a workout template. The most specific rule that fits applies.
- **TRN-10 (Later).** Effort refines the estimated one-rep max.
- **TRN-11 (Later).** Endurance detail: pace, heart rate, routes and splits.

### 5.7 Programs, proposals and changes

- **PROP-1 (MVP).** A program is a sequence of workout templates by week and day.
  Starting one on a date drafts a proposal that adds ordinary planned workouts, each
  marked with the program and week.
- **PROP-2 (MVP).** An unrecorded planned workout can be edited by itself, or for
  "this and later weeks", which drafts a proposal covering the later unrecorded
  workouts of that program.
- **PROP-3 (MVP).** A proposal previews each of its edits with a reason, in the week
  where it applies, and changes nothing until the person applies it. One short line
  says so: "Nothing changes until you apply."
- **PROP-4 (MVP).** A proposal never includes anything with a recorded outcome, and
  applies whole, against what was previewed. If anything it touches has changed or
  gained an outcome since it was drafted, nothing is applied and the person sees the
  updated preview.
- **PROP-5 (MVP).** A proposal can add, revise or remove plan items, set a practice
  target, add an entry, set an off day or a pause, and create or change seasons,
  goals, practices, exercises, workout templates and programs. It can also remove a
  goal or practice; removing one ends it from today rather than deleting it, so past
  weeks still show it as it was.
- **PROP-6 (MVP).** Applying a proposal creates one change. Change history lists every
  change in plain language with its date, who drafted it (Koach from the person's
  choice, or a named agent), and whether it was undone.
- **PROP-7 (MVP).** A change can be undone until any plan item it created or altered
  gets an outcome; after that it is permanent and change history says why. Undo
  reverts plan items, practice targets and off days only, so undoing the change that
  cleared plans for an off day restores those plan items and clears the off day
  together. An entry a change added stays an ordinary entry, deleted by hand if
  wrong. An undo is recorded in change history, not erased.
- **PROP-8 (MVP).** A dismissed proposal changes nothing.

### 5.8 Screens

- **UI-1 (MVP).** Four tabs: Today, Week, Season, You.
- **UI-2 (MVP).** Today shows, top to bottom:
  1. the weekday, the date, and the season and its week;
  2. up to four rings for day practices, in this order when they exist: steps,
     calories, vegetables, water;
  3. today's plan items, each with Done, Partly, Skipped and Something else, with
     planned rest, an off day, a pause ("Paused since <date>" with Unpause), or an
     open day each shown as a positive state;
  4. one line, "N suggestions", that opens a stack to review them one at a time;
  5. the remaining practices, one line each, with Yes and No for check-ins;
  6. today's log, newest five with "Show all".
- **UI-3 (MVP).** A planned workout shows a one-line summary, such as
  "4 exercises · ~40 min · Back squat 3×5 @ 135", and expands to its set targets on
  tap.
- **UI-4 (MVP).** Progress shows as a compact number: "4,100 / 8,000",
  "520 / ~2,200 kcal", "1 / ≤1 portion", "Off" on an off day, and "—" when not
  recorded. Colour carries the state:
  - grey: not recorded;
  - ink: in progress;
  - green: reached or on target;
  - honey: over.
  Red is never used. The full sentence ("1 portion, target at most 1 portion · At
  the limit") appears in the practice detail and to screen readers.
- **UI-5 (MVP).** Week shows the week's days with plan items, planned rest, off days
  and open days, a single "+" per day, week practices ("Paused" for a week entirely
  inside a pause), and open proposals as compact cards with their edits previewed on
  the days they touch. A card shows its title, a count of what it touches, such as
  "6 workouts · Review" or "1 practice target · Review", and Apply. It never says
  "N changes"; a change is an applied proposal.
- **UI-6 (MVP).** Below the week, Earlier continues the log back in time, a week at a
  time, with filters: Everything, Training, Meals, Drinks, Moments, Reflections,
  Measurements, Plans.
- **UI-7 (MVP).** Season shows the current season, its goals and practices with their
  progress, and other seasons.
- **UI-8 (MVP).** You shows the profile, body weight, the suggested calorie target,
  progression rules by activity type, usual meals, connected agents (PLAT-6), and the
  daily review's settings (AGT-16).
- **UI-9 (MVP).** A Tell Koach bar sits above the tabs on every screen. Typing in it
  opens the conversation as a sheet over the current screen. A camera button beside
  it attaches a meal photo.
- **UI-10 (MVP).** Quick-add chips sit above the bar and follow the time of day:
  - today's steps, at any time, opening today's entry once there is one;
  - the usual breakfast, in the morning until a breakfast is recorded;
  - "Weigh in", in the morning until a body weight is recorded, showing the last
    weight as a guide but never recording it unless typed;
  - "How was today?", in the evening until a reflection is recorded.
  Chips that ask for something don't appear on an off day.
- **UI-11 (MVP).** Explanatory text is kept out. One short line appears only where
  the person commits to something. There are no info buttons.
- **UI-12 (MVP).** Missing outcomes and values never appear as failures; skipping and
  changing plans use quiet tints, and nothing counts streaks.
- **UI-13 (MVP).** Outcome buttons keep short labels: Done, Partly, Skipped,
  Something else. Wherever an outcome is read back, such as the pill on a plan item,
  Week and Earlier, the full term is used: done, partly done, skipped, replaced.

## 6. Agent requirements

### 6.1 Tools

The agent, Koach's own or a connected one, works only through these tools. They
are the same capabilities the app uses.

| Tool | What it does |
|---|---|
| `read_log` | Entries over a span of dates, by kind or exercise |
| `read_plans` | Plan items, programs, outcomes, planned rest and off days |
| `read_season` | Seasons, goals, practices, practice targets and progression rules |
| `read_profile` | The profile |
| `read_weather` | The forecast for the home location |
| `record_entry` | Records an entry at the person's request |
| `ask_clarifying_question` | Asks one question with tappable options while recording |
| `draft_proposal` | Drafts a proposal, with a rationale and a reason for each edit |

- **AGT-1 (MVP).** The agent never applies a proposal, even when asked; it shows the
  proposal again for the person to apply.
- **AGT-2 (MVP).** Every tool call, by Koach's agent or a connected agent, appears in
  the conversation, linked to what it read, recorded or drafted: reads as one quiet
  "Looked at …" line, each recorded entry as a row with Edit and Undo, and each
  proposal as a compact card. A connected agent's calls appear as turns marked with
  its name.
- **AGT-2a (MVP).** A connected agent asks its clarifying questions in its own app,
  not through Koach; Koach's conversation shows the tool calls that result.

### 6.2 Recording

- **AGT-3 (MVP).** The agent records any entry kind the person asks for, from a
  sentence or a meal photo. Recorded entries take effect at once with the agent as
  source and its name on them.
- **AGT-4 (MVP).** When the agent records a training session that fulfils today's
  unrecorded planned workout of the same activity type, it marks the plan done
  without asking and says so. Undo removes the entry and makes the plan unrecorded
  again.
- **AGT-5 (MVP).** When the person explicitly gives steps or sleep for a day that
  already has them, the agent replaces that day's total with the value the person
  states, at once, even if the person recorded the earlier value. Undo restores the
  previous value, and the audit log keeps both.
- **AGT-6 (MVP).** A meal photo is sent to the model only to make the estimate and is
  not stored. The reply says the photo isn't kept.
- **AGT-7 (MVP).** The agent recognizes usual meals and uses the person's portions for
  them. It saves or updates a usual meal when asked, and otherwise suggests one.
- **AGT-8 (MVP).** At the person's explicit request, the agent may also correct or
  undo entries it recorded. Changing or deleting an entry the person recorded is a
  proposal, except replacing a day's total (AGT-5).
- **AGT-8a (Later).** Answering check-ins and recording outcomes beyond AGT-4 on
  request. The constitution allows check-ins; the MVP leaves them out to keep the
  agent's scope small.

### 6.3 Clarifying questions

- **AGT-9 (MVP).** The agent asks a clarifying question only when the answer would
  materially change an estimate, such as the amount of rice or of water.
- **AGT-10 (MVP).** A clarifying question offers two to four tappable options and
  accepts a typed answer. The agent then continues with the original request. It
  asks at most one per entry.

### 6.4 Sources and estimates

- **AGT-11 (MVP).** Every value the agent approximates is marked as an estimate,
  including each portion's nutrition and any duration or amount it inferred.
- **AGT-12 (MVP).** When the agent explains a number, such as the calorie target, it
  reads the data it used and shows the calculation.

### 6.5 Proposals and suggestions

- **AGT-13 (MVP).** Anything that changes plans, programs, practice targets,
  seasons, goals, practices, exercises or templates goes through `draft_proposal`,
  whether the person asked for it or the agent started it.
- **AGT-14 (MVP).** On request, the agent drafts program changes, such as clearing a
  week for travel or swapping an exercise, and practice target changes.
- **AGT-15 (MVP).** Progression is the agent's job; there is no rules engine. After
  each recorded strength session, in the daily review when it finds something, or on
  request, it suggests the next workout targets by following the most specific
  progression rule that fits, names the rule it followed, and drafts the change as a
  suggestion. Progression suggestions are not batched by week.
- **AGT-16 (MVP).** A scheduled daily review lets Koach's agent read the log, plans,
  season and weather and leave suggestions, such as moving a ride for rain, easing a
  calorie target, or next loads. It never touches an off day. Connected agents
  don't run it. Its starting values, each adjustable in You:
  - it runs once a day at 05:30 in the profile's time zone;
  - it leaves at most 3 suggestions, and none when nothing is worth saying;
  - it has its own monthly budget of $10. When the budget is used up, the review
    stops for the rest of the month and You says so; the conversation keeps working.
- **AGT-17 (MVP).** The agent can suggest an entry it inferred, as a proposal that
  adds the entry with its estimates marked. With no device data in the MVP, this is
  limited to what the person has said or recorded.
- **AGT-18 (MVP).** Every suggestion links back to the conversation turn that
  explains it ("Why?"), whichever agent drafted it.
- **AGT-19 (MVP).** Suggestions appear in "N suggestions" on Today, and those that
  touch plans also appear in Week.

## 7. Platforms

### 7.1 Web app and Home Screen app

- **PLAT-1 (MVP).** A responsive web app, designed for a phone first and usable on a
  desktop browser.
- **PLAT-2 (MVP).** The person can add Koach to the phone's Home Screen as the Home
  Screen app. Koach ships a web app manifest and Home Screen icons; opened from its
  icon, it runs full screen with no browser bar. It is the same web app, with no
  separate build. It requires a connection; nothing is recorded offline.
- **PLAT-8 (MVP).** In the Home Screen app, content clears the notch and the home
  indicator, and every screen, including sheets, the conversation and sign-in
  errors, can be left without a browser back button.
- **PLAT-9 (MVP).** Only in iPhone Safari outside the Home Screen app, Today shows an
  install card: "Add Koach to your Home Screen", with the one instruction iOS needs:
  tap Share, then Add to Home Screen. It never appears inside the Home Screen app or
  in other browsers. "Not now" hides it for 30 days in that browser.
- **PLAT-10 (MVP).** The first build step is a spike, run on the person's iPhone
  before other work: a throwaway build added to the Home Screen proves that sign-in
  completes inside the Home Screen app, and that a test Notification arrives and
  opens a given screen. Its findings are recorded in the TDD, and it is a release
  gate (section 10).

### 7.2 API and MCP

- **PLAT-3 (MVP).** An HTTP API offers every capability the web app uses. The web app
  uses nothing the API doesn't offer.
- **PLAT-4 (MVP).** An MCP server, built with FastMCP, offers the agent tools in 6.1,
  except `ask_clarifying_question` (AGT-2a), to connected agents such as Claude or
  ChatGPT, with the same rules as Koach's agent.
- **PLAT-5 (MVP).** Through the MCP server, a connected agent can help set up a
  season (goals, practices, exercises, templates, programs) as one proposal the person
  reviews and applies in Koach, and can read data out for the person. Its tool calls
  appear in Koach's conversation (AGT-2).
- **PLAT-6 (MVP).** The person creates and revokes connected-agent access in You. Each
  connected agent has a name that appears on what it records and drafts.
- **PLAT-7 (Later).** A native iOS app using the same API.

### 7.3 Notifications

Notifications are the first slice after the MVP. They are specified here so the MVP
leaves room for them.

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

- **PRIV-1 (MVP).** Personal health data stays server-side, in Koach's own database.
  The browser holds nothing beyond what the current screen needs, the sign-in, and
  the install card's dismissal (PLAT-9).
- **PRIV-2 (MVP).** No third-party analytics, advertising or tracking. Logs never
  contain entry content, notes, photos or other personal health data; the one
  exception is model traces in Logfire, which may contain conversation content.
- **PRIV-3 (MVP).** Personal health data goes only to the named processors: Fly.io
  (hosting and database), OpenRouter and the model providers it routes to, Logfire,
  and agents the person connects. Koach's agent sends a model only what the current
  request needs. You lists the processors.
- **PRIV-4 (MVP).** Meal photos are not stored by Koach.
- **PRIV-5 (MVP).** Before connecting an agent, the person is told that everything the
  agent reads goes to that agent's provider. Revoking access stops it at once.
- **PRIV-6 (MVP).** The weather tool sends only the home location, never health data,
  and a city-level location is enough. The weather provider is not yet a named
  processor, so the weather ADR chooses it, and how precise the location sent must
  be, before the tool is built.
- **PRIV-7 (MVP).** No personal health data is stored before ACC-1 is in place.
- **PRIV-8 (MVP).** Every saved write goes into an internal audit log with its
  before and after, source, interface and time. The audit log is not the change
  history and is never shown as one.

## 9. Non-functional requirements

- **NFR-1 (MVP).** Recording ease: a one-tap outcome, a quick-add chip, and a usual
  meal by sentence each take under ten seconds from opening the app, on a phone on a
  mobile connection.
- **NFR-2 (MVP).** Responsiveness: screens open and taps respond within one second
  on a phone on a mobile connection. Proposed limits for Koach's agent: a reply to a
  text request within 5 seconds, and to a photo within 10 seconds, for 95% of
  requests.
- **NFR-3 (MVP).** No lost input: if a save or an agent request fails, what the person
  typed stays on screen to retry.
- **NFR-4 (MVP).** Accessibility: tap targets at least 44 points; colour is never the
  only carrier of meaning to assistive technology; every compact number has its full
  sentence for screen readers; text meets WCAG AA contrast.
- **NFR-5 (MVP).** Dates and days follow the profile's time zone, and a week runs
  Monday to Sunday. Changing the time zone never moves existing entries. Quantities
  are stored in metric and shown in the person's preferred units.
- **NFR-6 (MVP).** Supported browsers: current Safari on iOS, in a tab and as the
  Home Screen app, and current Chrome and Safari on desktop.
- **NFR-7 (MVP).** Data is backed up automatically, encrypted and off-host, before any
  personal data is stored, and a restore is rehearsed before launch.
- **NFR-8 (MVP).** Hosting on Fly.io as one service with its database, with health
  probes for liveness and readiness.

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
not drivable there. Before the MVP is released, on the person's iPhone:

- **RG-1 (MVP).** The spike (PLAT-10) has passed and its findings are recorded.
- **RG-2 (MVP).** Koach, added to the Home Screen, opens full screen from its icon,
  and every screen can be left without a browser back button (PLAT-2, PLAT-8).
- **RG-3 (MVP).** Sign-in completes inside the Home Screen app and lands on Today
  (ACC-8).

## 11. Open questions

### Settled

Since the last draft: training on planned rest is offered as replaced, never
assumed (PLAN-11); undo reverts off days too (PROP-7, constitution 2.3); the agent
replaces a day's total the person states (AGT-5, constitution 4.1); outcome buttons
keep short labels and read-backs use the terms, and proposal cards count what they
touch (UI-5, UI-13); a proposal can remove a goal or practice, ending it from today
(PROP-5); the daily review's time, suggestion limit and budget (AGT-16); connected
agents ask clarifying questions in their own app (AGT-2a); progression follows each
strength session, without weekly batching (AGT-15); the weather ADR owns the
provider and location precision (PRIV-6); weeks with off days are judged as usual
(PLAN-9); pauses (PLAN-12 to PLAN-16); the Home Screen app (PLAT-2, PLAT-8 to
PLAT-10, ACC-2, ACC-8); Notifications come first after the MVP (7.3); and the two
remaining prototype differences (section 4).

Earlier: bodyweight sets record zero added load explicitly (TRN-5a); steps and
sleep are day totals (LOG-5); the constitution settles outcome sources, planned
rest as a plan item, undo, the model provider (OpenRouter), and time zones.

### Still open

1. **Weather provider.** The weather ADR chooses the provider and how precise the
   location sent must be (PRIV-6).
2. **If the spike fails.** If sign-in can't complete inside the Home Screen app
   (PLAT-10), does the MVP ship in a Safari tab without the Home Screen app, or does
   the native iOS app (PLAT-7) move forward?
3. **After Notifications.** Which comes next: the device endpoint (LOG-9) or the
   speak button?
4. **Ending a pause.** PLAN-16 reads Unpause as taking effect at once, with the
   unpause date as the first day back, so that dismissing the resume proposal leaves
   the pause ended with nothing put back. Confirm, and say whether ending a pause is
   a change that can be undone.
5. **Planning during a pause.** Every day in a pause is an off day, and nothing is
   planned on an off day, but a pause has no end date. Can the person plan a date
   after today while paused, or only once they unpause?
6. **"First workout not done."** If a program's workout was skipped before the
   pause, does the resume proposal pick up from it (it was not done) or from the
   first workout the pause removed?
7. **Applying the agent's rest-day suggestion.** PLAN-11 has the agent offer
   "mark as replaced?" as a suggestion. A proposal that records an outcome is not in
   PROP-5's list, and under PROP-7 such a change would be permanent at once. Is it a
   proposal of its own kind, or the same one-tap offer Koach shows, recorded by the
   person?
8. **Removing a goal or practice by hand.** PROP-5 ends a removed goal or practice
   from today. Should removing one by hand (SEA-2) do the same, so past weeks still
   show it, or delete it?
