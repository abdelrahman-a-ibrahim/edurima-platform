"""HTTP endpoints for authentication (prefix ``/auth``) and the ``/me`` profile.

Responsibilities here: rate limits, cookies, and mapping service results to
responses. Business rules live in ``service.py``.

Cookies:
- ``edurima_access``: short-lived JWT, HttpOnly, path ``/``.
- ``edurima_refresh``: rotating refresh token, HttpOnly, path ``/auth`` only
  (never sent to other endpoints).
- ``edurima_csrf``: random value readable by the web app's JavaScript, which
  echoes it in the ``X-CSRF-Token`` header on state-changing requests.
- ``edurima_browser``: random value that says "this browser signed in before",
  HttpOnly, path ``/auth`` only. It stays after a logout and opens nothing (#468).
All are ``SameSite=Lax`` and ``Secure`` outside local development.
"""

import secrets
from typing import Any, Literal
from urllib.parse import urlencode
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response, status
from fastapi.responses import JSONResponse, RedirectResponse

from edurima.core.config import Settings
from edurima.core.db.deps import ReadSession, WriteSession
from edurima.core.errors import AppError, NotFoundError, UnauthorizedError, problem_response
from edurima.core.identity import IdentityProviderError, create_google_provider
from edurima.core.logging import get_logger
from edurima.modules.auth import google, service, sign_ins
from edurima.modules.auth.deps import (
    ACCESS_COOKIE,
    BROWSER_COOKIE,
    CSRF_COOKIE,
    REFRESH_COOKIE,
    AppSettings,
    CurrentUser,
    Principal,
    client_country,
    client_ip,
    enforce_rate_limit,
)
from edurima.modules.auth.models import User
from edurima.modules.auth.schemas import (
    AccountDeleteIn,
    EmailChangeIn,
    EmailIn,
    LoginIn,
    MfaChallengeOut,
    MfaCodeIn,
    MfaDisableIn,
    MfaEnabledOut,
    MfaSetupOut,
    MfaStartIn,
    MfaTokenIn,
    PasswordChangeIn,
    ProfilePatch,
    ResetConfirmIn,
    SignInMethodsOut,
    SignInOut,
    SignupIn,
    StatusOut,
    TokenIn,
    UserOut,
)
from edurima.modules.auth.tokens import verify_mfa_token

router = APIRouter(tags=["auth"])
log = get_logger(__name__)

HOUR = 3600
MINUTE = 60

# Holds the sign-in with Google while the browser is away (#82).
GOOGLE_COOKIE = "edurima_google"
GOOGLE_PATH = "/auth/google"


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
    """Set access, refresh and CSRF cookies after login or refresh.

    The refresh and CSRF cookies live exactly as long as the refresh token:
    30 days (sliding) for students, at most 12 hours from login for staff (#252).
    """
    common = _cookie_kwargs(settings)
    session_seconds = issued.refresh_seconds_left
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
        max_age=session_seconds,
        **common,  # type: ignore[arg-type]
    )
    # Not HttpOnly on purpose: the web app reads it to send the CSRF header.
    response.set_cookie(
        CSRF_COOKIE,
        secrets.token_urlsafe(32),
        httponly=False,
        path="/",
        max_age=session_seconds,
        **common,  # type: ignore[arg-type]
    )
    # Recognises the browser at its next sign-in, for as long as sign-ins stay on record (#468).
    if issued.browser_token:
        response.set_cookie(
            BROWSER_COOKIE,
            issued.browser_token,
            httponly=True,
            path="/auth",
            max_age=settings.retention_sign_in_days * 24 * HOUR,
            **common,  # type: ignore[arg-type]
        )


def _clear_session_cookies(response: Response, settings: Settings) -> None:
    """Remove the cookies of the session (logout). The browser stays a known one."""
    for name, path in ((ACCESS_COOKIE, "/"), (REFRESH_COOKIE, "/auth"), (CSRF_COOKIE, "/")):
        response.delete_cookie(name, path=path, domain=settings.cookie_domain)


def _user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        username=user.username,
        managed=user.email is None,
        full_name=user.full_name,
        locale=user.locale,
        role=user.role,
        email_verified=user.email_verified_at is not None,
        mfa_enabled=user.mfa_enabled,
        has_password=user.password_hash is not None,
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
        terms=body.terms,
        ip=ip,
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
) -> UserOut | MfaChallengeOut:
    """Log in with email and password; sets the session cookies.

    Accounts that need a second factor get ``MfaChallengeOut`` and no cookies;
    the login finishes at ``/auth/mfa/verify`` (or setup + enable).

    A student already signed in on the maximum number of devices gets 409
    ``device_limit``; retrying with ``sign_out_oldest`` ends the least
    recently used session and continues (#168).
    """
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
        country=client_country(request, settings),
        sign_out_oldest=body.sign_out_oldest,
        current_refresh=request.cookies.get(REFRESH_COOKIE),
        browser=request.cookies.get(BROWSER_COOKIE),
        as_instructor=body.as_instructor,
    )
    if isinstance(issued, service.MfaChallenge):
        return MfaChallengeOut(mfa=issued.step, mfa_token=issued.mfa_token)  # type: ignore[arg-type]
    _set_session_cookies(response, settings, issued)
    return _user_out(issued.user)


# --- Sign in with Google (#82) ------------------------------------------------------
@router.get("/auth/methods")
async def sign_in_methods(settings: AppSettings) -> SignInMethodsOut:
    """Which extra sign-in buttons the web app should show."""
    return SignInMethodsOut(google=settings.google_enabled)


@router.get("/auth/google/start", status_code=status.HTTP_303_SEE_OTHER)
async def google_start(
    request: Request,
    settings: AppSettings,
    locale: Literal["en", "ar"] = "ar",
    next_path: str | None = Query(default=None, alias="next", max_length=300),
    sign_out_oldest: bool = False,
) -> RedirectResponse:
    """Send the browser to Google (opened as a link, not with fetch)."""
    provider = create_google_provider(settings)
    if provider is None:
        raise NotFoundError()
    ip = client_ip(request, settings)
    await enforce_rate_limit(request, f"google:ip:{ip}", limit=20, window_seconds=MINUTE)
    flow = google.new_flow(locale=locale, next_path=next_path, sign_out_oldest=sign_out_oldest)
    response = RedirectResponse(
        provider.authorize_url(
            state=flow.state,
            nonce=flow.nonce,
            code_challenge=google.code_challenge(flow.verifier),
        ),
        status_code=status.HTTP_303_SEE_OTHER,
    )
    # Lax: Google's redirect back is a top-level navigation, so it is sent then.
    # No domain: only this API ever sees it.
    response.set_cookie(
        GOOGLE_COOKIE,
        google.seal_flow(settings, flow),
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path=GOOGLE_PATH,
        max_age=google.FLOW_MINUTES * MINUTE,
    )
    return response


@router.get("/auth/google/callback", status_code=status.HTTP_303_SEE_OTHER)
async def google_callback(
    request: Request,
    session: WriteSession,
    settings: AppSettings,
    state: str | None = Query(default=None, max_length=200),
    code: str | None = Query(default=None, max_length=2000),
    error: str | None = Query(default=None, max_length=200),
) -> RedirectResponse:
    """Google sends the browser back here; always ends on a page of the web app.

    Success sets the session cookies. A refusal opens the login page with
    ``?google=<code>``, which shows the reason.
    """
    provider = create_google_provider(settings)
    if provider is None:
        raise NotFoundError()
    ip = client_ip(request, settings)
    await enforce_rate_limit(request, f"google:ip:{ip}", limit=20, window_seconds=MINUTE)
    flow = google.open_flow(settings, request.cookies.get(GOOGLE_COOKIE), state)

    async def attempt() -> service.IssuedSession | str:
        """The new session, or the reason there is none."""
        if flow is None:
            return "google_expired"
        # The person pressed "cancel" at Google, or Google refused.
        if error or not code:
            return "google_cancelled"
        try:
            identity = await provider.exchange(
                code=code, code_verifier=flow.verifier, nonce=flow.nonce
            )
            return await google.sign_in(
                session,
                settings,
                identity,
                locale=flow.locale,
                user_agent=request.headers.get("user-agent"),
                ip=ip,
                country=client_country(request, settings),
                sign_out_oldest=flow.sign_out_oldest,
                current_refresh=request.cookies.get(REFRESH_COOKIE),
                browser=request.cookies.get(BROWSER_COOKIE),
            )
        except IdentityProviderError as exc:
            log.warning("google_sign_in_failed", error=str(exc))
            return "google_failed"
        except AppError as exc:
            return exc.code

    result = await attempt()
    locale = flow.locale if flow else "ar"
    if flow is None or isinstance(result, str):
        # Keep where they were going, for the next try.
        query = {"google": str(result)} | ({"next": flow.next} if flow else {})
        path = f"/{locale}/login?{urlencode(query)}"
    else:
        path = flow.next
    response = RedirectResponse(
        settings.web_base_url.rstrip("/") + path, status_code=status.HTTP_303_SEE_OTHER
    )
    if not isinstance(result, str):
        _set_session_cookies(response, settings, result)
    # One use only, whatever happened.
    response.delete_cookie(GOOGLE_COOKIE, path=GOOGLE_PATH)
    return response


# --- Two-step sign-in (#149) --------------------------------------------------------
async def _limit_mfa(request: Request, settings: Settings, mfa_token: str) -> None:
    """Rate-limit code attempts per IP and per account (a 6-digit code is guessable).

    10 tries an hour per account keeps a guessing attack far below one success a year.
    """
    ip = client_ip(request, settings)
    await enforce_rate_limit(request, f"mfa:ip:{ip}", limit=20, window_seconds=MINUTE)
    claims = verify_mfa_token(settings, mfa_token)
    if claims is not None:
        await enforce_rate_limit(
            request, f"mfa:user:{claims.user_id}", limit=10, window_seconds=HOUR
        )


@router.post("/auth/mfa/start")
async def mfa_start(
    body: MfaStartIn,
    user: CurrentUser,
    request: Request,
    session: WriteSession,
    settings: AppSettings,
) -> MfaChallengeOut:
    """Begin the second step while logged in, with the password again (#402).

    The answer is the same as at login: "setup" the first time, "verify" after.
    """
    await _limit_password(request, user)
    begun = await service.mfa_start(session, settings, user_id=user.user_id, password=body.password)
    return MfaChallengeOut(mfa=begun.step, mfa_token=begun.mfa_token)  # type: ignore[arg-type]


@router.post("/auth/mfa/disable", status_code=status.HTTP_204_NO_CONTENT)
async def mfa_disable(
    body: MfaDisableIn,
    user: CurrentUser,
    request: Request,
    response: Response,
    session: WriteSession,
    settings: AppSettings,
) -> Response:
    """Turn the second step off with the password and a code; every session ends (#402)."""
    await _limit_password(request, user)
    await service.mfa_disable(
        session, settings, user_id=user.user_id, password=body.password, code=body.code
    )
    response.status_code = status.HTTP_204_NO_CONTENT
    _clear_session_cookies(response, settings)
    return response


async def _limit_password(request: Request, user: Principal) -> None:
    """A stolen session must not be able to guess the password here (#251, #402)."""
    await enforce_rate_limit(
        request, f"mfa-password:user:{user.user_id}", limit=5, window_seconds=15 * MINUTE
    )


@router.post("/auth/mfa/setup")
async def mfa_setup(
    body: MfaTokenIn, request: Request, session: WriteSession, settings: AppSettings
) -> MfaSetupOut:
    """Start setting up an authenticator app: returns the QR code and secret."""
    ip = client_ip(request, settings)
    await enforce_rate_limit(request, f"mfa-setup:ip:{ip}", limit=10, window_seconds=MINUTE)
    setup = await service.mfa_setup(session, settings, mfa_token=body.mfa_token)
    return MfaSetupOut(secret=setup.secret, otpauth_uri=setup.otpauth_uri, qr_svg=setup.qr_svg)


@router.post("/auth/mfa/enable")
async def mfa_enable(
    body: MfaCodeIn,
    request: Request,
    response: Response,
    session: WriteSession,
    settings: AppSettings,
) -> MfaEnabledOut:
    """Confirm the first code: MFA is on, the user is logged in, recovery codes returned."""
    await _limit_mfa(request, settings, body.mfa_token)
    issued, codes = await service.mfa_enable(
        session,
        settings,
        mfa_token=body.mfa_token,
        code=body.code,
        user_agent=request.headers.get("user-agent"),
        ip=client_ip(request, settings),
        country=client_country(request, settings),
        browser=request.cookies.get(BROWSER_COOKIE),
    )
    _set_session_cookies(response, settings, issued)
    return MfaEnabledOut(user=_user_out(issued.user), recovery_codes=codes)


@router.post("/auth/mfa/verify")
async def mfa_verify(
    body: MfaCodeIn,
    request: Request,
    response: Response,
    session: WriteSession,
    settings: AppSettings,
) -> UserOut:
    """Finish logging in with an authenticator code or a recovery code."""
    await _limit_mfa(request, settings, body.mfa_token)
    issued = await service.mfa_verify(
        session,
        settings,
        mfa_token=body.mfa_token,
        code=body.code,
        user_agent=request.headers.get("user-agent"),
        ip=client_ip(request, settings),
        country=client_country(request, settings),
        current_refresh=request.cookies.get(REFRESH_COOKIE),
        browser=request.cookies.get(BROWSER_COOKIE),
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
        country=client_country(request, settings),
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


# --- Where the account is signed in (#468) ---------------------------------------------
@router.get("/me/sign-ins")
async def my_sign_ins(user: CurrentUser, session: ReadSession) -> list[SignInOut]:
    """The caller's live sessions, last used first: no token and no IP address."""
    return [
        SignInOut(
            id=s.id,
            browser=s.browser.name,
            system=s.browser.system,
            country=s.country,
            first_used_at=s.first_used_at,
            last_used_at=s.last_used_at,
            current=s.id == user.session_id,
        )
        for s in await sign_ins.list_sign_ins(session, user.user_id)
    ]


@router.delete("/me/sign-ins/{sign_in_id}", status_code=status.HTTP_204_NO_CONTENT)
async def end_my_sign_in(sign_in_id: UUID, user: CurrentUser, session: WriteSession) -> Response:
    """Sign out one of the caller's own sessions (needs CSRF header); 404 for any other."""
    await sign_ins.end_sign_in(session, user_id=user.user_id, sign_in_id=sign_in_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/me/sign-ins", status_code=status.HTTP_204_NO_CONTENT)
async def end_my_other_sign_ins(user: CurrentUser, session: WriteSession) -> Response:
    """Sign out every session of the caller except this one (needs CSRF header)."""
    await service.logout_everywhere(session, user.user_id, keep=user.session_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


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


@router.post("/auth/own-email/confirm", status_code=status.HTTP_204_NO_CONTENT)
async def confirm_own_email(
    body: ResetConfirmIn,
    request: Request,
    response: Response,
    session: WriteSession,
    settings: AppSettings,
) -> Response:
    """The link that makes an account its student's own: a new password goes with it (#412)."""
    ip = client_ip(request, settings)
    await enforce_rate_limit(request, f"own-email-confirm:ip:{ip}", limit=10, window_seconds=HOUR)
    await service.confirm_own_email(
        session, settings, token=body.token, new_password=body.new_password
    )
    response.status_code = status.HTTP_204_NO_CONTENT
    _clear_session_cookies(response, settings)
    return response


@router.post("/auth/password/change", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    body: PasswordChangeIn,
    user: CurrentUser,
    request: Request,
    session: WriteSession,
    settings: AppSettings,
) -> Response:
    """Change the password with the current one (needs CSRF header, #251).

    Other devices are signed out; this one stays logged in. The rate limit
    stops a stolen session from guessing the current password.
    """
    await enforce_rate_limit(
        request, f"password-change:user:{user.user_id}", limit=5, window_seconds=15 * MINUTE
    )
    await service.change_password(
        session,
        settings,
        user_id=user.user_id,
        session_id=user.session_id,
        current_password=body.current_password,
        new_password=body.new_password,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Another email (#435) --------------------------------------------------------------
@router.post("/auth/email/change", status_code=status.HTTP_202_ACCEPTED)
async def change_email(
    body: EmailChangeIn, user: CurrentUser, request: Request, session: WriteSession
) -> StatusOut:
    """Email a link to the new address. The answer never says if it has an account."""
    email = str(body.email).lower()
    # The password is checked here, and somebody else's inbox may get the email.
    await _limit_password(request, user)
    await enforce_rate_limit(
        request, f"new-email:user:{user.user_id}", limit=10, window_seconds=24 * HOUR
    )
    await enforce_rate_limit(request, f"new-email:email:{email}", limit=3, window_seconds=HOUR)
    await service.request_new_email(
        session, user_id=user.user_id, email=email, password=body.password
    )
    return ACCEPTED


@router.post("/auth/email/confirm", status_code=status.HTTP_204_NO_CONTENT)
async def confirm_new_email(
    body: TokenIn, request: Request, session: WriteSession, settings: AppSettings
) -> Response:
    """The link that was sent to the new address; every other session ends."""
    ip = client_ip(request, settings)
    await enforce_rate_limit(request, f"new-email-confirm:ip:{ip}", limit=10, window_seconds=HOUR)
    await service.confirm_new_email(
        session, token=body.token, refresh_token=request.cookies.get(REFRESH_COOKIE)
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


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
    # A child's name is the guardian's or school's to change; sending the same one is fine.
    renamed = "full_name" in body.model_fields_set and body.full_name != record.full_name
    if record.email is None and renamed:
        raise service.ManagedAccountError()
    # Only the fields that were sent; role, email and status are never editable here.
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(record, field, value)
    await session.flush()
    return _user_out(record)


# --- Privacy: my data (#159) ----------------------------------------------------------
@router.get("/me/export")
async def export_my_data(
    user: CurrentUser, request: Request, session: ReadSession
) -> dict[str, Any]:
    """Download everything we hold about the caller as JSON (PDPL right of access).

    Sent as a file (``Content-Disposition: attachment``) and never cached.
    Rate limited: building it reads every module.
    """
    await enforce_rate_limit(request, f"export:user:{user.user_id}", limit=5, window_seconds=HOUR)
    data = await service.export_my_data(session, user.user_id)
    filename = f"edurima-my-data-{data['exported_at'][:10]}.json"
    return JSONResponse(  # type: ignore[return-value]
        data,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/me/delete", status_code=status.HTTP_204_NO_CONTENT)
async def delete_my_account(
    body: AccountDeleteIn,
    user: CurrentUser,
    request: Request,
    response: Response,
    session: WriteSession,
    settings: AppSettings,
) -> Response:
    """Delete the caller's account with their password (needs CSRF header, #159).

    Students only (staff get 409 ``staff_account``). Signs out everywhere and
    clears this browser's cookies. Same rate limit as changing the password.
    """
    await enforce_rate_limit(
        request, f"account-delete:user:{user.user_id}", limit=5, window_seconds=15 * MINUTE
    )
    await service.delete_account(session, user_id=user.user_id, password=body.password)
    response.status_code = status.HTTP_204_NO_CONTENT
    _clear_session_cookies(response, settings)
    return response
