FROM node:22-bookworm-slim AS frontend-build
WORKDIR /app/src/koach/web/frontend
RUN npm install --global pnpm@11.21.0
COPY src/koach/web/frontend/package.json src/koach/web/frontend/pnpm-lock.yaml src/koach/web/frontend/pnpm-workspace.yaml src/koach/web/frontend/.npmrc ./
RUN pnpm install --frozen-lockfile
COPY src/koach/web/frontend ./
RUN pnpm run build

FROM python:3.12-slim AS backend-build
COPY --from=ghcr.io/astral-sh/uv:0.12.3 /uv /usr/local/bin/uv
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --no-dev --frozen --no-install-project
COPY alembic.ini ./
COPY alembic ./alembic
COPY src ./src
COPY --from=frontend-build /app/src/koach/web/frontend/dist ./src/koach/web/frontend/dist
RUN uv sync --no-dev --frozen

FROM python:3.12-slim AS production
LABEL org.opencontainers.image.title="koach"
RUN groupadd --gid 1000 app && useradd --uid 1000 --gid 1000 --create-home app
WORKDIR /app
COPY --from=backend-build --chown=app:app /app /app
ENV PATH="/app/.venv/bin:${PATH}"
USER app
EXPOSE 8000
CMD ["uvicorn", "koach.app:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
