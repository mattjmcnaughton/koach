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
| AC-03 | `templates.spec.ts` and `schedule.spec.ts` retain the scheduled snapshot after template edits. |
| AC-04 | `schedule.spec.ts` distinguishes workouts, rest, and open dates in non-UTC desktop/mobile projects; controlled-clock backend tests cover the date edge. |
| AC-05 | `recording.spec.ts` quick-completes without measurements; `history-corrections.spec.ts` shows unknown actual details. |
| AC-06 | `detailed-recording.spec.ts` records changed strength work beside immutable targets; History renders both. |
| AC-07 | `recording.spec.ts` records a skip without a session or schedule rewrite; History shows its reason once. |
| AC-08 | `recording.spec.ts` records a replacement ride; History keeps the original plan and linked actual. |
| AC-09 | `detailed-recording.spec.ts` keeps rest beside a walk and preserves two sessions on one date. |
| AC-10 | Schedule, detailed-recording, and History journeys cover an untouched plan, historical backfill, and distinct planned/performed dates. |
| AC-11 | Recording and correction journeys cover stable retries, failure rollback, cancellation, retained identity, and explicit discard acknowledgement. |
| AC-12 | `auth.spec.ts` uses real Keycloak owner/denied identities; the personal-route inventory pins every route; CSRF tests reject non-matching origins; the restart test stops one FastAPI process, launches another against the same database, then checks a separately migrated empty database. |

The backend suite retains real-Postgres migration, constraint, ownership, matrix,
rollback, and concurrency coverage. `just gate` remains the formatting, lint, type,
and unit gate. The demo video is a readable product walkthrough, not sole proof of
any criterion.

Automated evidence establishes implementation behavior only. The PRD's two-week
usefulness result is pending the [owner trial](owner-trial.md).
