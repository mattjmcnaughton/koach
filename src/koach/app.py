"""FastAPI application factory."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from koach.errors import install_error_handlers
from koach.logging import configure_logging
from koach.middleware import RequestIDMiddleware
from koach.routers import (
    access_requests,
    agent_mode,
    auth,
    conversation,
    entries,
    food,
    health,
    model_keys,
    profile,
    seasons,
)
from koach.services.conversation import shutdown_replies
from koach.telemetry import configure_telemetry
from koach.web.serve import mount_frontend


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    configure_logging()
    yield
    # Replies still running are saved as failed before the process goes (5.7).
    await shutdown_replies()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title="koach",
        description="Personal fitness coaching that adapts to real life",
        version="0.1.0",
        lifespan=lifespan,
    )

    install_error_handlers(app)
    app.add_middleware(RequestIDMiddleware)
    configure_telemetry(app)

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(access_requests.router)
    app.include_router(profile.router)
    app.include_router(model_keys.router)
    app.include_router(entries.router)
    app.include_router(agent_mode.router)
    app.include_router(conversation.router)
    app.include_router(food.router)
    app.include_router(seasons.router)

    # Mount frontend static files (only serves if dist/ exists)
    mount_frontend(app)

    return app


app = create_app()
