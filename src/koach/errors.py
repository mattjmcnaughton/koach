"""The one error envelope every failure is returned in (U19).

Every error response is ``{"error": {"code", "message", "details"}}`` with the
request's ``X-Request-ID``. Services raise :class:`AppError` subclasses; a row that
is absent and a row that belongs to another User both raise :class:`NotFoundError`,
so a response never reveals that another User's identifier exists.
"""

from collections.abc import Mapping
from http import HTTPStatus
from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException

from koach.middleware import REQUEST_ID_HEADER
from koach.repositories.base import ConflictError

log = structlog.get_logger()


class ErrorDetail(BaseModel):
    """One problem with the request, such as a field that failed validation."""

    field: str | None
    problem: str


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[ErrorDetail]


class ErrorEnvelope(BaseModel):
    """The body of every error response."""

    error: ErrorBody


class AppError(Exception):
    """A refusal a service raises; rendered as the error envelope."""

    status_code = 400
    code = "bad_request"

    def __init__(self, message: str, details: list[ErrorDetail] | None = None):
        super().__init__(message)
        self.message = message
        self.details = details or []


class InvalidFieldError(AppError):
    """One field the service refused, with what is wrong with it."""

    status_code = 422
    code = "validation_failed"

    def __init__(self, field: str, problem: str) -> None:
        super().__init__(
            "The request is not valid.", [ErrorDetail(field=field, problem=problem)]
        )


class NotFoundError(AppError):
    """Absent, or not the current User's: the two are never told apart."""

    status_code = 404
    code = "not_found"

    def __init__(self, message: str = "Not found."):
        super().__init__(message)


def _respond(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    details: list[ErrorDetail] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    body = ErrorEnvelope(
        error=ErrorBody(code=code, message=message, details=details or [])
    )
    # The 500 handler runs outside the middleware stack, so set the header here.
    request_id = getattr(request.state, "request_id", None)
    headers = {
        **(headers or {}),
        **({REQUEST_ID_HEADER: request_id} if request_id else {}),
    }
    return JSONResponse(body.model_dump(), status_code=status_code, headers=headers)


async def _app_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AppError)
    return _respond(request, exc.status_code, exc.code, exc.message, exc.details)


async def _conflict(request: Request, exc: Exception) -> JSONResponse:
    # The repository's message names no stored values, but keep a fixed one anyway.
    return _respond(
        request, 409, "conflict", "This conflicts with what is already saved."
    )


async def _http_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, HTTPException)
    phrase = HTTPStatus(exc.status_code).phrase
    message = exc.detail if isinstance(exc.detail, str) else phrase
    return _respond(
        request,
        exc.status_code,
        phrase.lower().replace(" ", "_").replace("-", "_"),
        message,
        headers=exc.headers,
    )


async def _validation_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    # Only the location and Pydantic's message: never the input, which can hold
    # health data (constitution 5.6) or secrets.
    details = [
        ErrorDetail(field=".".join(str(part) for part in e["loc"]), problem=e["msg"])
        for e in exc.errors()
    ]
    return _respond(
        request, 422, "validation_failed", "The request is not valid.", details
    )


async def _unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    log.exception("unhandled_error", path=request.url.path)
    return _respond(request, 500, "internal_error", "Something went wrong.")


def _openapi_with_envelope(app: FastAPI):
    """Document the envelope as every operation's error response."""
    generate = app.openapi

    def openapi() -> dict[str, Any]:
        if app.openapi_schema:
            return app.openapi_schema
        schema = generate()
        schemas = schema.setdefault("components", {}).setdefault("schemas", {})
        schemas.pop("HTTPValidationError", None)
        schemas.pop("ValidationError", None)
        for model in (ErrorDetail, ErrorBody, ErrorEnvelope):
            schemas[model.__name__] = model.model_json_schema(
                ref_template="#/components/schemas/{model}"
            )
            schemas[model.__name__].pop("$defs", None)
        envelope = {
            "description": "Error",
            "content": {
                "application/json": {
                    "schema": {"$ref": "#/components/schemas/ErrorEnvelope"}
                }
            },
        }
        for path in schema.get("paths", {}).values():
            for operation in path.values():
                responses = operation.setdefault("responses", {})
                if "422" in responses:
                    responses["422"] = {**envelope, "description": "Validation Error"}
                responses["default"] = envelope
        app.openapi_schema = schema
        return schema

    return openapi


def install_error_handlers(app: FastAPI) -> None:
    """Render every failure as the envelope, and document it in OpenAPI."""
    app.add_exception_handler(AppError, _app_error)
    app.add_exception_handler(ConflictError, _conflict)
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(Exception, _unexpected_error)
    app.openapi = _openapi_with_envelope(app)
