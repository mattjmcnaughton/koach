from fastapi.routing import APIRoute

from koach.app import create_app
from koach.dependencies import get_current_account
from koach.routers import accounts, schedule, seasons, templates

PERSONAL_ROUTES = {
    ("GET", "/api/v1/account"),
    ("PATCH", "/api/v1/account"),
    ("GET", "/api/v1/seasons"),
    ("POST", "/api/v1/seasons"),
    ("GET", "/api/v1/seasons/current"),
    ("GET", "/api/v1/seasons/{season_id}"),
    ("PATCH", "/api/v1/seasons/{season_id}"),
    ("POST", "/api/v1/seasons/{season_id}/select-current"),
    ("POST", "/api/v1/seasons/{season_id}/goals"),
    ("PATCH", "/api/v1/seasons/{season_id}/goals/{goal_id}"),
    ("GET", "/api/v1/templates"),
    ("POST", "/api/v1/templates"),
    ("GET", "/api/v1/templates/{template_id}"),
    ("PATCH", "/api/v1/templates/{template_id}"),
    ("POST", "/api/v1/templates/{template_id}/archive"),
    ("POST", "/api/v1/schedule/workouts"),
    ("POST", "/api/v1/schedule/workouts/{plan_id}/record"),
    ("PATCH", "/api/v1/schedule/workouts/{plan_id}/record"),
    ("DELETE", "/api/v1/schedule/workouts/{plan_id}"),
    ("POST", "/api/v1/schedule/rest"),
    ("DELETE", "/api/v1/schedule/rest/{rest_id}"),
    ("POST", "/api/v1/training/sessions"),
    ("PATCH", "/api/v1/training/sessions/{session_id}"),
    ("GET", "/api/v1/today"),
    ("GET", "/api/v1/week"),
    ("GET", "/api/v1/history"),
}


def protected_routes() -> set[tuple[str, str]]:
    protected: set[tuple[str, str]] = set()
    for route in (
        *accounts.router.routes,
        *seasons.router.routes,
        *templates.router.routes,
        *schedule.router.routes,
    ):
        if not isinstance(route, APIRoute):
            continue
        dependencies = [*route.dependant.dependencies]
        while dependencies:
            dependency = dependencies.pop()
            if dependency.call is get_current_account:
                protected.update(
                    (method, route.path) for method in (route.methods or set())
                )
                break
            dependencies.extend(dependency.dependencies)
    return protected


def test_personal_route_inventory_is_explicit_and_authenticated() -> None:
    app = create_app()
    schema = app.openapi()
    implemented = {
        (method.upper(), path)
        for path, operations in schema["paths"].items()
        if path.startswith("/api/v1/") and path != "/api/v1/auth/session"
        for method in operations
    }

    assert implemented == PERSONAL_ROUTES
    assert protected_routes() == PERSONAL_ROUTES
