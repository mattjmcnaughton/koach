# API Reference

## Health

| Method | Path | Description |
| ------ | ---- | ----------- |
| GET | `/healthz` | Liveness probe — returns 200 if the process is alive |
| GET | `/readyz` | Readiness probe — returns 200 if the service is ready to accept traffic |

## Endpoints

| Method | Path | Authentication | Description |
| ------ | ---- | -------------- | ----------- |
| GET | `/auth/login` | Public | Begin the configured OIDC authorization-code flow |
| GET | `/auth/callback` | Provider callback | Verify the code and establish an owner session |
| POST | `/auth/logout` | Optional owner session | Clear the local Koach session; returns 204 |
| GET | `/api/v1/auth/session` | Optional | Return `{authenticated: false, account: null}` or the current owner account; always returns 200 |
| GET | `/api/v1/account` | Owner | Read the owner account and IANA time zone |
| PATCH | `/api/v1/account` | Owner | Validate and save `{ "time_zone": "America/New_York" }` |
| GET | `/api/v1/seasons` | Owner | List the owner's seasons, newest start date first |
| POST | `/api/v1/seasons` | Owner | Create a season with a name, start date, and optional end date |
| GET | `/api/v1/seasons/current` | Owner | Read the current season and goals, or `null` when none is selected |
| GET | `/api/v1/seasons/{season_id}` | Owner | Read one season and its goals |
| PATCH | `/api/v1/seasons/{season_id}` | Owner | Edit a season's name and dates |
| POST | `/api/v1/seasons/{season_id}/select-current` | Owner | Atomically select the current season |
| POST | `/api/v1/seasons/{season_id}/goals` | Owner | Add a goal with optional strategy text |
| PATCH | `/api/v1/seasons/{season_id}/goals/{goal_id}` | Owner | Edit a goal or optional strategy in place |
| GET | `/api/v1/templates` | Owner | List active workout templates; add `?include_archived=true` for history |
| POST | `/api/v1/templates` | Owner | Create a reusable workout template |
| GET | `/api/v1/templates/{template_id}` | Owner | Read an active or archived template |
| PATCH | `/api/v1/templates/{template_id}` | Owner | Edit a template in place |
| POST | `/api/v1/templates/{template_id}/archive` | Owner | Idempotently archive a template without deleting provenance |
| POST | `/api/v1/schedule/workouts` | Owner | Schedule an immutable template snapshot or direct prescription |
| POST | `/api/v1/schedule/workouts/{plan_id}/record` | Owner | Record a first completed, partial, skipped, or replaced outcome |
| PATCH | `/api/v1/schedule/workouts/{plan_id}/record` | Owner | Correct a planned outcome and its linked actual atomically |
| POST | `/api/v1/training/sessions` | Owner | Record an unplanned training session with a stable client UUID |
| PATCH | `/api/v1/training/sessions/{session_id}` | Owner | Correct an unplanned session in place without changing identity or season |
| DELETE | `/api/v1/schedule/workouts/{plan_id}` | Owner | Remove an unrecorded planned workout |
| POST | `/api/v1/schedule/rest` | Owner | Mark a date as planned rest |
| DELETE | `/api/v1/schedule/rest/{rest_id}` | Owner | Remove planned rest without changing actual sessions |
| GET | `/api/v1/today` | Owner | Read the local date, current direction, and all due commitments |
| GET | `/api/v1/week` | Owner | Read seven dates from Today or bounded strict `?starts_on=YYYY-MM-DD` |
| GET | `/api/v1/history` | Owner | List actual sessions and skips newest-first; optionally filter by owner-scoped `?season_id=` |

Protected endpoints return 401 without a valid owner session. Account ownership
always comes from the signed session's local Account UUID; request headers, query
parameters, and submitted account IDs do not select an account. Missing resources
inside owner-scoped collections return 404 rather than exposing other owners. Season
names are 1–120 trimmed characters, goal descriptions are 1–500, and strategies are
optional with a 2,000-character maximum. Blank optional strategies normalize to
`null`; an end date must be on or after its start date.

Every unsafe cookie-authenticated `/api/v1/**` request (`POST`, `PATCH`, `PUT`, or
`DELETE`) must include one syntactically valid `Origin` whose scheme, host, and
effective port exactly match the configured `OIDC_CALLBACK_URL` origin. Missing,
`null`, malformed, multiple, path-bearing, or cross-origin values return 403 after
authentication succeeds. Anonymous protected requests keep returning 401. Safe
methods do not require `Origin`. Authenticated `POST /auth/logout` uses the same
check; an anonymous logout remains an idempotent 204. Browser `fetch` supplies the
header automatically. Non-browser clients using a signed session cookie must send
it explicitly.

Template names are 1–120 trimmed characters. Each template uses one activity type
and its matching versioned prescription document. Strength prescriptions preserve
exercise and set order; other activities accept optional integer duration and
decimal-string distance. Loads and distances remain exact strings with explicit
units. Blank optional targets are omitted. Archived templates are excluded from
the default list but remain readable and available through the archived list.

Schedule creation accepts exactly one of two shapes. Template scheduling supplies
`season_id`, literal `planned_on`, and an active `template_id`; the server copies
the template name, type, and prescription while retaining its ID as provenance.
Direct scheduling replaces `template_id` with `name`, `activity_type`, and the
matching prescription. Both preserve exact decimal strings. Archived, missing, or
unowned templates and seasons return 404.

Multiple workouts may share an account/date. Planned rest is one explicit marker
and cannot share that account/date with a planned workout, even when the entries
name different seasons. Conflicts return 409. Plan/rest mutations serialize on the
owner account and commit atomically. A plan with an outcome or linked session cannot
be removed; missing and inaccessible plan/rest IDs return 404.

Today derives its date on the server from the authenticated account's IANA time
zone. Today and Week include commitments from all of the owner's seasons while
identifying current-season goals and strategies separately. Week always returns
seven literal business dates, so an explicit start must be no later than
`9999-12-25`. Empty, planned-rest, and planned-workout states are distinct; time
passing never changes a null outcome or creates an actual session.

Recording is a first-save command, not a correction. Completed and partial bodies
supply `outcome`, a stable client-generated `session_id`, literal `performed_on`,
an optional activity-specific `performance` document, and optional `note`; the
actual session inherits the plan's name, activity type, and season. Replaced adds
`actual_name` and `actual_activity_type`, and its performance must match that actual
type. Skipped supplies `outcome: "skipped"` and an optional `reason`, and creates no
session. Omitting or sending null performance creates the minimal typed quick-log
document only. Unknown measurements remain absent; the command never copies planned
duration, distance, exercises, sets, reps, or loads.

The server locks the owner-scoped plan and saves its outcome and linked session in
one transaction. Repeating the complete normalized payload with the same stable
session ID returns the saved record. Reusing that ID elsewhere, changing any saved
field, or attempting a different outcome returns 409 rather than correcting the
record. Missing and inaccessible plan IDs return 404. Today and Week return an
`actual_session` summary beside the immutable plan snapshot after recording.

Unplanned creation supplies `session_id`, explicit `season_id`, literal
`performed_on`, actual `name`, `activity_type`, optional matching `performance`,
and optional `note`. The season is never inferred from the current selection for a
historical request. The server serializes creation on the owner account. Repeating
the same normalized tuple with the same UUID returns the saved session; changing
any field, reusing a linked-session UUID, or colliding with another account's UUID
returns the same generic 409. Missing and inaccessible seasons return 404.

Strength performance contains ordered exercises and explicitly recorded sets. Each
set needs reps and/or load; zero load is valid, while blank placeholder sets fail.
Other activities accept optional duration and positive distance. Exact decimal
strings, units, and load basis round-trip unchanged. Today and Week list only
sessions whose `planned_workout_id` is null under `unplanned_sessions` on their
performed date, in stable creation order. Linked sessions remain beside their plan,
and actual activity can coexist with planned rest.

History returns every linked or unplanned session exactly once and every reported
skip exactly once. Untouched plans are omitted. Session entries sort by literal
`performed_on`, skips by `planned_on`, newest first with deterministic ties. A
planned entry includes the immutable plan snapshot beside its actual; unknown
actual measurements remain absent rather than copying targets. An optional
`season_id` filters both kinds, and a missing or inaccessible season returns the
same 404.

Planned correction accepts the complete desired state. Completed and partial use
the plan's immutable name, type, and season; replaced supplies its actual name and
type. A retained linked session keeps its existing ID even while its outcome,
date, note, or matching performance changes. Creating a session from skipped or
unrecorded uses the submitted stable `session_id`. Literal `outcome: "unrecorded"`
is request-only and returns the ordinary null outcome. Changing an existing actual
to skipped or unrecorded requires `discard_actual: true`; the server rejects a
missing acknowledgement before deleting the linked session. The plan snapshot is
never rewritten.

Unplanned correction supplies the full actual `performed_on`, `name`,
`activity_type`, optional matching `performance`, and optional `note`. The path ID
and stored season are retained; body identity or season fields are rejected and no
unplanned deletion endpoint is exposed. Both correction paths lock the account
before the owner-scoped resource, commit as one transaction, return generic
owner-safe errors for inaccessible records or UUID collisions, and roll back the
entire old state on failure. Audit history, general undo, automatic rescheduling,
season reassignment, and retrospective plan rewriting remain out of scope.
