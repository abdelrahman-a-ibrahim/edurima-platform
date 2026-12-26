"""FastAPI dependencies for authentication, authorization, CSRF and rate limits.

Other modules protect endpoints with these (imported via ``edurima.modules.auth``'s
public interface once import-linter allows it, or re-exported from ``core`` later):

    @router.get("/me/cohorts")
    async def my_cohorts(user: CurrentUser) -> ...

    @router.post("/admin/cohorts", dependencies=[Depends(require_role("admin"))])
"""

import hmac
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request

from edurima.core.cache.port import RateLimiter
from edurima.core.config import Settings
from edurima.core.errors import (
    AppError,
    ForbiddenError,
    TooManyRequestsError,
    UnauthorizedError,
)
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.models import PRIVILEGED_ROLES
from edurima.modules.auth.tokens import verify_access_token

# Cookie names, shared with router.py.
ACCESS_COOKIE = "edurima_access"
REFRESH_COOKIE = "edurima_refresh"
CSRF_COOKIE = "edurima_csrf"
BROWSER_COOKIE = "edurima_browser"
CSRF_HEADER = "X-CSRF-Token"

# Methods that never change state and therefore don't need CSRF protection.
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def get_app_settings(request: Request) -> Settings:
    """Return the settings this app instance was built with."""
    settings: Settings = request.app.state.settings
    return settings


AppSettings = Annotated[Settings, Depends(get_app_settings)]


def client_ip(request: Request, settings: Settings) -> str:
    """Best-effort client IP, trusting Cloudflare's header only when configured."""
    if settings.trust_proxy_headers:
        forwarded = request.headers.get("cf-connecting-ip")
        if forwarded:
            return forwarded.strip()
    return request.client.host if request.client else "unknown"


def client_country(request: Request, settings: Settings) -> str | None:
    """Two-letter country of the client from Cloudflare's CF-IPCountry header (#168).

    Trusted only behind Cloudflare (like the client IP); None when unknown.
    Cloudflare's special values (XX unknown, T1 Tor) count as unknown.
    """
    if not settings.trust_proxy_headers:
        return None
    country = (request.headers.get("cf-ipcountry") or "").strip().upper()
    if len(country) != 2 or not country.isalpha() or country in {"XX", "T1"}:
        return None
    return country


@dataclass(frozen=True)
class Principal:
    """The authenticated caller, taken from a verified access token."""

    user_id: UUID
    tenant_id: UUID
    role: str
    session_id: UUID
    # The session passed the second factor (always true for admins and instructors).
    mfa: bool = False


async def get_principal(request: Request, settings: AppSettings) -> Principal:
    """Authenticate the request from the access cookie or a Bearer token.

    Cookie-authenticated state-changing requests must also pass the CSRF check
    (double-submit: header value must equal the CSRF cookie). Bearer tokens
    (future mobile apps) aren't sent automatically by browsers, so they don't
    need it.

    Raises:
        UnauthorizedError: Missing, invalid or expired token, wrong tenant, or an
            admin or instructor token without the second factor (#149).
        ForbiddenError: CSRF check failed.
    """
    token = None
    from_cookie = False
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
    elif ACCESS_COOKIE in request.cookies:
        token, from_cookie = request.cookies[ACCESS_COOKIE], True

    claims = verify_access_token(settings, token) if token else None
    # A token from another academy is never valid here.
    if claims is None or claims.tenant_id != current_tenant():
        raise UnauthorizedError()
    # Admins and instructors only ever act from a session that passed MFA.
    if claims.role in PRIVILEGED_ROLES and not claims.mfa:
        raise UnauthorizedError()

    if from_cookie and request.method not in SAFE_METHODS:
        sent = request.headers.get(CSRF_HEADER, "")
        expected = request.cookies.get(CSRF_COOKIE, "")
        # Constant-time comparison; both must be present.
        if not sent or not expected or not hmac.compare_digest(sent, expected):
            raise ForbiddenError("CSRF check failed.", reason="csrf")

    return Principal(claims.user_id, claims.tenant_id, claims.role, claims.session_id, claims.mfa)


class SecondStepError(AppError):
    """This page needs a session that passed the second step (#402).

    A 403 with its own code: the web app sends the person to set it up, or to
    type a code.
    """

    status_code = 403
    code = "second_step_needed"
    title = "Two-step sign-in needed"


def require_second_step(principal: Principal) -> None:
    """Refuse a session with only a password.

    Raises:
        SecondStepError: The session didn't pass the second step.
    """
    if not principal.mfa:
        raise SecondStepError()


CurrentUser = Annotated[Principal, Depends(get_principal)]


def require_role(*roles: str) -> Callable[[Principal], Awaitable[Principal]]:
    """Dependency factory: allow only callers whose role is in ``roles``."""

    async def checker(principal: CurrentUser) -> Principal:
        if principal.role not in roles:
            raise ForbiddenError()
        return principal

    return checker


async def enforce_rate_limit(
    request: Request, key: str, *, limit: int, window_seconds: int
) -> None:
    """Count one hit for ``key``; raise 429 with Retry-After when over the limit."""
    result = await RateLimiter(request.app.state.store).hit(
        key, limit=limit, window_seconds=window_seconds
    )
    if not result.allowed:
        raise TooManyRequestsError(result.retry_after_seconds)
