"""HTTP endpoints for authentication (prefix ``/auth``) and the ``/me`` profile.

Responsibilities here: rate limits, cookies, and mapping service results to
responses. Business rules live in ``service.py``.

Cookies:
- ``edurima_access``: short-lived JWT, HttpOnly, path ``/``.
- ``edurima_refresh``: rotating refresh token, HttpOnly, path ``/auth`` only
  (never sent to other endpoints).
- ``edurima_csrf``: random value readable by the web app's JavaScript, which
  echoes it in the ``X-CSRF-Token`` header on state-changing requests.
All are ``SameSite=Lax`` and ``Secure`` outside local development.
"""

import secrets

from fastapi import APIRouter, Request, Response, status
from fastapi.responses import JSONResponse

from edurima.core.config import Settings
from edurima.core.db.deps import ReadSession, WriteSession
from edurima.core.errors import UnauthorizedError, problem_response
from edurima.modules.auth import service
from edurima.modules.auth.deps import (
    ACCESS_COOKIE,
    CSRF_COOKIE,
    REFRESH_COOKIE,
    AppSettings,
    CurrentUser,
    client_ip,
    enforce_rate_limit,
)
from edurima.modules.auth.models import User
from edurima.modules.auth.schemas import (
    EmailIn,
    LoginIn,
    ProfilePatch,
    ResetConfirmIn,
    SignupIn,
    StatusOut,
    TokenIn,
    UserOut,
)

router = APIRouter(tags=["auth"])

HOUR = 3600
MINUTE = 60


# --- Cookie helpers ---------------------------------------------------------------
def _cookie_kwargs(settings: Settings) -> dict[str, object]:
    """Attributes shared by every auth cookie."""
    return {
        "secure": settings.cookie_secure,
        "samesite": "lax",
        "domain": settings.cookie_domain,
    }


def _set_session_cookies(
    response: Response, settings: Settings, issued: service.IssuedSession
) -> None:
    """Set access, refresh and CSRF cookies after login or refresh."""
    common = _cookie_kwargs(settings)
    response.set_cookie(
        ACCESS_COOKIE,
        issued.access_token,
        httponly=True,
        path="/",
        max_age=settings.access_token_minutes * MINUTE,
        **common,  # type: ignore[arg-type]
    )
    response.set_cookie(
        REFRESH_COOKIE,
        issued.refresh_token,
        httponly=True,
        path="/auth",
        max_age=settings.refresh_token_days * 24 * HOUR,
        **common,  # type: ignore[arg-type]
    )
    # Not HttpOnly on purpose: the web app reads it to send the CSRF header.
    response.set_cookie(
        CSRF_COOKIE,
        secrets.token_urlsafe(32),
        httponly=False,
        path="/",
        max_age=settings.refresh_token_days * 24 * HOUR,
        **common,  # type: ignore[arg-type]
    )


def _clear_session_cookies(response: Response, settings: Settings) -> None:
    """Remove all auth cookies (logout)."""
    for name, path in ((ACCESS_COOKIE, "/"), (REFRESH_COOKIE, "/auth"), (CSRF_COOKIE, "/")):
        response.delete_cookie(name, path=path, domain=settings.cookie_domain)


def _user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        locale=user.locale,
        role=user.role,
        email_verified=user.email_verified_at is not None,
    )


# The same body for every "maybe it exists" endpoint: reveals nothing.
ACCEPTED = StatusOut(status="accepted")


# --- Accounts ---------------------------------------------------------------------
@router.post("/auth/signup", status_code=status.HTTP_202_ACCEPTED)
async def signup(
    body: SignupIn, request: Request, session: WriteSession, settings: AppSettings
) -> StatusOut:
    """Create an account and email a verification link (same answer if it exists)."""
    ip = client_ip(request, settings)
    await enforce_rate_limit(request, f"signup:ip:{ip}", limit=5, window_seconds=HOUR)
    await service.signup(
        session,
        settings,
        email=str(body.email),
        password=body.password,
        full_name=body.full_name,
        locale=body.locale,
    )
    return ACCEPTED


@router.post("/auth/verify")
async def verify(
    body: TokenIn, request: Request, session: WriteSession, settings: AppSettings
) -> UserOut:
    """Confirm the email address with the token from the verification link."""
    ip = client_ip(request, settings)
    await enforce_rate_limit(request, f"verify:ip:{ip}", limit=20, window_seconds=HOUR)
    return _user_out(await service.verify_email(session, body.token))


@router.post("/auth/verify/resend", status_code=status.HTTP_202_ACCEPTED)
async def resend_verification(
    body: EmailIn, request: Request, session: WriteSession, settings: AppSettings
) -> StatusOut:
    """Send a new verification email (same answer whether or not the email exists)."""
    ip = client_ip(request, settings)
    await enforce_rate_limit(request, f"resend:ip:{ip}", limit=5, window_seconds=HOUR)
    await enforce_rate_limit(
        request, f"resend:email:{str(body.email).lower()}", limit=3, window_seconds=HOUR
    )
    await service.resend_verification(session, str(body.email))
    return ACCEPTED


# --- Sessions ---------------------------------------------------------------------
@router.post("/auth/login")
async def login(
    body: LoginIn,
    request: Request,
    response: Response,
    session: WriteSession,
    settings: AppSettings,
) -> UserOut:
    """Log in with email and password; sets the session cookies."""
    ip = client_ip(request, settings)
    # Per-IP limits stop spraying; per-email limits stop brute force on one account.
    await enforce_rate_limit(request, f"login:ip:{ip}", limit=20, window_seconds=MINUTE)
    await enforce_rate_limit(
        request, f"login:email:{str(body.email).lower()}", limit=5, window_seconds=MINUTE
    )
    issued = await service.login(
        session,
        settings,
        email=str(body.email),
        password=body.password,
        user_agent=request.headers.get("user-agent"),
        ip=ip,
    )
    _set_session_cookies(response, settings, issued)
    return _user_out(issued.user)


@router.post("/auth/refresh", response_model=UserOut)
async def refresh(
    request: Request, response: Response, session: WriteSession, settings: AppSettings
) -> UserOut | JSONResponse:
    """Rotate the refresh token and issue a new access token."""
    ip = client_ip(request, settings)
    await enforce_rate_limit(request, f"refresh:ip:{ip}", limit=60, window_seconds=MINUTE)
    token = request.cookies.get(REFRESH_COOKIE)
    if not token:
        raise UnauthorizedError()
    issued = await service.refresh(
        session,
        settings,
        refresh_token=token,
        user_agent=request.headers.get("user-agent"),
        ip=ip,
    )
    # Rejected: answer 401 without raising, so any revocation commits with the request.
    if issued is None:
        rejection = problem_response(request, UnauthorizedError())
        _clear_session_cookies(rejection, settings)
        return rejection
    _set_session_cookies(response, settings, issued)
    return _user_out(issued.user)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request, response: Response, session: WriteSession, settings: AppSettings
) -> Response:
    """End this device's session and clear cookies."""
    await service.logout(session, request.cookies.get(REFRESH_COOKIE))
    response.status_code = status.HTTP_204_NO_CONTENT
    _clear_session_cookies(response, settings)
    return response


@router.post("/auth/logout-all", status_code=status.HTTP_204_NO_CONTENT)
async def logout_all(
    user: CurrentUser, response: Response, session: WriteSession, settings: AppSettings
) -> Response:
    """End the user's sessions on every device (needs CSRF header)."""
    await service.logout_everywhere(session, user.user_id)
    response.status_code = status.HTTP_204_NO_CONTENT
    _clear_session_cookies(response, settings)
    return response


# --- Password reset -----------------------------------------------------------------
@router.post("/auth/password-reset", status_code=status.HTTP_202_ACCEPTED)
async def request_password_reset(
    body: EmailIn, request: Request, session: WriteSession, settings: AppSettings
) -> StatusOut:
    """Email a reset link (same answer whether or not the email exists)."""
    ip = client_ip(request, settings)
    await enforce_rate_limit(request, f"reset:ip:{ip}", limit=5, window_seconds=HOUR)
    await enforce_rate_limit(
        request, f"reset:email:{str(body.email).lower()}", limit=3, window_seconds=HOUR
    )
    await service.request_password_reset(session, str(body.email))
    return ACCEPTED


@router.post("/auth/password-reset/confirm", status_code=status.HTTP_204_NO_CONTENT)
async def confirm_password_reset(
    body: ResetConfirmIn,
    request: Request,
    response: Response,
    session: WriteSession,
    settings: AppSettings,
) -> Response:
    """Set a new password with the reset token; all sessions are signed out."""
    ip = client_ip(request, settings)
    await enforce_rate_limit(request, f"reset-confirm:ip:{ip}", limit=10, window_seconds=HOUR)
    await service.confirm_password_reset(
        session, settings, token=body.token, new_password=body.new_password
    )
    response.status_code = status.HTTP_204_NO_CONTENT
    _clear_session_cookies(response, settings)
    return response


# --- Profile -----------------------------------------------------------------------
@router.get("/me")
async def me(user: CurrentUser, session: ReadSession) -> UserOut:
    """Return the logged-in user's profile."""
    record = await session.get(User, user.user_id)
    if record is None or not record.is_active:
        raise UnauthorizedError()
    return _user_out(record)


@router.patch("/me")
async def update_me(body: ProfilePatch, user: CurrentUser, session: WriteSession) -> UserOut:
    """Update the caller's own name or email language (needs CSRF header)."""
    record = await session.get(User, user.user_id)
    if record is None or not record.is_active:
        raise UnauthorizedError()
    # Only the fields that were sent; role, email and status are never editable here.
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(record, field, value)
    await session.flush()
    return _user_out(record)
