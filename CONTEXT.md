# Koach domain context

This is the shared reference for Koach's ubiquitous language: the terms used in
product discussions, PRDs, interfaces, code, and tests. Keep it focused on domain
meaning and rules. The [product brief](docs/product/brief.md) describes the broader
vision; the [PRD](docs/prds/01-season-training.md) defines the first feature and the [TDD](docs/tdds/01-season-training.md)
defines its data model. [Architecture](docs/architecture.md) describes the existing
technical structure.

## Current scope and decision status

The initial product direction is **see today's plan, do what fits, record what
actually happened**. The daily workout mock is an exploration, not a specification.

The domain also includes a broader phase of life in which a person works toward
chosen health goals. We call this a **health season** (or **season** for short).
Seasons provide context for training and for goals outside exercise. Recognizing
this concept does not by itself add habit tracking to the first PRD.

The agreed direction is one overarching current season, with a start date, an
optional end date, and several goals that can evolve within it. Strategy captures
the approach to a goal; initially it is optional text on that goal.

The vocabulary and v1 rules below are accepted for season-training implementation.
The PRD and TDD are authoritative for behavior, cardinalities, validation bounds,
and storage design. Do not infer them from the mock.

## Ubiquitous language

| Term | Meaning | Example |
| ---- | ------- | ------- |
| Health season | A phase of life organized around a set of health goals. Its time frame may follow a calendar period or personal circumstances. "Season" is the short form. | 2026 Q3: cut out alcohol and start cycling. |
| Goal | A desired change or outcome a person is working toward during a season. It may be qualitative and need not involve exercise. | Cut out alcohol; start cycling. |
| Strategy | A chosen approach for pursuing a goal, adjustable as experience and circumstances change. | Build cycling consistency through short, accessible rides. |
| Workout template | A reusable description of intended training, independent of a date. | Strength A: squat, bench press, dumbbell row. |
| Planned workout | An intention to do a particular workout on a particular date, including its targets. It can be based on a template. | Monday's Strength A, with three sets of five squats. |
| Schedule | The arrangement of planned workouts and planned rest across dates. | Strength Monday, run Tuesday, rest Wednesday. |
| Training session | A particular occurrence of actual training. It may fulfill a planned workout or happen without one. | Monday's 20-minute session with squats and bench press. |
| Activity type | The kind of training performed or planned. | Strength, run, ride, ruck, walk. |
| Exercise | A named movement that can be prescribed or performed within a session. | Squat or bench press. |
| Target | An intended amount of work. A target is not evidence that the work occurred. | Three sets of five reps, or a 30-minute run. |
| Recorded set | An actual set performed for an exercise, with whatever details the user recorded. | Five squat reps at 135 lb. |
| Workout outcome | The user's assessment of what happened to a planned workout: completed, partially completed, skipped, or replaced. | Strength A was partially completed. |
| Planned rest | An explicit intention to leave room for recovery. It is distinct from having no plan for a date. | Wednesday is a rest day. |
| Training log | A history showing actual sessions alongside relevant plans and outcomes. This is a view of domain information. | Last week's training history. |

Use **planned workout** for intention and **training session** for actual training.
Avoid using bare **workout** to mean a template, a plan, and an actual session
interchangeably in technical discussions. Natural interface wording can still say
"record workout" where the meaning is clear.

## Seasons and goals

A season answers **what am I focusing on in this phase of life?** Its goals
express the desired changes. Workout templates, schedules, and planned workouts
can support those goals; actual sessions record what happened.

For example, the **2026 Q3** season has two goals:

- **Cut out alcohol.** This belongs in the season even though it does not produce
  a workout. How to support or record progress is a separate product decision.
- **Start cycling.** Planned rides and actual cycling sessions can support this
  goal. The goal does not imply a particular frequency, distance, or deadline
  beyond what the person chooses.

A **goal** supplies direction across a season; a workout **target** describes
intended work within a particular workout. "Start cycling" is a goal; "ride for
30 minutes" is a workout target.

A **strategy** explains how the person intends to pursue a goal. The goal can stay
the same while the strategy changes: weekday rides might give way to weekend rides.
An optional text field on the goal captures this distinction initially; a separate
strategy identity, multiple strategies per goal, and strategy history are deferred.

A season sits above workout planning conceptually. The v1 model keeps
workout templates reusable across seasons, rather than making each template
belong exclusively to one season. Season context is sufficient attribution in v1:
workouts do not link directly to goals or strategies. A workout can support more
than one goal, and a goal need not have a workout associated with it.

## Domain rules

- A season can include both training and non-training goals. Every goal need not
  have a numeric success threshold.
- A season need not match a calendar quarter. Its name and its time frame are
  separate concepts; an end date is optional.
- Recording actual training preserves what was originally planned. Completing a
  different amount of work does not rewrite the original targets.
- Changing a template does not silently rewrite an existing planned workout or
  historical session.
- A session can be recorded without a planned workout. A planned workout can be
  skipped without creating a session.
- An unrecorded outcome means we do not know what happened. The passage of time
  alone does not establish that a workout was skipped.
- Completion is a user-reported outcome. It does not manufacture actual sets,
  reps, loads, distance, or duration from planned targets.
- Missing measurements mean "not recorded," not zero. Load needs a unit and,
  where relevant, a convention such as per hand versus total.
- Planned rest is not a skipped workout. Actual activity can still occur on a
  date intended for rest.
- Recording an outcome does not automatically rearrange the schedule in the
  first version. Adaptive scheduling is a separate capability.

## Examples driving the data model

The PRD and TDD resolve these cases as follows.

1. **Replacement:** Strength A was planned, but a bike ride happened instead.
   The original plan receives a `replaced` outcome and links to one actual ride
   session. No replacement plan is invented, and future plans do not change.
2. **Session boundaries:** A morning lift and an evening walk occur on the same
   date. They are two sessions. A planned workout links to at most one session,
   and a session links to at most one planned workout in v1.
3. **Partial completion:** A person performs all exercises with lower loads, or
   does two of three exercises. The person chooses completed or partial; Koach
   does not derive the outcome from targets or measurements.
4. **Rescheduling:** Monday's workout happens Tuesday. Was the same planned
   workout is completed late: its planned date remains Monday and its linked
   session's performed date is Tuesday. Tuesday's existing plan is unchanged.
5. **Recording detail:** Must the first version support per-set measurements,
   or is an outcome plus optional duration and notes sufficient? V1 supports
   both quick outcomes with unknown measurements and optional detailed sets or
   cardio measurements; targets are never copied into actuals.
6. **Season boundaries:** One overarching season is current at a time and can be
   open-ended. Current selection is explicit rather than date-driven. Season date
   ranges may overlap and do not prevent late sessions or change current selection.
7. **Goals across seasons:** If "start cycling" becomes "build cycling
   endurance" next season, it is a new goal in the new season. The previous goal
   and its season remain visible; goal genealogy is deferred.

## Data model follow-up

The [TDD](docs/tdds/01-season-training.md) defines identities, relationships, and consistency rules
against these examples. Not every term needs a table or an independent service.
Start with training as one domain; Today, Week, and History are views into it.
Seasons and goals provide broader health context. Whether they warrant a separate
domain boundary should follow concrete workflows.
