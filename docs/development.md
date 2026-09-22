# Development

Follow the root [README](../README.md) for setup, checks, and local servers.

## Database changes

Define SQLAlchemy models using `koach.db.Base`, and import each model from
`koach.models` so Alembic sees its metadata. Generate and inspect migrations:

```sh
uv run alembic revision --autogenerate -m "describe the change"
uv run alembic upgrade head
```

Commit migration files and inspect generated constraints before applying them.

The local PostgreSQL dependency runs through Docker Compose and binds only to
loopback. Keycloak also runs through Compose at `127.0.0.1:18081`. Start both,
migrate the database, and run the app with:

```sh
just auth-deps-up
uv run alembic upgrade head
just dev
```

Open `http://127.0.0.1:5173` (use this exact loopback host so the OIDC state
cookie and callback host match). The synthetic local owner is `owner` /
`owner-dev`; `denied` / `denied-dev` is an intentionally unauthorized fixture.
Registration and password grants are disabled. These checked-in credentials are
only for the local development realm.

The Vite server proxies `/api`, `/auth`, and health probes to FastAPI. `just dev`
sets the callback to `http://127.0.0.1:5173/auth/callback`; built FastAPI and the
browser tests use the exact registered `http://127.0.0.1:8000/auth/callback`.
Hosted provider and deployment configuration remain deferred until after v1.
Uvicorn access logs are disabled because callback URLs contain short-lived OIDC
codes and state; application logs must not record tokens, claims, or provider errors.

Integration tests require a disposable local PostgreSQL server whose configured
user can create databases, plus the local Keycloak provider. The fixtures migrate
one template database per worker and clone it for each test; they never use or drop
the database named in `DATABASE_URL` itself. Run them against both Compose
dependencies with:

```sh
docker compose up -d --wait postgres keycloak
export DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/koach
just test-integration
```

Focused private-access verification uses the same real dependencies:

```sh
just test-auth-integration
just test-auth-e2e
```

The season-management slice has focused real-Postgres API and production-browser
checks. With the dependencies running, use an explicit database override when the
Compose service is not on the ordinary port:

```sh
DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:55433/koach_test \
  uv run pytest tests/integration/test_seasons_api.py
DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:55433/koach_test \
  KOACH_SCREENSHOT_DIR=/tmp/koach-w4-screenshots just test-seasons-e2e
```

The browser journey uses only the checked-in synthetic owner. It creates the
example 2026 Q3 goals, switches current seasons, reloads prior-season detail, and
captures desktop/mobile screenshots when `KOACH_SCREENSHOT_DIR` is set.

Reusable templates have the same focused API and production-browser coverage:

```sh
DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:55433/koach_test \
  uv run pytest tests/integration/test_templates_api.py
DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:55433/koach_test \
  KOACH_SCREENSHOT_DIR=/tmp/koach-w5-screenshots just test-templates-e2e
```

The template runner gives each desktop/mobile project a disposable database and
also retains the season and private-access browser regressions. It preserves the
shared PostgreSQL and Keycloak services.

Schedule planning adds focused strict-boundary, real-Postgres transaction/race,
frontend, and production-browser coverage:

```sh
DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:55433/koach_test \
  uv run pytest tests/integration/test_schedule_api.py \
    tests/integration/test_schedule_conflicts_api.py
DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:55433/koach_test \
  KOACH_SCREENSHOT_DIR=/tmp/koach-w6-screenshots just test-schedule-e2e
```

The schedule runner rejects externally managed browser URLs before creating a
database. It runs retained auth, season, and template regressions together, then the
self-provisioning schedule journey separately; every desktop/mobile invocation gets
its own disposable database. Playwright uses `America/Los_Angeles` so date-only
assertions run outside UTC. Each database is dropped without stopping shared services.

Quick planned-workout recording has focused transaction and production-browser
coverage. The browser journey records completed, partial, skipped, and replaced
outcomes, commits a save whose response is deliberately withheld, retries the exact
stable session UUID and payload, and cancels a fifth draft without mutation:

```sh
DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:55433/koach_test \
  uv run pytest tests/integration/test_recording_api.py
DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:55433/koach_test \
  KOACH_SCREENSHOT_DIR=/tmp/koach-w7-screenshots just test-recording-e2e
```

The recording runner first retains the authentication, season, and template
journeys together, then the schedule journey, then recording. Each suite/project
combination receives a disposable database; desktop and mobile use real Keycloak,
the production frontend, and `America/Los_Angeles`. Shared services and volumes are
preserved, and every disposable database is dropped after its invocation.

Detailed planned actuals and unplanned training add focused transaction and browser
coverage while retaining every earlier journey:

```sh
DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:55433/koach_test \
  uv run pytest tests/integration/test_detailed_recording_api.py \
    tests/integration/test_recording_api.py
DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:55433/koach_test \
  KOACH_SCREENSHOT_DIR=/tmp/koach-w8-screenshots just test-detailed-recording-e2e
```

The W8 journey records partial strength with actual sets beside immutable targets,
two independent sessions on one date, a walk without removing planned rest, and a
cardio backfill into an explicitly chosen previous season. It withholds one committed
unplanned response and retries the identical UUID/body. Retained auth, season,
template, schedule, and quick-recording specs run in separate disposable databases
for desktop and mobile; shared services and volumes remain untouched.

History and safe correction add a focused real-Postgres contract plus a production
browser journey while retaining every earlier suite:

```sh
DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:55433/koach_test \
  uv run pytest tests/unit/test_recording_dtos.py \
    tests/integration/test_history_corrections_api.py
DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:55433/koach_test \
  KOACH_SCREENSHOT_DIR=/tmp/koach-w9-screenshots just test-history-e2e
```

The W9 runner gives desktop and mobile separate disposable databases for retained
auth/season/template, schedule, quick-recording, detailed-recording, and History
journeys. The final journey signs into real Keycloak through the production
FastAPI-served frontend and checks cross-season order/no-duplication, immutable
targets beside raw actual decimals, correction cancel/failure/retry, retained
identities, explicit discard acknowledgement, keyboard focus, and responsive
overflow. The runner rejects an external base URL and only drops databases it
created; shared PostgreSQL and Keycloak remain running.

## Complete season-training verification

The assembled product command builds the production frontend; runs the focused
CSRF, personal-route, distinct-process restart, schedule snapshot/local-date,
outcome-matrix, and midnight-boundary checks; then retains every earlier real-Keycloak
browser journey on desktop and mobile:

```sh
docker compose up -d --wait postgres keycloak
DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/koach \
  just test-season-training-e2e
```

Each browser project and restart/fresh-negative scenario owns a UUID-named database
and drops it on success or failure. The command rejects `BASE_URL`, uses the
production frontend served by managed FastAPI processes, and runs browser dates in
`America/Los_Angeles`. It does not stop Compose services or remove their volumes.
See [season-training evidence](season-training-evidence.md) for the AC-01–AC-12 map.

The demo recorder follows the same real-provider boundary with one disposable
database. Rehearse quickly without producing the final reviewed artifact:

```sh
DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/koach \
  KOACH_DEMO_OUTPUT_DIR=/tmp/koach-demo-rehearsal \
  just rehearse-season-training-demo
```

After review fixes are complete and the branch SHA is frozen, record the paced
1440×900 walkthrough (about two minutes) by choosing an artifact directory:

```sh
DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/koach \
  KOACH_DEMO_OUTPUT_DIR=/absolute/path/to/reviewed-demo \
  just record-season-training-demo
```

Playwright closes the browser context to finalize WebM and also saves representative
Today and History PNGs. The synthetic demo signs into actual Keycloak and uses only
the real API; it is illustrative evidence, not a substitute for the acceptance suite.

The browser suite builds the frontend, serves it through FastAPI, signs the owner
and denied fixture into real Keycloak, verifies time-zone failure/persistence,
reloads `/account` directly, and checks 204 logout behavior. Browser traces,
videos, reports, and any saved auth state are ignored.

## Checks

`just gate` checks formatting, lint, types, and unit tests in both halves.
`just gate-expensive` also runs the full integration suite, including production
frontend serving and real-provider flows. Start PostgreSQL and Keycloak before
running it; `just gate` needs neither live dependency.
Readiness behavior is unit tested with available/unavailable database sessions.
The initial domain migration, constraints, account access, season transactions,
schedule races, first-save outcome/session matrix, coherent History reads, and
transactional correction matrices have real-Postgres integration coverage. The
focused auth, season, template, schedule, recording, detailed actual, and History
browser suites exercise the real local provider.

Backend tests live in `tests/`; frontend tests are colocated in `src/`.
The generated `routeTree.gen.ts` is ignored and regenerated by Vite, including
when running frontend type checks from a fresh checkout.
