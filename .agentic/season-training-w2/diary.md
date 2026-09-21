# Diary: Season training database foundation

**Slug**: season-training-w2
**Started**: 2026-09-21
**Checkpoints**: yes
**TDD**: yes
**Current step**: done

---

## Step 1: Validate workout documents
**Status**: completed
**Commit**: checkpoint commit for this entry
**Files**: `src/koach/dtos/training.py`, `src/koach/dtos/__init__.py`, `tests/unit/test_training_documents.py`
**What**: Added separate closed prescription/performance DTOs, activity-aware validators, exact decimal-string validation, collection limits, and storage dumps that omit null measurements. Recorded a collection-error RED followed by 41 focused passing tests and the full gate.
**Why**: Keep validation independent from persistence, reject coercion at JSON boundaries, and make unknown measurements explicit.
**Deviations**: none

## Step 2: Create the domain schema and migration
**Status**: completed
**Commit**: checkpoint commit for this entry
**Files**: `src/koach/models/base.py`, `src/koach/models/training.py`, `src/koach/models/__init__.py`, `src/koach/db.py`, `alembic/versions/1829c3fa2448_create_season_training_domain.py`, `tests/integration/conftest.py`, `tests/integration/test_migrations.py`, `tests/integration/test_domain_models.py`, `.github/workflows/ci.yml`
**What**: Added the seven-table SQLAlchemy model and reversible initial migration, all accepted ownership-scoped foreign keys/checks/indexes, minimal database retargeting, opt-in per-test database clones, and CI Compose startup. The first real-Postgres RED found the absent schema; the GREEN run passed 7 focused tests, followed by the full gate.
**Why**: Put ownership and history-preservation invariants at the database boundary while keeping non-database integration tests independent of Postgres.
**Deviations**: none

## Step 3: Compose configuration and developer contract
**Status**: completed
**Commit**: checkpoint commit for this entry
**Files**: `docker-compose.yml`, `.env.example`, `docs/development.md`, `.github/workflows/ci.yml`, `tests/integration/conftest.py`, `tests/integration/test_migrations.py`
**What**: Added a loopback-only configurable PostgreSQL port and healthcheck, documented the migration/integration workflow, started Compose in CI before integration checks, and added Alembic metadata-drift verification. `docker compose config`, the metadata check, and the complete built-frontend plus PostgreSQL integration suite passed.
**Why**: Keep one Compose-based dependency workflow for development and CI.
**Deviations**: none

## Final step: Validation and verification
**Status**: completed
**Commit**: validation record commit
**Files**: `.agentic/season-training-w2/diary.md`
**What**: `just gate` passed with 44 backend unit tests and 2 frontend tests. `DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:55433/koach_test just test-integration` built the frontend and passed all 8 integration tests. The focused database suite passed 7 tests, including migration repetition/reversal and metadata parity. `POSTGRES_PORT=55433 docker compose config`, Ruff, and ty also passed.
**Why**: Confirm every acceptance criterion on the committed implementation.
**Deviations**: none
