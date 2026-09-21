# Plan: Season training database foundation

**Slug**: season-training-w2
**Gate command**: just gate
**Optimization target**: Correct persistence boundaries with the smallest explicit schema and DTO implementation; not optimizing for generic repositories, service transactions, authentication routes, or future document versions.

## Goal

Implement ticket 01-02's database foundation for Account, seasons, goals, templates, planned workouts, planned rest, and training sessions. The initial Alembic migration must enforce accepted account/season ownership and restrictive history preservation rules in PostgreSQL.

Add separate typed prescription and performance DTOs that preserve exact decimal strings and unknown measurements while enforcing the accepted v1 bounds and activity-specific shapes. Provide focused unit tests and isolated real-Postgres integration tests suitable for later workflow tickets.

## Acceptance criteria

1. A fresh PostgreSQL database upgrades to the seven-table domain schema, a repeated upgrade is harmless, and the migration has no data seeds — verified by `tests/integration/test_migrations.py`.
2. PostgreSQL rejects cross-account/season links, duplicate current seasons, duplicate plan/session links, invalid date ranges, and destructive referenced deletes — verified by `tests/integration/test_domain_models.py`.
3. PostgreSQL represents multiple plans/sessions per day, unplanned sessions, planned rest, goals with strategy but no workout link, and sessions without measurements — verified by `tests/integration/test_domain_models.py`.
4. Prescription and performance DTOs accept only their activity-compatible v1 shapes and exact bounds, reject unknown fields/versions/nonfinite or malformed decimal strings, normalize null measurements to omission, and preserve unknown actuals — verified by `tests/unit/test_training_documents.py`.
5. The repository gate passes and local PostgreSQL use remains Docker Compose based with a loopback-bindable configurable port and healthcheck — verified by `just gate` and the dedicated Compose PostgreSQL service on port 55433.

## Verification plan

- Commands to run: `DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:55433/koach_test uv run pytest tests/integration/test_migrations.py tests/integration/test_domain_models.py`; `just gate`.
- Surfaces to inspect: SQLAlchemy metadata, PostgreSQL catalogs/constraint behavior, serialized DTO output, and `docker-compose.yml`.
- Expected outputs: focused tests and gate pass; catalog contains exactly the documented domain tables/keys/indexes; invalid inserts raise PostgreSQL integrity errors; DTO dumps omit unknown/null measurements without inventing zeroes.

## Research

**Patterns to mirror**: `src/koach/db.py` and `alembic/env.py`; Aleph commit `9d4f29a4da96630d517522277d1db3330e770460` patterns in `src/aleph/models/base.py`, `tests/integration/conftest.py`, and `tests/integration/test_migrations.py`, trimmed to Koach's needs.
**External references**: accepted `docs/tdds/01-season-training.md`, `docs/prds/01-season-training.md`, and ticket `01-02` in `docs/tickets/01-season-training.md`.
**Domain notes**: every owned table has `(account_id, id)` uniqueness; composite foreign keys enforce ownership; training-session plan links additionally bind season; delete behavior is restrictive; JSON activity type is supplied by the owning row/request rather than duplicated inside the document.

## Environment readiness

- Gate command: `just gate` — dry-run: PASS (`just --list` exposes the documented backend/frontend checks; locked backend and frontend dependencies installed).
- Dev runtime: `.venv/bin/uvicorn koach.app:app --host 127.0.0.1 --port 8012` — boots: YES (application startup completed; sandbox socket policy prevented a local curl, so route behavior remains covered by the existing unit test).
- Database runtime: dedicated `koach-season-training-postgres-1` Compose service — ready on `127.0.0.1:55433`.
- Blockers: none.

## Implementation approach

### Step 1: Validate workout documents
- Write focused failing unit tests for each accepted shape, bound, normalization, and cross-shape rejection.
- Implement the minimum Pydantic types and activity-aware validation entry points, preserving decimal strings and excluding omitted measurements.
- Files: `src/koach/dtos/training.py`, `src/koach/dtos/__init__.py`, `tests/unit/test_training_documents.py`.
- Acceptance criteria advanced: 4.

### Step 2: Create the domain schema and migration
- Write failing catalog/model integration tests using a migrated template database cloned per test.
- Add the UUID/audit mixin and seven explicit SQLAlchemy models, register metadata, and create one hand-inspected initial migration with checks, composite ownership foreign keys, indexes, and restrictive deletes.
- Add only the database retarget/dispose helpers required by isolated integration tests.
- Files: `src/koach/models/base.py`, `src/koach/models/training.py`, `src/koach/models/__init__.py`, `src/koach/db.py`, `alembic/versions/*`, `tests/integration/conftest.py`, `tests/integration/test_migrations.py`, `tests/integration/test_domain_models.py`.
- Acceptance criteria advanced: 1, 2, 3.

### Step 3: Compose configuration and developer contract
- Make the existing PostgreSQL Compose service bind to loopback on an environment-configurable port and add a healthcheck without adding a second runtime path.
- Document the integration-test database URL and command.
- Files: `docker-compose.yml`, `.env.example`, `docs/development.md`.
- Acceptance criteria advanced: 5.

### Final step: Validation and verification
- Run `just gate`.
- Run focused migration and domain-model tests against the dedicated real PostgreSQL service.
- Confirm every acceptance criterion and record exact results in `diary.md`.
