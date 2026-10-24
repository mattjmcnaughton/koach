# koach

A comprehensive companion for your current health season: training, food, water,
movement, sleep, how you feel, and time with people, in one place.

A health season is a phase of life organized around a few goals. Each goal has
practices, with optional practice targets. Plans are plan items, each with an
honest outcome, and one log holds every entry of what actually happened. An agent,
Koach's own or one you connect through the MCP server, records what you ask it to
and proposes everything else as a suggestion that only you can apply.

Koach is for a few people, each with their own private data; only addresses on a
sign-up allowlist can join. It is phone-first, installs to your phone as a Home
Screen app, and keeps your data private and server-side.

## Status

The product is defined: a [product brief](docs/product/brief.md), an
[MVP PRD](docs/product/prd.md), a [constitution](docs/constitution.md), and a
clickable prototype. The app itself is still the FastAPI/React bootstrap: a
starter page and health probes.

## Documents

- [Product brief](docs/product/brief.md): what Koach is and where it is going.
- [MVP PRD](docs/product/prd.md): scope and requirements for the first version.
- [Constitution](docs/constitution.md): agreed product and engineering principles.
- [CONTEXT.md](CONTEXT.md): the ubiquitous language; use its terms exactly.
- [Design direction](docs/product/design.md): how Koach should look and feel.
- [Architecture](docs/architecture.md) and [development](docs/development.md).

## Prototype

Open [`docs/product/koach-prototype.html`](docs/product/koach-prototype.html) in
a browser; it is a single self-contained file with sample data that stays in the
browser. Its source lives in `prototype/`. After changing it, run
`prototype/build.sh` (needs Node 22+ and pnpm) to type-check and rebuild the HTML,
and commit the rebuilt file with the change.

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
has been provisioned yet. Every interface will be authenticated before personal
health data is stored (constitution 5.2).

## Template provenance

Generated from `repos/templates/templates/python-web` and composed with
`frontend-react`, at template repository revision
`72a28b9be899c6ccd39f06f8482d55e460556acd`. Answers are recorded in the root and
frontend `.copier-answers.yml` files. Aleph influenced the nested frontend,
router → service → repository layering, async migrations, and single-container
production build. The earlier standalone frontend mock has been discarded.
