# TDD 01: Seasons, goals, and training data model

Status: accepted v1 technical design, focused on persistence and domain rules.

References: [PRD 01](../prds/01-season-training.md), [ubiquitous language](../../CONTEXT.md),
[existing architecture](../architecture.md), [implementation tickets](../tickets/01-season-training.md).

## Design intent

Represent why the person is training, what they intended to do, and what actually
happened without conflating those facts. Use the existing Postgres, SQLAlchemy,
Alembic, and router → service → repository architecture. No new persistence
framework, event store, or separate services are needed.

Strategy is a domain concept represented by optional text on Goal. Schedule and
Training log are queries, not independent stored aggregates. Templates are reusable
across seasons. The schema below implements the accepted v1 product decisions.

## Relationships

```mermaid
erDiagram
    ACCOUNT ||--o{ HEALTH_SEASON : owns
    HEALTH_SEASON ||--o{ GOAL : contains
    ACCOUNT ||--o{ WORKOUT_TEMPLATE : owns
    HEALTH_SEASON ||--o{ PLANNED_WORKOUT : contextualizes
    WORKOUT_TEMPLATE o|--o{ PLANNED_WORKOUT : inspires
    HEALTH_SEASON ||--o{ PLANNED_REST_DAY : contains
    HEALTH_SEASON ||--o{ TRAINING_SESSION : contextualizes
    PLANNED_WORKOUT o|--o| TRAINING_SESSION : fulfilled_or_replaced_by
```

Every business record belongs to an account, including tables where that edge is
omitted for readability. A session may have no planned workout. A plan may have no
session; if it has one, the session belongs to the same account and season.

Goals have no direct workout foreign keys in v1. Season membership supplies their
shared context. This avoids requiring one goal per workout or a speculative
many-to-many attribution system.

## Common storage conventions

- UUID primary keys; `created_at` and `updated_at` are UTC timestamps.
- Every owned table has a non-null `account_id` FK and a unique `(account_id, id)`
  key for ownership-scoped foreign keys.
- Business dates use `DATE`. Creation timestamps are never substituted for planned
  or actual dates. `account.time_zone` determines Today and default date entry.
- Required names and goal text must be nonblank. Optional blank text normalizes
  to null. Numeric measurements must be finite and within documented input bounds.
- Units are stored alongside measurements. Use decimal values for load and distance;
  never infer a unit from the current display preference.
- Ownership comes from authenticated server context, not request-supplied account IDs.

## Tables

### `account`

| Field | Type / rule |
| ----- | ----------- |
| `id` | UUID PK |
| `auth_issuer`, `auth_subject` | Non-null text with a unique pair; stable OIDC issuer and subject |
| `time_zone` | Non-null valid IANA time zone name |

This is the ownership boundary, not a public signup feature. Provision one owner
from the configured exact `(issuer, subject)` pair; do not serialize the pair into
one key or use email as identity. Do not add passwords or provider credentials to
this domain schema.

### Authentication and session contract

Copy Aleph's provider-neutral OIDC relying-party pattern. Authlib discovers the
provider from `OIDC_ISSUER` (with an optional metadata URL override) and implements
`/auth/login` and `/auth/callback`. Local development and CI use a Koach Keycloak
realm/client on port 18081; hosted production uses Auth0 later through the same
contract. The requested scopes are `openid profile email`, but only required `iss`
and `sub` claims identify the owner. An explicitly unverified email is ignored.

`OWNER_OIDC_ISSUER` and `OWNER_OIDC_SUBJECT` define the one identity allowed to
provision or reuse the owner Account. The callback compares both values exactly,
creates the Account transactionally on that identity's first login if needed, and
denies every other otherwise-valid identity without creating a row or session.
Concurrent first logins converge on the unique identity pair. Local and CI use a
checked-in synthetic Keycloak owner; production owner values are configured only
when Auth0 and Fly are provisioned after v1. There is no public signup or generic
first-login provisioning.

After callback, a first-party signed session cookie contains only the local Account
UUID. It is HttpOnly and SameSite=Lax, and production forces Secure. The server
loads that Account on every protected request; browser-supplied account IDs and
identity headers are ignored. `GET /api/v1/auth/session` returns an anonymous shape
with HTTP 200 for the SPA login gate, protected API dependencies return 401 without
a valid owner session, and inaccessible ownership-scoped records return 404. A
valid but unprovisioned OIDC identity returns to login with a generic access-denied
result. `POST /auth/logout` clears only Koach's local session.

Unsafe requests authenticated by that cookie require a single non-null `Origin`
matching the configured callback origin by scheme, host, and effective port. The
check runs only after owner resolution so anonymous protected mutations remain
401; authenticated logout applies the same check while anonymous logout remains
idempotent. This is the v1 CSRF boundary; no token framework is needed for the
same-origin private browser client.

Use Aleph's production guards: `ENV` is a closed development/test/production value;
production startup rejects missing OIDC issuer/client credentials, missing owner
identity, and an empty or checked-in development session secret, and forces Secure
cookies. Keycloak defaults and a development session secret are allowed only outside
production. OIDC provider secrets and the session key become Fly secrets when Fly
deployment is configured after v1; this feature does not provision or deploy Fly.

### `health_season`

| Field | Type / rule |
| ----- | ----------- |
| `id`, `account_id` | Identity and ownership |
| `name` | Nonblank text; e.g. `2026 Q3` |
| `starts_on` | Required date |
| `ends_on` | Nullable date; if present, at least `starts_on` |
| `is_current` | Boolean, default false |

A partial unique index on `account_id WHERE is_current` enforces at most one current
season per account. Changing current season is one transaction serialized by locking
the account row. An account may have no current season during setup.

Current is an explicit user selection, not computed from the clock. An end date does
not automatically close a season. Dates describe its intended time frame; historical
date overlap is allowed and does not create multiple current seasons.
Season ranges do not reject a late session linked to an earlier season's plan.

### `goal`

| Field | Type / rule |
| ----- | ----------- |
| `id`, `account_id` | Identity and ownership |
| `season_id` | Required ownership-scoped FK to `health_season` |
| `description` | Nonblank text expressing the desired change |
| `strategy` | Nullable text expressing the chosen approach |

Goals belong to one season in this version. Edit description or strategy in place.
A new season gets new goal records even if wording is reused. No score, automatic
completion flag, strategy table, goal genealogy, or revision table is required.
Deleting a goal does not delete workouts: they have no direct dependency on it.

### `workout_template`

| Field | Type / rule |
| ----- | ----------- |
| `id`, `account_id` | Identity and ownership |
| `name` | Nonblank text |
| `activity_type` | Checked text: `strength`, `run`, `ride`, `ruck`, `walk`, `other` |
| `prescription` | Required JSONB, validated typed document described below |
| `archived_at` | Nullable timestamp |

Templates are mutable reusable definitions. Archive rather than delete a referenced
template. No season ownership, template version table, or shared exercise library.
New templates may be created by copying existing content without tracking ancestry.

### `planned_workout`

| Field | Type / rule |
| ----- | ----------- |
| `id`, `account_id` | Identity and ownership |
| `season_id` | Required ownership-scoped FK to `health_season` |
| `template_id` | Optional ownership-scoped FK to `workout_template`; provenance only |
| `planned_on` | Required date |
| `name`, `activity_type`, `prescription` | Required snapshot of intended workout |
| `outcome` | Nullable checked text: `completed`, `partial`, `skipped`, `replaced` |
| `outcome_note` | Optional text, including reasons for skipping or replacing |

Copy the name, activity type, and prescription when scheduling. Reads of a planned
workout use this snapshot, never the template's current content. Actual recording
does not overwrite it. The first version treats this snapshot and planned date as
immutable: remove/recreate an unrecorded plan to change it. A recorded plan cannot
be removed through that operation.

Null outcome means unrecorded, not skipped. An outcome is stored on the plan because
a skipped plan has no session. Multiple planned workouts may share a date.

### `planned_rest_day`

| Field | Type / rule |
| ----- | ----------- |
| `id`, `account_id` | Identity and ownership |
| `season_id` | Required ownership-scoped FK to `health_season` |
| `planned_on` | Required date; unique `(account_id, planned_on)` |

An explicit row distinguishes rest from an empty schedule. A date cannot have both
planned rest and planned workouts for the same account, even across seasons. The
service locks the account row while changing either kind of schedule entry and
checks the other table. Actual sessions do not violate planned rest.

### `training_session`

| Field | Type / rule |
| ----- | ----------- |
| `id`, `account_id` | Identity and ownership; accept a stable client-generated UUID on creation for safe retries |
| `season_id` | Required ownership-scoped FK to `health_season` |
| `planned_workout_id` | Nullable unique FK; at most one session per planned workout |
| `performed_on` | Required actual local date |
| `name`, `activity_type` | Actual activity, potentially different from the plan |
| `performance` | Required JSONB containing only recorded actual work; may contain no measurements |
| `note` | Optional session note |

Use a composite FK `(account_id, season_id, planned_workout_id)` to a unique
`(account_id, season_id, id)` key on `planned_workout`. This ensures a linked session
cannot cross account or season boundaries. Null `planned_workout_id` denotes an
unplanned session; the separate season FK still applies.

There is no uniqueness constraint on the performed date: a morning lift and an
evening walk are separate sessions. A replacement is linked to the original plan
with its own actual name, type, and measurements. No second replacement plan is
invented. Corrections preserve session identity unless the user explicitly removes
the session while changing the outcome to skipped or unrecorded.

## Workout and measurement documents

Use separate Pydantic DTOs for prescriptions and performances; neither is a database
model. JSONB keeps small ordered workout details together without introducing an
exercise catalog or child-table hierarchy before cross-session exercise queries
are required. JSONB is a storage choice, not an unvalidated extension point.

Both document types have `schema_version: 1`. Reject unknown fields and unsupported
versions. Activity type determines which fields are valid. Future schema changes
need explicit migrations; avoid building a generic versioning framework now.

Apply the same bounds in frontend forms and backend DTOs. Lengths count trimmed
Unicode characters: season/template/session/exercise names are 1–120, goal
descriptions are 1–500, and strategy plus plan/session notes or reasons are
1–2000. Optional blank text normalizes to null. A workout document contains at
most 30 exercises, 50 sets per exercise, and 300 sets total.

| Document | Fields |
| -------- | ------ |
| Strength prescription | Ordered `exercises`: each has nonblank `name` and ordered `sets` containing optional positive integer `reps` and optional `load`. Optional positive integer `duration_minutes` for the whole workout. |
| Strength performance | Ordered actual `exercises` and `sets` with the same measurement shapes, but only explicitly recorded values. Optional actual `duration_minutes`. Empty exercises are valid for quick logging. |
| Other activity prescription | Optional positive integer `duration_minutes` and optional `distance`. |
| Other activity performance | Optional actual `duration_minutes` and `distance`; both may be absent. |

`load` is an object with non-negative decimal-string `value`, `unit` (`kg` or `lb`),
and `basis` (`total` or `per_hand`). `distance` has a positive decimal-string `value`
and `unit` (`km` or `mi`). Decimal strings preserve exact entered decimal values
through JSON transport; parse them as decimals for validation and calculation.

Duration is an integer from 1 through 1440 minutes and reps are integers from 1
through 1000. Load is from 0 through 100000 and distance is greater than 0 through
100000; each decimal string permits at most three fractional digits, has a maximum
lexical length of 32 characters, and rejects exponents and non-finite values. The
lexical limit prevents numerically valid values padded with unbounded leading
zeroes while preserving the entered string. Business dates use ISO dates, season
end must be on or after its start, and v1 adds no arbitrary date horizon or
requirement that a planned/performed date fall within its season range.

Omit unknown measurements rather than writing zero. Null optional measurement
input normalizes to omission before JSONB storage. If a measurement object is
present, its value, unit, and convention are required. An entered actual set must
contain reps or load; do not persist blank placeholder rows. Reps count per side
for unilateral exercises must be made explicit in the exercise name
in v1; automated cross-exercise comparisons are deferred.

Example actual ride:

```json
{
  "schema_version": 1,
  "duration_minutes": 25,
  "distance": {"value": "6.5", "unit": "km"}
}
```

Example quick strength completion:

```json
{"schema_version": 1, "exercises": []}
```

Do not align actual sets to targets by array position or compute completion from
them. Added, omitted, and changed exercises are valid. Detailed progress analytics
would justify stable exercise identities and possibly normalized set tables later.

## Recording invariants and transaction boundaries

| Plan outcome | Linked session count | Meaning |
| ------------ | -------------------- | ------- |
| null | 0 | Outcome not recorded |
| `skipped` | 0 | User reports no session for this plan |
| `completed` | 1 | User considers the planned workout completed |
| `partial` | 1 | User considers the planned workout partly completed |
| `replaced` | 1 | User performed a different workout in its place |

These count rules span tables. The service owns them; ordinary row CHECK constraints
cannot enforce them. All recording and correction commands lock the affected plan
and update outcome/session together in one database transaction. Roll back both
on failure. The unique plan link prevents two sessions for one plan under races.

For completed/partial, session activity type must match the plan's type; exercises
and measurements can differ. For replaced, actual type may match or differ. An
unplanned session has no plan outcome. These are the accepted v1 product rules.

Support the following operations without separate event/command tables:

- **Schedule workout:** validate ownership and prescription, lock account, reject
  conflicting rest, and insert the independent snapshot.
- **Record/correct outcome:** lock plan, validate the entire proposed state, then
  create/update/remove its session and update outcome atomically. Require explicit
  acknowledgement in the request if recorded session details would be discarded.
- **Record unplanned session:** validate season ownership and actual measurements,
  then insert using the submitted stable session ID. A repeated creation with the
  same ID and payload returns the existing result; conflicting content is rejected.
- **Retry planned recording:** use the plan's unique session relationship and stable
  creation ID to recognize an identical retry. Reject conflicting stale creation
  requests; changes use the explicit correction operation. Serialize on the plan.
- **Switch current season:** lock account, clear the previous selection and set the
  new one atomically. Existing training associations are unchanged.

Sessions linked to a plan inherit its season. Unplanned entries must name a season;
Today can supply the current one. Do not silently attach backfilled training to
whichever season is current at entry time. Do not restrict a performed date to the
plan's date or season date range.

## Queries and indexes

- Today/Week: query all account plans and rest entries in a local-date range,
  independently of which season is current. Join recorded outcomes and sessions.
- History: show sessions by `performed_on` and skipped plans by `planned_on`;
  completed/replaced plans appear with their session, not as duplicate activities.
  Unrecorded past plans remain visible in the schedule as unrecorded.
- Season view: query its goals, strategies, planned workouts, rest, and sessions.
- Initial indexes: `(account_id, planned_on)` on plans, `(account_id, performed_on)`
  on sessions, and `(account_id, season_id)` access paths on season-owned tables.
  The plan's unique `(account_id, season_id, id)` key supplies that leftmost prefix,
  so it needs no duplicate index. Unique keys also cover current season, rest dates,
  and linked sessions. No JSONB indexes until a real query requires them.

## Ownership, corrections, and deletion

Every read and write is scoped to the authenticated account. Composite foreign
keys provide a second boundary against cross-account associations. Authentication
is required for all personal-data routes. Keep health details out of routine logs.

Use restrictive foreign keys for seasons and referenced templates. There is no
season hard-delete workflow in this PRD; changing current season leaves history
intact. Unrecorded plans may be deleted. Outcome corrections may explicitly remove
linked sessions as described above. No broad cascading deletion from a template,
goal, or season into actual training.

Edits update current records and `updated_at`; this design does not retain complete
goal/strategy or measurement revision history. Original planned snapshots remain
preserved for recorded workouts. Deleting an unplanned session is unspecified and
deferred. An event-sourced audit trail is deferred.

## Implementation and verification

The implemented `models` package uses `db.Base` metadata and the initial Alembic
migration for the accepted tables and constraints. DTO, repository, service, and
router code follows the existing layers without a generic persistence abstraction.
Development and verification use only synthetic examples; migrations seed no
personal data.

Implement schema/DTO validation, the Keycloak/OIDC owner boundary, transactional
operations, and views in that order. Keep detailed API and frontend component design
in their implementation tickets. Reuse Aleph's auth conventions rather than
inventing a second local identity stack.

Verification should demonstrate:

| Test boundary | Evidence |
| ------------- | -------- |
| DTO/unit | Reject invalid units, incompatible activity fields, blank names, invalid dates, nonfinite numbers, and unknown document fields; preserve unknown measurements. |
| Postgres integration | Migrations work on a fresh database; FK ownership, unique current season, unique session link, and date checks reject invalid writes. |
| Transaction integration | Failure rolls back outcome and session together; competing saves cannot duplicate sessions; competing rest/workout creation cannot produce conflicting plans. |
| Service integration | Template edits preserve snapshots; skipping creates no session; replacement retains the original plan; corrections and retries obey the outcome/session matrix. |
| API authorization | Unauthenticated requests fail; a synthetic second account cannot read or associate the owner's records. |
| End-to-end | Exercise PRD AC-01 through AC-12 with synthetic data, including rest, replacement, multiple sessions per day, and backfilled dates. |

Use real Postgres for database constraints and race tests. Run the repository's
`just gate` and relevant integration/end-to-end checks when implementing. This
documentation change itself does not add or execute application behavior.
