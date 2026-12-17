"""FastAPI application factory."""

import asyncio
import contextlib
from contextlib import asynccontextmanager

from fastapi import FastAPI

from koach.dependencies import get_sessions
from koach.errors import install_error_handlers
from koach.logging import configure_logging
from koach.mcp import LazyMCP, MountMCP
from koach.middleware import NoFramingMiddleware, RequestIDMiddleware
from koach.routers import (
    access_requests,
    agent_instructions,
    agent_mode,
    agent_skills,
    api_keys,
    auth,
    calorie_target,
    conversation,
    entries,
    food,
    goals,
    health,
    live_workouts,
    model_keys,
    oauth,
    oauth_requests,
    off_days,
    offers,
    places,
    plans,
    profile,
    programs,
    progress,
    progression_rules,
    reflections,
    reminders,
    reports,
    seasons,
    series,
    templates,
    training,
    training_maxes,
    weather,
    weekly_review,
)
from koach.services import reminders as reminders_service
from koach.services import suggestion_runs, usual_meal_runs
from koach.services.conversation import shutdown_replies
from koach.telemetry import configure_telemetry
from koach.web.serve import mount_frontend


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    configure_logging()
    # Suggestion runs left waiting by the last process start now (TDD R2 7).
    sessions = app.dependency_overrides.get(get_sessions, get_sessions)()
    suggestion_runs.kick_all(sessions)
    # Reminders tick every 5 minutes in each process (T79, ADR 0014's pattern).
    ticking = asyncio.create_task(reminders_service.run(sessions))
    # The weekly usual meal scan, Monday 05:30 in each person's time zone.
    scanning = asyncio.create_task(usual_meal_runs.run(sessions))
    try:
        async with app.state.mcp.serving():
            yield
            # Replies still running are saved as failed before the process goes (5.7).
            await shutdown_replies()
    finally:
        for task in (ticking, scanning):
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title="koach",
        description="Personal fitness coaching that adapts to real life",
        version="0.1.0",
        lifespan=lifespan,
    )

    install_error_handlers(app)
    # MCP at /mcp, dispatched before routing so the SPA never answers it (8a).
    # Added before RequestIDMiddleware, so that one wraps it: MCP writes carry
    # a request ID in the audit log. Sessions follow the routes' dependency.
    app.state.mcp = LazyMCP(
        lambda: app.dependency_overrides.get(get_sessions, get_sessions)()
    )
    app.add_middleware(MountMCP, mcp=app.state.mcp)
    app.add_middleware(NoFramingMiddleware)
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
    app.include_router(conversation.conversations_router)
    app.include_router(food.router)
    app.include_router(seasons.router)
    app.include_router(api_keys.router)
    app.include_router(progress.router)
    app.include_router(weekly_review.router)
    app.include_router(series.router)
    app.include_router(agent_instructions.router)
    app.include_router(agent_skills.router)
    app.include_router(goals.router)
    # Before training: its `/training-sessions/{entry_id}` would match first.
    app.include_router(live_workouts.router)
    app.include_router(training.router)
    app.include_router(templates.router)
    app.include_router(plans.router)
    app.include_router(calorie_target.router)
    app.include_router(off_days.router)
    app.include_router(training_maxes.router)
    app.include_router(offers.router)
    # OAuth for hosted apps (R3 TDD 5): protocol routes, then the consent API.
    app.include_router(oauth.router)
    app.include_router(oauth_requests.router)
    app.include_router(reflections.router)
    app.include_router(programs.router)
    app.include_router(progression_rules.router)
    # Home city and the forecast (R4 TDD 6).
    app.include_router(places.router)
    app.include_router(weather.router)
    # Reminders over Web Push (T79).
    app.include_router(reminders.router)
    # Report: the person's notes about Koach (issue #34, ADR 0022).
    app.include_router(reports.router)

    # Mount frontend static files (only serves if dist/ exists)
    mount_frontend(app)

    return app


app = create_app()
