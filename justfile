fe_dir := "src/koach/web/frontend"

# Check formatting (backend + frontend)
fmt: fmt-be fmt-fe

# Check backend formatting
fmt-be:
    uv run ruff format --check .

# Check frontend formatting
fmt-fe:
    cd {{fe_dir}} && pnpm run fmt

# Fix formatting (backend + frontend)
fmt-fix: fmt-fix-be fmt-fix-fe

# Fix backend formatting
fmt-fix-be:
    uv run ruff format .

# Fix frontend formatting
fmt-fix-fe:
    cd {{fe_dir}} && pnpm run fmt-fix

# Check linting (backend + frontend)
lint: lint-be lint-fe

# Check backend linting
lint-be:
    uv run ruff check .

# Check frontend linting
lint-fe:
    cd {{fe_dir}} && pnpm run lint

# Fix linting (backend + frontend)
lint-fix: lint-fix-be lint-fix-fe

# Fix backend linting
lint-fix-be:
    uv run ruff check --fix .

# Fix frontend linting
lint-fix-fe:
    cd {{fe_dir}} && pnpm run lint-fix

# Run type checker (backend + frontend)
typecheck: typecheck-be typecheck-fe

# Run backend type checker
typecheck-be:
    uv run ty check

# Run frontend type checker
typecheck-fe:
    cd {{fe_dir}} && pnpm run typecheck

# Run all tests
test-all: test-unit test-integration

# Run unit tests (backend + frontend)
test-unit: test-unit-be test-unit-fe

# Run backend unit tests
test-unit-be:
    uv run pytest tests/unit

# Run frontend unit tests
test-unit-fe:
    cd {{fe_dir}} && pnpm run test

# Run integration tests
test-integration: build-fe
    uv run pytest tests/integration

# Start local Postgres and Keycloak for application development
auth-deps-up:
    docker compose up -d --wait postgres keycloak

# Run the focused real-Postgres and real-Keycloak auth integration checks
test-auth-integration:
    uv run pytest tests/integration/test_auth_api.py

# Run real owner/denied browser login against built FastAPI + local Keycloak
test-auth-e2e:
    cd {{fe_dir}} && pnpm run build && pnpm exec playwright test tests/e2e/auth.spec.ts

# Run the focused season journey plus its existing authentication regression
test-seasons-e2e:
    cd {{fe_dir}} && pnpm run build
    uv run python -m tests.e2e.run_seasons

# Run the template journey plus authentication and season regressions
test-templates-e2e:
    cd {{fe_dir}} && pnpm run build
    uv run python -m tests.e2e.run_templates

# Run the schedule journey plus authentication, season, and template regressions
test-schedule-e2e:
    cd {{fe_dir}} && pnpm run build
    uv run python -m tests.e2e.run_schedule

# Run quick recording plus retained authentication, season, template, and schedule journeys
test-recording-e2e:
    cd {{fe_dir}} && pnpm run build
    uv run python -m tests.e2e.run_recording

# Run detailed recording plus all retained authentication, season, template, schedule, and quick recording journeys
test-detailed-recording-e2e:
    cd {{fe_dir}} && pnpm run build
    uv run python -m tests.e2e.run_detailed_recording

# Run History/corrections plus all retained browser journeys
test-history-e2e:
    cd {{fe_dir}} && pnpm run build
    uv run python -m tests.e2e.run_history

# Run the assembled AC-01 through AC-12 product verification
test-season-training-e2e:
    cd {{fe_dir}} && pnpm run build
    uv run python -m tests.e2e.run_season_training

# Rehearse the real-Keycloak demo quickly; use run_demo directly for final pacing
rehearse-season-training-demo:
    cd {{fe_dir}} && pnpm run build
    KOACH_DEMO_PAUSE_MS=50 uv run python -m tests.e2e.run_demo

# Record the paced demo (set KOACH_DEMO_OUTPUT_DIR for the canonical artifact)
record-season-training-demo:
    cd {{fe_dir}} && pnpm run build
    uv run python -m tests.e2e.run_demo

# Fast pre-push check (backend + frontend)
gate: gate-be gate-fe

# Backend gate
gate-be: fmt-be lint-be typecheck-be test-unit-be

# Frontend gate
gate-fe: fmt-fe lint-fe typecheck-fe test-unit-fe

# Full check
gate-expensive: gate test-integration

# Start backend dev server
dev-be:
    uv run uvicorn koach.app:app --reload --no-access-log

# Start frontend dev server
dev-fe:
    cd {{fe_dir}} && pnpm run dev --host 127.0.0.1

# Start both dev servers
dev:
    #!/usr/bin/env bash
    export OIDC_CALLBACK_URL="${OIDC_CALLBACK_URL:-http://127.0.0.1:5173/auth/callback}"
    just dev-be &
    just dev-fe &
    wait

# Build the production frontend
build-fe:
    cd {{fe_dir}} && pnpm run build
