# Season-training acceptance evidence

The focused command for the complete synthetic v1 loop is:

```sh
docker compose up -d --wait postgres keycloak
DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/koach \
  just test-season-training-e2e
```

It builds the production frontend, uses real local Keycloak and PostgreSQL, runs
the focused backend assembly checks, and runs every retained browser journey on
desktop and mobile. Browser projects use `America/Los_Angeles`. Each invocation
owns and drops only its UUID-named databases, including failure paths.

| Criterion | Automated evidence |
| --------- | ------------------ |
| AC-01 | `seasons.spec.ts` creates/reloads the example goals and strategies; the restart scenario retains a goal. |
| AC-02 | `seasons.spec.ts` switches current seasons; `history-corrections.spec.ts` retains previous-season training. |
| AC-03 | `templates.spec.ts` and `schedule.spec.ts` retain the scheduled snapshot after template edits; `tests/integration/test_schedule_api.py::test_template_and_direct_schedule_round_trip_and_snapshot` checks both creation paths and the immutable snapshot. |
| AC-04 | `schedule.spec.ts` distinguishes workouts, rest, and open dates in non-UTC desktop/mobile projects; `tests/integration/test_schedule_api.py::test_today_uses_account_zone_and_keeps_previous_season_commitment` checks the account-local date and `tests/integration/test_schedule_conflicts_api.py::test_both_midnight_directions_exact_week_and_clock_advance_stay_unrecorded` checks both midnight directions and clock advance. |
| AC-05 | `recording.spec.ts` quick-completes without measurements; `history-corrections.spec.ts` shows unknown actual details; `tests/integration/test_recording_api.py::test_all_outcomes_preserve_plan_and_persist_only_explicit_actuals` checks persisted outcome rows. |
| AC-06 | `detailed-recording.spec.ts` records changed strength work beside immutable targets; History renders both. |
| AC-07 | `recording.spec.ts` records a skip without a session or schedule rewrite; History shows its reason once; `tests/integration/test_recording_api.py::test_all_outcomes_preserve_plan_and_persist_only_explicit_actuals` checks the skipped parameter. |
| AC-08 | `recording.spec.ts` records a replacement ride; History keeps the original plan and linked actual; `tests/integration/test_recording_api.py::test_all_outcomes_preserve_plan_and_persist_only_explicit_actuals` checks the replaced parameter. |
| AC-09 | `detailed-recording.spec.ts` keeps rest beside a walk and preserves two sessions on one date. |
| AC-10 | Schedule, detailed-recording, and History journeys cover an untouched plan, historical backfill, and distinct planned/performed dates; `tests/integration/test_schedule_api.py::test_today_uses_account_zone_and_keeps_previous_season_commitment` checks previous-season visibility and `tests/integration/test_schedule_conflicts_api.py::test_both_midnight_directions_exact_week_and_clock_advance_stay_unrecorded` asserts the past plan remains outcome-null with zero sessions. |
| AC-11 | Recording and correction journeys cover stable retries, failure rollback, cancellation, retained identity, and explicit discard acknowledgement. |
| AC-12 | `auth.spec.ts` uses real Keycloak owner/denied identities; the personal-route inventory pins every route; CSRF tests reject non-matching origins; the restart test stops one FastAPI process, launches another against the same database, then checks a separately migrated empty database. |

The backend suite retains real-Postgres migration, constraint, ownership, matrix,
rollback, and concurrency coverage. `just gate` remains the formatting, lint, type,
and unit gate. The demo video is a readable product walkthrough, not sole proof of
any criterion.

Automated evidence establishes implementation behavior only. The PRD's two-week
usefulness result is pending the [owner trial](owner-trial.md).
