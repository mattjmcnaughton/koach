# Koach

Koach is a comprehensive companion for a person's health during a chosen phase of
life: the goals that matter now, what they practise to pursue them, and an honest
record of what actually happened, whether entered by the person or later by an AI agent.

## Language

### Seasons, goals, systems and habits

A season answers three questions, from outcome to process: what the person wants (goals), how they will get there (systems), and what they do repeatedly (habits). Koach reads each goal's number from the log or from the values the person records for it; it judges habits period by period, alongside plans and the log; systems give habits a shape.

**Health season**:
A phase of life organized around a few chosen health goals, with a start date and an optional end date. "Season" is the short form.
_Avoid_: Phase, program, block, quarter

**Goal**:
A quantifiable result the person wants from a season: one number Koach reads, compared with a threshold, such as "deadlift 140 kg for 1 rep" or "body weight between 75 and 78 kg". The number comes from a personal record, from body weight, or from **goal values** the person records. It is an **achievement** (stored as a reach goal) or a **state** (stored as a keep goal), with an optional **end date**. An achievement counts only what is logged on or after the day the goal was created; its all-time best shows beside it. A run goal reads the **best time** over its distance from the log. It can carry an optional **identity**, who the person is becoming, such as "someone who trains", which holds the softer aspiration. A goal is pursued through one or more systems.
_Avoid_: Objective, target, resolution, intent

**Achievement**:
The screens' and tools' name for a reach goal: a goal met once.

**State**:
The screens' and tools' name for a keep goal: a goal held within its threshold over a window.

**Counts toward**:
The goals a session served, or a template or planned workout is for. A session links them when it is recorded: its plan's goals, and achievements its exercises or distance can move, never a state. The person or an agent can change them. A session's goals are *undecided* until something links them, or until the person says **No goal**, which is an answer and never the same as undecided. A goal's number never depends on a link.
_Avoid_: Tags, attribution

**Focus goal**:
The one goal a session, template or planned workout is mainly for, shown ◎ first among the goals it counts toward. At most one.
_Avoid_: Primary goal, main goal

**Reach goal**:
A goal met once, when its number first reaches the threshold, such as a first unassisted pull-up or a 21.1 km run. It reads not yet until then, then reached on the date it happened. An end date is the date to reach it by; after it, the goal reads not reached by that date and can still be reached. Reaching it ends nothing: its systems continue until the person removes them.
_Avoid_: Milestone, achievement, target

**Keep goal**:
A goal to hold a number within its threshold over a window, such as body weight between 75 and 78 kg from 1 January to 31 March. The window runs from the goal's start to its end date, or on with no end date. It is judged week by week: a week is held or slipped by its latest value, and a week with none is not recorded, never a slip. When the window ends, it is kept if every recorded week held. It judges the result as it stands; a habit judges what the person did in each period.
_Avoid_: Maintenance goal (see maintenance calories), streak

**Goal value**:
A dated number recorded for a goal that reads neither a personal record nor body weight, in the unit the person chose for it, such as a 5 km time in minutes or a waist in cm. The person records it, or an agent at their request.
_Avoid_: Goal answer, check-in (a check-in answers a habit), measurement (a measurement is an entry in the log)

**End date**:
The optional last day of a goal: the date a reach goal is to be reached by, or the last day of a keep goal's window. Like the goal's kind and threshold, it is set when the goal is added.
_Avoid_: Deadline, by-date

**System**:
How the person pursues a goal: a named, repeatable process, such as "Lift twice a week" or "Weekday eating", with an optional line on when and where it runs, such as "Mon and Thu at 7, before work". A system holds the habits that run it and, from R2, a program; the person adjusts it as the season shows what works. Goals and systems are peers in a season: every goal has at least one system, and a system serves one or more of its season's goals.
_Avoid_: Routine, plan, strategy, approach

**Habit**:
A specific, trackable thing the person does repeatedly as part of a system, such as "8,000 steps a day", "strength sessions, twice a week" or "screens off by 10 pm". A system has zero or more habits, and each habit has one home system; habits can change while the system and goal stay the same. A habit can carry an optional **cue**, when, where or after what it happens, such as "after my morning coffee". Removing a goal, system or habit ends it, and everything under it, from that date: earlier periods still show and judge it.
_Avoid_: Practice, commitment, target, routine

**Streak**:
A habit's consecutive reached periods, days for a day habit and weeks for a week habit, counted back from the latest. A period wholly on planned off days or a pause is skipped; a past period not reached, or with nothing recorded, breaks it; the period in progress counts only once reached and never breaks it. A break just shows the new count, never in red (Matt, 2 Dec 2026). Goals have no streak: a keep goal is judged week by week.
_Avoid_: Run, chain, "days in a row"

**Measure**:
How a habit judges progress over its period: a **check-in**, a **count**, or an **amount**. Every habit has exactly one measure.
_Avoid_: Metric, tracker, KPI

**Check-in**:
The person's explicit yes-or-no answer for a habit over one period, such as "alcohol-free today". An unanswered period is unknown, never a no.
_Avoid_: Tick, streak day

**Count**:
A measure that counts the entries matching a habit within a period, such as rides this week.

**Amount**:
A measure that sums a quantity across the entries matching a habit within a period, such as grams of protein today. No matching entries means "not recorded", not zero.

**Period**:
The span a habit is judged over: a day or a week. A week runs Monday to Sunday in the profile's time zone.
_Avoid_: Interval, window

**Habit target**:
The optional number a habit aims for within its period, such as 2 L or 3 rides. A habit without one is for awareness only. A habit target changes only when the person changes it; a calculated value, such as a calorie estimate from the profile, is only ever suggested. Each period is judged against the target that applied then.
_Avoid_: Goal (a goal is the result), quota

**Target direction**:
Which side of a habit target counts as on track: *at least* (more is fine), *at most* (going over is the miss), or *about* (within a tolerance either way). The actual count or amount is always shown; the direction only decides how it reads.
_Avoid_: Goal type, comparison

### The person

**User**:
A person who signs in and to whom their own data belongs. Koach admits several Users, each private to themselves; only people on the sign-up allowlist can become one, and none is an admin. Everyday definitions and copy still say "the person" or "you"; User is the term for identity, ownership and credentials. Deleting the User permanently removes the User and all their data; the app labels this "Delete all my data".
_Avoid_: Account, Owner, Member

**Sign-in**:
One browser or Home Screen app where the User is signed in. It lasts 90 days since its last use; the User can end one, or all of them with "Sign out everywhere".
_Avoid_: Session (a training session is an entry), login

**Profile**:
The steady facts about the person that calculations need, such as birth date, sex, height, activity level, calorie aim, preferred units, time zone, and home location (for weather). Body weight is not part of the profile; it is a measurement, because it changes.
_Avoid_: Account, settings, bio

**Home location**:
The city, town or district the person picks as home, used only for the weather. Koach keeps the place's name and its coordinates rounded to about a kilometre, never the device's position or an address, and sends only those coordinates to the weather provider (default (recommendation), awaiting Matt; TDD R4 Q2, ADR 0013).
_Avoid_: Address, GPS, current location

**Activity level**:
The person's own description of how active they generally are, from sedentary to very active, used to estimate daily energy needs. It already accounts for training, so calories burned in a session are never added back to a day's calorie target. The levels are sedentary, lightly active, moderately active, very active and extra active (default (recommendation), awaiting Matt; TDD R2 Q3).
_Avoid_: Fitness level, training load

**Maintenance calories**:
The calories a day the person is estimated to need to keep their weight: resting energy from their latest body weight, height, age and sex, times their activity level's factor. It is derived, never entered.
_Avoid_: TDEE, burn, expenditure

**Calorie aim**:
The calories a day the person adds to or takes off their maintenance calories for what they want, such as −500 to lose fat. It is part of the profile, and absent until the person sets it. Maintenance calories plus the calorie aim give the suggested calorie target, which changes nothing until the person adopts it as a habit target.
_Avoid_: Deficit, surplus, calorie adjustment

### On the phone

**Home Screen app**:
Koach added to the phone's Home Screen: the same web app, opened full screen from its own icon.
_Avoid_: PWA, native app

**Notification**:
A short message Koach sends to a Device, of a fixed set of kinds, and links back into Koach. It may name what is still open today ("protein not recorded"), so it is encrypted end to end to the Device: the push service carries it but can't read it (ADR 0018).
_Avoid_: Push, alert, prompt

**Reminder**:
A Notification sent at a time the person set, only when something is missing: a planned workout not done (a workout in progress isn't done), or no food or a daily habit not recorded today. Never on an off day, at most once a day each, and never more than 2 hours late.
_Avoid_: Nudge, alarm, streak warning

**Device**:
One browser or Home Screen app where the person allowed Notifications; stored in `push_devices`.
_Avoid_: Subscription, endpoint, push device

**Report**:
A one-line note about Koach itself, such as a bug or an idea, that the person files from any screen. Koach keeps it as the person's own data, with only the note, the screen's name and its route, and only they see it, in You › Reports (ADR 0022).
_Avoid_: Bug report, feedback, ticket

### Plans

**Plan item**:
An intention for something to happen on a date, such as a workout or rest. It records what was intended and is never rewritten by what actually happened.
_Avoid_: Task, event, appointment, reminder

**Activity type**:
The kind of training a planned workout or training session is, such as strength, ride, run, walk, or ruck.
_Avoid_: Sport, discipline

**Planned workout**:
The structured kind of plan item for training, with an activity type and workout targets.
_Avoid_: Workout (ambiguous between plan and actual), session

**Workout target**:
An intended amount of training work in a planned workout, such as three sets of five squats or a 30-minute ride. It is not evidence that the work happened.
_Avoid_: Goal, habit target, prescription

**Planned rest**:
The kind of plan item that is an explicit intention to recover on a date. It is distinct from a date with nothing planned and from an off day, can share its date with other plan items, and takes an outcome like any plan item; training instead means it was replaced.
_Avoid_: Day off, empty day

**Off day**:
A date the person sets aside from the season. Day habits are not judged, nothing is planned, and Koach neither asks for nor suggests anything about it. Week habits still count what is recorded, against an unchanged habit target. Weekly off days make chosen weekdays off days from the day they are set; one such date can be made ordinary again, to train on it anyway.
_Avoid_: Day off, skip day

**Pause**:
A span of off days from a start date until the person ends it: time away from the whole season. Nothing can be planned while it lasts, weeks entirely inside it are not judged, and ending it takes effect at once.
_Avoid_: Break, hiatus, holiday mode

**Outcome**:
The person's account of what became of a plan item: done, partly done, skipped, or replaced. A plan item with no outcome is unrecorded, which means unknown, never skipped.
_Avoid_: Status, result, completion

**Replaced**:
The outcome where something different happened instead of the plan item, such as a trail run instead of a long ride or a phone call instead of dinner. The plan item is kept and linked to the entry that happened instead.
_Avoid_: Swapped, substituted

**Recorded from the plan**:
A training session recorded as its planned workout's sets, each answering its set target, with only what differed said: "did it as planned" says nothing more, and "as planned, except bench set 3 was 4" says one change. What a plan leaves open, such as a 4–6 rep range, stays unknown until said. Koach suggests the outcome, done when every working set met its target and otherwise partly done, and the person confirms it in Finish.
_Avoid_: Auto-complete, copy the plan

**In-progress session** (live workout):
A training session started and not yet finished, recorded as it happens: each set is saved as it is ticked, so any device resumes it. The plan's values are shown to tick, never stored; only ticked sets are recorded. Until Finish it is in no reading of the log, so it moves no record, habit or goal, and Finish writes its plan's outcome.
_Avoid_: Draft session, active workout

**Fulfil**:
An entry fulfils a plan item when it is what actually happened for that intention. The entry may fall on a different date from the plan item.
_Avoid_: Complete, satisfy

### The log

**Entry**:
One thing that actually happened, recorded once: a meal, a drink, a training session, a day's step count. A single entry can count toward several habits; an occasion involving several kinds, such as a ride with a café stop, is recorded as one entry of each kind.
_Avoid_: Record, event, activity, journal entry

**Log**:
All of a person's entries over time, the single record of what actually happened. Today, the week, and history are views of the log.
_Avoid_: Journal, diary, timeline, feed

**Entry kind**:
The type of an entry: training session, meal, drink, measurement, or reflection.
_Avoid_: Category, log type

**Training session**:
An entry for actual training: its activity type and whatever was recorded, such as duration, distance, or sets.
_Avoid_: Workout (ambiguous between plan and actual), exercise, activity

**Meal**:
An entry for food eaten, described in words and usually made of portions, whose calories and nutrients add up from those portions. A meal can also simply hold totals, such as "dinner out, about 800 kcal".
_Avoid_: Food log, snack (a snack is a small meal)

**Portion**:
One food within a meal, with an amount, its nutrition, and its food labels, such as about 150 g of salmon. Portions are usually filled in by the agent and can always be corrected or entered by hand.
_Avoid_: Food item, ingredient, line item

**Food label**:
A category on a portion that habits can count, such as *vegetable*, *fruit*, *whole grain*, or *ultra-processed*.
_Avoid_: Food group, tag

**Usual meal**:
A meal the person eats repeatedly, with their corrected portions and nutrition, which the agent recognizes and reuses. Usual meals are visible and editable; they are the agent's memory of the person's eating, not a hidden model. The agent saves or updates one when the person asks, and otherwise suggests it. Each Monday morning a **usual meal offer** suggests, one card each, the meals the person has eaten 4 or more times in the last 6 weeks: matched on their foods alone, whatever the time of day, with the latest such meal's portions, named by the model and explained as "Eaten 9 times in 6 weeks, usually before 11:00". Koach never offers foods a usual meal already holds, or an offer still open; after Yes or Not now it waits the person's **back-off window** before offering the same foods again, 12 weeks by default or never (Matt, 17 Dec 2026). "Common meal" is the same thing.
_Avoid_: Saved meal, favourite, recipe, common meal

**Drink**:
An entry for something drunk, with what it was and optionally how much and its calories. Drinks have no labels for now.
_Avoid_: Beverage, hydration

**Measurement**:
An entry holding one dated number with a unit, such as steps, body weight, or hours of sleep. Some measurements, such as steps and sleep, are a day's total: a day has at most one of each, entering it again replaces it, and sleep belongs to the day the person wakes. Others, such as body weight, can be taken several times a day.
_Avoid_: Metric, stat, reading

_Avoid_: Activity, event, other

**Reflection**:
An entry for how the person felt at a point in time, with optional ratings such as energy, mood, soreness, stress, and sleep quality, and an optional note, which can be a longer journal-style reflection. Objective quantities, such as hours slept, are measurements instead.
_Avoid_: Mood log, journal entry, check-in (a check-in answers a habit)

_Avoid_: Label, category

### Training

**Exercise**:
A named, reusable movement, such as back squat or Bulgarian split squat, that workout targets and recorded sets refer to. Renaming an exercise keeps its history.
_Avoid_: Movement, lift, exercise name

**Exercise library**:
The person's own collection of exercises, seeded with common movements and extended as they go.
_Avoid_: Catalog, database

**Load convention**:
How an exercise's load is stated: total weight (a barbell), per hand (dumbbells), or bodyweight plus added weight. It belongs to the exercise, not to each set.
_Avoid_: Weight type

**Set target**:
One intended set of an exercise in a template or planned workout: its reps (exact, a range such as 8–12, or as many as possible), or a time or distance for an exercise measured that way, such as a plank or a carry; its load (absolute, or a percentage of the training max when one is set, otherwise of the estimated one-rep max), its set type, and optionally the rest after it. A run's set targets are its segments: a distance or a time, optionally a pace range and a label (warm-up, rep, jog, cool-down). "3 × 5 at 135 lb" is shorthand for three identical set targets.
_Avoid_: Prescription, scheme

**Split**:
A run's time over one stretch of its distance, in order: a mile for now, the last often shorter (the 0.2 mi left over). A steady run (one rep with a pace range) is on pace only when no split but a shorter last one ran slower than the range. Splits are not sets: personal records and best times never read them.
_Avoid_: Lap

**Set type**:
Whether a set is a *warm-up* or a *working* set. Warm-up sets never count toward personal records or progression.
_Avoid_: Set kind

**Superset**:
Two or more exercises in a template performed alternately, one set of each in turn.
_Avoid_: Circuit, giant set

**Estimated one-rep max**:
The heaviest single repetition an exercise's recorded working sets suggest the person could lift. It is derived, never entered, and anchors percentage-based set targets when no training max is set.
_Avoid_: 1RM (as a recorded value), max

**Training max**:
A load the person sets for an exercise, from a date, for percentage-based set targets to use instead of the estimated one-rep max, such as a tested max or a deliberately conservative number. It is the person's own value, never an estimate, and each planned workout uses the training max that applied on its date.
_Avoid_: 1RM, working max

**Workout template**:
A reusable description of intended training, independent of any date, listing exercises with their workout targets and optional progression rules. Planning a workout copies the template's targets, so later template edits never rewrite existing plans.
_Avoid_: Routine, program (a program is a sequence of workouts over weeks)

**Program**:
A reusable sequence of workout templates arranged by week and day, such as a 12-week strength block. Starting a program on a date creates ordinary planned workouts that can be moved, skipped, or replaced one at a time; changes spanning the program are made together, after a confirmation that lists them. Programs usually arrive as an agent's offer. Each start of a program is a **program run**, so the same program can run again; removing a program leaves the workouts it planned (default (recommendation), awaiting Matt; TDD R2 Q17).
_Avoid_: Plan (a plan item is one intention), routine, block

**Progression rule**:
An instruction in the person's own words, attached to an activity type, a system, or an exercise in a workout template, that the agent follows when suggesting next workout targets, such as "add 5 lb when every working set hits its reps". The most specific rule that fits applies. Progressions the agent drafts are always offers.
_Avoid_: Auto-progression, algorithm

**Personal record**:
The best recorded result for an exercise by a defined measure, such as the heaviest load for five reps or the highest estimated one-rep max. Personal records are derived from recorded working sets, never entered; warm-up sets and unknown values never create one.
_Avoid_: PB, best, max

**Recorded set**:
One set actually performed for an exercise within a training session, with whatever was recorded, such as reps and load, or a time or distance for an exercise measured that way. Missing values are unknown, not zero; a set at bodyweight alone records zero added load explicitly.
_Avoid_: Set log, rep

**Effort**:
How hard training felt, rated 1 to 10: optionally for a whole training session, and optionally for an individual recorded set (often called RPE). Neither is ever required.
_Avoid_: Intensity, difficulty, exertion

### Sources, agents and offers

**Source**:
Who or what recorded an entry or a goal value, answered a check-in, or recorded an outcome: the person, the agent on the person's behalf, or a device such as a phone counting steps. Each has exactly one source. When the source is an agent, it also names which agent.
_Avoid_: Origin, author, provider

**Agent**:
An AI acting for the person: the **built-in agent** or an **external agent**. It does what the person asks, through the same capabilities the app uses: recording, changing or removing anything except the person-only settings, as the **agent mode** allows. It asks clarifying questions when an answer would materially change an estimate, and offers anything it originates for the person to confirm, as the **agent mode** allows. Whatever it records, the person can edit or enter by hand. It works through tools, each one capability such as reading the log or recording an entry; they are the same capabilities the app uses, and the conversation shows which ones it used.
_Avoid_: Bot, assistant

**Agent mode**:
How far the person lets agents write, set in You and enforced by the server. The built-in agent and **external agents** each have their own (T80, ADR 0020), so the person can let Claude Code apply directly while Koach asks first: **Read only** (agents read and answer; every write is refused), **Ask first** (every write is an offer), or **Apply directly**, the default (what the person asks for is written at once, whatever it changes; anything the agent starts on its own is an offer). Changes to Instructions and skills are offers in every mode. No agent can change either mode.

**Instructions**:
The person's own Markdown document of how they want agents to work with them, written in You. The built-in agent follows it every Turn, below its own rules, and every agent can read it. It never widens what an agent may do. Only the person writes it; from R2 an agent can offer a change, which always waits for the person's Apply, and the person can start an interview from You that ends in such an offer (default (recommendation), awaiting Matt; TDD R2 Q12).
_Avoid_: AGENT.md, system prompt, memory

**Skill**:
Named instructions the person writes for one kind of request, with a "when to use" line, such as "Deload week". An agent loads a matching skill before acting on the request. Only the person writes skills; from R2 an agent can offer one, which always waits for the person's Apply, and "Draft with Koach" in You ends in such an offer (default (recommendation), awaiting Matt; TDD R2 Q12).
_Avoid_: Macro, routine, playbook
_Avoid_: Permission, autonomy level

**Built-in agent**:
Koach's own agent, reached through the Tell Koach bar in the app.
_Avoid_: Koach's agent, assistant, sidebar

**External agent**:
An agent the person connects to Koach from another app, such as Claude, Codex or Amp, through Koach's MCP server, with an API key or, from R3, a connection. It has the built-in agent's tools and rules, and its name appears on what it records and offers.
_Avoid_: Connected agent, MCP client, integration

**Connection**:
An app's access to Koach's MCP server through OAuth, such as Claude from claude.ai, approved by the person on Koach's consent page and named there. It acts as an external agent exactly as an API key does, and is disconnected in You. It lasts 90 days from its last use (default (recommendation), awaiting Matt; TDD R3 Q6).
_Avoid_: OAuth client, integration, token

**Model key**:
The OpenRouter key a User's agent runs on and is billed to: their own, pasted in You, or one Koach provisions for them with a spend limit. Koach shows only its last four characters.
_Avoid_: API key (an API key lets an external agent reach Koach), token

**Conversation**:
One exchange between the person and an agent, made of turns: what they told or asked it, what it looked at, and what it recorded or offered. The person has many, each titled from its first message; each external agent has one of its own, and each suggestion run starts one. A conversation's turns are the agent's whole memory of it: other conversations reach it only through the log. Tell Koach resumes the newest one the person started if its last message was under 2 hours ago, otherwise starts a new one. Archiving hides one from the list and deletes nothing (ADR 0017). An offer sits at the turn that explains it, whichever agent made it.
_Avoid_: Thread, session

**Open offers**:
The filter on the list of conversations that gathers every conversation holding an open offer. Today's line says how many and opens it; with one, it opens straight to that offer.
_Avoid_: Pending changes, inbox

**Turn**:
One contribution to the conversation: the person's words, or one reply from an agent with the tool calls it made. Every turn belongs to exactly one conversation.
_Avoid_: Message (a Notification is a short message), chat

**Clarifying question**:
A question the agent asks while recording, such as "about a cup of rice, or more?", when the answer would materially change an estimate or which meal a listed food belongs to. It is part of recording, not a record of its own.
_Avoid_: Prompt

**Estimate**:
A value on an entry that was approximated rather than known, such as an agent's guess at a meal's calories. It stays marked as an estimate until the person sets the value themselves.
_Avoid_: Guess, approximation

**Offer**:
Writes an agent has drafted in one turn that wait for the person's yes, shown in the conversation: one change as a card with Yes and Not now, several as a **summary card** that lists each in plain language with one Apply. Applying runs them whole or not at all, checked again at that moment; if any is refused, nothing changes and the offer closes as refused. Not now changes nothing. Only the person applies an offer, never an agent. Anything with a recorded outcome is never part of one. An offer drafted in a reply that then fails is dropped and never shown (default (recommendation), awaiting Matt; TDD R2 Q2). An external agent's offer is made in one call and sits on a turn of its own under its message; revoking the agent closes its open offers (default (recommendation), awaiting Matt; TDD R3 Q3, Q10).
_Avoid_: Proposal, pending change, draft

**Suggestion**:
An offer the agent makes on its own rather than at the person's request, such as next workout targets after a strength session.
_Avoid_: Recommendation, nudge

**Suggestion run**:
One piece of agent work Koach starts on its own, such as following a recorded strength session, or a timed run against planned paces (T85), with a progression suggestion. It runs as its own turn, can only offer, never runs on an off day or in Read only, and shows nothing when it has nothing to offer (default (recommendation), awaiting Matt; TDD R2 D27).
_Avoid_: Job, background task, automation

**Daily review**:
Archived, never built (Matt, 2026-12-08, issue #35): the weekly review and the two reminders cover it, and it comes back only if Matt misses an evening summary. As designed, the suggestion run Koach would start each morning, from 05:30 in the profile's time zone by default: the built-in agent reads the log, plans, season and weather and offers at most a few changes, each as a turn of its own with its reason. It is on by default, runs once a day at most and not on an off day, and its settings are the person's alone (default (recommendation), awaiting Matt; TDD R4 Q3, Q4, Q6). External agents don't run it.
_Avoid_: Morning check-in, digest, report

**Review budget**:
Archived with the daily review (issue #35). As designed, the most the daily review would spend in a calendar month, $10 by default, counted from what OpenRouter reports each of its model calls cost on the person's own key. Once it is used up the review stops until the next month; the person's own conversation is not counted against it (default (recommendation), awaiting Matt; TDD R4 Q9, Q10).
_Avoid_: Allowance, credits, quota

**Audit log**:
The internal, append-only record of every saved write, with its before and after, source, interface and time. It is not shown in the app and never counts toward a habit.
_Avoid_: Change history, changelog
