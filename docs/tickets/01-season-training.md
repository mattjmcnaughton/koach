# Season training implementation tickets

These are local planning documents, not published tracker issues. Ticket 01-01 has
resolved the v1 product decisions; later tickets remain drafts until implemented.
Update status and link implementation evidence as work progresses. Dependencies
mean prerequisites for completing a ticket, not a demand to defer all design or
preparation until then.

## Dependency overview

[PRD 01](../prds/01-season-training.md) · [TDD 01](../tdds/01-season-training.md) ·
[Ubiquitous language](../../CONTEXT.md)

| Ticket | Deliverable | Depends on | PRD criteria |
| ------ | ----------- | ---------- | ------------ |
| [01-01](#01-01-confirm-domain-defaults-and-private-access-approach) | Resolve domain defaults and access approach | — | Enables all |
| [01-02](#01-02-persist-the-domain-model-and-validate-workout-documents) | Database model, migrations, and validated workout documents | 01-01 | Foundation for all |
| [01-03](#01-03-establish-private-owner-access-and-account-context) | Private owner access and account context | 01-02 | AC-12 |
| [01-04](#01-04-manage-seasons-goals-and-strategies) | Create and manage seasons, goals, and strategies | 01-03 | AC-01, AC-02 |
| [01-05](#01-05-create-and-maintain-reusable-workout-templates) | Reusable workout templates | 01-03 | AC-03, together with 01-06 |
| [01-06](#01-06-schedule-training-and-show-today-and-week) | Schedule workouts/rest and view Today/Week | 01-04, 01-05 | AC-03, AC-04, AC-10 (unrecorded plans) |
| [01-07](#01-07-record-completion-partial-completion-skips-and-replacements) | Quick completion, partial completion, skip, and replacement | 01-06 | AC-05, AC-07, AC-08, AC-10 (late completion), AC-11 (retries) |
| [01-08](#01-08-record-actual-details-and-unplanned-training) | Actual sets, cardio measurements, and spontaneous sessions | 01-07 | AC-06, AC-09, AC-10 (backfill), AC-11 (unplanned retries) |
| [01-09](#01-09-review-history-and-safely-correct-training-records) | History, original plans, and safe corrections | 01-08 | AC-02, AC-05–AC-11 (history), AC-11 (corrections/cancel) |
| [01-10](#01-10-verify-the-complete-daily-loop-and-prepare-the-owner-trial) | Integrated acceptance evidence and owner trial instructions | 01-09 | AC-01–AC-12 |

Start with 01-01. After access is available, seasons and templates can be developed
independently. The first quick training loop is available after 01-07; detailed
recording and correction/history finish the feature. 01-10 verifies the assembled
experience rather than postponing testing from earlier tickets.

## Shared completion expectations

- Use the [domain language](../../CONTEXT.md) and the resolved PRD/TDD decisions.
  Update those documents if implementation requires a deliberate design change.
- Implement an API and usable frontend for feature tickets, through the existing
  router → service → repository layering. Foundation tickets state their narrower
  boundary explicitly.
- Every personal-data endpoint authenticates and scopes reads/writes to the owner.
  A later route is not protected merely because 01-03 is complete.
- Cover each ticket's acceptance behavior at the cheapest meaningful layer. Use
  real Postgres for constraints, transactions, and concurrency. Use synthetic data.
- Include relevant formatting, lint, type, and unit checks (`just gate` for code),
  plus focused integration/browser checks where called for. Record commands and
  results in the implementation PR; update affected API/development documentation.
- Respect deferred scope. Do not add AI, habit tracking, integrations, recurrence,
  analytics, public signup, or new domain entities to finish these tickets.

## Acceptance coverage

| PRD criterion | Primary implementation tickets |
| ------------- | ------------------------------ |
| AC-01 | 01-04 |
| AC-02 | 01-04, 01-09 |
| AC-03 | 01-05, 01-06 |
| AC-04 | 01-06 |
| AC-05 | 01-07, 01-09 |
| AC-06 | 01-08, 01-09 |
| AC-07 | 01-07, 01-09 |
| AC-08 | 01-07, 01-09 |
| AC-09 | 01-08, 01-09 |
| AC-10 | 01-06, 01-07, 01-08, 01-09 |
| AC-11 | 01-07, 01-08, 01-09 |
| AC-12 | 01-02, 01-03, all subsequent endpoint tickets |

01-10 checks the complete matrix. Each primary ticket remains responsible for its
own verification; no acceptance criterion is assigned only to a final test pass.

## 01-01: Confirm domain defaults and private access approach

Status: Complete

Depends on: None

References: [PRD 01](../prds/01-season-training.md), [TDD 01](../tdds/01-season-training.md),
[CONTEXT.md](../../CONTEXT.md). Coverage: enables all acceptance criteria.

### Outcome

Make the remaining choices concrete before migrations and workflows encode them.
This is a bounded design ticket; its deliverable is updated decision text in the
existing documents, not another planning layer or application code.

### Work

- Resolve the PRD's labeled defaults with the owner: replacement semantics,
  user-assessed completion, one-to-one plan/session links, optional measurement
  detail, and season-level goal attribution.
- Confirm explicit current-season selection, treatment of season date overlap,
  late completion versus rescheduling, and which records can be corrected/deleted.
- Confirm Strategy as optional Goal text and that templates are reusable across
  seasons. Preserve already agreed language rather than reopening it without cause.
- Select the private authentication mechanism and stable subject-to-account mapping.
  Document owner provisioning, local development access, production configuration,
  and how unauthenticated requests fail. Keep public signup out of scope.
- Review the typed workout documents and record validation limits needed by both
  frontend and backend, including how unknown measurements are represented.

### Acceptance criteria

- [x] Every implementation-affecting draft default is marked accepted or replaced
  in the PRD/TDD; unplanned-session deletion is explicitly deferred.
- [x] Replacement, rest-day activity, two sessions on a date, and late completion
  each have an unambiguous expected plan/outcome/session representation.
- [x] The access approach defines a trustworthy account identity without assuming
  that a browser-supplied account ID or unverified header proves ownership.
- [x] PRD, TDD, CONTEXT, and affected tickets use consistent decisions and links.

### Verification

Walk through the example cases against the accepted schema and outcome matrix.
Check that the chosen access mechanism fits the existing deployment architecture.
No implementation tests, provider installation, or provisioning are required here.

## 01-02: Persist the domain model and validate workout documents

Status: Complete

Depends on: [01-01](#01-01-confirm-domain-defaults-and-private-access-approach)

References: [PRD 01](../prds/01-season-training.md), [TDD 01](../tdds/01-season-training.md).
Coverage: persistence foundation for AC-01–AC-12.

### Outcome

The database can represent seasons, goals, reusable templates, intended training,
rest, and actual training while rejecting invalid associations.

### Work

- Add the TDD's Account, HealthSeason, Goal, WorkoutTemplate, PlannedWorkout,
  PlannedRestDay, and TrainingSession models using the existing `db.Base`.
- Register metadata and create the initial domain Alembic migration. Implement
  ownership-scoped foreign keys, checks, unique constraints, indexes, and restrictive
  deletion behavior from the resolved TDD. Store Strategy as Goal text.
- Add separate validated Pydantic prescription/performance documents, including
  activity-specific fields, units, decimal handling, accepted collection/numeric/
  text bounds, and unknown-measurement normalization from the TDD.
- Add the minimum reusable real-Postgres test setup needed for migrations and
  constraints. Keep service transactions in the feature tickets that use them.

### Acceptance criteria

- [x] A fresh database migrates to the domain schema, and a repeated upgrade to
  head is harmless. Production migration paths do not seed personal example data.
- [x] Database constraints reject cross-account references, cross-season linked
  sessions, two current seasons for an account, and two sessions linked to one plan.
- [x] Multiple plans/sessions on one date and unplanned sessions are representable.
- [x] A goal with Strategy and no workout link, explicit planned rest, and an actual
  session with no measurements all persist correctly.
- [x] Invalid date ranges and invalid document values are rejected at their
  specified boundary; missing values are not replaced with zero or target values.
- [x] Referenced templates/seasons cannot cascade-delete recorded training.

### Verification

Use Postgres integration tests for migrations, FK/uniqueness/check constraints,
and restrictive deletion. Use focused DTO unit tests for invalid units, fields,
versions, nonfinite numbers, blank names, and empty quick-log documents. Document
the database test setup. Auth endpoints and frontend workflows are out of scope.

## 01-03: Establish private owner access and account context

Status: Complete

Depends on: [01-02](#01-02-persist-the-domain-model-and-validate-workout-documents)

References: [PRD 01](../prds/01-season-training.md), [TDD 01](../tdds/01-season-training.md).
Coverage: AC-12.

### Outcome

The owner can enter the private app, and subsequent feature routes have a concrete
authenticated account context. Real health data is not required to verify access.

### Work

- Copy Aleph's discovery-based Authlib flow with Koach Keycloak for local/CI.
  Validate `(issuer, subject)` and provision only the exact configured owner;
  unknown identities never create an account. Add the minimal frontend session gate.
- Resolve authenticated identity to Account server-side. Provide the account
  dependency used by feature routes; reject unknown or unauthenticated identities.
- Support reading/updating the owner's IANA time zone for Today and date defaults.
- Add production config guards matching Aleph, but defer Auth0, Fly provisioning,
  and deployment until after v1. Never commit credentials or log health details.

### Acceptance criteria

- [x] The provisioned owner can access their account and save a valid time zone.
- [x] Unauthenticated and unauthorized identities cannot read or mutate account data.
- [x] Submitted account IDs cannot select a different owner; a synthetic second
  account demonstrates isolation through the implemented account endpoints.
- [x] Invalid time zones are rejected, and the chosen time zone survives reload.
- [x] Protected responses are never exposed through an unauthenticated frontend
  fallback. Public health probes retain their existing operational behavior.
- [x] Development authentication does not silently enable a production bypass.

### Verification

Exercise authenticated, unauthenticated, invalid-identity, and cross-account API
requests using the chosen authentication boundary. Verify the browser's owner and
unauthenticated flows. Later tickets must verify authorization on their own routes.
Public registration and actual production deployment are not part of this ticket.

## 01-04: Manage seasons, goals, and strategies

Status: Complete

Depends on: [01-03](#01-03-establish-private-owner-access-and-account-context)

References: [PRD 01](../prds/01-season-training.md), [TDD 01](../tdds/01-season-training.md).
Coverage: AC-01, AC-02; authorization applies under AC-12.

### Outcome

The owner can establish their current health chapter and describe the changes they
want to make and the approaches they intend to use.

### Work

- Implement scoped persistence operations, services, DTOs, routes, and frontend
  setup/edit views for season names/dates, goals, and optional strategy text.
- Implement atomic current-season selection and access to previous seasons/goals.
- Provide a useful no-current-season state and a compact current-season summary
  that the Today view can use. Keep goals independent of workout associations.

### Acceptance criteria

- [x] Create a sample season with both training and non-training goals, save optional
  strategies, reload, and see the original values.
- [x] Edit a goal or strategy without creating another season or deleting training.
- [x] An optional end date works; invalid ranges and blank required text fail clearly.
- [x] Switching current season leaves previous seasons/goals available and changes
  no existing training associations. Concurrent switches leave at most one current.
- [x] Starting another season does not silently copy previous goals or training.
- [x] Owner isolation applies to every read, edit, and selection operation.

### Verification

Test atomic switching with real Postgres, including competing requests and rollback.
Use synthetic preexisting training to verify preservation. Exercise setup, edit,
switch, previous-season access, and reload in the frontend. Habit tracking, goal
scores, and strategy history are deferred.

## 01-05: Create and maintain reusable workout templates

Status: Complete

Depends on: [01-03](#01-03-establish-private-owner-access-and-account-context)

References: [PRD 01](../prds/01-season-training.md), [TDD 01](../tdds/01-season-training.md).
Coverage: AC-03 with 01-06; authorization applies under AC-12.

### Outcome

The owner can define Strength A or an easy ride once and reuse the intended work
when scheduling across seasons.

### Work

- Implement authenticated template list/create/edit/archive routes and corresponding
  frontend controls, using the prescription DTOs from 01-02.
- Support names, one activity type per template, ordered strength exercises/set
  targets, and optional duration/distance targets for other activities.
- Keep templates account-owned and independent of seasons/goals. Archived templates
  remain available as provenance but are excluded from new scheduling choices.

### Acceptance criteria

- [x] Create and reload a strength and a cardio template with their intended work.
- [x] Edit exercise order, sets, and measurements using explicit units and conventions.
- [x] Unknown targets can remain unspecified; malformed fields fail with usable
  validation and do not partially save.
- [x] Templates can be used across seasons without duplication or reassignment.
- [x] Archiving a referenced template preserves its existing planned workouts.
- [x] Another account's templates cannot be listed, edited, archived, or selected.

### Verification

Test API round trips and authorization, plus a small frontend create/edit/archive
flow. Use a persisted planned-workout fixture to verify archival preservation;
01-06 verifies snapshot independence through the full scheduling workflow. No
global exercise catalog, template versioning, or program generator.

## 01-06: Schedule training and show Today and Week

Status: Complete

Depends on: [01-04](#01-04-manage-seasons-goals-and-strategies), [01-05](#01-05-create-and-maintain-reusable-workout-templates)

References: [PRD 01](../prds/01-season-training.md), [TDD 01](../tdds/01-season-training.md).
Coverage: AC-03, AC-04, AC-10 (unrecorded plans); authorization under AC-12.

### Outcome

The owner can arrange a week of training and see all of today's commitments with
their original targets and season context.

### Work

- Schedule dated workouts from a copied template or directly entered prescription.
  Remove unrecorded plans and add/remove explicit planned-rest markers.
- Implement the transactional rest/workout conflict checks and scoped date-range
  queries from the TDD, including commitments from non-current seasons.
- Build Today/Week views with current-season goals/strategies, local-date handling,
  all planned workouts, rest and empty states, and links into recording when available.

### Acceptance criteria

- [x] Scheduling copies template content; later template edits do not change the plan.
- [x] Multiple workouts may share a date. Rest and planned workouts cannot conflict,
  including when competing requests or different seasons are involved.
- [x] Remove/recreate changes an unrecorded plan; recorded plans cannot be deleted
  by that path. Existing actual training is never removed when a rest marker changes.
- [x] Today uses the account's time zone near UTC midnight; Week includes the correct
  date range and distinguishes workouts, planned rest, and empty days.
- [x] Switching the current season does not hide a previous season's workout due today.
- [x] An unanswered past workout remains unrecorded as time advances.
- [x] Every date-range and mutation route enforces owner isolation.

### Verification

Use Postgres tests for snapshot copying, deletion guards, and concurrent schedule
conflicts. Test local dates with a controlled clock. Exercise template scheduling,
direct entry, rest, and empty views in the frontend. Do not add recurrence,
automatic rearrangement, or workout recording in this ticket.

## 01-07: Record completion, partial completion, skips, and replacements

Status: Complete

Depends on: [01-06](#01-06-schedule-training-and-show-today-and-week)

References: [PRD 01](../prds/01-season-training.md), [TDD 01](../tdds/01-season-training.md).
Coverage: AC-05, AC-07, AC-08, AC-10 (late completion), AC-11 (retries);
authorization under AC-12. Full history display follows in 01-09.

### Outcome

The owner can quickly record how a planned workout went and immediately see the
saved result alongside its original plan.

### Work

- Implement the resolved outcome/session matrix in one recording transaction.
  Support optional notes, actual date, and duration; accept validated actual
  documents without automatically filling them from targets.
- Add completed, partial, skipped, and replaced recording flows to Today/Week.
  Replacement captures the actual session's own name and activity type.
- Use stable session identity and plan locking for safe retries. Save success
  shows the persisted outcome and actual summary; validation/failure leaves the
  saved record intact and preserves editable user input.

### Acceptance criteria

- [x] Quick completed/partial logging creates exactly one session with unknown
  measurements; no target sets, weights, or duration are invented.
- [x] Skipping saves a reason if provided and creates no session.
- [x] Replacing Strength A with a ride preserves Strength A's snapshot and creates
  the linked ride using the approved replacement semantics.
- [x] Completion may occur after the planned date; both dates and inherited season
  remain accurate. Recording does not change tomorrow's plan.
- [x] Identical retried saves return the saved result without duplication; conflicting
  creation attempts fail clearly and do not act as silent corrections.
- [x] Failure rolls back outcome and session together, and concurrent requests cannot
  create an inconsistent matrix or two sessions for one plan.
- [x] Cancelling an unsaved recording changes no persisted state; all routes are scoped.

### Verification

Test every outcome, rollback, conflicts, retries, and concurrency with real Postgres.
Exercise the four quick flows, including a simulated failed/retried save, in the
frontend. Detailed set entry and unplanned sessions belong to 01-08; editing a
previously saved outcome belongs to 01-09.

## 01-08: Record actual details and unplanned training

Status: Complete

Depends on: [01-07](#01-07-record-completion-partial-completion-skips-and-replacements)

References: [PRD 01](../prds/01-season-training.md), [TDD 01](../tdds/01-season-training.md).
Coverage: AC-06, AC-09, AC-10 (backfill), AC-11 (unplanned retries);
authorization under AC-12. Full history display follows in 01-09.

### Outcome

The owner can record actual training in enough detail to use Koach as their log,
including activity that was never scheduled.

### Work

- Extend recording controls with optional actual strength exercises/sets, reps,
  loads and units/conventions, and cardio duration/distance.
- Allow actual exercise/set lists to differ from the plan. Reuse validated document
  shapes without treating actual values as a copy of prescribed targets.
- Implement unplanned-session creation on any date, with explicit season selection
  for historical entries and current-season defaults for today's entries.
- Preserve stable creation IDs across unplanned-session retries; distinguish
  identical retries from a new session on the same date.

### Acceptance criteria

- [x] Record fewer or more exercises/sets than planned, including changed loads;
  reload and see the actual values with their units and original plan intact.
- [x] Blank optional inputs remain unknown; invalid units/values or placeholder
  set rows are handled according to the DTO rules without fabricated measurements.
- [x] Record a spontaneous walk on planned rest; the rest intention remains visible.
- [x] Record a morning lift and evening walk on one date as two independent sessions.
- [x] Backfill a session into a chosen historical season, independently of the current
  season and entry timestamp. Linked sessions inherit their plan's season.
- [x] A retried unplanned creation does not duplicate activity; a conflicting payload
  for the same identity fails clearly. Cross-account associations are rejected.

### Verification

Test detailed round trips, unknown values, units, cardinalities, and idempotent
creation at DTO/service/API boundaries. Exercise partial strength, unplanned rest-day
activity, and historical cardio entry in the frontend. Keep goal scoring, workout
comparison analytics, and habit tracking out of scope.

## 01-09: Review history and safely correct training records

Status: Complete

Depends on: [01-08](#01-08-record-actual-details-and-unplanned-training)

References: [PRD 01](../prds/01-season-training.md), [TDD 01](../tdds/01-season-training.md).
Coverage: AC-02, AC-05–AC-11 (history), AC-11 (corrections/cancel);
authorization under AC-12.

### Outcome

The owner can understand what was planned and what happened, then correct mistakes
without losing the original intention or creating duplicate sessions.

### Work

- Implement history queries and frontend records for actual sessions and skips,
  with original planned targets, outcome/reasons, season, and distinct planned/
  performed dates. Keep unrecorded past plans visible in their schedule.
- Expose previous-season training from the season view. Linked plans appear with
  their session, not as a second activity in history.
- Implement correction of actual date, name/type where valid, notes, measurements,
  and outcome using the existing transaction rules and stable session identity.
- Make removal of existing session details explicit before changing to skipped or
  unrecorded; enforce the corresponding acknowledgement server-side.

### Acceptance criteria

- [x] History accurately displays completed, partial, skipped, replaced, and
  unplanned records without duplicate activities or invented measurements.
- [x] Original targets remain available after template changes and record corrections.
- [x] Late completion shows both dates; previous seasons retain their training after
  current-season switching. Untouched past plans remain unrecorded.
- [x] Save corrections updates the existing session when retained. Transitioning to
  skipped/unrecorded removes a session only after explicit acknowledgement and
  leaves the matrix consistent. Transitioning back creates the required session.
- [x] Cancel changes nothing. Failed saves roll back fully; unsafe state transitions
  and cross-account edits are rejected.
- [x] History sorting uses actual dates for sessions and planned dates for skips,
  rather than creation timestamps.

### Verification

Test the correction transition matrix, deletion acknowledgement, rollback, identity
preservation, ownership, and history query results. Exercise edit/save/cancel and
the discard-details path in the frontend. No audit event store, general undo,
automatic rescheduling, or retrospective rewriting of original plan snapshots.

## 01-10: Verify the complete daily loop and prepare the owner trial

Status: Complete (automated readiness; owner trial result pending)

Depends on: [01-09](#01-09-review-history-and-safely-correct-training-records)

References: [PRD 01](../prds/01-season-training.md), [TDD 01](../tdds/01-season-training.md).
Coverage: AC-01–AC-12 across the assembled feature.

### Outcome

Demonstrate that the complete feature meets the PRD and give the owner a practical
way to evaluate it for two weeks. This ticket completes before the two-week trial;
the actual usability result must be reported afterward, not assumed.

### Work

- Assemble a repeatable synthetic scenario: season/goals/strategies, strength and
  cardio plans, rest, partial completion, skip, replacement, spontaneous activity,
  backfill, and a correction. Reuse earlier tests rather than duplicate their logic.
- Fill integration/browser coverage gaps across the acceptance matrix, including
  reload/restart persistence, local-date behavior, authorization, and save failures.
- Check the usable frontend at narrow and desktop widths with keyboard navigation,
  readable validation, and access to original plans.
- Update API/development documentation with actual setup and test commands. The
  bootstrap does not currently supply product E2E coverage; add a runnable focused
  command and document dependencies if earlier tickets have not already done so.
- Record criterion-by-criterion evidence and a short owner trial checklist here or
  in the implementation PR. Capture follow-up usability gaps as separate tickets.

### Acceptance criteria

- [x] Every PRD criterion has passing evidence or an explicit unresolved failure;
  the feature is not marked complete while required criteria are failing.
- [x] The loop works against the production frontend served by FastAPI as well as
  the chosen private authentication boundary, using synthetic data in a test environment.
- [x] Restarting the app preserves goals, plans, outcomes, and sessions. Unauthenticated
  and cross-account requests cannot access any implemented personal-data route.
- [x] Required repository checks and focused integration/browser checks pass, with
  reproducible commands and environment prerequisites recorded.
- [x] Trial instructions ask the owner to use Koach for two weeks and note any need
  for a separate tracker, confusing language, or inability to record real training.
- [x] The PRD's two-week usefulness criterion is explicitly pending until observed.

### Verification

Run `just gate`, production frontend integration checks, and the documented focused
product E2E command. Use real Postgres for persistence. Do not treat the existing
static-serving integration check as evidence of product behavior. Provisioning a
new production deployment or collecting real personal data is not required to
complete this verification ticket.

The reproducible commands and criterion-by-criterion mapping are in
[season-training evidence](../season-training-evidence.md). The practical trial is
in the [owner trial guide](../owner-trial.md); its usefulness result remains pending.
