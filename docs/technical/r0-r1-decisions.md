# R0 and R1 design decisions (working list)

Status: working draft, 2026-10-23. Not yet agreed. This list feeds the ADRs and
the R0 and R1 TDDs; once those are written it will be removed or folded into
their decision records.

Each decision shows the AI recommendation. Nothing here is approved until the
project owner says so; approved choices are marked **Approved** with the date.

## Contested: walk through one at a time

| # | Decision | Options | Recommendation | Status |
|---|---|---|---|---|
| C1 | Sign-in sessions | A server-side sessions table (opaque cookie, hashed token); B signed cookie plus a per-User session version; C signed cookie only (aleph) | A | **Approved** 2026-10-23: A. A row per Sign-in |
| C0 | How many Users | A several people, each with their own private data; B one User (constitution 5.1 as written); C shared data | B for the MVP | **Approved** 2026-10-23: A, several Users with private data, no admins. Supersedes constitution 5.1's "only one User is admitted"; needs amendments to the constitution, PRD and `CONTEXT.md` |
| C2 | Who may sign up | An environment variable lists who may sign up; no admins, no invitations | — | **Approved** 2026-10-23 |
| C3 | Postgres hosting | Neon, as in aleph | — | **Approved** 2026-10-23: Neon, as in aleph. Needs an ADR under constitution 5.4; no backups (C3b) |
| C4 | Audit log mechanism | A services write one audit row per operation; B Postgres triggers on every User-data table, actor set per transaction, writes without an actor rejected; C services write, triggers only guard | B | **Approved** 2026-10-23: B |
| C5 | Stale writes and retries | A `Idempotency-Key` on every write plus a `version` per row with `expected_version`; B client-generated IDs for creates plus `version`; C idempotency only for agent tool calls | A | **Approved** 2026-10-23: repeat-safe writes only; last write wins; constitution 3.4 amended |
| C6 | Entry storage | A one `entries` table plus a typed child table per entry kind; B one table with a JSON payload per kind; C a separate table per kind | A | **Approved** 2026-10-23: A, class table. Schema rule: shared identity in one table, typed columns where rules or sums live, JSON only for snapshots read back whole |
| C7 | How Koach's agent replies reach the phone | A server-sent events over POST (aleph); B one POST returning the whole turn; C start, then poll | A, with every turn persisted so a dropped stream loses nothing | **Approved** 2026-10-23: A |
| C8 | CSRF protection for cookie sign-in | A SameSite=Lax plus an Origin check and JSON-only bodies on writes; B double-submit token; C SameSite=Strict | A (C breaks the sign-in callback) | **Approved** 2026-10-23: A |
| C9 | Deploys | A deploy on green CI on `main` for `feat`/`fix`/`perf` commits (aleph, with semantic-release); B deploy every green `main`; C manual deploys | B, without semantic-release | **Approved** 2026-10-23: A, as aleph does (semantic-release; `feat`, `fix` and `perf` deploy) |

## Uncontested: proposed defaults, agreed unless you object

| # | Decision | Proposed choice | Source |
|---|---|---|---|
| U1 | Stack | Existing FastAPI, async SQLAlchemy, Alembic, React, TanStack Router and Query | Bootstrap |
| U2 | Domain and agent code | `src/koach/domain/` holds pure rules and calculations; `src/koach/agents/` holds agent definitions; a subprocess import test fails the build if either imports services, repositories, models, db, config, FastAPI, SQLAlchemy or a provider | 7.1, aleph `test_agents_layering.py` |
| U3 | Transactions | Repositories never commit; one service operation is one transaction, including its audit rows | 3.4, 6.4, aleph |
| U4 | Sign-in provider | OIDC through Authlib; Keycloak in development and CI, Auth0 in production; uvicorn `--proxy-headers` | Task brief, aleph |
| U5 | Agent framework | pydantic-ai; agents bind no model; one OpenRouter service resolves the model per role from an allowlist; a deterministic stub model, refused when `ENV=production` | 4.4, aleph |
| U6 | Migrations | Alembic, hand-numbered, forward-only (no `downgrade`), run by Fly `release_command` with retries | 6.5 |
| U7 | Soft delete | `deleted_at` on every User-owned row; repositories filter it by default; partial unique indexes include `WHERE deleted_at IS NULL` | 6.3 |
| U8 | Delete all my data | One service operation deletes the User row with `ON DELETE CASCADE`, including the audit log, inside a guarded transaction; then all sign-ins end | 6.3, ACC-7 |
| U9 | Quantities | Postgres `numeric` in metric units; exact conversion factors (1 lb = 0.45359237 kg, 1 in = 2.54 cm, 1 mi = 1.609344 km, 1 US fl oz = 29.5735295625 ml); rounding only in display | 6.2 |
| U10 | Dates | Local `date` plus optional local `time` on entries and plan items; "today" and week boundaries from the profile's time zone; system timestamps `timestamptz` UTC | 6.1 |
| U11 | Source | `source` enum (person, agent, device) plus `agent_id`, set by the service from the credential; write DTOs have no source field; an `interface` (web, agent, mcp) recorded in the audit log | 1.4, LOG-2 |
| U12 | Logfire | Request attributes dropped on every route; SQL instrumented without parameters; pydantic-ai traced with content, with image parts replaced by a "photo sent" marker before export | 8.2, AGT-6 |
| U13 | OpenAPI | `docs/openapi.json` committed; a unit test regenerates it and fails on drift; a second test checks that each agent tool names one API operation | 3.3 |
| U14 | Concurrent rules | Partial unique indexes: one current season per User, one day total per kind per day, one check-in per practice and period, one current outcome per plan item, one off day per date | 3.4 |
| U15 | Practice progress | Computed on read by domain code from entries, check-ins and practice target history; nothing derived is stored | 1.6 |
| U16 | Home Screen app | Manifest, icons, `viewport-fit=cover` and safe areas in R0; no service worker until Notifications | PLAT-2, NOTE-8 |
| U17 | Machines | One app machine kept running (`min_machines_running = 1`) so taps respond within NFR-2 | NFR-2, 7.5 |
| U18 | Integration tests | Fresh database per test, cloned from a migrated template database (aleph `conftest.py`) | 7.2 |
| U19 | Error shape | One error envelope `{error: {code, message, details}}`, a request ID, and 404 for anything not the User's | aleph |

## Follow-ups from C0 (several Users)

Documents that say Koach has one User, and need amending with the owner's
agreement: constitution 5.1 (and its "Why"), 5.2's "its User is deleted"
wording, 7.5's "a single User"; PRD section 2 non-goals ("multiple users"),
ACC-1, ACC-7, section 3 ("One person"); the brief's "Who it is for"; `CONTEXT.md`
User ("the one person who signs in"); README. There is no admin class (C2).

## Undo removed (approved 2026-10-24)

Undo is removed everywhere until it earns its place. In R1, agent-recorded rows
in the conversation offer Edit and Delete; deleting an entry that fulfils a plan
item makes it unrecorded (PLAN-5); a replaced day total is corrected by Edit.
A Change remains the record of an applied proposal; whether change history
stays is decided in the R2 TDD. Amend: constitution 2.3 (and 4.1's "correct or
undo"), `CONTEXT.md` Change and Change history, PRD AGT-2, AGT-4, AGT-5, AGT-8,
PROP-6, PROP-7, PLAN-10, PLAN-16, section 4 and open question 5.

## Follow-ups from C3 (Neon)

- Constitution 5.4, **approved** 2026-10-23: amended to name Neon as the
  database provider.
- C3b, **approved** 2026-10-23: no backups. Constitution 8.3 removed, and 6.3
  and 6.5 amended. PRD NFR-7 and the R0 row (backups, "a restore has been
  rehearsed") still need the matching change.

## Gaps and contradictions found so far

None of these edit `CONTEXT.md`, the constitution or the PRD. Each needs your call.

1. **Approved 2026-10-23: Sign-in.** **"Session" is an avoided term.** `CONTEXT.md` lists "session" under Avoid for
   Conversation, and uses it in "training session". A signed-in browser or Home
   Screen app needs a name. Proposal: **Sign-in**, "one browser or Home Screen
   app where the User is signed in". Code names: `sign_ins` table, `SignIn`.
2. **Approved 2026-10-23: Turn.** **"Turn" is not a defined term.** The conversation needs a unit: one message
   from the person, or one reply from the agent with its tool calls. Proposal:
   add **Turn** to `CONTEXT.md`.
3. **Approved 2026-10-23: as proposed.** **Exercise unit versus metric storage.** TRN-2 gives each exercise a unit (lb
   or kg); constitution 6.2 stores metric. Proposed reading: the exercise's unit
   is how its loads are entered and shown, and loads are stored in kg exactly.
   The profile's preferred units apply everywhere else.
4. **Approved 2026-10-23: Calorie aim, in the profile.** 4a approved: maintenance calories and the eating target are derived and shown in You from R1 (the display part of ACC-5 moves to R1; adopting stays R2). 4b approved: portions and meals also carry fibre, sugar, saturated fat and sodium (eight nutrients; FOOD-2 needs the matching change). 4c approved: no protein aim; protein is an ordinary practice with a hand-set target, and a protein practice joins Today's ring order after calories (steps, calories, protein, vegetables, water; first four that exist). UI-2 needs the matching change. **"Calorie aim" is not in `CONTEXT.md`.** ACC-3 puts it in the profile; the
   prototype calls it a calorie adjustment. Proposal: add it to the Profile
   definition.
5. **Approved 2026-10-24: A, as proposed.** **Planning on an off day in R1.** PLAN-1 allows a plan item on any date, but
   `CONTEXT.md` says nothing is planned on an off day. Proposed: R1 refuses to add
   a plan item to an off day and says why. Also unstated: whether the person can
   clear an off day by hand in R1. Proposed: yes, directly, because it removes
   nothing.
6. **Approved 2026-10-24: A, as proposed.** **Making a season current: R1 or R2?** SEA-1 (R1) says "make any season
   current"; SEA-10 (R2) lists other seasons "and lets the person make one
   current"; UI-7 (R1) shows other seasons. Proposed: R1 lists other seasons and
   can make one current; SEA-10 adds their goals and dates in full.
7. **Approved 2026-10-24: A, the session's own date.** **Which day a recorded session fulfils.** AGT-4 says "today's unrecorded
   planned workout"; constitution 4.1 says "that day". When the agent records
   yesterday's ride, does it mark yesterday's planned ride done? Proposed: the
   planned workout on the session's own date.
8. **Approved 2026-10-24: A, and every percentage load shows the estimated one-rep max it used.** 8a approved: a **Training max**, a per-exercise value the person sets, with an effective date; percentage loads use it when set, otherwise the estimated one-rep max, and show which. Needs a new `CONTEXT.md` term, amended Set target, and a constitution 1.6 clarification. (Editing one planned workout's load to an absolute value is already ordinary plan editing.) **Percentage loads anchor date.** TRN-7 says "the last 8 weeks" without saying
   from when. Proposed: the 8 weeks before the planned workout's date, or before
   today if that date is in the future.
9. **Moot 2026-10-24: undo removed everywhere (see below).** **Undoing a day-total replacement (AGT-5).** Undo restores the previous value,
   but the audit log is internal. Proposed: the tool call stores the value it
   replaced, so Undo does not read the audit log.
10. **Approved 2026-10-24: A.** No guarantee that Logfire traces are removed before they expire; the deletion confirmation and You say so. **Logfire retention and Delete all my data.** Model traces may hold
    conversation text (8.2), and deleting the User cannot remove them. Proposed:
    state Logfire's retention window next to the backup window in the deletion
    copy and in the backups ADR.
11. **Resolved 2026-10-24 by removing undo.** **Undo beyond plan items** (PRD open question 5, constitution 2.3 versus
    PROP-7). Flagged, not resolved; needed before R2.
12. **Approved 2026-10-24: A, follow `CONTEXT.md`.** **Prototype difference not in the PRD's list:** the prototype never lets
    planned rest share a date with a planned workout; `CONTEXT.md` and PLAN-7 say
    it can. The design follows `CONTEXT.md`.
