# CLAUDE.md

A comprehensive companion for your current health season.

Read [docs/constitution.md](docs/constitution.md) for the agreed product and
engineering principles before planning, implementation, or review.

Python web application using FastAPI, uvicorn, uv, ruff, ty, and pytest. Frontend lives in `src/koach/web/frontend/`.

## Quick Reference

| Command | Purpose |
| ------- | ------- |
| `just fmt` | Check formatting (backend + frontend) |
| `just fmt-fix` | Fix formatting (backend + frontend) |
| `just lint` | Check linting (backend + frontend) |
| `just lint-fix` | Fix linting (backend + frontend) |
| `just typecheck` | Run type checker (backend + frontend) |
| `just test-unit` | Run unit tests (backend + frontend) |
| `just test-integration` | Run integration tests |
| `just test-all` | Run all tests |
| `just gate` | Fast pre-push check (fmt + lint + typecheck + test-unit) |
| `just gate-expensive` | Full check (gate + production frontend integration) |
| `just dev` | Start backend and frontend dev servers |
| `just dev-be` | Start backend dev server only |
| `just dev-fe` | Start frontend dev server only |

All formatting, linting, typecheck, test-unit, and gate targets have `-be` and `-fe` variants (e.g. `just fmt-be`, `just fmt-fe`).

## Project Structure

```
src/koach/
  app.py                    # FastAPI app factory
  config.py                 # Pydantic-settings based config
  logging.py                # structlog setup
  routers/                  # HTTP endpoint definitions
    health.py               # /healthz, /readyz
  services/                 # Business logic
  dtos/                     # Pydantic request/response models
  web/                      # Frontend integration
    serve.py                # Static file serving for production
    frontend/               # Frontend application (composed from frontend-react)
  db.py                     # Async engine/session setup
  models/                   # SQLAlchemy models
  repositories/             # Data access layer
tests/
  unit/                     # Unit tests
  integration/              # Integration tests
  e2e/                      # End-to-end tests
```

## Key Conventions

- Source code lives in `src/koach/` (src layout).
- **Layering:** routers -> services -> repositories.
- **DTOs** are Pydantic models for API I/O, always separate from DB models.
- **Frontend** is composed from frontend-react into `src/koach/web/frontend/` using the `frontend-react` template.
- Tests are organized by type in `tests/unit/`, `tests/integration/`, `tests/e2e/`.
- Use `@pytest.mark.external` for tests that hit external services.
- After changing a route, run `just gen-api` and commit `docs/openapi.json` and
  `src/koach/web/frontend/src/lib/api.gen.ts`.
- Backend tooling is configured in `pyproject.toml`; frontend tooling lives in its package.
- Backend: `just dev-be`. Frontend: `just dev-fe`. Both: `just dev`.

## More Information

- `docs/architecture.md` — read before adding new modules or changing project structure
- `docs/development.md` — read for environment setup, debugging, or common tasks
- `docs/api.md` — API endpoint reference
- `docs/technical/box-operations.md` — read before changing deployment, the
  database roles, or a migration that production must run
