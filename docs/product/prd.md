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
for water, sleep or mood. Each judges a narrow slice, most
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
- **G4. An agent that helps and never takes over.** The built-in agent, or one the
  person connects, records what it is asked to, as the agent mode allows, and
  offers everything else for the person to confirm in the conversation.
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
- Data export beyond what an external agent can read.
- A native iOS app; on the phone, the Home Screen app serves instead (PLAT-2).
- A program editor built by hand; programs arrive as the agent's offers.

## 3. The user and the core loop

Each person who uses Koach, on their phone, often one-handed right after training.
Planning the week and looking back also happen on a larger screen.

The core loop:

1. **Season.** Choose a few goals, give each a system for pursuing it, give the
   systems habits with habit targets, and optionally start a program.
2. **Today.** Open to the day's plan items and habits.
3. **Record.** Give each plan item an outcome in one tap, add entries by chip, form,
   sentence or photo, and answer check-ins.
4. **Week.** See the week's plan and week habits. Move, skip, or replace plan items
   as life happens.
5. **Reflect.** Record reflections, look back through Earlier, talk it over with the
   agent, apply what it offers, and adjust habit targets, plans and programs.

## 4. What the prototype settled

The clickable prototype ran in cycles with `CONTEXT.md` until the interactions and
language held. It settled the following, which the requirements below build on:

- Four tabs (Today, Week, Season, You), with the log as "Earlier" in Week and a
  Tell Koach bar above the tabs on every screen. (Since 2026-12-03 Koach is the
  centre tab on a phone; see UI-9.)
- Today puts the plan first, with one-tap outcomes.
- Summary first, details on tap; compact progress numbers whose colour carries the
  state, never red.
- The conversation shows what the agent looked at, recorded and offered, with Edit
  and Delete.
- The agent records what it is asked and offers the rest; applying is always the
  person's tap.
- Several changes offered together arrive as one summary card with one Apply
  (revised 2026-11-28: they were previewed in the week as a proposal).
- Off days, progression rules the agent follows, and personal records, added during
  MVP scoping.

The prototype is a reference for shape, not a target. Where it differs from the
constitution, the constitution wins. It is updated to show what the decisions in
this PRD look like: planned rest with outcomes, the offer to mark planned rest
replaced, a pause, the Bodyweight choice for a set, offers and the summary card in
the conversation, and an external agent's turn there. It also shows the
whole MVP at once, including features that arrive in later releases. One difference
remains: the prototype gives outcomes no source. The real build follows PLAN-2
instead, with a test that proves it. Like the
real build, the prototype has no undo (PROP-7).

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
| Releases | R0 foundation, R1 daily driver, R2 offers and programs, R3 hosted external agents, R4 daily review, R5 pause; Notifications follow R4 (see Releases) |
| Agent recording | Any entry kind the person asks for, including marking the planned workout it fulfils (R1) |
| Users | Several Users, each private to themselves; an operator-set sign-up allowlist; no admins (ACC-1) |
| Undo | None; an applied offer or an entry is corrected by hand (PROP-7) |
| Offers | The agent's changes beyond what the person asked it to record wait in the conversation: one change as a card with Yes and Not now, several as a summary card with one Apply, applied whole or not at all, checked again when applied; no change history, no previews in Week (R2) |
| Agent mode | Read only, Ask first or Apply directly (the default), set in You and enforced by the server for every agent; Read only and Apply directly in R1, Ask first with offers in R2 (AGT-20) |
| Day totals through the agent | The agent replaces a day's total with the value the person states, whoever recorded it; the audit log keeps the old value |
| Agent changes to the person's entries | From R1, at the person's request the agent corrects or deletes any entry, whoever recorded it; Read only blocks it, and the audit log names the agent (AGT-8, ADR 0008) |
| Suggestions the agent starts | Progression suggestions (R2); the daily review and the weather (R4). Inferred entries are cut |
| Daily review | 05:30 in the profile's time zone, claimed once by the hourly scheduled job; at most 3 suggestions; its own $10 monthly budget counted from OpenRouter's reported cost on the person's own model key; adjustable in You (R4) |
| Meal photos | Attached in Tell Koach, used for the estimate, never stored or traced |
| Speaking | Keyboard dictation; no speak button |
| Steps and sleep | Entered by hand or through the agent |
| Progression | The agent follows progression rules on an activity type, a system, or an exercise; a suggestion after each strength session (R2) and from the daily review (R4) |
| Programs | The built-in agent offers the first program (R2) |
| Supersets | Deferred out of R1; percentage loads and training max come in R2 |
| Personal records | In the exercise library |
| Installing | The Home Screen app, added from Safari, full screen, online only; no install card; the R0 sign-in ticket (TDD T04) checks sign-in inside it |
| Staying signed in | 90 days since the last visit, renewed on every response |
| API keys | From R1, for external agents through MCP only, as in accanto: created and revoked in You from a signed-in browser, shown once, stored as hashes. Direct API access with a key waits until a script needs it |
| External agents | Through the MCP server with an API key from R1, with the built-in agent's tools, which cover everything the API does except the person-only settings (AGT-21); they ask clarifying questions in their own app; their tool calls appear in the conversation. OAuth for hosted apps and season setup through one offer come in R3 |
| Instructions and skills | From R1, as in accanto: the person's Instructions, which the built-in agent follows every Turn, and named skills an agent loads when a request matches, written in You and read by every agent (AGT-23, AGT-24) |
| Agent quality | No quality bar yet, and quality is not measured; NFR-1 and NFR-2 figures are targets, not gates; evals deferred |
| Weigh-in | From Today's + Add or You; an opt-in reminder comes with Notifications |
| Notifications | The first slice outside the MVP, built after R4 and before R5: all three kinds together, through Web Push |
| Training on planned rest | Koach offers to mark the rest replaced; nothing is assumed |
| Off days | Day habits not judged, nothing planned, Koach leaves the day alone; week habits judged as usual. In R2, whole |
| Pause | An open-ended span of off days; starting it confirms what it removes, and ending it shows what it would put back (R5) |
| Outcome labels | Short on buttons ("Partly", "Something else"), full terms wherever read back |

### Releases

R0 to R5 make up the MVP and are built in this order. Each release is usable on
its own, and no personal health data is stored until R0 is done (PRIV-7).

| Release | Contents | Exit criterion | Why in this order |
|---|---|---|---|
| R0 Foundation | Access: sign-in for allowlisted Users, sign out everywhere (ACC-1, ACC-2 without API keys or OAuth, ACC-8). Platform: the Home Screen app shell with manifest, full screen, safe areas and four tabs (PLAT-1 to PLAT-3, PLAT-8, PLAT-10, UI-1). Shared write path: server-set source, audit log, repeat-safe writes, database constraints for concurrent rules (LOG-2, PRIV-8, constitution 3.4). Operations: the Amp Box and Neon with health probes (NFR-8). Agent: the OpenRouter seam with the stub model (constitution 4.4). Profile: time zone and units only, taken from the browser at first sign-in. Privacy and accessibility rules (PRIV-1 to PRIV-3, PRIV-7, NFR-4, NFR-6) | RG-2 and RG-3 pass on the person's iPhone, and the probes report accurately | Every later release writes through it, and PRIV-7 forbids storing data without it |
| R1 Daily driver | Profile units and time zone, weigh-in, Delete all my data (ACC-3 in part, ACC-4, ACC-7). Seasons, goals, systems, habits, with reach and keep goals, end dates and goal values (SEA-1 to SEA-8, SEA-11, SEA-12). Every entry kind except reflections (LOG-1, LOG-3 to LOG-5, LOG-8). Food with portions carrying calories, protein, carbs and fat, food labels, usual meals (FOOD-1 to FOOD-5). Plan items with one-tap outcomes and planned rest (PLAN-1 to PLAN-7, PLAN-11). Exercise library, workout templates without supersets, set-by-set logging, absolute loads, estimated one-rep max, personal records (TRN-1 to TRN-6, TRN-8). Today, Week, Earlier, Season, You, quick-add chips (UI-2 to UI-13). The built-in agent recording from a sentence or photo, with clarifying questions (AGT-1 to AGT-11, AGT-13). Agents doing anything the API does, as the agent mode allows (AGT-21, AGT-22). The agent mode with Read only and Apply directly (AGT-20). Instructions and skills (AGT-23, AGT-24). External agents through the MCP server with API keys, reading and recording with the same tools (PLAT-4, PLAT-6, AGT-2a, PRIV-5). PRIV-4, NFR-1 to NFR-3, NFR-5 | The person records a usual meal, a planned workout's outcome and today's steps on the phone, and uses Koach daily instead of separate apps | It is the smallest thing that replaces the separate apps for daily recording; everything later is planning help |
| R2 Offers and programs | Offers and the summary card, the person's confirmations, and Ask first (PROP-3 to PROP-6, PROP-8, PROP-9, AGT-13 `offer_changes`, AGT-20). Off days (PLAN-8 to PLAN-10). Percentage loads and training max (TRN-7, TRN-7a). The rest of the profile, maintenance calories and the suggested calorie target (ACC-3, ACC-5). Programs and "this and later weeks", with the built-in agent drafting the first program (PROP-1, PROP-2, AGT-14). Progression rules and suggestions in the conversation (TRN-9, SEA-9, AGT-15, AGT-18, AGT-19). Adopting the suggested calorie target (ACC-6, AGT-12). Agent changes to Instructions and skills as offers, with the interview and drafting a skill (AGT-23, AGT-24). Other seasons (SEA-10). Reflections and the "How was today?" chip (LOG-6, UI-10). Fibre, sugar, saturated fat and sodium (FOOD-2) | A program the agent offered runs for a week, and a progression suggestion is applied | Builds offers with their real consumers, completes plans that bend and lifting depth, and unblocks R3 to R5 |
| R3 Hosted external agents | OAuth for apps that cannot hold an API key, such as claude.ai and phone apps, following aleph's flow, and season setup through one offer (PLAT-4 OAuth, PLAT-5) | Claude, connected through OAuth, offers a season setup that the person applies in Koach | Setup through one offer needs R2; API keys already serve CLI agents from R1 |
| R4 Daily review | The scheduled job, the daily review and its budget, its settings in You, the weather tool after the weather ADR (AGT-16, PRIV-6, `read_weather`) | The review posts its suggestions in the conversation on schedule for a week within its budget, and stops when the budget is used up | It is the first agent work the person did not ask for, safest once offers are in use; Notifications reuse its job |
| R5 Pause | Pause and resume (PLAN-12 to PLAN-16) | A pause started and ended mid-program resumes the program as PLAN-16 says | Resume depends on programs and offers; off days per date cover short absences until then |

Notifications, all three kinds together (7.3), are built after R4 and before R5:
"suggestions ready" needs the daily review, and the reminders reuse its scheduled
job. They stay marked Later because they are outside the MVP's scope, even though
R5 follows them.

What R1 gives up until later releases: programs (workouts are planned from templates
by hand), progression suggestions (loads are adjusted by hand), off days, percentage
loads and training max, maintenance calories and the suggested calorie target,
reflections, the four extra nutrients, offers and Ask first, agent changes to the person's entries, OAuth
for hosted apps such as claude.ai, the daily review, the weather, pauses, and
supersets. The person may keep a lifting app for program tracking until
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
  everywhere. A revoked credential loses access at once. From R1, external agents
  use API keys through the MCP server (PLAT-4): each key is created, named, listed
  and revoked only from a signed-in browser, shown once at creation, and stored only
  as a hash. A key works only through the MCP server, so it can do what the agent
  tools do and nothing else; direct API access with a key waits until a script needs
  it. From R3, apps that cannot hold a key, such as claude.ai, connect through
  OAuth: a connection lasts 90 days from its last use (default (recommendation), awaiting Matt; TDD R3 Q6), Koach accepts
  no dynamic client registration (default (recommendation), awaiting Matt; TDD R3 Q7), and Sign out everywhere ends
  browser sign-ins only, while connections and keys are revoked one by one in You
  (default (recommendation), awaiting Matt; TDD R3 Q8).
- **ACC-8 (R0).** The Home Screen app keeps its own cookies, separate from Safari's,
  so the person signs in once more after adding it. Sign-in completes inside the
  Home Screen app, without escaping to Safari, and lands on Today.
- **ACC-3 (R1 in part, whole in R2).** The profile holds birth date, sex, height,
  activity level, calorie aim, preferred units, time zone and home location. Body
  weight is not part of it. R1 has preferred units and time zone, set from the
  browser at first sign-in and editable in You; the rest comes in R2 with ACC-5,
  except home location, which waits for R4's weather ADR (PRIV-6) (default (recommendation), awaiting Matt; TDD R2 Q5).
  From R4 the home location is a city, town or district the person picks from a
  search, stored as its coordinates rounded to 0.01°, and never the device's
  location (default (recommendation), awaiting Matt; TDD R4 Q2); an agent may set it at the person's request, as the
  agent mode allows (default (recommendation), awaiting Matt; TDD R4 Q11).
- **ACC-4 (R1).** You shows body weight measurements newest first and a "Weigh in"
  action.
- **ACC-5 (R2).** You shows maintenance calories and the suggested calorie target,
  each with its calculation: resting energy (Mifflin–St Jeor) from the latest body
  weight, height, age and sex, times the activity level's factor, gives maintenance
  calories; plus the calorie aim gives the suggested calorie target; both rounded to
  the nearest 50 kcal. With no calorie aim set, only maintenance calories show. Calories burned in training are never added back. With no body weight
  recorded, it says a weight is needed instead of guessing. The activity levels
  and their factors are sedentary 1.2, lightly active 1.375, moderately active
  1.55, very active 1.725 and extra active 1.9 (default (recommendation), awaiting Matt; TDD R2 Q3). Sex is female or
  male, used only for resting energy; with it unset, You says sex is needed for
  the estimate, and no averaged formula stands in (default (recommendation), awaiting Matt; TDD R2 Q4).
- **ACC-6 (R2).** The suggested calorie target changes nothing until the person
  adopts it. Adopting it sets the habit target from today; earlier days keep the
  target that applied then. It sets a live day habit of the current season that
  sums calories: with several, the person picks one; with none, Koach says to add
  a calories habit first. The target keeps the direction and tolerance in force,
  or is "about" ± 150 kcal when none is (default (recommendation), awaiting Matt; TDD R2 Q6).
- **ACC-7 (R1).** "Delete all my data" permanently removes the User and all their
  data after a confirmation. No agent can do it. The confirmation says that copies
  in the database provider's restore history and in Logfire's model traces expire on
  those services' own schedules, with no earlier guarantee.

### 5.2 Seasons, goals, systems and habits

A season runs from outcome to process, after *Atomic Habits* (goals are the results
you want, systems are the processes that lead to them, and habits are what the
systems are made of) and Ben Meer's *How to Be Good at Life* (build a system for each
goal, then validate and evolve it). Koach reads each goal's status, judges habits
period by period, and systems give habits a shape.

- **SEA-1 (R1).** The person can start a season with a name, a start date and an
  optional end date, and make any season current; Season lists the other seasons by
  name and dates (SEA-10 adds their goals in R2). There is at most one current
  season.
- **SEA-2 (R1).** A goal is a quantifiable result: a title in the person's words,
  such as "Deadlift 140 kg" or "Body weight between 75 and 78 kg", a kind (reach or
  keep), the number it reads and its threshold (SEA-2d), an optional end date, an
  optional identity line (who the person is becoming, such as "someone who
  trains"), and one or more systems. Adding a goal asks for its first system in the
  same step, so no goal is left without a way to pursue it.
- **SEA-2a (R1).** A system has a title, such as "Lift twice a week", an optional
  line on when and where it runs, such as "Mon and Thu at 7, before work", and zero
  or more habits. From R2 a program can run in a system (PROP-1).
- **SEA-2b (R1).** Removing a goal, system or habit, by hand or (from R2) through an
  offer, ends it and everything under it from today rather than deleting it:
  earlier days and weeks still show and judge it. Removing a goal or system asks for
  confirmation when it has habits, and never removes entries or goal values. A
  goal's only live system can't be removed on its own; the person removes the goal
  instead (SEA-2).
- **SEA-2c (R1).** A reach goal is met once, when its number first meets the
  threshold on or after the goal started. It reads "Not yet" with the best value so
  far, then "Reached <date>", the date it happened, and stays reached; its systems
  and habits continue until the person removes them. Its end date, if it has one,
  is the date to reach it by: after it, the goal reads "Not reached by <date>" and
  can still be reached.
- **SEA-2d (R1).** A goal reads exactly one number:
  - a personal record, for a reach goal on an exercise measured by reps: the
    heaviest load in a working set with at least N reps recorded on or after the goal
    started, using the added load for bodyweight-plus-added exercises, so a first
    unassisted pull-up is 1 rep at 0 added; the threshold is at least a load;
  - body weight: a day's latest body weight, against at most or at least a value
    for a reach goal, and at most, at least, or between two values for a keep goal;
  - goal values: a number the person records for the goal, in a unit they name, such
    as a 5 km time in minutes, a waist in cm or the longest run in km, against the
    same directions as body weight.
  Warm-up sets and unknown reps, loads or values never reach a goal or make a week
  slip. A goal's number is never set by hand; its status is always worked out
  (constitution 1.6).
- **SEA-2e (R1).** A goal value has a date and a number, and a date holds at most
  one per goal: entering it again replaces it. The person records it from the goal
  on Season, or asks an agent to, which records it at their explicit request
  (`record_goal_value`, constitution 4.1). A goal with no values reads "Not yet" or
  "Not known", never missed. Goal values are listed with the goal on Season, newest first, and can
  be edited and deleted there like entries.
- **SEA-2f (R1).** A goal's kind, what it reads, its unit, threshold and end date are
  set when it is added. To change them, the person removes the goal and adds
  another. Its title and identity line stay editable.
- **SEA-2g (R1).** A keep goal holds its number within the threshold over a window:
  from the day it started to its end date, or open-ended without one. It is judged
  week by week, Monday to Sunday in the profile's time zone: a week holds when its
  latest value meets the threshold, slips when it doesn't, and is not recorded when
  it has no value, which is never a slip. While the window runs, the goal reads
  "Holding" or "Slipped" from its latest value in the last 14 days, with that
  value's date, or "Not known" without one; Season shows a mark for each week of the
  window so far, up to the last 8, and still shows the window's last 8 after it
  ends. After the end date it reads "Kept" when every
  recorded week held, "Not kept" when any slipped, and "Not known" when no week was
  recorded, with the weeks recorded, such as "Kept · 11 of 13 weeks recorded". No
  goal shows how long it has held or how long since it slipped.
- **SEA-3 (R1).** A habit has a title, an optional cue (when, where or after what
  it happens, such as "after my morning coffee"), a period (day or week), and exactly
  one measure:
  - a check-in;
  - a count of matching entries (for example strength training sessions, or rides);
  - an amount summed from matching entries (calories, protein, portions with a food
    label, steps, sleep). Body weight is read by goals (SEA-2d), not summed by
    habits.
- **SEA-4 (R1).** A habit target is optional and has a target direction:
  at least, at most, or about with a tolerance. Changing it applies from the chosen
  date; each period is judged against the target that applied then.
- **SEA-5 (R1).** An unanswered check-in is unknown, never no.
- **SEA-6 (R1).** An amount with no matching entries is not recorded and shows as
  "—", never 0. A count with no matching entries is 0.
- **SEA-7 (R1).** Food-label amounts count only meals broken into portions. A
  totals-only meal makes the day's label amount incomplete: the known count shows
  with a plus, such as "2+ portions", and is judged only where the missing meal
  could not change the verdict. With no meal broken into portions, it is unknown,
  not zero.
- **SEA-8 (Later).** Water habits. Later: the person drinks enough water, so no
  habit sums it in the MVP. Drinks are still recorded (FOOD-5).
- **SEA-9 (R2).** A system can hold a progression rule for the season, shown under
  its title on Season (see TRN-9).
- **SEA-10 (R2).** Season lists other seasons with their dates and goals, and lets
  the person make one current. Each goal's status reads as of the season's end
  date once it has passed, otherwise today (default (recommendation), awaiting Matt; TDD R2 Q14).
- **SEA-11 (R1).** Each habit shows its recent record on Season: the last 7 days for
  a day habit, the last 4 weeks for a week habit, one quiet mark per period
  (reached, recorded but not reached, not recorded, and, from R2, off). It never
  counts a run of misses, and a miss is never red (UI-12). The marks are
  worked out from the log, like all progress:
  - the period in progress is marked like any other, from what is recorded so far;
  - a check-in answered No is recorded but not reached;
  - a count with an "at most" target and no entries is reached once its period is
    over, and in progress until then;
  - periods before the habit started show no mark.
- **SEA-11a (core refactor T87).** Each habit shows its **streak**: the consecutive
  reached periods (days for a day habit, weeks for a week habit), counted back from
  the latest, with hits per week against its target beside it on a chart.
  Matt, 2 Dec 2026: "I do like the idea of streaks as long as we respect planned off days."
  - a period wholly on planned off days or a pause is skipped: it neither breaks
    nor extends the streak;
  - a past period not reached breaks it, and so does one with nothing recorded,
    which still shows its "not recorded" mark, never a failure;
  - the period in progress never breaks it, and counts once it's reached;
  - a broken streak shows the new count, with no red and no alert (UI-12).
- **SEA-12 (R1).** Not adopted from those books, because they conflict with the
  honest record (constitution 1.1, UI-12): "never miss twice" alerts, rewards for
  consecutive days, and goal durations such as "held for 42 days". Streaks were on
  this list until Matt's decision of 2 Dec 2026 (SEA-11a), which allows them only
  as a quiet count that skips planned off days. A
  weekly look back at each system (Meer's "validate and evolve", his System Sunday)
  is Later, alongside the weekly look back in section 2.
- **SEA-13 (Later).** More goals read from the log: a training session's distance
  or time ("a 21.1 km run"), season totals ("2,000 km this season"), a keep goal
  read from a habit's recent record ("sleep 7 h on most nights"), and personal
  records for exercises measured by time or distance. Also Later: changing a
  goal's threshold without ending it, and the agent suggesting a next goal once one
  is reached.

### 5.3 The log

- **LOG-1 (R1).** The person can add, edit and delete entries of every kind: training
  session, meal, drink, measurement and, from R2, reflection. A deleted entry
  disappears from every view, total and agent read.
- **LOG-2 (R0).** Every entry, check-in and outcome has exactly one source: the
  person, an agent, or a device, set by Koach from the credential that made the
  call. An agent's source names the agent, such as Koach or Claude. Entries and
  outcomes show their source when it isn't the person.
- **LOG-3 (R1).** An estimated value shows as an estimate (≈) until the person sets
  it.
- **LOG-4 (R1).** A missing value on an entry is unknown and never treated as zero
  by any total, habit or personal record.
- **LOG-5 (R1).** Steps and sleep are a day's total: a day has at most one of each,
  and entering one again replaces it, through any interface. Sleep belongs to the day
  the person wakes. Body weight can be recorded several times a day; a goal on it
  uses the day's latest.
- **LOG-6 (R2).** A reflection holds optional ratings (energy, mood, soreness,
  stress, sleep quality, each 1 to 5) and an optional note of any length.
- **LOG-7 (Cut).** Moments: a named entry with tags, such as coffee with a friend,
  that habits count by tag. Cut: social features belong in a different app, and a
  habit such as meditating is a check-in habit.
- **LOG-8 (R1).** One occasion, such as a ride with a café stop, can be recorded as
  one entry of each kind involved, and each counts toward its own habits.
- **LOG-9 (Later).** A device endpoint accepts daily measurements (steps, sleep,
  weight) with "device" as the source, using a token that can only write
  measurements. Inferred entries (AGT-17) are reconsidered with it.

### 5.4 Food

- **FOOD-1 (R1).** A meal has a description and either portions or totals only.
  With portions, its calories and nutrients add up from them.
- **FOOD-2 (R1, more nutrients in R2).** A portion has a food, an amount in words,
  calories, protein, carbs, fat, and food labels (vegetable, fruit, whole grain,
  legume, ultra-processed). Fibre, sugar, saturated fat and sodium join them in R2.
  Each portion can be corrected or entered by hand.
- **FOOD-3 (R1).** Usual meals are listed in You with their portions and the words
  that identify them. The person can edit or remove them, and can save any meal as a
  usual meal.
- **FOOD-4 (R1).** A recognized usual meal is recorded with the person's own
  portions. A value the agent estimated keeps its estimate mark (≈) in the usual
  meal and every meal recorded from it, until the person sets that value.
- **FOOD-5 (R1).** A drink has what it was and optionally an amount and calories.
  Drinks have no food labels.

### 5.5 Plans, rest, off days and pauses

- **PLAN-1 (R1).** The person can add a plan item to a date: a planned workout or
  planned rest. From R2, a date that is an off day takes no plan items; Koach says so
  and offers to clear the off day. Planned meals and planned moments are cut: meals are recorded,
  not planned, and moments are cut (LOG-7).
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
- **PLAN-8 (R2).** The person can make any date an off day. If the date
  has unrecorded plan items, a confirmation lists them, and confirming removes them
  and sets the off day in one step (PROP-9); cancelling changes nothing. Plan items with outcomes
  stay either way. The person can clear an off day directly at any time.
- **PLAN-9 (R2).** On an off day, day habits show "Off" and aren't judged, the
  weigh-in and reflection chips don't appear, and no suggestion from the agent
  concerns that date. The person can still record entries, and the agent still
  answers. Entries recorded that day stay in the log and count toward week
  habits; a training session recorded on an off day is not followed by a
  progression suggestion (AGT-15). A week with off days is judged as usual,
  against an unchanged habit target.
- **PLAN-10 (R2).** Nothing is planned on an off day, so making a date an off day
  removes unrecorded planned rest along with any other unrecorded plan items
  (PLAN-8).
- **PLAN-11 (R1).** After a training session is recorded on a date with unrecorded
  planned rest, Koach offers "Planned rest: mark as replaced?", which records the
  outcome replaced, linked to that session, in one tap. When the agent records the
  session, its reply shows the same one-tap offer; the person's tap records the
  outcome, with the person as its source. It is not an agent's offer.
  Nothing is assumed: without that tap the planned rest stays unrecorded.

#### Pause

- **PLAN-12 (R5).** The person can start a pause from a start date. It lasts until
  the person ends it, and every day in it is an off day (PLAN-9). While a pause
  lasts, nothing can be planned: where the person would plan, Koach says "Unpause to
  plan", and program starts and "this and later weeks" changes are refused.
- **PLAN-13 (R5).** Starting a pause shows one confirmation listing every unrecorded
  plan item from the start date on; confirming sets the pause and removes them in
  one step (PROP-9). Plan items with outcomes stay. Cancelling changes nothing.
- **PLAN-14 (R5).** While paused, Today shows "Paused since <date>" with Unpause.
  Each day in the pause behaves as PLAN-9 says of an off day: day habits are not
  judged, chips that ask for something don't appear, the agent makes no suggestions
  about those dates, the person can still record entries, and the agent still
  answers.
- **PLAN-15 (R5).** A week entirely inside a pause shows "Paused" for its week
  habits and is not judged. A week partly inside a pause is judged as usual
  (PLAN-9).
- **PLAN-16 (R5).** Unpause ends the pause at once; the unpause date is the first
  day back. Ending a pause is final; the person starts a new pause instead. Unpause then shows a confirmation of what it would put back, and
  cancelling it leaves the pause ended with nothing put back:
  - each program picks up from the first workout the pause removed, on that
    workout's usual weekday, from the week after the unpause, and its later weeks
    follow in order; unrecorded workouts dated before the pause stay where they are;
  - other plan items the pause removed that are dated after the unpause are offered
    back unchanged; those dated inside the pause are not.
  The person can untick items, and confirming puts back what remains, whole or not
  at all (PROP-9).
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
  - reps: exact, a range, or as many as possible; or, for an exercise measured by
    time or distance, such as a plank or a carry, a time or a distance;
  - load: absolute, or, from R2, a percentage of the training max when one is set,
    otherwise of the estimated one-rep max; a bodyweight-plus-added exercise takes
    an absolute added load only (default (recommendation), awaiting Matt; TDD R2 Q16);
  - a set type (warm-up or working);
  - optional rest after the set.
  Grouping exercises into supersets is deferred out of R1; its release is not yet
  chosen (section 11). Percentage loads come in R2.
- **TRN-4 (R1).** Planning a workout from a template copies its targets. Later
  template edits never change existing planned workouts.
- **TRN-5 (R1).** A training session records an activity type, and optionally
  duration, distance, session effort (1 to 10), a note, and recorded sets with reps
  (or a time or distance, as the exercise is measured), load and optional effort per
  set.
- **TRN-5a (R1).** For a bodyweight-plus-added exercise, a set can record
  "Bodyweight" (zero added load). The set form selects it by default when the
  planned set target has no added load; an empty load stays unknown.
- **TRN-6 (R1).** The estimated one-rep max uses the Epley formula,
  load × (1 + reps ÷ 30), on recorded working sets of 1 to 10 reps with both reps and
  load known. Bodyweight-plus-added exercises have no estimate.
- **TRN-7 (R2).** A percentage load uses the exercise's training max that applied
  on the planned workout's date, when one is set. Otherwise it uses the best
  estimated one-rep max from the 8 weeks before the planned workout's date, or
  before today when that date is in the future. The load always shows which max it
  used and its value, such as "75% of training max 215 lb ≈ 160 lb". With neither,
  the load shows as unknown ("75% of 1RM, no recent sets"), never a guess. The
  load shown is rounded to the nearest 5 lb or 2.5 kg, in the exercise's unit
  (default (recommendation), awaiting Matt; TDD R2 Q7).
- **TRN-7a (R2).** The person can set an exercise's training max from a date, in the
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
  exercises keep records on the added load. An exercise measured by time or
  distance has two records: its longest working set, and the heaviest load used for
  at least a given time or distance. There are no volume records.
- **TRN-9 (R2).** Progression rules can be written in the person's words on an
  activity type (in You, kept across seasons), on a system (for this season), or on an
  exercise in a workout template. The most specific rule that fits applies.
- **TRN-10 (Later).** Effort refines the estimated one-rep max.
- **TRN-11 (Later).** Endurance detail: pace, heart rate, routes and splits.

### 5.7 Programs and offers

- **PROP-1 (R2).** A program is a sequence of workout templates by week and day.
  Starting one on a date adds ordinary planned workouts, each marked with the
  program and week, after a confirmation that lists them (PROP-9). The person's first
  program is offered by the built-in agent (AGT-14); an external agent can offer one
  from R3. Week 1 is the start date's Monday-to-Sunday week, and its workouts
  before the start date are left out (default (recommendation), awaiting Matt; TDD R2 Q10); a workout that falls on an
  off day is left out (default (recommendation), awaiting Matt; TDD R2 Q11); the confirmation lists both. Removing a
  program leaves the workouts it planned as ordinary plan items, still marked
  with the program and week (default (recommendation), awaiting Matt; TDD R2 Q17).
- **PROP-2 (R2).** An unrecorded planned workout can be edited by itself, or for
  "this and later weeks", which lists the later unrecorded workouts of that program
  from the same workout template in a confirmation and changes them together (PROP-9).
- **PROP-3 (R2).** An offer is the writes an agent drafts in one turn for the person
  to apply, shown in the conversation under the reply that explains them. A single
  write shows as a card saying what it changes, with Yes and Not now. Several show
  as one summary card: a title, each write as one plain-language line, a count of
  what it touches, such as "6 workouts · 1 habit target", and Apply and Not now; one
  short line on it says "Nothing changes until you apply." Neither card carries a
  rationale; the reply above it gives the reason. Week shows no previews.
- **PROP-4 (R2).** An offer never includes anything with a recorded outcome. Applying
  runs every write through the ordinary operations in one transaction, checked
  against the data at that moment. If any is refused, such as a workout that has
  since gained an outcome, nothing is applied, and the card says which line failed
  and why. The offer is then closed as refused; the person can ask the agent for a
  fresh one. An offer applies at most once. An offer drafted in a reply that
  then fails is dropped and never shown (default (recommendation), awaiting Matt; TDD R2 Q2).
- **PROP-5 (R2).** An offer can add, revise or remove plan items, set a habit target,
  add an entry, with the outcome it fulfils, record a goal value (both in Ask first,
  AGT-20), change or delete an entry the person recorded (AGT-8), set an off
  day, and create or change seasons, goals, systems, habits, exercises, workout
  templates and programs. Removing a goal, system or habit ends it from today rather
  than deleting it, so past weeks still show it as it was. Setting a pause comes with
  R5; offering through the MCP server comes with R3.
- **PROP-6 (R2).** An offer reads as open, applied with its date, not now, or refused
  with the line that failed (PROP-4), at its turn in the conversation. There is no separate change history: the conversation
  shows what was offered and applied, and the audit log keeps every write.
- **PROP-7 (Cut).** Undoing a change. Cut: undo has not earned its place. An applied
  offer is reversed by hand or by another offer (constitution 2.3), and an entry it
  added is an ordinary entry, deleted by hand if wrong. It returns only if a real
  need appears.
- **PROP-8 (R2).** Not now changes nothing and closes the offer; the agent can offer
  again. An open offer from an earlier turn can still be applied, checked as PROP-4
  says.
- **PROP-9 (R2).** The person's own changes that touch several things at once,
  starting a program (PROP-1), "this and later weeks" (PROP-2), an off day over
  unrecorded plans (PLAN-8), and starting and ending a pause (PLAN-13, PLAN-16),
  list what they change in a confirmation sheet and apply whole on Confirm. They are
  not offers and never wait in the conversation.

### 5.8 Screens

- **UI-1 (R0).** Four tabs: Today, Week, Season, You.
- **UI-2 (R1).** Today shows, top to bottom:
  1. the weekday, the date, and the season and its week;
  2. up to four rings: the first four day habits that exist in the fixed order
     steps, calories, protein, vegetables, where a steps habit sums steps, a
     calories habit sums calories, a protein habit sums protein, and a
     vegetables habit sums portions labelled vegetable;
  3. today's plan items, each with Done, Partly, Skipped and Something else, with
     planned rest, an off day (from R2), a pause ("Paused since <date>" with Unpause, from
     R5), or an open day each shown as a positive state;
  4. from R2, while any offer is open, one line, "Koach has an offer", with no
     count (default (recommendation), awaiting Matt; TDD R2 Q15), that opens the conversation at the newest open offer;
     from R3 it names that offer's agent, such as "Claude has an offer" (default (recommendation), awaiting Matt; TDD R3 Q4);
  5. the remaining habits, one line each, with Yes and No for check-ins;
  6. today's log, newest five with "Show all".
- **UI-3 (R1).** A planned workout shows a one-line summary, such as
  "4 exercises · ~40 min · Back squat 3×5 @ 135", and expands to its set targets on
  tap.
- **UI-4 (R1).** Progress shows as a compact number: "4,100 / 8,000",
  "520 / ~2,200 kcal", "1 / ≤1 portion", "Off" on an off day (from R2), and "—" when not
  recorded. Colour carries the state:
  - grey: not recorded;
  - ink: in progress;
  - green: reached or on target;
  - honey: over.
  Red is never used for the person's progress, misses or goals; it is kept for a
  failed save and for destructive actions such as Delete. A goal's status uses the same colours: grey for not known or
  nothing recorded, ink for not yet and not reached by, green for reached, holding or kept, and honey for
  slipped or not kept. The full sentence ("1 portion, target at most 1 portion · At
  the limit") appears in the habit detail and to screen readers.
- **UI-5 (R1).** Week shows the week's days with plan items, planned rest, off days (from R2)
  and open days, a single "+" per day, week habits ("Paused" for a week entirely
  inside a pause, from R5). Offers stay in the conversation and are not previewed
  here (PROP-3).
- **UI-6 (R1).** Below the week, Earlier continues the log back in time, a week at a
  time, with filters: Everything, Training, Meals, Drinks, Measurements, Plans, and
  Reflections from R2.
- **UI-7 (R1).** Season shows the current season, then each goal with its kind,
  threshold and end date, its identity line, its status (SEA-2c, SEA-2g), a keep
  goal's weekly marks, and "Add value" when it reads goal values (SEA-2e); then its systems with their when-and-where
  line, and each system's habits with their progress and recent record (SEA-11);
  then other seasons. "Add habit" sits on each goal and asks which system when the
  goal has more than one; "Add system" sits beside it.
- **UI-8 (R1).** You shows the profile, body weight, usual meals, the agent mode
  (AGT-20), Instructions and skills (AGT-23, AGT-24), external agents and their API keys (PLAT-6), and the processors (PRIV-3). Later releases add the
  rest of the profile, maintenance calories, the suggested calorie target and
  adopting it, and progression rules by activity type (R2), OAuth connections (R3),
  and the daily review's settings and home city (AGT-16, R4), which no agent can
  change (default (recommendation), awaiting Matt; TDD R4 Q4).
- **UI-9 (R1).** Koach is one tap from every screen: the centre tab on a phone,
  which opens the conversation over the whole screen, and the Tell Koach field at
  the foot of the screen's column on wider screens, which opens it as a panel beside
  the screen that can fill the window. Its composer's camera attaches a meal photo.
  (Changed 2026-12-03 from a bar above the tabs, at Matt's request.)
- **UI-10 (R1).** Today's log has one way to add: "+ Add" opens a sheet of what can
  be added, in Week's words (a meal, a drink, a workout, steps, sleep or weight, and
  how the day was), with Log a meal, the most added by hand, beside it. At most one
  suggestion sits under Today's header: the usual breakfast, from 05:00 until 11:00
  in the profile's time zone, until a breakfast is recorded. The usual breakfast is
  the usual meal recorded most often before 11:00; with none, nothing is suggested.
  A planned workout shows Start workout (or Record run) and Done as planned; its
  other outcomes, Change the plan and Tell Koach are in the sheet tapping it opens.
  Planned rest is its row, recorded from its sheet. The week's counts are on Week,
  not repeated on Today. (Changed 2026-12-04 from a row of chips and add pills, at
  Matt's request.)
- **UI-11 (R1).** Explanatory text is kept out. One short line appears only where
  the person commits to something. There are no info buttons.
- **UI-12 (R1).** Missing outcomes and values never appear as failures; skipping and
  changing plans use quiet tints. A habit's streak (SEA-11a) is a quiet count that
  skips off days; a break is never red.
- **UI-13 (R1).** Outcome buttons keep short labels: Done, Partly, Skipped,
  Something else. Wherever an outcome is read back, such as the pill on a plan item,
  Week and Earlier, the full term is used: done, partly done, skipped, replaced.

## 6. Agent requirements

### 6.1 Tools

The agent, Koach's own or a connected one, works only through tools. They are the
same capabilities the app uses: one tool for every API operation except the
person-only ones (AGT-21). The table lists the families; each is named for what it
does, such as `edit_measurement` or `end_goal`.

| Tool | What it does | Release |
|---|---|---|
| `read_log` | Entries over a span of dates, by kind or exercise | R1 |
| `read_plans` | Plan items, programs, outcomes, planned rest and off days | R1 |
| `read_season` | Seasons, goals with their status, systems, habits, habit targets and progression rules | R1 |
| `read_profile` | The profile | R1 |
| `read_weather` | The forecast for the home location, after the weather ADR (PRIV-6) | R4 |
| `record_entry` | Records an entry at the person's request | R1 |
| `record_goal_value` | Records a goal value at the person's request (SEA-2e) | R1 |
| `read_usual_meals` | The person's usual meals, with their portions and identifying words | R1 |
| `save_usual_meal` | Saves or updates a usual meal when the person asks or agrees | R1 |
| Edit and delete tools | Change or delete any entry, goal value, check-in or usual meal, whoever recorded it | R1 |
| Season tools | Create, change, make current and end seasons, goals, systems, habits and habit targets; answer check-ins | R1 |
| Training and plan tools | Create and change exercises, workout templates and plan items; record outcomes | R1 |
| `edit_profile` | Changes the profile's units and time zone | R1 |
| `read_instructions`, `list_skills`, `load_skill` | The person's Instructions and skills (AGT-23, AGT-24) | R1 |
| `ask_clarifying_question` | Asks one question with tappable options while recording | R1 |
| `offer_changes` | Offers one or more writes for the person to apply, as one card (PROP-3) | R2 |

- **AGT-1 (R1).** The agent never applies an offer, even when asked: no tool applies
  one, and it points the person to Apply.
- **AGT-2 (R1).** Every tool call, by the built-in agent or an external agent, appears in
  the conversation, linked to what it read, recorded or drafted: reads as one quiet
  "Looked at …" line, each recorded entry as a row with Edit and Delete, and each
  offer as a card (from R2). An external agent's calls appear as turns
  marked with its name (from R1).
- **AGT-2a (R1).** An external agent asks its clarifying questions in its own app,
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
  them. It saves, updates or removes a usual meal when asked. Otherwise it may
  suggest saving one in its reply, and saves it only when the person says yes.
- **AGT-8 (R1).** At the person's explicit request, the agent may correct or
  delete any entry, whoever recorded it, and replace a day's total (AGT-5). A
  corrected entry keeps its source, and the audit log names the agent; an agent's
  write never clears an estimate mark (constitution 1.5).
- **AGT-8a (R1).** On request, the agent answers check-ins and records outcomes
  beyond AGT-4, such as Skipped on a plan item the person names (AGT-21).

### 6.3 Clarifying questions

- **AGT-9 (R1).** The agent asks a clarifying question only when the answer would
  materially change an estimate, such as the amount of rice or of oil, or which
  meal a listed food belongs to (AGT-10a).
- **AGT-10 (R1).** A clarifying question offers two to four tappable options and
  accepts a typed answer. The agent then continues with the original request. It
  asks about an estimate at most once per entry.
- **AGT-10a (T83).** A list of foods is split into meals by what the person said
  (breakfast, "then at 3", after the run), each with its time when one was
  given. Meals no question touches are recorded at once. Each unclear point gets
  one question per reply, and the meals it touches are recorded on the answer.
  After three such questions for one list, the agent records its best grouping
  and says so. It never folds everything into one meal to avoid asking.

### 6.4 Sources and estimates

- **AGT-11 (R1).** Every value the agent approximates is marked as an estimate,
  including each portion's nutrition and any duration or amount it inferred.
- **AGT-12 (R2).** When the agent explains a number, such as the calorie target, it
  reads the data it used and shows the calculation.

### 6.5 Offers, suggestions and the agent mode

- **AGT-13 (R1, `offer_changes` in R2).** A change the agent starts on its own,
  rather than one the person asked for, is never written directly: in R1 it is a
  suggestion in the agent's reply, and from R2 it goes through `offer_changes`. A
  change the person asks for to plans, habit targets, seasons, goals, systems,
  habits, exercises or templates is written as the agent mode allows (AGT-20,
  AGT-21).
- **AGT-14 (R2).** On request, the agent offers program changes, such as clearing a
  week for travel or swapping an exercise, and habit target changes.
- **AGT-15 (R2).** Progression is the agent's job; there is no rules engine. After
  each recorded strength session, in the daily review when it finds something (from
  R4), or on request, it suggests the next workout targets by following the most
  specific progression rule that fits, names the rule it followed, and offers the
  change in the conversation. It says nothing when no change is due, and a session
  recorded without sets is not followed by one. Progression suggestions are not
  batched by week. No progression suggestion follows a training session recorded on
  an off day. A session counts as recorded once it has a working set with known
  reps, when the person saves it or an agent records or edits it, and is followed
  at most once (default (recommendation), awaiting Matt; TDD R2 Q8). The suggestion changes the next unrecorded planned
  workout from the same template; later ones only when the rule says so, and the
  template only when no planned workout follows (default (recommendation), awaiting Matt; TDD R2 Q9).
- **AGT-16 (R4).** A scheduled daily review lets the built-in agent read the log, plans,
  season and weather and post its suggestions in the conversation as offers, such as
  moving a ride for rain, easing a calorie target, or next loads. It never touches an off day. External agents
  don't run it. Its starting values, each adjustable in You:
  - it runs once a day at 05:30 in the profile's time zone;
  - it makes at most 3 suggestions, and none when nothing is worth saying;
  - it has its own monthly budget of $10, spent from the person's own model key
    (ADR 0007), so a provisioned key's limit also caps it. When the budget is used
    up, the review stops for the rest of the month and You says so; the
    conversation keeps working while the key has spend left.
  A scheduled job runs hourly and claims the day's review once, at the first run at
  or after the review time in the profile's time zone; a database constraint keeps
  two machines from both claiming it (constitution 3.4). Spending against the budget
  is OpenRouter's reported cost for each call the review makes, and the month is a
  calendar month in the profile's time zone (NFR-5). The review is on by default
  for everyone with a model key (default (recommendation), awaiting Matt; TDD R4 Q3), and its settings are
  person-only, so no agent changes them (default (recommendation), awaiting Matt; TDD R4 Q4). It runs only between
  its time and 12:00 local, a missed morning is not caught up, and times run from
  04:00 to 11:00 (default (recommendation), awaiting Matt; TDD R4 Q5). It does not run when its date is an
  off day (default (recommendation), awaiting Matt; TDD R4 Q6). The person may set 1 to 3 suggestions and a budget of
  $1 to $50 (default (recommendation), awaiting Matt; TDD R4 Q14). A review may pass its budget by at most the one
  model response that crossed it (default (recommendation), awaiting Matt; TDD R4 Q9), and a call whose cost
  OpenRouter does not report stops the review until the person turns it off and
  on again (default (recommendation), awaiting Matt; TDD R4 Q10). Each suggestion is a turn of its own (AGT-18).
- **AGT-17 (Cut). The agent can suggest an entry it inferred, as an offer that
  adds the entry with its estimates marked. Cut: with no device data, what the
  person says is recorded directly (AGT-3), so it has no distinct use. It returns for
  decision with the device endpoint (LOG-9).
- **AGT-18 (R2).** A suggestion is a turn in the conversation: the agent's reply
  says why, and the offer sits under it, whichever agent made it. A suggestion the
  person didn't ask for, such as after a strength session or from the daily review,
  starts its own turn; there are no "Why?" links.
- **AGT-19 (R2).** Suggestions live only in the conversation. Today shows one line
  while an offer is open (UI-2); Week and Notifications show no suggestion's content.
- **AGT-20 (R1, Ask first in R2).** The person sets the agent mode in You, and the
  server enforces it for the built-in agent and external agents alike:
  - **Read only:** agents read and answer; every agent write and every offer is
    refused, no suggestion is made, and the agent says the mode is Read only;
  - **Ask first:** every agent write is an offer, including what the person
    explicitly asked to record;
  - **Apply directly**, the default: what the person explicitly asks for is
    written at once, whatever it changes (AGT-21, constitution 4.1), and anything
    the agent starts on its own is an offer (AGT-13).
  The conversation shows the mode beside Tell Koach. No agent can change it, and
  applying or declining an offer works in every mode. In R1, before offers exist,
  the choices are Read only and Apply directly. In R2, until offers come to MCP in
  R3, Ask first refuses an external agent's writes and says to make the change in
  Koach (default (recommendation), awaiting Matt; TDD R2 Q1). From R3, in Ask
  first each write an external agent makes is an offer of one write, and writes
  that depend on each other come together as one offer (default (recommendation), awaiting Matt; TDD R3 Q1).
- **AGT-21 (R1).** Agents can do anything the API does, as the agent mode allows,
  as in accanto: every API operation is a tool for the built-in agent and external
  agents alike, except the person-only ones (AGT-22). A test fails when an
  operation has neither. Writes keep the source rules (constitution 1.4), and the
  audit log names the agent.
- **AGT-22 (R1).** Person-only operations need the person in a signed-in browser,
  in every mode: the agent mode, API keys, the model key, signing in and out,
  Delete all my data, access requests, the conversation's own routes, writing
  Instructions and skills, and from R2 applying or declining an offer.
- **AGT-23 (R1, agent changes as offers in R2).** The person's **Instructions**:
  one Markdown document, written in You, that the built-in agent follows every
  Turn below its own rules, and that every agent can read. It never widens what an
  agent may do. In R1 only the person writes it. From R2 an agent can offer a
  change, which waits for Apply in Ask first and Apply directly alike, and an
  "Interview me for Instructions" start asks one question per reply and ends in
  such an offer. Because the conversation is never emptied (PRIV-9), the start
  sits in You › Instructions, and as a chip while the conversation is empty
  (default (recommendation), awaiting Matt; TDD R2 Q12).
- **AGT-24 (R1, agent changes as offers in R2).** **Skills**: named instructions
  the person writes in You, each with a "when to use" line and an on or off
  switch, such as "Deload week". Each Turn lists the enabled skills by name and
  "when to use", and an agent loads one before acting on a matching request; the
  conversation shows it. A skill never changes tools, the agent mode or what the
  person asked for. In R1 only the person writes skills; from R2 an agent's skill
  change, and drafting a skill with Koach, ends in an offer that always waits.
  "Draft with Koach" starts from You › Skills' new and edit forms (default (recommendation), awaiting Matt; TDD R2 Q12).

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
- **PLAT-10 (R0).** The R0 sign-in ticket (TDD T04) checks, on the person's iPhone, that Koach's
  own sign-in provider completes inside the Home Screen app (ACC-8, RG-3). It is not
  a separate spike or release gate: sign-in and Notifications from a Home Screen app
  have already been shown to work in aleph (section 4).

### 7.2 API and MCP

- **PLAT-3 (R0).** An HTTP API offers every capability the web app uses. The web app
  uses nothing the API doesn't offer.
- **PLAT-4 (R1, OAuth in R3).** An MCP server, built with FastMCP as in accanto,
  stateless and JSON-only at `/mcp`, offers the agent tools in 6.1, except
  `ask_clarifying_question` (AGT-2a), to external agents such as Claude Code, Codex
  or Amp, with the same rules as the built-in agent. Each MCP tool and each built-in
  agent tool is the same entry in one tool catalog, calling one service operation.
  From R1 it accepts API keys (ACC-2); from R3 it also accepts OAuth, following
  aleph's flow, for apps such as claude.ai, with one scope, so the agent mode
  alone limits what a connection writes (default (recommendation), awaiting Matt; TDD R3 Q9).
- **PLAT-5 (R1, season setup as one offer in R3).** Through the MCP server, an
  external agent can read data out for the person and, from R1, set up a season
  (goals, systems, habits, exercises, templates) with the same tools as the
  built-in agent, as the agent mode allows (AGT-21). From R3 it can also offer a
  whole setup as one summary card the person applies in Koach, and Koach's MCP
  instructions ask it to offer a setup that way in Apply directly too (default (recommendation), awaiting Matt; TDD R3 Q11).
  Its tool calls appear in Koach's conversation (AGT-2).
- **PLAT-6 (R1).** The person creates and revokes external-agent access in You: an
  API key from R1, and OAuth connections from R3. Each key or connection has a name,
  such as Claude Code, that appears on what that external agent records and offers.
  A connection's name is the app's, prefilled on the consent page and editable
  there, and never "Koach" (default (recommendation), awaiting Matt; TDD R3 Q5). Revoking a key or connection closes
  its open offers (default (recommendation), awaiting Matt; TDD R3 Q10).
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
    Notifications are allowed, and can be turned off. Tapping opens the
    conversation at them.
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
  contain entry content, notes, photos or other personal health data, and model
  traces in Logfire carry no conversation text and no images (AGT-6; constitution
  8.2, owner's decision 2026-11-28).
- **PRIV-3 (R0).** Personal health data goes only to the named processors: Amp
  (hosting, on its Box), Neon (database), OpenRouter and the model providers it routes to, Logfire,
  and agents the person connects. The built-in agent sends a model only what the current
  request needs. You lists the processors (from R1).
- **PRIV-4 (R1).** Meal photos are not stored by Koach, including in model traces.
- **PRIV-5 (R1).** Before connecting an agent, the person is told that everything the
  agent reads goes to that agent's provider. Revoking access stops it at once.
- **PRIV-6 (R4).** The weather tool sends only the home location, never health data,
  and a city-level location is enough. The weather provider is not yet a named
  processor, so the weather ADR chooses it, and how precise the location sent must
  be, before the tool is built. ADR 0013 chooses Open-Meteo, called only from the
  server with the home city's rounded coordinates and the time zone, and listed in
  You's processors as receiving the home city only (default (recommendation), awaiting Matt; TDD R4 Q1, Q2).
- **PRIV-7 (R0). No personal health data is stored before ACC-1 is in place.
- **PRIV-8 (R0).** Every saved write goes into an internal audit log with its
  before and after, source, interface and time. The audit log is not the change
  history and is never shown as one.
- **PRIV-9 (R1).** The conversation is kept as long as the User's account: Turns and
  their tool calls never expire on a schedule, and there is no 30-day limit. Delete
  all my data removes them with everything else (ACC-7). Owner's decision,
  2026-11-28.

## 9. Non-functional requirements

- **NFR-1 (R1).** Recording ease: a one-tap outcome, a quick-add chip, and a usual
  meal by sentence each take under ten seconds from opening the app, on a phone on a
  mobile connection. This is a target, not a release gate.
- **NFR-2 (R1).** Responsiveness: screens open and taps respond within one second
  on a phone on a mobile connection. Proposed limits for the built-in agent: a reply to a
  text request within 5 seconds, and to a photo within 10 seconds, for 95% of
  requests. These figures are targets, not release gates. The built-in agent has no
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
- **NFR-8 (R0).** Hosting on the Amp Box as one service at
  https://koach.mattjmcnaughton.com, with its database on Neon, and health probes
  for liveness and readiness (`docs/technical/box-operations.md`).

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

On 2026-11-29, with the owner away and overnight work authorized through R4, the
AI's recommendations for the questions the R4 TDD raised (its Q1 to Q15) became
defaults R4 builds to, each a **default (recommendation), awaiting Matt** that the
owner can veto: Open-Meteo as the weather provider and a home city rounded to
0.01°, set by the person or an agent at their request (PRIV-6, ACC-3); the daily
review on by default, with person-only settings, between its time and noon, not
on off days, within 1 to 3 suggestions and $1 to $50, passing its budget by at
most one response and stopping on an unreported cost (AGT-16, UI-8); and no
weather on Today.

On 2026-11-29, with the owner away and overnight work authorized through R4, the
AI's recommendations for the questions the R3 TDD raised (its Q1 to Q13) became
defaults R3 builds to, each a **default (recommendation), awaiting Matt** that the
owner can veto: in Ask first an external agent's write is a one-write offer
(AGT-20); at most 20 open offers per external agent, each with the agent's own
message; Today's offer line names the agent (UI-2); a connection's name,
lifetime, scope and what revoking closes (ACC-2, PLAT-4, PLAT-6); no dynamic
client registration; consent in Safari rather than the Home Screen app, and
loopback apps allowed with a warning; and season setups offered as one card
(PLAT-5).

On 2026-11-29, with the owner away, the Space adopted the AI's recommendations for
the questions the R2 TDD raised (its Q1 to Q17) as defaults R2 builds to, each a
**default (recommendation), awaiting Matt** that the owner can veto: Ask first
refuses external agents' writes until R3 (AGT-20); an offer from a failed reply is
dropped (PROP-4); activity levels and factors, sex, and home location waiting for
R4 (ACC-3, ACC-5); which habit adopting sets (ACC-6); rounding of percentage loads
and no percentage on bodyweight-plus-added exercises (TRN-3, TRN-7); when a session
is followed by a suggestion and what it changes (AGT-15); week 1, off days and
removing a program (PROP-1); where the interview and skill drafting start (AGT-23,
AGT-24); evening from 18:00 (UI-10); other seasons' goal status (SEA-10); and no
count on Today's offer line (UI-2).

On 2026-11-29, by the owner's decision, following accanto: agents can do anything
the API does, as the agent mode allows (AGT-21, AGT-22, ADR 0008); in R1 the agent
no longer declines plan and target changes (AGT-13). Decided by the AI, awaiting
the owner: an agent may change or delete what the person recorded and remove a
usual meal (AGT-7, AGT-8); it answers check-ins and records outcomes on request
(AGT-8a); Instructions and skills come in R1, written only by the person until R2's
offers (AGT-23, AGT-24). Earlier entries below that limit agents to what they
recorded are superseded.

On 2026-11-28, from the third prototype round: a refused apply closes the offer as
refused (PROP-4, PROP-6); Read only refuses offers and makes no suggestions
(AGT-20); in Ask first an offer can record an entry with its outcome or a goal value
(PROP-5); only the summary card says "Nothing changes until you apply." (PROP-3);
Today's offer line opens the newest open offer (UI-2); a keep goal keeps its last 8
week marks after its window (SEA-2g); goal values are listed with their goal
(SEA-2e); "this and later weeks" covers workouts from the same template (PROP-2);
no progression turn when no change is due (AGT-15); not reached by is ink (UI-4).

On 2026-11-28, earlier: proposals are replaced by offers in the conversation, with
the summary card for several changes, applied whole or not at all and checked
again when applied; the change history, Week previews, the suggestions stack and
"Why?" links are cut; the person's own multi-item changes use a confirmation sheet
(PROP-1 to PROP-9, AGT-13 to AGT-19, UI-2, UI-5, PLAN-8, PLAN-13, PLAN-16). Agent
modes follow accanto: Read only, Ask first, and Apply directly by default, enforced
by the server for every agent (AGT-20). Every goal is quantifiable: it reads a
personal record, body weight or goal values the person or an agent at their request
records; it can have an end date; a keep goal holds over a window, judged week by
week; goal answers are gone (SEA-2 to SEA-2g, UI-7). Earlier entries below that
mention proposals, the change history or goal answers are superseded.

On 2026-11-28, latest: a goal states a discernible result and is a reach goal (a
one-off) or a keep goal (a state to maintain); Koach reads its status from a
personal record or body weight, and otherwise the person answers; a goal's
criterion is fixed once added; body weight leaves habit matchers (SEA-2, SEA-2c to
SEA-2f, SEA-3, LOG-5, UI-4, UI-7).

On 2026-11-28, later: a season runs from goals through systems to habits, after
*Atomic Habits* and Ben Meer's *How to Be Good at Life*. Practice is renamed habit; a
system sits between a goal and its habits (SEA-2, SEA-2a); goals gain an identity
line and habits a cue (SEA-2, SEA-3); each habit shows its recent record without
streaks (SEA-11, SEA-12); progression rules attach to a system instead of a goal
(SEA-9, TRN-9).

On 2026-12-02: habits show a streak that skips planned off days and pauses, with
hits per week on a chart (SEA-11a, T87). Matt, 2 Dec 2026: "I do like the idea of streaks as long as we respect planned off days." An unrecorded past period
breaks a streak, as a missed one does; today, while in progress, never does. This
lifts the no-streaks rule of SEA-11, SEA-12 and UI-12.

On 2026-11-28: Koach's own agent is the built-in agent and an agent the person
connects is an external agent; external agents follow accanto's design, reaching a
FastMCP server with API keys from R1, with OAuth for hosted apps and season setup in
R3 (ACC-2, PLAT-4 to PLAT-6); off days (PLAN-8, PLAN-9), percentage loads and training
max (TRN-7, TRN-7a), and the rest of the profile with maintenance calories and the
suggested calorie target (ACC-3, ACC-5) move to R2.

On 2026-11-27, while cutting scope before the build: moments, tags and every social
example are cut, since social features belong in a different app (LOG-7); planned
meals are cut (PLAN-1); reflections move to R2 (LOG-6, UI-10); fibre, sugar,
saturated fat and sodium move to R2 (FOOD-2); water habits move to Later
(SEA-8); usual meals keep estimate marks (FOOD-4); an incomplete food-label amount
shows its known count (SEA-7); exercises can be measured by time or distance (TRN-3,
TRN-5, TRN-8); the agent gets two usual-meal tools (6.1); and the profile's time zone
and units arrive in R0 (section 4).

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
half is dropped (PLAT-10, RG-1 to RG-3); the built-in agent has no quality bar yet, and
NFR-1 and NFR-2 figures are targets, not gates (NFR-1, NFR-2); supersets are
deferred out of R1 while percentage loads stay (TRN-3); the built-in agent drafts the
first program (PROP-1); the agent changes or deletes an entry the person recorded
only through a proposal, from R2 (AGT-8, PROP-5); undoing a change that created
goals, systems, habits, workout templates or programs ends them from today (PROP-7); a
change that started a pause is settled when the pause ends (PLAN-16, constitution
2.3); recording a training session covers marking done the planned workout it
fulfils (AGT-4, constitution 4.1); model traces never include images (AGT-6,
PRIV-2, constitution 8.2); the daily review is claimed once by an hourly scheduled
job and its budget is counted from OpenRouter's reported cost (AGT-16); which
habits get rings and which usual meal is the usual breakfast (UI-2, UI-10); no
progression suggestion follows a session on an off day (AGT-15, PLAN-9); and the
weather tool waits for its ADR, in R4 (6.1, PRIV-6).

Earlier: training on planned rest is offered as replaced, never assumed (PLAN-11);
undo reverts off days too (PROP-7, constitution 2.3); the agent replaces a day's
total the person states (AGT-5, constitution 4.1); outcome buttons keep short
labels and read-backs use the terms, and proposal cards count what they touch
(UI-5, UI-13); removing a goal, system or habit, by hand or through a proposal, ends it
from today (SEA-2, PROP-5); the agent's rest-day offer is the same one-tap offer,
recorded by the person (PLAN-11); a pause ends at once when the person unpauses,
can't be undone, allows no planning while it lasts, and resumes programs from the
first workout it removed (PLAN-12, PLAN-16); the daily review's time, suggestion
limit and budget (AGT-16); external agents ask clarifying questions in their own
app (AGT-2a); progression follows each strength session, without weekly batching
(AGT-15); the weather ADR owns the provider and location precision (PRIV-6); weeks
with off days are judged as usual (PLAN-9); the Home Screen app (PLAT-2, PLAT-8,
ACC-8); the two remaining prototype differences (section 4); bodyweight sets record
zero added load explicitly (TRN-5a); steps and sleep are day totals (LOG-5); the
constitution settles outcome sources, planned rest as a plan item, undo, the model
provider (OpenRouter), and time zones.

### Still open

1. **Weather provider.** The weather ADR chooses the provider and how precise the
   location sent must be (PRIV-6), before R4 builds `read_weather`. ADR 0013
   proposes Open-Meteo and a home city rounded to 0.01° (default (recommendation),
   awaiting Matt; TDD R4 Q1, Q2); the owner confirms Koach's use is non-commercial.
2. **After Notifications.** Which comes next: the device endpoint (LOG-9) or the
   speak button?
3. **Evals.** Deferred: the built-in agent has no quality bar yet, and its quality is
   not measured (NFR-2).
4. **Supersets.** Deferred out of R1 (TRN-3); no release is chosen.
5. ~~**Undo beyond plan items.**~~ Resolved 2026-10-24: undo is cut (PROP-7).
