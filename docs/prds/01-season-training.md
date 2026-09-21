# PRD 01: Today's training in the context of a health season

Status: accepted for v1 implementation.

References: [ubiquitous language](../../CONTEXT.md), [product brief](../product/brief.md),
[TDD 01](../tdds/01-season-training.md), [implementation tickets](../tickets/01-season-training.md).

## Problem and outcome

Health priorities change with life. A person needs to connect what matters during
the current phase with manageable daily training, then record reality when the
day differs from the plan.

Koach's first useful loop is:

**Choose a season and goals → choose an approach → plan training → record what
happened → review the history.**

The first version should make it possible to answer "what am I doing today?" and
record the day's training without needing a separate workout tracker. It should
keep non-training goals visible without requiring a habit-tracking system.

## Initial user and example

The initial user is Koach's owner, using a private application for their own health
and training. Shared coaching and multiple-user product experiences are out of scope.

Example season: **2026 Q3**.

| Goal | Example strategy |
| ---- | ---------------- |
| Cut out alcohol | Make an alcohol-free drink the default at home and when socializing. |
| Start cycling | Build consistency through short, accessible rides. |

The goals come from the product discussion; these strategies are illustrative.
Neither goal requires a numeric success threshold. "Start cycling" can inform an
easy ride on Tuesday, while "cut out alcohol" remains meaningful without a workout.

## V1 decisions

Agreed direction:

- A health season is an overarching chapter with several goals, rather than
  separate simultaneous seasons for each goal.
- A season has a start date and may have an end date. It need not be a quarter.
- Goals can evolve within a season. Strategy describes how a goal will be pursued.
- Workout templates can be reused across seasons.
- Planned training and actual training are distinct concepts.

Accepted defaults:

| Decision | V1 behavior |
| -------- | ------------- |
| Strategy representation | One optional text field per goal; editing it does not create a new goal. |
| Season selection | At most one explicitly current season; changing current season is a deliberate action. |
| Replacement | "Replaced" is an outcome of the original planned workout, linked to the actual replacement session. |
| Completion | The user chooses completed or partially completed; Koach does not derive it from target attainment. |
| Session boundaries | Multiple sessions may occur on a date. Initially a planned workout links to at most one actual session, and vice versa. |
| Recording detail | Quick outcome logging plus optional per-set strength details and cardio duration/distance. |
| Goal attribution | Season context is sufficient initially; individual workouts do not require links to particular goals or strategies. |

## Required experience

### 1. Establish the current season

Create a season with a name, start date, optional end date, and goals. Each goal has
plain-language intent and an optional strategy. Editing a goal or strategy changes
the current wording; detailed revision history is deferred.

Select a current season. Previous seasons and their training remain accessible.
Starting a new season does not automatically copy, delete, or move previous goals
or training. The Today view shows the current season and gives access to its goals
and strategies. When there is no current season, offer season setup. Season date
ranges may overlap; dates describe the intended period and do not select or close
a season automatically.

### 2. Make a manageable training schedule

Create and edit simple reusable workout templates: a name, activity type, and
intended work. Support strength exercises with set targets and cardio sessions
with optional duration/distance targets. Use one activity type per workout in v1.

Place workouts on explicit dates, using a template or entering a workout directly.
Scheduling copies the intended work so subsequent template edits do not rewrite
existing plans. Mark a date as planned rest when appropriate. An empty date means
"nothing planned," which is distinct from planned rest.

The week view shows dated workouts, planned rest, and recorded outcomes. Multiple
workouts can share a date. Initially plan dates directly; automatic recurrence,
rescheduling, and program generation are deferred. Unrecorded plans can be removed
and recreated when the user wants to change them.

### 3. See today's training

Show the date in the user's time zone, the current season, and all workouts planned
for that date. Each workout shows its intended work and recording action. A rest
day and an empty day both allow logging spontaneous activity.

If a past season still has a workout scheduled for today, keep it visible with its
season label. Switching seasons must not silently hide commitments.

### 4. Record what actually happened

For each planned workout, choose completed, partially completed, skipped, or
replaced. Notes are optional. A quick completion creates an actual session whose
measurements are unknown until entered; it does not copy targets into actuals.

Optional details include actual duration, cardio distance, and strength exercises
and sets. Permit fewer or more sets and exercises than planned, with actual reps,
load, load unit, and per-hand/total convention where relevant. Missing values stay
unknown. A session may be recorded after the day it happened.

Skipping records an outcome and optional reason without creating a session.
Replacing preserves the original workout and records the actual activity under
its own name and activity type. Neither operation changes future plans.

Allow an unplanned session on any date, including a rest day or a date with other
sessions. Select its season explicitly for historical entries; default today's
unplanned entries to the current season. A later session can fulfill an earlier
plan without changing the original planned date.

### 5. Review and correct the record

History shows actual sessions and recorded skips with access to original planned
targets. Planned date and actual date remain distinguishable. An unanswered past
workout remains unrecorded; absence of a record does not mean skipped.

Allow corrections to outcomes, dates, notes, and measurements. Saving a correction
updates the existing record rather than creating a duplicate. If a correction
would discard actual session details, make that effect explicit before saving.
Goals and strategies are edited in place. Referenced templates are archived rather
than deleted; only unrecorded planned workouts and planned-rest rows can be deleted.
Seasons have no hard-delete workflow. Deleting unplanned sessions is unspecified
and deferred. Full edit history and general-purpose undo are deferred.

## Acceptance criteria

| ID | Observable behavior |
| -- | ------------------- |
| AC-01 | Create the example season with both goals and strategies, including a goal with no workout association. Reload and see the saved values. |
| AC-02 | Switch the current season; previous goals and training remain available and only one season is current. |
| AC-03 | Schedule a template, edit that template, and verify the existing workout's intended work is unchanged. |
| AC-04 | Today and Week distinguish a scheduled workout, planned rest, and an empty date using the user's local date. |
| AC-05 | Complete a workout with no measurements; history shows completion and unknown details, with no invented actual sets or duration. |
| AC-06 | Record part of a strength workout with actual sets and notes; history retains both the original targets and actual work, including added or omitted sets. |
| AC-07 | Skip a workout; its reason is retained, no actual session is created, and tomorrow's schedule is unchanged. |
| AC-08 | Replace Strength A with a ride; history shows the original Strength A, the replacement relationship, and the actual ride's details. |
| AC-09 | Record a walk on planned rest and two sessions on one date; all remain separate records and planned rest remains visible. |
| AC-10 | Backfill Tuesday's session against Monday's plan; both dates remain accurate. An untouched past plan stays unrecorded. |
| AC-11 | Correct or retry a save without creating duplicate sessions. Cancelling an edit preserves the saved record. |
| AC-12 | Unauthenticated access cannot read or mutate personal records. Records persist privately across app restarts. |

## Success and evaluation

Use Koach for two weeks. The initial success criterion is that the owner can look
up each day's training and record every session outcome without a separate
workout tracker. Review where they needed another tool or could not express what
happened; use those examples to revise scope and language.

Also assess whether quick outcome entry feels practical immediately after training
and whether the season/goals context helps guide choices. These are usability
questions, not a requirement to add analytics or a numerical coaching score.

## Explicitly deferred

- AI coaching, conversational entry, automated adaptations, and generated plans.
- Alcohol consumption tracking, habit streaks, nutrition, weight, and recovery logs.
- Goal scoring, structured strategy/action hierarchies, and strategy version history.
- Wearable/Strava integrations, dashboards, and trend analysis.
- Recurring schedule rules, multi-week training programs, and a global exercise catalog.
- Splitting one planned workout across sessions or combining several plans into one session.
- Sharing, public signup, coach accounts, and social features.
- General data export and full plan-change audit history from the broader brief.

## Private access and deployment

Private authenticated access is required before entering real personal data. V1
copies Aleph's provider-neutral OpenID Connect pattern: local and CI use Keycloak;
hosted production will use Auth0 after v1. Only an explicitly provisioned owner
identity may receive a Koach account/session; there is no public signup or automatic
first-login provisioning. The stable ownership key is the provider's issuer and
subject, never email, a browser-supplied account ID, or an unverified header.

Fly provisioning and deployment happen after v1 and will reuse Aleph's production
configuration, secret, migration-release, and HTTPS patterns. The [TDD](../tdds/01-season-training.md)
defines the accepted auth/session contract and validation bounds. The interactive
mock remains illustrative; it does not define cardinalities or acceptance.
