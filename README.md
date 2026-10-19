# koach

A comprehensive companion for your current health season: training, food, water,
movement, sleep, how you feel, and time with people, in one place. Choose a few
goals, decide how to practise them, plan the days, and record what actually happened.

Koach treats the plan as a helpful default, not a contract. It keeps plans and
reality distinct, never turns a missing record into a "no", and shows where every
number came from. It is a private, single-owner, phone-first app, designed so an
AI agent can operate it alongside you.

## Status

Prototype phase. The app is still the infrastructure bootstrap (a starter page
and health probes). The product is being shaped in a browser-local clickable
prototype with sample data, developed alongside the domain language in
[CONTEXT.md](CONTEXT.md). See the [product brief](docs/product/brief.md) and
[design direction](docs/product/design.md).

## Prototype

Open [`docs/product/koach-prototype.html`](docs/product/koach-prototype.html) in
a browser; it is a single self-contained file. Its source lives in `prototype/`.
After changing it, run `prototype/build.sh` (needs Node 22+ and pnpm) to
type-check and rebuild the HTML, and commit the rebuilt file with the change.

## Stack

FastAPI, async SQLAlchemy/Postgres, Alembic, and a React/TypeScript frontend under
the Python package, bootstrapped from `python-web` and influenced by aleph.

## Development

Requires Python 3.12+, uv, Node 22+, pnpm 11.21.0, just, and Docker for Postgres.
From this directory:

```sh
uv sync --dev --frozen
pnpm --dir src/koach/web/frontend install --frozen-lockfile
cp .env.example .env
docker compose up -d
uv run alembic upgrade head
just dev
```

React runs at http://localhost:5173 and proxies `/api`, `/healthz`, and `/readyz`
to FastAPI at http://localhost:8000. API docs are at http://localhost:8000/docs.
The sample database credentials are for the local Compose database.

```sh
just gate            # Formatting, lint, types, unit tests (both halves)
just gate-expensive  # Also build and verify production frontend serving
just build-fe        # Build the frontend for FastAPI to serve
```

## Container and Fly.io

```sh
docker build -t koach .
docker run --rm -p 8000:8000 -e DATABASE_URL koach
```

Set `DATABASE_URL` to a Postgres URL reachable from the container, using the
`postgresql+asyncpg://` scheme. One process serves the built React app and API on
port 8000. `/healthz` checks liveness; `/readyz` also checks the database.

Fly.io is the deployment target. No Fly app, database, secrets, or deployment
has been provisioned by this bootstrap. Authentication and access configuration
will be addressed before storing personal health data.

## Template provenance

Generated from `repos/templates/templates/python-web` and composed with
`frontend-react`, at template repository revision
`72a28b9be899c6ccd39f06f8482d55e460556acd`. Answers are recorded in the root and
frontend `.copier-answers.yml` files. Aleph influenced the nested frontend,
router → service → repository layering, async migrations, and single-container
production build. The earlier standalone frontend mock has been discarded.

See [architecture](docs/architecture.md) and [development](docs/development.md).
