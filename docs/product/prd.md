# Koach MVP: product requirements

Status: draft, 2026-10-19. Builds on the [product brief](brief.md), the domain
language in [CONTEXT.md](../../CONTEXT.md), and the
[clickable prototype](koach-prototype.html). Terms are used exactly as `CONTEXT.md`
defines them. The engineering constitution, written in parallel, sets the system
principles these requirements rely on.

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

For a single owner these are judgements, not dashboards:

- The owner uses Koach daily for a full season instead of separate apps.
- Recording a usual meal, a planned workout's outcome, or today's steps takes under
  ten seconds from opening the app.
- After a season, the owner can answer "how did it go?" from Week and Earlier
  without exporting anything.

## 2. Non-goals

Out of scope for good: multiple users, shared coaching, and social features.

Later, not now (from the brief). The domain leaves room for each, and each needs its
own decision before it is built:

- Prompts beyond quick-add chips (morning questions, "how did that feel?", a weekly
  look back), notifications, and inspiration.
- A dedicated speak button; the MVP relies on keyboard dictation.
- Device data: a measurement endpoint for phone steps and sleep, then Strava and
  wearables.
- Endurance depth: pace, heart rate, routes, splits.
- Trends and dashboards.
- Food databases and barcode lookup.
- Stored meal photos.
- Offline recording.
- Data export beyond what a connected agent can read.
- A native iOS app.
- A program editor built by hand; programs arrive as proposals.

## 3. The user and the core loop

One person, the owner, on their phone, often one-handed right after training.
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

What the prototype cannot show: real agent quality and latency, estimates from real
photos, real use on a phone over weeks, sign-in, and data at rest. Requirements on
those come from the brief and the constitution.

### MVP scope decisions

| Decision | Choice |
|---|---|
| Agent recording | Any entry kind the person asks for, including marking the planned workout it fulfils |
| Suggestions the agent starts | Yes: a scheduled daily review, the weather, and inferred entries |
| Meal photos | Attached in Tell Koach, used for the estimate, not stored |
| Speaking | Keyboard dictation; no speak button |
| Steps and sleep | Entered by hand or through the agent |
| Progression | The agent follows progression rules on an activity type, a goal, or an exercise; always as suggestions |
| Personal records | In the exercise library |
| Installing | Installable to the home screen; online only |
| Connected agents | Same tools as Koach's agent, plus season setup through one proposal |
| Weigh-in | A morning quick-add chip; notifications later |
| Off days | Day practices not judged, nothing planned, Koach leaves the day alone |

## 5. Functional requirements

### 5.1 Access and profile

- **ACC-1 (MVP).** Only the owner can use Koach. Every screen, API endpoint and MCP
  tool requires the owner to be signed in, except the health probes.
- **ACC-2 (MVP).** The owner stays signed in on their phone between uses and can
  sign out everywhere.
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
- **ACC-6 (MVP).** The suggested calorie target changes nothing until the owner
  adopts it. Adopting it sets the practice target from today; earlier days keep the
  target that applied then.

### 5.2 Seasons, goals and practices

- **SEA-1 (MVP).** The owner can start a season with a name, a start date and an
  optional end date, and make any season current. There is at most one current
  season.
- **SEA-2 (MVP).** A goal has a title in the owner's words and zero or more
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
  the owner make one current.

### 5.3 The log

- **LOG-1 (MVP).** The owner can add, edit and delete entries of every kind: training
  session, meal, drink, measurement, reflection and moment.
- **LOG-2 (MVP).** Every entry has exactly one source: the owner, an agent, or a
  device. An agent's entries name the agent, such as Koach or Claude. Entries show
  their source when it isn't the owner.
- **LOG-3 (MVP).** An estimated value shows as an estimate (≈) until the owner sets
  it.
- **LOG-4 (MVP).** A missing value on an entry is unknown and never treated as zero
  by any total, practice or personal record.
- **LOG-5 (MVP).** Steps and sleep are a day's total. Entering them again for a day
  updates that day's entry instead of adding a second one.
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
  that identify them. The owner can edit or remove them, and can save any meal as a
  usual meal.
- **FOOD-4 (MVP).** A recognized usual meal is recorded with the owner's own
  portions, which are not estimates.
- **FOOD-5 (MVP).** A drink has what it was and optionally an amount and calories.
  Drinks have no food labels.

### 5.5 Plans, rest and off days

- **PLAN-1 (MVP).** The owner can add a plan item to any date: a planned workout, a
  planned meal, or a planned moment (with tags).
- **PLAN-2 (MVP).** A plan item's outcome is done, partly done, skipped (with an
  optional reason), or replaced (linked to the entry that happened instead). A plan
  item without an outcome is unrecorded, never skipped.
- **PLAN-3 (MVP).** Recording an outcome never changes what the plan item intended.
- **PLAN-4 (MVP).** Done in one tap records an entry that fulfils the plan item and
  offers "Add details". Partly, Skipped and Something else open a short form with
  that outcome chosen.
- **PLAN-5 (MVP).** Deleting the entry that fulfils a plan item makes the plan item
  unrecorded again.
- **PLAN-6 (MVP).** An entry can fulfil a plan item on a different date, and the
  plan item shows when it was done.
- **PLAN-7 (MVP).** The owner can make any date planned rest. Planned rest shows as a
  positive state, distinct from an open day with nothing planned.
- **PLAN-8 (MVP).** The owner can make any date an off day. If the date has
  unrecorded plan items, Koach drafts a proposal that removes them and sets the off
  day; nothing changes until the owner applies it. Plan items with outcomes stay.
- **PLAN-9 (MVP).** On an off day, day practices show "Off" and aren't judged, the
  weigh-in and reflection chips don't appear, and no suggestion from the agent
  concerns that date. Entries recorded that day stay in the log and count toward
  week practices against an unchanged practice target.
- **PLAN-10 (MVP).** Planned rest and an off day are exclusive: choosing one for a
  date clears the other.

### 5.6 Training

- **TRN-1 (MVP).** The exercise library starts with common exercises. The owner can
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
- **TRN-9 (MVP).** Progression rules can be written in the owner's words on an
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
  where it applies, and changes nothing until the owner applies it. One short line
  says so: "Nothing changes until you apply."
- **PROP-4 (MVP).** A proposal never includes anything with a recorded outcome. Edits
  whose plan item gets an outcome before applying are left out and shown as left
  out.
- **PROP-5 (MVP).** A proposal can add, revise or remove plan items, set a practice
  target, add an entry, set an off day, and create or change seasons, goals,
  practices, exercises, workout templates and programs.
- **PROP-6 (MVP).** Applying a proposal creates one change. Change history lists every
  change in plain language with its date, who drafted it (Koach from the owner's
  choice, or a named agent), and whether it was undone.
- **PROP-7 (MVP).** A change can be undone until any plan item it created or altered
  gets an outcome; after that it is permanent and says why.
- **PROP-8 (MVP).** A dismissed proposal changes nothing.

### 5.8 Screens

- **UI-1 (MVP).** Four tabs: Today, Week, Season, You.
- **UI-2 (MVP).** Today shows, top to bottom:
  1. the weekday, the date, and the season and its week;
  2. up to four rings for day practices, in this order when they exist: steps,
     calories, vegetables, water;
  3. today's plan items, each with Done, Partly, Skipped and Something else, or
     planned rest, an off day, or an open day, each shown as a positive state;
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
  and open days, a single "+" per day, week practices, and open proposals as compact
  cards (title, change count, Review, Apply) with their edits previewed on the days
  they touch.
- **UI-6 (MVP).** Below the week, Earlier continues the log back in time, a week at a
  time, with filters: Everything, Training, Meals, Drinks, Moments, Reflections,
  Measurements, Plans.
- **UI-7 (MVP).** Season shows the current season, its goals and practices with their
  progress, and other seasons.
- **UI-8 (MVP).** You shows the profile, body weight, the suggested calorie target,
  progression rules by activity type, and usual meals.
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
  the owner commits to something. There are no info buttons.
- **UI-12 (MVP).** Missing outcomes and values never appear as failures; skipping and
  changing plans use quiet tints, and nothing counts streaks.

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
| `record_entry` | Records an entry at the owner's request |
| `ask_clarifying_question` | Asks one question with tappable options while recording |
| `draft_proposal` | Drafts a proposal, with a rationale and a reason for each edit |

- **AGT-1 (MVP).** The agent never applies a proposal, even when asked; it shows the
  proposal again for the owner to apply.
- **AGT-2 (MVP).** Each conversation turn shows which tools the agent used: reads as
  one quiet "Looked at …" line; each recorded entry as a row with Edit and Undo; each
  proposal as a compact card.

### 6.2 Recording

- **AGT-3 (MVP).** The agent records any entry kind the owner asks for, from a
  sentence or a meal photo. Recorded entries take effect at once with the agent as
  source and its name on them.
- **AGT-4 (MVP).** When the agent records a training session that fulfils today's
  unrecorded planned workout of the same activity type, it marks the plan done
  without asking and says so. Undo removes the entry and makes the plan unrecorded
  again.
- **AGT-5 (MVP).** When the owner gives steps or sleep for a day that already has
  them, the agent updates that entry. Undo restores the previous value.
- **AGT-6 (MVP).** A meal photo is sent to the model only to make the estimate and is
  not stored. The reply says the photo isn't kept.
- **AGT-7 (MVP).** The agent recognizes usual meals and uses the owner's portions for
  them.
- **AGT-8 (MVP).** The agent does not answer check-ins or set outcomes other than as
  in AGT-4. **(Later:** outcomes and check-ins on request.)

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
  whether the owner asked for it or the agent started it.
- **AGT-14 (MVP).** On request, the agent drafts program changes, such as clearing a
  week for travel or swapping an exercise, and practice target changes.
- **AGT-15 (MVP).** Progression is the agent's job; there is no rules engine. After
  a strength session is recorded, in the daily review, or on request, it suggests the
  next workout targets by following the most specific progression rule that fits,
  names the rule it followed, and drafts the change as a suggestion.
- **AGT-16 (MVP).** A scheduled daily review lets Koach's agent read the log, plans,
  season and weather and leave suggestions, such as moving a ride for rain, easing a
  calorie target, or next loads. It never touches an off day. Connected agents
  don't run it.
- **AGT-17 (MVP).** The agent can suggest an entry it inferred, as a proposal that
  adds the entry with its estimates marked. With no device data in the MVP, this is
  limited to what the owner has said or recorded.
- **AGT-18 (MVP).** Every suggestion links back to the conversation turn that
  explains it ("Why?"). A suggestion from a connected agent shows its rationale
  instead.
- **AGT-19 (MVP).** Suggestions appear in "N suggestions" on Today, and those that
  touch plans also appear in Week.

## 7. Platforms

- **PLAT-1 (MVP).** A responsive web app, designed for a phone first and usable on a
  desktop browser.
- **PLAT-2 (MVP).** The web app installs to the phone's home screen with its own icon
  and opens full screen. It requires a connection; nothing is recorded offline.
- **PLAT-3 (MVP).** An HTTP API offers every capability the web app uses. The web app
  uses nothing the API doesn't offer.
- **PLAT-4 (MVP).** An MCP server, built with FastMCP, offers the agent tools in 6.1
  to connected agents such as Claude or ChatGPT, with the same rules as Koach's
  agent.
- **PLAT-5 (MVP).** Through the MCP server, a connected agent can help set up a
  season (goals, practices, exercises, templates, programs) as one proposal the owner
  reviews and applies in Koach, and can read data out for the owner.
- **PLAT-6 (MVP).** The owner creates and revokes connected-agent access in You. Each
  connected agent has a name that appears on what it records and drafts.
- **PLAT-7 (Later).** A native iOS app using the same API.

## 8. Privacy

- **PRIV-1 (MVP).** Personal health data stays server-side, in Koach's own database.
  The browser holds nothing beyond what the current screen needs and the sign-in.
- **PRIV-2 (MVP).** No third-party analytics, advertising or tracking. Logs never
  contain entry content, notes, photos or other personal health data.
- **PRIV-3 (MVP).** Koach's agent sends a model provider only what the current
  request needs. You says which provider is used and what is sent.
- **PRIV-4 (MVP).** Meal photos are not stored by Koach.
- **PRIV-5 (MVP).** Before connecting an agent, the owner is told that everything the
  agent reads goes to that agent's provider. Revoking access stops it at once.
- **PRIV-6 (MVP).** The weather tool sends only the home location, never health data.
- **PRIV-7 (MVP).** No personal health data is stored before ACC-1 is in place.

## 9. Non-functional requirements

- **NFR-1 (MVP).** Recording ease: a one-tap outcome, a quick-add chip, and a usual
  meal by sentence each take under ten seconds from opening the app, on a phone on a
  mobile connection.
- **NFR-2 (MVP).** Responsiveness: screens open and taps respond within one second
  on a phone on a mobile connection. Proposed limits for Koach's agent: a reply to a
  text request within 5 seconds, and to a photo within 10 seconds, for 95% of
  requests.
- **NFR-3 (MVP).** No lost input: if a save or an agent request fails, what the owner
  typed stays on screen to retry.
- **NFR-4 (MVP).** Accessibility: tap targets at least 44 points; colour is never the
  only carrier of meaning to assistive technology; every compact number has its full
  sentence for screen readers; text meets WCAG AA contrast.
- **NFR-5 (MVP).** Dates and days follow the profile's time zone. Units are stored
  canonically and shown in the owner's preferred units.
- **NFR-6 (MVP).** Supported browsers: current Safari on iOS and current Chrome and
  Safari on desktop.
- **NFR-7 (MVP).** Data is backed up daily, and a restore has been tested before the
  owner relies on Koach.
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
- **AC-5.** Nothing the agent originates takes effect without the owner's agreement.
- **AC-6.** Recording is really easy: a tap, a sentence, or a photo, in seconds on a
  phone. When ease and precision conflict, ease wins and precision comes from the
  agent and later corrections.
- **AC-7.** Personal health data stays private and server-side.

## 11. Open questions

### Gaps found in the prototype and `CONTEXT.md`

1. **Bodyweight sets with no added load.** A chin-up set with no load could mean no
   added weight or unknown. The prototype treats it as unknown, so chin-ups show no
   records. Should "bodyweight only" be recordable as an explicit zero added load?
2. **Outcome source.** `CONTEXT.md` defines an outcome as the person's account, yet
   AGT-4 lets the agent mark a plan done. Should outcomes carry a source, like
   entries and check-ins?
3. **Day totals.** LOG-5 makes steps and sleep a day's total, but `CONTEXT.md`
   defines a measurement as one dated number and an amount as a sum. This needs a
   term or a change to Measurement.
4. **Planned rest as data.** The prototype stores planned rest as marked dates, not
   plan items, and a rest day can still hold a planned meal. Is planned rest a plan
   item (with an outcome) or a mark on a date?
5. **Undo for non-plan changes.** PROP-7's rule covers plan items. When do changes
   that set a practice target, add an entry, set an off day, or set up a season become
   permanent?
6. **Labels that differ from terms.** Today's buttons say "Partly" and "Something
   else", while the outcomes are partly done and replaced. Proposal cards say
   "6 changes", while a change is an applied proposal. Are these accepted UI labels,
   or should the screens use the terms?
7. **Proposal reach.** `CONTEXT.md` now lets a proposal set up a season. Can a
   proposal also remove goals or practices, and what happens to their history?

### Agent

8. **Daily review.** What time does it run, how many suggestions may it leave a day,
   and what is the cost ceiling?
9. **Connected agents and clarifying questions.** May a connected agent ask its
   clarifying questions through Koach, or only in its own app?
10. **Progression timing.** Does a progression suggestion follow every recorded
    strength session, or arrive batched by week? (AGT-15 allows both.)
11. **Weather.** Which provider, and how precise must the home location be?

### Product

12. **Model provider.** Which provider runs Koach's agent and photo estimates, and on
    what data terms? (Shared with the constitution.)
13. **Off days and week practices.** PLAN-9 keeps off-day entries counting toward week
    practices with unchanged targets. Confirm that a week with off days is judged the
    same as any other.
14. **Travel and time zones.** When the owner travels, do days follow the profile's
    time zone or the phone's?
15. **What comes after the MVP.** The device endpoint (LOG-9), notifications, and the
    speak button are the leading candidates. Which comes first?
