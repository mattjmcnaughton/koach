# Koach

Koach is a comprehensive companion for a person's health during a chosen phase of
life: the goals that matter now, what they practise to pursue them, and an honest
record of what actually happened, whether entered by the person or later by an AI agent.

## Language

### Seasons and goals

**Health season**:
A phase of life organized around a few chosen health goals, with a start date and an optional end date. "Season" is the short form.
_Avoid_: Phase, program, block, quarter

**Goal**:
A desired change the person is working toward during a season, stated in human terms. It may be qualitative and need not involve exercise; it is the "why", not the thing tracked.
_Avoid_: Objective, target, resolution

**Practice**:
A specific, trackable thing the person does in pursuit of a goal, such as "2 L of water a day" or "see a friend twice a week". A goal has zero or more practices; practices can change while the goal stays the same. Removing a goal or practice ends it from that date: earlier periods still show and judge it.
_Avoid_: Habit, commitment, target, approach, strategy

**Measure**:
How a practice judges progress over its period: a **check-in**, a **count**, or an **amount**. Every practice has exactly one measure.
_Avoid_: Metric, tracker, KPI

**Check-in**:
The person's explicit yes-or-no answer for a practice over one period, such as "alcohol-free today". An unanswered period is unknown, never a no.
_Avoid_: Tick, streak day

**Count**:
A measure that counts the entries matching a practice within a period, such as rides this week.

**Amount**:
A measure that sums a quantity across the entries matching a practice within a period, such as litres of water today. No matching entries means "not recorded", not zero.

**Period**:
The span a practice is judged over: a day or a week. A week runs Monday to Sunday in the profile's time zone.
_Avoid_: Interval, window

**Practice target**:
The optional number a practice aims for within its period, such as 2 L or 3 rides. A practice without one is for awareness only. A practice target changes only when the person changes it; a calculated value, such as a calorie estimate from the profile, is only ever suggested. Each period is judged against the target that applied then.
_Avoid_: Goal (a goal is the "why"), quota

**Target direction**:
Which side of a practice target counts as on track: *at least* (more is fine), *at most* (going over is the miss), or *about* (within a tolerance either way). The actual count or amount is always shown; the direction only decides how it reads.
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

**Activity level**:
The person's own description of how active they generally are, from sedentary to very active, used to estimate daily energy needs. It already accounts for training, so calories burned in a session are never added back to a day's calorie target.
_Avoid_: Fitness level, training load

**Maintenance calories**:
The calories a day the person is estimated to need to keep their weight: resting energy from their latest body weight, height, age and sex, times their activity level's factor. It is derived, never entered.
_Avoid_: TDEE, burn, expenditure

**Calorie aim**:
The calories a day the person adds to or takes off their maintenance calories for what they want, such as −500 to lose fat. It is part of the profile, and absent until the person sets it. Maintenance calories plus the calorie aim give the suggested calorie target, which changes nothing until the person adopts it as a practice target.
_Avoid_: Deficit, surplus, calorie adjustment

### On the phone

**Home Screen app**:
Koach added to the phone's Home Screen: the same web app, opened full screen from its own icon.
_Avoid_: PWA, native app

**Notification**:
A short message Koach sends to a Device, of a fixed set of kinds. It carries no personal health data and links back into Koach.
_Avoid_: Push, alert, prompt

**Device**:
One browser or Home Screen app where the person allowed Notifications.
_Avoid_: Subscription, endpoint

### Plans

**Plan item**:
An intention for something to happen on a date, such as a workout, a meal, dinner with a friend, or rest. It records what was intended and is never rewritten by what actually happened.
_Avoid_: Task, event, appointment, reminder

**Activity type**:
The kind of training a planned workout or training session is, such as strength, ride, run, walk, or ruck.
_Avoid_: Sport, discipline

**Planned workout**:
The structured kind of plan item for training, with an activity type and workout targets.
_Avoid_: Workout (ambiguous between plan and actual), session

**Workout target**:
An intended amount of training work in a planned workout, such as three sets of five squats or a 30-minute ride. It is not evidence that the work happened.
_Avoid_: Goal, practice target, prescription

**Planned rest**:
The kind of plan item that is an explicit intention to recover on a date. It is distinct from a date with nothing planned and from an off day, can share its date with other plan items, and takes an outcome like any plan item; training instead means it was replaced.
_Avoid_: Day off, empty day

**Off day**:
A date the person sets aside from the season. Day practices are not judged, nothing is planned, and Koach neither asks for nor suggests anything about it. Week practices still count what is recorded, against an unchanged practice target.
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

**Fulfil**:
An entry fulfils a plan item when it is what actually happened for that intention. The entry may fall on a different date from the plan item.
_Avoid_: Complete, satisfy

### The log

**Entry**:
One thing that actually happened, recorded once: a meal, a drink, a training session, time with a friend, a day's step count. A single entry can count toward several practices; an occasion involving several kinds, such as dinner with a friend, is recorded as one entry of each kind.
_Avoid_: Record, event, activity, journal entry

**Log**:
All of a person's entries over time, the single record of what actually happened. Today, the week, and history are views of the log.
_Avoid_: Journal, diary, timeline, feed

**Entry kind**:
The type of an entry: training session, meal, drink, measurement, reflection, or moment. Kinds get their own structure only where detail matters; everything else is a moment.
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
A category on a portion that practices can count, such as *vegetable*, *fruit*, *whole grain*, or *ultra-processed*.
_Avoid_: Food group, tag (tags belong to moments)

**Usual meal**:
A meal the person eats repeatedly, with their corrected portions and nutrition, which the agent recognizes and reuses. Usual meals are visible and editable; they are the agent's memory of the person's eating, not a hidden model. The agent saves or updates one when the person asks, and otherwise suggests it.
_Avoid_: Saved meal, favourite, recipe

**Drink**:
An entry for something drunk, with what it was and optionally how much and its calories. Only plain water counts toward a water practice; drinks have no labels for now.
_Avoid_: Beverage, hydration

**Measurement**:
An entry holding one dated number with a unit, such as steps, body weight, or hours of sleep. Some measurements, such as steps and sleep, are a day's total: a day has at most one of each, entering it again replaces it, and sleep belongs to the day the person wakes. Others, such as body weight, can be taken several times a day.
_Avoid_: Metric, stat, reading

**Moment**:
An entry for anything else that happened, identified by a name and tags, such as "coffee with Sam" tagged *friends* or a ten-minute meditation.
_Avoid_: Activity, event, other

**Reflection**:
An entry for how the person felt at a point in time, with optional ratings such as energy, mood, soreness, stress, and sleep quality, and an optional note, which can be a longer journal-style reflection. Objective quantities, such as hours slept, are measurements instead.
_Avoid_: Mood log, journal entry, check-in (a check-in answers a practice)

**Tag**:
A word on a moment that practices can match, such as *friends* or *meditation*.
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
One intended set of an exercise in a template or planned workout: its reps (exact, a range such as 8–12, or as many as possible), its load (absolute, or a percentage of the training max when one is set, otherwise of the estimated one-rep max), its set type, and optionally the rest after it. "3 × 5 at 135 lb" is shorthand for three identical set targets.
_Avoid_: Prescription, scheme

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
A reusable sequence of workout templates arranged by week and day, such as a 12-week strength block. Starting a program on a date creates ordinary planned workouts that can be moved, skipped, or replaced one at a time; changes spanning the program go through a proposal. Programs usually arrive as an agent suggestion.
_Avoid_: Plan (a plan item is one intention), routine, block

**Progression rule**:
An instruction in the person's own words, attached to an activity type, a goal, or an exercise in a workout template, that the agent follows when suggesting next workout targets, such as "add 5 lb when every working set hits its reps". The most specific rule that fits applies. Progressions the agent drafts are always suggestions.
_Avoid_: Auto-progression, algorithm

**Personal record**:
The best recorded result for an exercise by a defined measure, such as the heaviest load for five reps or the highest estimated one-rep max. Personal records are derived from recorded working sets, never entered; warm-up sets and unknown values never create one.
_Avoid_: PB, best, max

**Recorded set**:
One set actually performed for an exercise within a training session, with whatever was recorded, such as reps and load. Missing values are unknown, not zero; a set at bodyweight alone records zero added load explicitly.
_Avoid_: Set log, rep

**Effort**:
How hard training felt, rated 1 to 10: optionally for a whole training session, and optionally for an individual recorded set (often called RPE). Neither is ever required.
_Avoid_: Intensity, difficulty, exertion

### Sources and suggestions

**Source**:
Who or what recorded an entry, answered a check-in, or recorded an outcome: the person, the agent on the person's behalf, or a device such as a phone counting steps. Each has exactly one source. When the source is an agent, it also names which agent.
_Avoid_: Origin, author, provider

**Agent**:
An AI acting for the person, either Koach's own or one the person connects to Koach. It records what the person asks it to record, asks clarifying questions when an answer would materially change an estimate, and proposes anything it originates as a suggestion. Whatever it records, the person can edit or enter by hand. It works through tools, each one capability such as reading the log or recording an entry; they are the same capabilities the app uses, and the conversation shows which ones it used.
_Avoid_: Bot, assistant

**Conversation**:
The running exchange between the person and their agent, made of turns: what they told or asked it, what it looked at, and what it recorded or proposed. A suggestion links back to the point in the conversation where the agent explains it.
_Avoid_: Chat, thread, session

**Turn**:
One contribution to the conversation: the person's words, or one reply from an agent with the tool calls it made.
_Avoid_: Message (a Notification is a short message), chat

**Clarifying question**:
A question the agent asks while recording, such as "about a cup of rice, or more?", when the answer would materially change an estimate. It is part of recording, not a record of its own.
_Avoid_: Prompt

**Estimate**:
A value on an entry that was approximated rather than known, such as an agent's guess at a meal's calories. It stays marked as an estimate until the person sets the value themselves.
_Avoid_: Guess, approximation

**Proposal**:
A previewed set of changes, such as revising planned workouts across a program, or setting up a season's goals and practices, that takes effect only when the person applies it. The agent drafts proposals at the person's request; Koach drafts one from the person's own choices, such as changing "this and later weeks", making a planned date an off day, or starting or ending a pause. Anything with a recorded outcome is never part of one.
_Avoid_: Draft, plan change, edit

**Suggestion**:
A proposal the agent originates on its own, such as a moved workout, a new practice target, or an entry it inferred. A dismissed suggestion changes nothing.
_Avoid_: Recommendation, nudge

**Change**:
An applied proposal: the unit of change history. There is no undo; a change is reversed by hand or by another proposal. An entry a change added is an ordinary entry, deleted by hand if wrong.
_Avoid_: Revision, update, edit

**Change history**:
The visible, read-only record of every applied change, in plain language, with its date and who drafted it.
_Avoid_: Changelog

**Audit log**:
The internal, append-only record of every saved write, with its before and after, source, interface and time. It is not the change history, is not shown as one, and never counts toward a practice.
_Avoid_: Change history
