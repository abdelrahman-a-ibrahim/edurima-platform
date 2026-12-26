"""Sign in with Google: the browser round trip and the account rules (#82).

1. ``start``: random state, nonce and PKCE verifier go into a short-lived
   signed cookie, and the browser goes to Google.
2. Google sends the browser back with a one-time code and the same state.
3. ``finish``: the state must match the cookie, the code is traded for a
   verified identity, and the account is found, linked or created.

Staff never sign in this way: they keep the password plus authenticator (#149).
"""

import base64
import hashlib
import secrets
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta

import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings
from edurima.core.errors import AppError
from edurima.core.identity import ExternalIdentity
from edurima.core.logging import get_logger
from edurima.core.tenancy import current_tenant
from edurima.modules.auth import service
from edurima.modules.auth.models import PRIVILEGED_ROLES, User
from edurima.modules.auth.tokens import ISSUER, JWT_ALGORITHM
from edurima.modules.terms.service import record

log = get_logger(__name__)

# Its own audience: this cookie can never pass as an access or MFA token.
_AUDIENCE = "edurima-google"
FLOW_MINUTES = 10


# --- Errors (the web app shows a message per code) ---------------------------------
class GoogleStaffError(AppError):
    """Accounts with two-step sign-in use their password and authenticator."""

    status_code = 403
    code = "google_staff"
    title = "Use your password for this account"


class GoogleLinkError(AppError):
    """An account has this email, and Google can't prove it is the same person."""

    status_code = 409
    code = "google_link"
    title = "Log in with your password"


class GoogleEmailError(AppError):
    """The email of the Google account was never verified."""

    status_code = 403
    code = "google_email"
    title = "Verify your email with Google first"


# --- The round trip ----------------------------------------------------------------
@dataclass(frozen=True)
class Flow:
    """What must survive the trip to Google and back (kept in a signed cookie)."""

    state: str
    nonce: str
    verifier: str
    locale: str
    # Path on the web app to open afterwards.
    next: str
    sign_out_oldest: bool


def new_flow(*, locale: str, next_path: str | None, sign_out_oldest: bool) -> Flow:
    """Fresh random values for one sign-in."""
    return Flow(
        state=secrets.token_urlsafe(32),
        nonce=secrets.token_urlsafe(32),
        verifier=secrets.token_urlsafe(48),
        locale=locale,
        next=safe_next(next_path, locale),
        sign_out_oldest=sign_out_oldest,
    )


def safe_next(path: str | None, locale: str) -> str:
    """``path`` if it stays inside the web app's pages, else the dashboard.

    It must start with the language folder, and may not hold characters that
    browsers rewrite (a backslash, spaces or control characters).
    """
    if (
        path
        and len(path) <= 300
        and path.startswith(f"/{locale}/")
        and path.isascii()
        and all(c.isprintable() and c not in "\\ " for c in path)
    ):
        return path
    return f"/{locale}/dashboard"


def code_challenge(verifier: str) -> str:
    """PKCE S256 challenge for ``verifier`` (RFC 7636)."""
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def seal_flow(settings: Settings, flow: Flow) -> str:
    """Sign the flow for the cookie."""
    claims = {
        **asdict(flow),
        "iss": ISSUER,
        "aud": _AUDIENCE,
        "exp": datetime.now(UTC) + timedelta(minutes=FLOW_MINUTES),
    }
    return jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm=JWT_ALGORITHM)


def open_flow(settings: Settings, cookie: str | None, state: str | None) -> Flow | None:
    """The flow this browser started, if the cookie is ours, fresh and matches ``state``."""
    if not cookie or not state:
        return None
    try:
        data = jwt.decode(
            cookie,
            settings.jwt_secret.get_secret_value(),
            algorithms=[JWT_ALGORITHM],
            issuer=ISSUER,
            audience=_AUDIENCE,
            options={"require": ["exp", "aud"]},
        )
        flow = Flow(**{name: data[name] for name in Flow.__dataclass_fields__})
    except (jwt.PyJWTError, KeyError):
        return None
    return flow if secrets.compare_digest(flow.state.encode(), state.encode()) else None


# --- The account -------------------------------------------------------------------
async def sign_in(
    session: AsyncSession,
    settings: Settings,
    identity: ExternalIdentity,
    *,
    locale: str,
    user_agent: str | None,
    ip: str | None,
    country: str | None,
    sign_out_oldest: bool,
    current_refresh: str | None,
    browser: str | None = None,
) -> service.IssuedSession:
    """Find, link or create the account for ``identity`` and start a session.

    Raises:
        AppError: Refused; ``code`` says why.
    """
    user = await session.scalar(
        select(User).where(User.tenant_id == current_tenant(), User.google_sub == identity.subject)
    )
    if user is None:
        user = await _link_or_create(session, identity, locale, ip)
    _check_allowed(user)
    return await service.start_student_session(
        session,
        settings,
        user,
        user_agent=user_agent,
        ip=ip,
        country=country,
        sign_out_oldest=sign_out_oldest,
        current_refresh=current_refresh,
        browser=browser,
    )


def _check_allowed(user: User) -> None:
    """Refuse disabled accounts, and accounts that need a second factor."""
    if not user.is_active:
        raise service.AccountDisabledError()
    if user.role in PRIVILEGED_ROLES or user.mfa_enabled:
        raise GoogleStaffError()


async def _link_or_create(
    session: AsyncSession, identity: ExternalIdentity, locale: str, ip: str | None
) -> User:
    """First sign-in with this Google account: link by email, or a new student."""
    if not identity.email_verified:
        raise GoogleEmailError()
    user = await session.scalar(
        select(User)
        .where(User.tenant_id == current_tenant(), User.email == identity.email)
        .with_for_update()
    )

    # Nobody has this email: a new student, already verified, with no password.
    if user is None:
        user = User(
            tenant_id=current_tenant(),
            email=identity.email,
            google_sub=identity.subject,
            full_name=identity.full_name,
            locale=locale,
            role="student",
            email_verified_at=datetime.now(UTC),
        )
        session.add(user)
        await session.flush()
        # The sentence under the button says that continuing means agreeing (#486).
        await record(session, user_id=user.id, place="google", locale=locale, ip=ip)
        log.info("google_account_created", user_id=str(user.id))
        return user

    # The email has an account: link it only when Google runs the mailbox, and
    # never replace a different Google account.
    _check_allowed(user)
    if not identity.email_authoritative or user.google_sub is not None:
        raise GoogleLinkError()
    user.google_sub = identity.subject
    if user.email_verified_at is None:
        # Someone signed up with this email but never proved it was theirs. That
        # could be an attacker waiting for the owner: their password must die.
        user.password_hash = None
        user.email_verified_at = datetime.now(UTC)
        # Whoever signed up agreed for themselves, not for the owner (#486).
        await record(session, user_id=user.id, place="google", locale=locale, ip=ip)
    await session.flush()
    log.info("google_account_linked", user_id=str(user.id))
    return user
