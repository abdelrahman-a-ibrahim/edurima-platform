"""Application errors and their HTTP representation (RFC 7807 problem+json).

Business code raises ``AppError`` subclasses; the handlers registered in
``register_error_handlers`` turn them into consistent JSON responses that never
leak stack traces or internals, and always include the request ID so support
can find the matching logs.
"""

from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from edurima.core.logging import get_logger

log = get_logger(__name__)

PROBLEM_JSON = "application/problem+json"


class AppError(Exception):
    """Base class for expected, user-facing errors.

    Attributes:
        status_code: HTTP status to return.
        code: Stable machine-readable error code (clients and translations key on it).
        title: Short human-readable summary (English; the web app translates by code).
    """

    status_code: int = status.HTTP_400_BAD_REQUEST
    code: str = "bad_request"
    title: str = "Bad request"

    def __init__(
        self, detail: str | None = None, *, headers: dict[str, str] | None = None, **extra: Any
    ) -> None:
        """Create the error with an optional detail, response headers and extra fields."""
        super().__init__(detail or self.title)
        self.detail = detail or self.title
        self.headers = headers or {}
        self.extra = extra


class BadRequestError(AppError):
    """The request is malformed or invalid."""


class NotFoundError(AppError):
    """The resource doesn't exist, or the caller may not know it exists."""

    status_code = status.HTTP_404_NOT_FOUND
    code = "not_found"
    title = "Not found"


class ConflictError(AppError):
    """The request conflicts with the current state (e.g. duplicate, sold out)."""

    status_code = status.HTTP_409_CONFLICT
    code = "conflict"
    title = "Conflict"


class UnauthorizedError(AppError):
    """No valid credentials were provided."""

    status_code = status.HTTP_401_UNAUTHORIZED
    code = "not_authenticated"
    title = "Not authenticated"


class ForbiddenError(AppError):
    """The caller is authenticated but not allowed to do this."""

    status_code = status.HTTP_403_FORBIDDEN
    code = "forbidden"
    title = "Forbidden"


class TooManyRequestsError(AppError):
    """Rate limit exceeded; ``Retry-After`` tells the client when to try again."""

    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    code = "rate_limited"
    title = "Too many requests"

    def __init__(self, retry_after_seconds: int) -> None:
        """Create the error with the number of seconds to wait."""
        super().__init__(
            "Too many attempts. Please wait and try again.",
            headers={"Retry-After": str(retry_after_seconds)},
            retry_after=retry_after_seconds,
        )


class TenantMissingError(AppError):
    """Tenant data was accessed outside a tenant context (a programming error)."""

    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    code = "tenant_missing"
    title = "Internal error"


def _problem(
    request: Request,
    status_code: int,
    code: str,
    title: str,
    detail: str,
    headers: dict[str, str] | None = None,
    **extra: Any,
) -> JSONResponse:
    """Build a problem+json response including the request ID."""
    body: dict[str, Any] = {
        "type": f"https://edurima.com/problems/{code}",
        "title": title,
        "status": status_code,
        "code": code,
        "detail": detail,
        "request_id": getattr(request.state, "request_id", None),
        **extra,
    }
    return JSONResponse(body, status_code=status_code, media_type=PROBLEM_JSON, headers=headers)


def problem_response(request: Request, error: AppError) -> JSONResponse:
    """Build the problem+json response for ``error`` without raising it.

    Used when an endpoint must reject a request but still commit its
    transaction (e.g. revoking a session after token reuse is detected).
    """
    return _problem(
        request,
        error.status_code,
        error.code,
        error.title,
        error.detail,
        error.headers,
        **error.extra,
    )


def register_error_handlers(app: FastAPI) -> None:
    """Attach handlers that convert exceptions into problem+json responses."""

    # Expected business errors: return their status, code and message.
    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        # 5xx AppErrors are bugs: log them loudly but still hide internals.
        if exc.status_code >= 500:
            log.error("app_error", code=exc.code, detail=exc.detail)
            return _problem(request, exc.status_code, exc.code, exc.title, "Internal error.")
        return _problem(
            request, exc.status_code, exc.code, exc.title, exc.detail, exc.headers, **exc.extra
        )

    # Input validation errors from FastAPI/Pydantic: list the invalid fields.
    @app.exception_handler(RequestValidationError)
    async def handle_validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {"field": ".".join(str(p) for p in e.get("loc", ())), "message": e.get("msg")}
            for e in exc.errors()
        ]
        return _problem(
            request,
            422,
            "validation_error",
            "Invalid input",
            "Some fields are invalid.",
            errors=errors,
        )

    # Framework HTTP errors (404 on unknown routes, 405, ...): same shape.
    @app.exception_handler(StarletteHTTPException)
    async def handle_http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return _problem(request, exc.status_code, "http_error", str(exc.detail), str(exc.detail))

    # Anything unexpected: log with stack trace, return a generic 500.
    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled_error")
        return _problem(request, 500, "internal_error", "Internal error", "Internal error.")
