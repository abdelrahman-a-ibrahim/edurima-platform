"""Auth business logic: accounts, email verification, sessions, password reset.

The HTTP layer (``router.py``) handles cookies and rate limits; everything that
decides *whether* something is allowed lives here, so it can be reused by other
entry points later (mobile app, admin tools) and tested without HTTP.

Security properties:
- No account enumeration: sign-up, resend and forgot-password answer the same
  whether or not the email exists; failed logins take the same time either way.
- One-time tokens are random, stored hashed, single-use and short-lived; issuing
  a new one invalidates the previous ones.
- Refresh tokens rotate on every use; replaying an old one revokes the session.
- Admins and instructors (and anyone who turned MFA on) need a TOTP code or a
  recovery code after the password; sessions remember that they passed it (#149).
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import delete, distinct, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from edurima.core.config import Settings
from edurima.core.errors import AppError, ConflictError, UnauthorizedError
from edurima.core.ids import new_id
from edurima.core.logging import get_logger
from edurima.core.observability import LOGIN_FAILURES, SHARING_ALERTS, STAFF_NEW_LOCATIONS
from edurima.core.privacy import erase_user_data, export_user_data
from edurima.core.queue.outbox import publish_event
from edurima.core.queue.retention import purge_queue_rows_for
from edurima.core.tenancy import current_tenant
from edurima.modules.auth import mfa, sign_ins
from edurima.modules.auth.breach import is_breached
from edurima.modules.auth.models import (
    PRIVILEGED_ROLES,
    MfaRecoveryCode,
    OneTimeToken,
    RefreshToken,
    User,
)
from edurima.modules.auth.passwords import hash_password, needs_rehash, verify_password
from edurima.modules.auth.tokens import (
    hash_token,
    issue_access_token,
    issue_mfa_token,
    new_opaque_token,
    verify_mfa_token,
)
from edurima.modules.terms.service import TermsIn, check_version, record

log = get_logger(__name__)

VERIFY_TTL = timedelta(hours=48)
RESET_TTL = timedelta(minutes=30)
# Two browser tabs may refresh at the same moment; within this window a reused
# token is treated as a race, not as theft.
REFRESH_REUSE_GRACE = timedelta(seconds=10)

# Hash of a random password, verified against when the email doesn't exist, so
# "unknown email" and "wrong password" take the same time (no timing oracle).
_DUMMY_HASH = hash_password(new_opaque_token())


# --- Errors (codes are stable: the web app translates by code) -----------------
class InvalidCredentialsError(AppError):
    """Email or password is wrong (deliberately not saying which)."""

    status_code = 401
    code = "invalid_credentials"
    title = "Invalid email or password"


class EmailNotVerifiedError(AppError):
    """The password was right but the email isn't verified yet."""

    status_code = 403
    code = "email_not_verified"
    title = "Email not verified"


class NotInstructorError(AppError):
    """They chose "instructor" on the login page, but the account is a student's (#482)."""

    status_code = 403
    code = "not_instructor"
    title = "Not an instructor's account"


class AccountDisabledError(AppError):
    """The account was disabled by an admin."""

    status_code = 403
    code = "account_disabled"
    title = "Account disabled"


class InvalidTokenError(AppError):
    """The link is invalid, expired or already used."""

    status_code = 400
    code = "invalid_token"
    title = "This link is invalid or has expired"


class WeakPasswordError(AppError):
    """The password is too weak (breached or based on the email)."""

    status_code = 422
    code = "weak_password"
    title = "Password is too weak"


class WrongPasswordError(AppError):
    """The current password given to change the password is wrong (#251).

    A 400, not a 401: the caller is logged in, and the web app treats 401 as
    "session over".
    """

    status_code = 400
    code = "wrong_password"
    title = "Your current password is wrong"


class StaffAccountError(AppError):
    """Admins and instructors can't delete their own account (#159).

    Removing staff changes who runs courses and who audits; an owner does it.
    """

    status_code = 409
    code = "staff_account"
    title = "Staff accounts are closed by an administrator"


class ManagedAccountError(AppError):
    """Only the guardian (#373) or the school (#382) can do this to a child's account."""

    status_code = 409
    code = "managed_account"
    title = "Ask the person who manages this account"


class ConsentNeededError(AppError):
    """The guardian hasn't agreed to this account, or took it back (#373)."""

    status_code = 403
    code = "consent_needed"
    title = "Your guardian needs to agree first"


class DeviceLimitError(AppError):
    """A student is already signed in on the maximum number of devices (#168).

    The client may retry with ``sign_out_oldest`` to end the least recently
    used session and continue.
    """

    status_code = 409
    code = "device_limit"
    title = "Signed in on too many devices"


class MfaTokenError(AppError):
    """The step between password and code expired or is invalid: log in again."""

    status_code = 401
    code = "mfa_expired"
    title = "This sign-in step expired; log in again"


class InvalidMfaCodeError(AppError):
    """The authenticator or recovery code is wrong, already used or too old."""

    status_code = 401
    code = "invalid_mfa_code"
    title = "That code didn't work"


class MfaStateError(AppError):
    """The request doesn't fit the account's MFA state (e.g. already turned on)."""

    status_code = 409
    code = "mfa_state"
    title = "Two-step sign-in is not in the expected state"


# --- Helpers -----------------------------------------------------------------
def _now() -> datetime:
    return datetime.now(UTC)


async def _user_by_email(session: AsyncSession, email: str) -> User | None:
    """Find a user by email (case-insensitive) in the current tenant."""
    result = await session.scalar(
        select(User).where(User.tenant_id == current_tenant(), User.email == email)
    )
    return result


async def _user_by_login(session: AsyncSession, login: str) -> User | None:
    """Find a user by what they type to log in: an email, or a child's username (#373)."""
    if "@" in login:
        return await _user_by_email(session, login)
    return await session.scalar(
        select(User).where(User.tenant_id == current_tenant(), User.username == login)
    )


def _login_of(user: User) -> str:
    """The email or username a password must not contain."""
    return user.email or user.username or ""


async def validate_password(settings: Settings, password: str, email: str) -> None:
    """Reject passwords that contain the email name (or username) or appear in known breaches.

    Raises:
        WeakPasswordError: With ``reason`` "similar_to_email" or "breached".
    """
    # The part before "@" is the first thing attackers try.
    local_part = email.split("@", 1)[0].lower()
    if len(local_part) >= 4 and local_part in password.lower():
        raise WeakPasswordError(
            "Don't use your email address in your password.", reason="similar_to_email"
        )
    if settings.hibp_enabled and await is_breached(password):
        raise WeakPasswordError(
            "This password appeared in a data breach. Choose another.", reason="breached"
        )


async def _void_links(session: AsyncSession, user: User, *purposes: str) -> None:
    """Make the unused links of these purposes stop working."""
    await session.execute(
        update(OneTimeToken)
        .where(
            OneTimeToken.tenant_id == current_tenant(),
            OneTimeToken.user_id == user.id,
            OneTimeToken.purpose.in_(purposes),
            OneTimeToken.used_at.is_(None),
        )
        .values(used_at=_now())
    )


async def _issue_one_time_token(
    session: AsyncSession, user: User, purpose: str, ttl: timedelta, *, email: str | None = None
) -> str:
    """Create a new single-use token for ``user`` and invalidate older ones.

    Returns:
        The plain token (only ever sent by email; the database keeps its hash).
    """
    # Only the newest link works.
    await _void_links(session, user, purpose)
    token = new_opaque_token()
    session.add(
        OneTimeToken(
            tenant_id=user.tenant_id,
            user_id=user.id,
            purpose=purpose,
            token_hash=hash_token(token),
            expires_at=_now() + ttl,
            email=email,
        )
    )
    await session.flush()
    return token


async def _consume_one_time_token(session: AsyncSession, token: str, purpose: str) -> User:
    """Validate and use up a token; return its user."""
    return (await _consume_token(session, token, purpose))[0]


async def _consume_token(
    session: AsyncSession, token: str, purpose: str
) -> tuple[User, OneTimeToken]:
    """Validate and use up a token; return its user and the token's row.

    Raises:
        InvalidTokenError: Unknown, expired, already used, or wrong purpose.
    """
    # Lock the row so two concurrent requests can't both use the same token.
    record = await session.scalar(
        select(OneTimeToken)
        .where(
            OneTimeToken.tenant_id == current_tenant(),
            OneTimeToken.token_hash == hash_token(token),
            OneTimeToken.purpose == purpose,
        )
        .with_for_update()
    )
    if record is None or record.used_at is not None or record.expires_at <= _now():
        raise InvalidTokenError()
    record.used_at = _now()
    user = await session.get(User, record.user_id)
    if user is None or not user.is_active:
        raise InvalidTokenError()
    return user, record


async def _send_verification(session: AsyncSession, user: User) -> None:
    """Issue a verification token and publish the event that emails it."""
    token = await _issue_one_time_token(session, user, "verify_email", VERIFY_TTL)
    await publish_event(
        session,
        "auth.verification_requested",
        {
            "user_id": str(user.id),
            "email": user.email,
            "name": user.full_name,
            "locale": user.locale,
            "token": token,
            "expires_hours": int(VERIFY_TTL.total_seconds() // 3600),
        },
    )


# --- Accounts ----------------------------------------------------------------
async def signup(
    session: AsyncSession,
    settings: Settings,
    *,
    email: str,
    password: str,
    full_name: str,
    locale: str,
    terms: TermsIn,
    ip: str | None,
) -> None:
    """Create an unverified account and send the verification email.

    If the email already exists, nothing is created (an unverified account gets
    a fresh verification email), and the caller returns the same response.

    Raises:
        ConflictError: ``terms_changed``: the page showed older legal texts (#486).
    """
    check_version(terms)
    existing = await _user_by_email(session, email)
    if existing is not None:
        # Help people who lost the first email, without revealing anything to others.
        if existing.email_verified_at is None and existing.is_active:
            await _send_verification(session, existing)
        return

    await validate_password(settings, password, email)
    user = User(
        tenant_id=current_tenant(),
        email=email,
        password_hash=hash_password(password),
        full_name=full_name.strip(),
        locale=locale,
        role="student",
    )
    session.add(user)
    await session.flush()
    await record(session, user_id=user.id, place="signup", locale=terms.locale, ip=ip)
    await _send_verification(session, user)


async def verify_email(session: AsyncSession, token: str) -> User:
    """Mark the user's email verified using the token from the email link."""
    user = await _consume_one_time_token(session, token, "verify_email")
    user.email_verified_at = user.email_verified_at or _now()
    return user


async def resend_verification(session: AsyncSession, email: str) -> None:
    """Send a new verification email if the account exists and isn't verified."""
    user = await _user_by_email(session, email)
    if user is not None and user.is_active and user.email_verified_at is None:
        await _send_verification(session, user)


# --- Sessions ------------------------------------------------------------------
@dataclass
class IssuedSession:
    """Tokens handed to the client after login or refresh."""

    user: User
    access_token: str
    refresh_token: str
    session_id: UUID
    # When the refresh token stops working (the refresh cookie lives as long).
    refresh_expires_at: datetime
    # What the browser keeps so that we know it next time (#468); None after a refresh.
    browser_token: str | None = None

    @property
    def refresh_seconds_left(self) -> int:
        """Seconds until the refresh token expires (cookie Max-Age; never negative)."""
        return max(0, int((self.refresh_expires_at - _now()).total_seconds()))


@dataclass
class MfaChallenge:
    """The password was right; a second factor comes next (#149).

    ``step`` is "verify" (type a code) or "setup" (an admin or instructor who
    hasn't set up an authenticator app yet must do it now).
    """

    user: User
    step: str
    mfa_token: str


def _refresh_expiry(settings: Settings, user: User, previous: datetime | None) -> datetime:
    """When a new refresh token in a session expires (#252).

    Students: ``refresh_token_days`` from now, renewed on every refresh (sliding),
    so an active student is never logged out.
    Admins and instructors: ``staff_session_hours`` from the login, never
    extended (absolute), so they re-authenticate, with MFA, at least every 12h
    (ASVS 3.3.2). ``previous`` is the expiry of the token being rotated, which
    for staff already carries the login time plus the cap.
    """
    if user.role in PRIVILEGED_ROLES:
        return previous or _now() + timedelta(hours=settings.staff_session_hours)
    return _now() + timedelta(days=settings.refresh_token_days)


async def _new_refresh_token(
    session: AsyncSession,
    settings: Settings,
    user: User,
    family_id: UUID,
    user_agent: str | None,
    ip: str | None,
    *,
    mfa_passed: bool,
    expires_at: datetime,
    country: str | None = None,
    browser_hash: str | None = None,
) -> str:
    """Store a new hashed refresh token in ``family_id`` and return the plain token."""
    token = new_opaque_token()
    session.add(
        RefreshToken(
            tenant_id=user.tenant_id,
            user_id=user.id,
            family_id=family_id,
            token_hash=hash_token(token),
            expires_at=expires_at,
            user_agent=(user_agent or "")[:300] or None,
            ip_address=ip,
            country=country,
            mfa=mfa_passed,
            browser_hash=browser_hash,
        )
    )
    await session.flush()
    return token


def _access_token(settings: Settings, user: User, family_id: UUID, *, mfa_passed: bool) -> str:
    """Sign the access token for a session (``mfa_passed`` comes from the session)."""
    return issue_access_token(
        settings,
        user_id=user.id,
        tenant_id=user.tenant_id,
        role=user.role,
        session_id=family_id,
        mfa=mfa_passed,
    )


async def _start_session(
    session: AsyncSession,
    settings: Settings,
    user: User,
    *,
    user_agent: str | None,
    ip: str | None,
    mfa_passed: bool,
    country: str | None = None,
    browser: str | None = None,
) -> IssuedSession:
    """Begin a new refresh-token family for ``user`` and sign its first access token.

    ``browser`` is the value that this browser kept from an earlier sign-in, if
    any (#468). The owner hears about a browser that is new to the account.
    """
    browser = sign_ins.browser_token(browser)
    browser_hash = sign_ins.browser_hash(user.id, browser)
    # The first sign-in ever has nothing to compare with: silent.
    if user.last_login_at is not None and await sign_ins.is_worth_a_notice(
        session, user.id, browser_hash
    ):
        await _announce_new_browser(session, user, user_agent)
    user.last_login_at = _now()
    # Staff only: compare with earlier sign-ins before this one is stored (#154).
    if user.role in PRIVILEGED_ROLES:
        await _check_staff_location(session, user, country)
    family_id = new_id()
    expires_at = _refresh_expiry(settings, user, previous=None)
    refresh = await _new_refresh_token(
        session,
        settings,
        user,
        family_id,
        user_agent,
        ip,
        mfa_passed=mfa_passed,
        expires_at=expires_at,
        country=country,
        browser_hash=browser_hash,
    )
    # Students only: flag accounts used from too many places (#168).
    if user.role not in PRIVILEGED_ROLES:
        await _check_account_sharing(session, settings, user)
    access = _access_token(settings, user, family_id, mfa_passed=mfa_passed)
    return IssuedSession(user, access, refresh, family_id, expires_at, browser)


async def _announce_new_browser(session: AsyncSession, user: User, user_agent: str | None) -> None:
    """Email the owner that a browser new to the account signed in (#468).

    A guardian gets it for their child, in the guardian's language. An account
    without an address (made by a school) gets nothing.
    """
    reader = (await get_readers(session, {user.id})).get(user.id)
    if reader is None:
        return
    browser = sign_ins.describe(user_agent)
    await publish_event(
        session,
        "auth.new_browser",
        {
            "user_id": str(user.id),
            "email": reader.email,
            "name": reader.name,
            "locale": reader.locale,
            "student": reader.student,
            "browser": browser.name,
            "system": browser.system,
            "at": _now().isoformat(),
        },
    )


async def login(
    session: AsyncSession,
    settings: Settings,
    *,
    email: str,
    password: str,
    user_agent: str | None,
    ip: str | None,
    country: str | None = None,
    sign_out_oldest: bool = False,
    current_refresh: str | None = None,
    browser: str | None = None,
    as_instructor: bool = False,
) -> IssuedSession | MfaChallenge:
    """Check credentials and start a new session (refresh-token family).

    Accounts that need a second factor get an ``MfaChallenge`` instead: no
    session exists until the code step succeeds.

    Students are limited to ``max_devices`` sessions (#168). At the limit the
    login is refused, unless ``sign_out_oldest`` asks to end the least recently
    used session(s) to make room. The check runs once the password is proven.
    ``current_refresh`` is the refresh cookie the browser still holds, if any:
    signing in again on the same browser replaces that session, not a new slot.
    ``browser`` is what lets us recognise this browser (#468).
    ``as_instructor`` refuses accounts that don't teach (#482); an admin's may pass.

    Raises:
        InvalidCredentialsError, AccountDisabledError, EmailNotVerifiedError,
        NotInstructorError, DeviceLimitError.
    """
    user = await _user_by_login(session, email)
    # Always run one hash verification so timing doesn't reveal whether the email exists.
    if user is None or user.password_hash is None:
        verify_password(_DUMMY_HASH, password)
        LOGIN_FAILURES.labels("password").inc()
        raise InvalidCredentialsError()
    if not verify_password(user.password_hash, password):
        LOGIN_FAILURES.labels("password").inc()
        raise InvalidCredentialsError()
    if not user.is_active:
        raise AccountDisabledError()
    if user.awaiting_consent:
        raise ConsentNeededError()
    # A child's account has no email to confirm: a guardian or a school made it.
    if user.email is not None and user.email_verified_at is None:
        raise EmailNotVerifiedError()
    # Said only to somebody who knows the password.
    if as_instructor and user.role not in PRIVILEGED_ROLES:
        raise NotInstructorError()

    # Upgrade the stored hash if hashing parameters were strengthened since.
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)

    # Device limit (students): refuse, or make room when the student asked to.
    await _enforce_device_limit(
        session, settings, user, sign_out_oldest=sign_out_oldest, current_refresh=current_refresh
    )

    # Second factor: always for admins and instructors, and for anyone who turned it on.
    if user.mfa_enabled or user.role in PRIVILEGED_ROLES:
        step = "verify" if user.mfa_enabled else "setup"
        token = issue_mfa_token(settings, user_id=user.id, tenant_id=user.tenant_id)
        return MfaChallenge(user, step, token)
    return await _start_session(
        session,
        settings,
        user,
        user_agent=user_agent,
        ip=ip,
        mfa_passed=False,
        country=country,
        browser=browser,
    )


async def start_student_session(
    session: AsyncSession,
    settings: Settings,
    user: User,
    *,
    user_agent: str | None,
    ip: str | None,
    country: str | None,
    sign_out_oldest: bool,
    current_refresh: str | None,
    browser: str | None = None,
) -> IssuedSession:
    """Start a session for a student proven by another provider (#82).

    The device limit applies as at a password login. The caller has already
    refused disabled accounts and accounts that need a second factor.

    Raises:
        DeviceLimitError: at the limit and ``sign_out_oldest`` is False.
    """
    await _enforce_device_limit(
        session, settings, user, sign_out_oldest=sign_out_oldest, current_refresh=current_refresh
    )
    return await _start_session(
        session,
        settings,
        user,
        user_agent=user_agent,
        ip=ip,
        mfa_passed=False,
        country=country,
        browser=browser,
    )


# --- Device limit and account sharing (#168) ------------------------------------------
async def active_sessions(session: AsyncSession, user_id: UUID) -> list[UUID]:
    """The user's live sessions (one per device), least recently used first.

    A session is live while its current token (the one not yet replaced) is
    neither revoked nor expired. Its last use is when that token was issued,
    i.e. the last login or refresh.
    """
    rows = await session.execute(
        select(RefreshToken.family_id)
        .where(
            RefreshToken.tenant_id == current_tenant(),
            RefreshToken.user_id == user_id,
            RefreshToken.replaced_at.is_(None),
            RefreshToken.revoked_at.is_(None),
            RefreshToken.expires_at > _now(),
        )
        .order_by(RefreshToken.created_at, RefreshToken.id)
    )
    return list(rows.scalars())


async def _enforce_device_limit(
    session: AsyncSession,
    settings: Settings,
    user: User,
    *,
    sign_out_oldest: bool,
    current_refresh: str | None,
) -> None:
    """Keep a student under ``max_devices`` live sessions, counting the new one.

    Staff are exempt: their sessions already need MFA and end after 12 hours.

    Raises:
        DeviceLimitError: at the limit and ``sign_out_oldest`` is False.
    """
    if user.role in PRIVILEGED_ROLES:
        return
    # Lock the user row so two simultaneous logins can't both squeeze in.
    await session.execute(select(User.id).where(User.id == user.id).with_for_update())
    # Same browser signing in again: its old session gives way to the new one.
    if current_refresh:
        family_id = await session.scalar(
            select(RefreshToken.family_id).where(
                RefreshToken.tenant_id == current_tenant(),
                RefreshToken.user_id == user.id,
                RefreshToken.token_hash == hash_token(current_refresh),
            )
        )
        if family_id is not None:
            await revoke_family(session, family_id)
    live = await active_sessions(session, user.id)
    excess = len(live) - settings.max_devices + 1
    if excess <= 0:
        return
    if not sign_out_oldest:
        raise DeviceLimitError(
            f"You're signed in on {settings.max_devices} devices, the maximum.",
            max_devices=settings.max_devices,
        )
    # End the least recently used sessions to make room for this one.
    for family_id in live[:excess]:
        await revoke_family(session, family_id)
    log.info("device_limit_signed_out", user_id=str(user.id), sessions=excess)


async def _check_account_sharing(session: AsyncSession, settings: Settings, user: User) -> None:
    """Log an alert when a student's sessions come from too many places (#168).

    Counts the distinct IP addresses and countries of every token issued to
    the user (logins and refreshes) in the last 24 hours. The warning feeds the
    security alerts (#154); nothing is blocked automatically, because shared
    networks and mobile carriers change addresses often.
    """
    since = _now() - timedelta(hours=24)
    ips, countries = (
        await session.execute(
            select(
                func.count(distinct(RefreshToken.ip_address)),
                func.count(distinct(RefreshToken.country)),
            ).where(
                RefreshToken.tenant_id == current_tenant(),
                RefreshToken.user_id == user.id,
                RefreshToken.created_at >= since,
            )
        )
    ).one()
    if ips >= settings.sharing_alert_ips or countries >= settings.sharing_alert_countries:
        SHARING_ALERTS.inc()
        log.warning("account_sharing_suspected", user_id=str(user.id), ips=ips, countries=countries)


# --- Staff sign-ins from a new country (#154) -----------------------------------------
async def _check_staff_location(session: AsyncSession, user: User, country: str | None) -> None:
    """Raise a security signal when staff sign in from a country new to the account.

    Known countries are those of the account's stored sign-ins (kept for
    ``retention_sign_in_days``). The first sign-in with a country has nothing
    to compare with, and without the Cloudflare header there is no country:
    both stay silent. Nothing is blocked, because staff travel.
    """
    if country is None:
        return
    known = set(
        await session.scalars(
            select(distinct(RefreshToken.country)).where(
                RefreshToken.tenant_id == current_tenant(),
                RefreshToken.user_id == user.id,
                RefreshToken.country.is_not(None),
            )
        )
    )
    if known and country not in known:
        STAFF_NEW_LOCATIONS.inc()
        log.warning("staff_new_location", user_id=str(user.id), country=country)


# --- Two-step sign-in (#149) ---------------------------------------------------------
@dataclass
class MfaSetup:
    """What the setup screen shows: the QR code, and the secret for manual entry."""

    secret: str
    otpauth_uri: str
    qr_svg: str


async def _user_for_mfa_token(session: AsyncSession, settings: Settings, token: str) -> User:
    """The user who passed the password step, row-locked (codes are checked one at a time).

    Raises:
        MfaTokenError: Invalid or expired token, another academy, or a disabled account.
    """
    claims = verify_mfa_token(settings, token)
    if claims is None or claims.tenant_id != current_tenant():
        raise MfaTokenError()
    user = await session.get(User, claims.user_id, with_for_update=True)
    if user is None or not user.is_active:
        raise MfaTokenError()
    return user


def _decrypted_secret(settings: Settings, user: User) -> str:
    """The user's TOTP secret in plain text.

    Raises:
        MfaStateError: No secret stored, or it can't be decrypted (wrong key or tampered).
    """
    stored = user.mfa_secret_encrypted
    secret = (
        mfa.decrypt_secret(
            stored,
            user_id=user.id,
            encryption_key=settings.mfa_encryption_key.get_secret_value(),
        )
        if stored
        else None
    )
    if secret is None:
        raise MfaStateError()
    return secret


async def mfa_start(
    session: AsyncSession, settings: Settings, *, user_id: UUID, password: str
) -> MfaChallenge:
    """Begin the second step for someone who is already logged in (#402).

    From the settings page, or on the way to a page that needs it. The password
    comes first, so a stolen session can't add its own authenticator.

    Raises:
        UnauthorizedError: The account is gone or disabled.
        ManagedAccountError: A child's account; a guardian or a school looks after it.
        WrongPasswordError: Wrong, or the account has none yet (Google, #82).
    """
    user = await _user_with_password(session, user_id, password)
    if user.email is None:
        raise ManagedAccountError()
    step = "verify" if user.mfa_enabled else "setup"
    token = issue_mfa_token(settings, user_id=user.id, tenant_id=user.tenant_id)
    return MfaChallenge(user, step, token)


async def _user_with_password(session: AsyncSession, user_id: UUID, password: str) -> User:
    """The logged-in user, row-locked, once their password is proven again."""
    user = await session.get(User, user_id, with_for_update=True)
    if user is None or not user.is_active or user.tenant_id != current_tenant():
        raise UnauthorizedError()
    if user.password_hash is None or not verify_password(user.password_hash, password):
        raise WrongPasswordError()
    return user


async def mfa_setup(session: AsyncSession, settings: Settings, *, mfa_token: str) -> MfaSetup:
    """Create a new authenticator secret (not active until the first code is confirmed).

    Calling it again replaces the secret, for someone who restarts the setup.

    Raises:
        MfaTokenError, MfaStateError (MFA is already on).
    """
    user = await _user_for_mfa_token(session, settings, mfa_token)
    if user.mfa_enabled:
        raise MfaStateError()
    secret = mfa.new_secret()
    user.mfa_secret_encrypted = mfa.encrypt_secret(
        secret, user_id=user.id, encryption_key=settings.mfa_encryption_key.get_secret_value()
    )
    uri = mfa.otpauth_uri(secret, _login_of(user))
    return MfaSetup(secret, uri, mfa.qr_svg_data_uri(uri))


async def mfa_enable(
    session: AsyncSession,
    settings: Settings,
    *,
    mfa_token: str,
    code: str,
    user_agent: str | None,
    ip: str | None,
    country: str | None = None,
    browser: str | None = None,
) -> tuple[IssuedSession, list[str]]:
    """Confirm the first code, turn MFA on, issue recovery codes and log in.

    Returns:
        The new session and the plain recovery codes (shown once, stored hashed).

    Raises:
        MfaTokenError, MfaStateError (already on, or setup not started),
        InvalidMfaCodeError.
    """
    user = await _user_for_mfa_token(session, settings, mfa_token)
    if user.mfa_enabled:
        raise MfaStateError()
    step = mfa.match_step(_decrypted_secret(settings, user), code, after_step=user.mfa_last_step)
    if step is None:
        LOGIN_FAILURES.labels("mfa").inc()
        raise InvalidMfaCodeError()
    user.mfa_enabled = True
    user.mfa_last_step = step

    # A fresh set of recovery codes replaces any earlier one.
    await session.execute(delete(MfaRecoveryCode).where(MfaRecoveryCode.user_id == user.id))
    codes = mfa.new_recovery_codes()
    session.add_all(
        MfaRecoveryCode(
            tenant_id=user.tenant_id, user_id=user.id, code_hash=mfa.hash_recovery_code(c)
        )
        for c in codes
    )
    log.info("mfa_enabled", user_id=str(user.id))
    # Every session from before had only the password: they end, on this device too.
    await logout_everywhere(session, user.id)
    await _announce_second_step(session, user, on=True)
    issued = await _start_session(
        session,
        settings,
        user,
        user_agent=user_agent,
        ip=ip,
        mfa_passed=True,
        country=country,
        browser=browser,
    )
    return issued, codes


async def mfa_verify(
    session: AsyncSession,
    settings: Settings,
    *,
    mfa_token: str,
    code: str,
    user_agent: str | None,
    ip: str | None,
    country: str | None = None,
    current_refresh: str | None = None,
    browser: str | None = None,
) -> IssuedSession:
    """Finish logging in with an authenticator code or a recovery code.

    ``current_refresh`` is the session this browser still holds, if any: the new
    one takes its place instead of a second device slot (#168).

    Raises:
        MfaTokenError, MfaStateError (MFA isn't on), InvalidMfaCodeError.
    """
    user = await _user_for_mfa_token(session, settings, mfa_token)
    if not user.mfa_enabled:
        raise MfaStateError()
    await _accept_code(session, settings, user, code)
    await logout(session, current_refresh)
    return await _start_session(
        session,
        settings,
        user,
        user_agent=user_agent,
        ip=ip,
        mfa_passed=True,
        country=country,
        browser=browser,
    )


async def mfa_disable(
    session: AsyncSession, settings: Settings, *, user_id: UUID, password: str, code: str
) -> None:
    """Turn the second step off with both proofs, and end every session (#402).

    Raises:
        UnauthorizedError, WrongPasswordError, InvalidMfaCodeError.
        MfaStateError: It isn't on, or the account's role can't be without it.
    """
    user = await _user_with_password(session, user_id, password)
    if not user.mfa_enabled or user.role in PRIVILEGED_ROLES:
        raise MfaStateError()
    await _accept_code(session, settings, user, code)
    await _forget_second_step(session, user)
    await _announce_second_step(session, user, on=False)
    log.warning("mfa_disabled", user_id=str(user.id))


async def _accept_code(session: AsyncSession, settings: Settings, user: User, code: str) -> None:
    """Use up an authenticator code or a recovery code of a row-locked user.

    Raises:
        InvalidMfaCodeError, MfaStateError (the stored secret can't be read).
    """
    if mfa.looks_like_recovery_code(code):
        # Recovery codes work once each.
        record = await session.scalar(
            select(MfaRecoveryCode)
            .where(
                MfaRecoveryCode.user_id == user.id,
                MfaRecoveryCode.code_hash == mfa.hash_recovery_code(code),
                MfaRecoveryCode.used_at.is_(None),
            )
            .with_for_update()
        )
        if record is None:
            LOGIN_FAILURES.labels("mfa").inc()
            raise InvalidMfaCodeError()
        record.used_at = _now()
        log.warning("mfa_recovery_code_used", user_id=str(user.id))
    else:
        # Authenticator code: a code (or an older one) that already worked is refused.
        step = mfa.match_step(
            _decrypted_secret(settings, user), code, after_step=user.mfa_last_step
        )
        if step is None:
            LOGIN_FAILURES.labels("mfa").inc()
            raise InvalidMfaCodeError()
        user.mfa_last_step = step


async def _forget_second_step(session: AsyncSession, user: User) -> None:
    """Remove the authenticator and the recovery codes, and end every session."""
    user.mfa_enabled = False
    user.mfa_secret_encrypted = None
    user.mfa_last_step = None
    await session.execute(delete(MfaRecoveryCode).where(MfaRecoveryCode.user_id == user.id))
    await logout_everywhere(session, user.id)


async def _announce_second_step(session: AsyncSession, user: User, *, on: bool) -> None:
    """Email the owner that the second step was turned on or off (ASVS 2.2.3, #402)."""
    await publish_event(
        session,
        "auth.second_step_changed",
        {
            "user_id": str(user.id),
            "email": user.email or "",
            "name": user.full_name,
            "locale": user.locale,
            "on": on,
        },
    )


async def mfa_reset(session: AsyncSession, email: str) -> bool:
    """Turn MFA off for a user who lost both phone and recovery codes (ops tool).

    Their sessions end. An admin or instructor sets it up again at the next login,
    the staff of an organisation before its pages open.
    Returns False if the email is unknown.
    """
    user = await _user_by_email(session, email)
    if user is None:
        return False
    await _forget_second_step(session, user)
    await _announce_second_step(session, user, on=False)
    log.warning("mfa_reset", user_id=str(user.id))
    return True


async def revoke_family(session: AsyncSession, family_id: UUID) -> None:
    """Revoke every token of a session family (logout or theft detected)."""
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=_now())
    )


async def refresh(
    session: AsyncSession,
    settings: Settings,
    *,
    refresh_token: str,
    user_agent: str | None,
    ip: str | None,
    country: str | None = None,
) -> IssuedSession | None:
    """Exchange a refresh token for new tokens (rotation with reuse detection).

    Returns None when the refresh is rejected (unknown, expired, revoked or
    replayed token). Rejections don't raise, because a replayed token must revoke
    the session AND that revocation must commit: the caller answers 401 while
    letting the transaction commit.
    """
    # Lock the token row: concurrent refreshes of the same token are serialised.
    record = await session.scalar(
        select(RefreshToken)
        .where(
            RefreshToken.tenant_id == current_tenant(),
            RefreshToken.token_hash == hash_token(refresh_token),
        )
        .with_for_update()
    )
    if record is None or record.revoked_at is not None or record.expires_at <= _now():
        return None

    # Already rotated: either a race between tabs (just now) or a stolen token replayed.
    if record.replaced_at is not None:
        if _now() - record.replaced_at > REFRESH_REUSE_GRACE:
            log.warning(
                "refresh_token_reuse_detected",
                family_id=str(record.family_id),
                user_id=str(record.user_id),
            )
            await revoke_family(session, record.family_id)
        return None

    user = await session.get(User, record.user_id)
    if user is None or not user.is_active or user.awaiting_consent:
        await revoke_family(session, record.family_id)
        return None
    # A session that skipped MFA can't continue once the account is an admin or
    # instructor (promoted, or a session from before MFA was required).
    if user.role in PRIVILEGED_ROLES and not record.mfa:
        await revoke_family(session, record.family_id)
        return None

    # Rotate: retire the presented token and issue its successor in the same family.
    record.replaced_at = _now()
    # Staff sessions keep the login-time expiry; students' slides forward.
    expires_at = _refresh_expiry(settings, user, previous=record.expires_at)
    new_refresh = await _new_refresh_token(
        session,
        settings,
        user,
        record.family_id,
        user_agent,
        ip,
        mfa_passed=record.mfa,
        expires_at=expires_at,
        country=country,
        browser_hash=record.browser_hash,
    )
    access = _access_token(settings, user, record.family_id, mfa_passed=record.mfa)
    return IssuedSession(user, access, new_refresh, record.family_id, expires_at)


async def logout(session: AsyncSession, refresh_token: str | None) -> None:
    """End the session that owns ``refresh_token`` (no error if unknown)."""
    if not refresh_token:
        return
    record = await session.scalar(
        select(RefreshToken).where(
            RefreshToken.tenant_id == current_tenant(),
            RefreshToken.token_hash == hash_token(refresh_token),
        )
    )
    if record is not None:
        await revoke_family(session, record.family_id)


async def logout_everywhere(
    session: AsyncSession, user_id: UUID, *, keep: UUID | None = None
) -> None:
    """Revoke the user's sessions on every device, except the session ``keep``."""
    query = update(RefreshToken).where(
        RefreshToken.tenant_id == current_tenant(),
        RefreshToken.user_id == user_id,
        RefreshToken.revoked_at.is_(None),
    )
    if keep is not None:
        query = query.where(RefreshToken.family_id != keep)
    await session.execute(query.values(revoked_at=_now()))


# --- Password reset --------------------------------------------------------------
async def request_password_reset(session: AsyncSession, email: str) -> None:
    """Email a reset link if the account exists and is active (silent otherwise)."""
    user = await _user_by_email(session, email)
    if user is None or not user.is_active:
        return
    token = await _issue_one_time_token(session, user, "reset_password", RESET_TTL)
    await publish_event(
        session,
        "auth.password_reset_requested",
        {
            "user_id": str(user.id),
            "email": user.email,
            "name": user.full_name,
            "locale": user.locale,
            "token": token,
            "expires_minutes": int(RESET_TTL.total_seconds() // 60),
        },
    )


async def confirm_password_reset(
    session: AsyncSession, settings: Settings, *, token: str, new_password: str
) -> None:
    """Set a new password and sign the user out everywhere."""
    user = await _consume_one_time_token(session, token, "reset_password")
    await validate_password(settings, new_password, _login_of(user))
    user.password_hash = hash_password(new_password)
    # Receiving the email proves ownership of the address.
    user.email_verified_at = user.email_verified_at or _now()
    # Whoever knew the old password may have asked for another email (#435).
    await _void_links(session, user, "new_email")
    # A reset usually means the old password may be compromised: end all sessions.
    await logout_everywhere(session, user.id)
    await _announce_password_changed(session, user)


# --- An account becomes its student's own (#412) ---------------------------------------
async def request_own_email(
    session: AsyncSession, *, user_id: UUID, email: str, password: str
) -> None:
    """Email a link to the address that a grown-up student wants for their account.

    An address that already has an account gets nothing, and the caller can't
    tell. The ``family`` module has checked the age.

    Raises:
        UnauthorizedError: The account is gone or disabled.
        WrongPasswordError: ``password`` is wrong.
        ConflictError: The account has an email already (``has_email``).
    """
    user = await _user_with_password(session, user_id, password)
    if user.email is not None:
        raise ConflictError("This account has an email.", reason="has_email")
    if await _user_by_email(session, email) is not None:
        return
    token = await _issue_one_time_token(session, user, "own_email", VERIFY_TTL, email=email)
    await publish_event(
        session,
        "auth.own_email_requested",
        {
            "user_id": str(user.id),
            "email": email,
            "name": user.full_name,
            "locale": user.locale,
            "token": token,
            "expires_hours": int(VERIFY_TTL.total_seconds() // 3600),
        },
    )


async def confirm_own_email(
    session: AsyncSession, settings: Settings, *, token: str, new_password: str
) -> None:
    """Give the account its email and a new password; nobody else owns it from now on.

    The guardian or school may know the old password, so the student chooses
    another and every session ends.

    Raises:
        InvalidTokenError: Unknown, expired or used, or the address got an account since.
        WeakPasswordError: The password is too easy to guess, or is the old one
            (``same_as_old``).
    """
    user, record = await _consume_token(session, token, "own_email")
    if user.email is not None or record.email is None:
        raise InvalidTokenError()
    if user.password_hash is not None and verify_password(user.password_hash, new_password):
        raise WeakPasswordError("Choose a new password.", reason="same_as_old")
    await validate_password(settings, new_password, record.email)
    user.email = record.email
    user.email_verified_at = _now()
    user.guardian_id = None
    user.school_account = False
    user.awaiting_consent = False
    user.password_hash = hash_password(new_password)
    try:
        await session.flush()
    except IntegrityError as error:
        # Somebody signed up with the address after the link was sent.
        raise InvalidTokenError() from error
    await logout_everywhere(session, user.id)
    log.info("account_handed_over", user_id=str(user.id))


# --- Another email for the account (#435) ------------------------------------------------
def mask_email(email: str) -> str:
    """``n•••@gmail.com``: enough for the owner, not for whoever reads the old mailbox now."""
    name, _, domain = email.partition("@")
    return f"{name[:1]}•••@{domain}"


async def _tell_old_address(session: AsyncSession, user: User, *, new: str, done: bool) -> None:
    """Tell the address the account has now about a change, asked for or done."""
    await publish_event(
        session,
        "auth.email_change_announced",
        {
            "user_id": str(user.id),
            "email": user.email,
            "name": user.full_name,
            "locale": user.locale,
            "new_email": mask_email(new),
            "done": done,
        },
    )


async def request_new_email(
    session: AsyncSession, *, user_id: UUID, email: str, password: str
) -> None:
    """Email a link to the address the caller wants for their account.

    Nothing changes before it is opened. The old address hears about it at once,
    while its owner can still stop it by resetting the password. An address that
    already has an account gets nothing, and the caller can't tell.

    Raises:
        UnauthorizedError: The account is gone or disabled.
        WrongPasswordError: ``password`` is wrong, or the account has none.
        ManagedAccountError: A child's or a school's account has no email.
        ConflictError: It is the account's email already (``same_email``).
    """
    user = await _user_with_password(session, user_id, password)
    if user.email is None:
        raise ManagedAccountError()
    if user.email.lower() == email.lower():
        raise ConflictError("The account has this email.", reason="same_email")
    # Told in both cases, or the old mailbox would show whether the address is taken.
    await _tell_old_address(session, user, new=email, done=False)
    if await _user_by_email(session, email) is not None:
        await _void_links(session, user, "new_email")
        return
    token = await _issue_one_time_token(session, user, "new_email", VERIFY_TTL, email=email)
    await publish_event(
        session,
        "auth.new_email_requested",
        {
            "user_id": str(user.id),
            "email": email,
            "name": user.full_name,
            "locale": user.locale,
            "token": token,
            "expires_hours": int(VERIFY_TTL.total_seconds() // 3600),
        },
    )


async def confirm_new_email(
    session: AsyncSession, *, token: str, refresh_token: str | None
) -> None:
    """Give the account the address its link went to, and end the other sessions.

    A linked Google account stays linked: Google is found by its permanent id, not
    by the email.

    Args:
        session: The database session.
        token: From the link.
        refresh_token: This browser's, whose session stays if it is the same person's.

    Raises:
        InvalidTokenError: Unknown, expired or used, or the address got an account since.
    """
    user, record = await _consume_token(session, token, "new_email")
    if user.email is None or record.email is None:
        raise InvalidTokenError()
    await _tell_old_address(session, user, new=record.email, done=True)
    user.email = record.email
    user.email_verified_at = _now()
    try:
        await session.flush()
    except IntegrityError as error:
        # Somebody signed up with the address after the link was sent.
        raise InvalidTokenError() from error
    # A reset link that waits in the old mailbox must not open the account.
    await _void_links(session, user, "reset_password", "verify_email", "new_email")
    here = await session.scalar(
        select(RefreshToken.family_id).where(
            RefreshToken.tenant_id == current_tenant(),
            RefreshToken.user_id == user.id,
            RefreshToken.token_hash == hash_token(refresh_token or ""),
        )
    )
    await logout_everywhere(session, user.id, keep=here)
    log.info("email_changed", user_id=str(user.id))


async def _announce_password_changed(session: AsyncSession, user: User) -> None:
    """Email the owner that the password changed (ASVS 2.2.3, #251).

    If someone else changed it, this email is how the owner finds out.
    """
    contact = await get_user_contact(session, user.id)
    await publish_event(
        session,
        "auth.password_changed",
        {
            "user_id": str(user.id),
            # A child's guardian gets it (#373).
            "email": contact.email if contact else "",
            "name": user.full_name,
            "locale": user.locale,
        },
    )


async def change_password(
    session: AsyncSession,
    settings: Settings,
    *,
    user_id: UUID,
    session_id: UUID,
    current_password: str,
    new_password: str,
) -> None:
    """Change a logged-in user's password (#251, ASVS 2.1.5).

    Needs the current password, so a stolen session alone can't take over the
    account. Every other session is signed out; the caller's session stays.

    Raises:
        UnauthorizedError: The account is gone or disabled.
        WrongPasswordError: ``current_password`` is wrong.
        WeakPasswordError: ``new_password`` fails the strength checks.
    """
    user = await session.get(User, user_id)
    if user is None or not user.is_active or user.tenant_id != current_tenant():
        raise UnauthorizedError()
    # Accounts without a password (none today) can't prove the current one.
    if user.password_hash is None or not verify_password(user.password_hash, current_password):
        raise WrongPasswordError()
    await validate_password(settings, new_password, _login_of(user))
    user.password_hash = hash_password(new_password)
    # Whoever knew the old password may have asked for another email (#435).
    await _void_links(session, user, "new_email")
    # End every other session; this device stays logged in.
    await logout_everywhere(session, user.id, keep=session_id)
    await _announce_password_changed(session, user)


# --- Public helpers for other modules -----------------------------------------------
@dataclass(frozen=True)
class UserContact:
    """Name of a user and the email to write to, for receipts and payment providers.

    For a child's account ``email`` is the guardian's (#373): messages about a
    child always go to the adult. It is empty for a school's account (#382): the
    mailer drops those messages.
    """

    user_id: UUID
    email: str
    full_name: str
    locale: str
    # As the user typed it in their profile; None when they gave none.
    phone: str | None = None
    role: str = "student"
    # Set for a child's account.
    guardian_id: UUID | None = None


async def get_user_contact(session: AsyncSession, user_id: UUID) -> UserContact | None:
    """Return a user's contact details in the current tenant (None if unknown)."""
    return (await get_user_contacts(session, {user_id})).get(user_id)


@dataclass(frozen=True)
class UserAccount:
    """Who an email belongs to, with the role (admin screens that assign staff)."""

    user_id: UUID
    email: str
    full_name: str
    role: str
    is_active: bool


async def find_user_by_email(session: AsyncSession, email: str) -> UserAccount | None:
    """Look up an account by email in the current tenant (None if unknown)."""
    user = await _user_by_email(session, email.strip().lower())
    if user is None:
        return None
    return UserAccount(user.id, user.email or "", user.full_name, user.role, user.is_active)


async def get_user_contacts(session: AsyncSession, user_ids: set[UUID]) -> dict[UUID, UserContact]:
    """Contact details for many users in one query (admin lists), keyed by id."""
    if not user_ids:
        return {}
    guardian = aliased(User)
    rows = await session.execute(
        select(User, guardian.email)
        .outerjoin(guardian, guardian.id == User.guardian_id)
        .where(User.tenant_id == current_tenant(), User.id.in_(user_ids))
    )
    return {
        u.id: UserContact(
            u.id,
            u.email or guardian_email or "",
            u.full_name,
            u.locale,
            u.phone,
            u.role,
            u.guardian_id,
        )
        for u, guardian_email in rows
    }


async def active_users(session: AsyncSession, user_ids: set[UUID]) -> set[UUID]:
    """Those of ``user_ids`` whose account is open: not suspended, not deleted."""
    if not user_ids:
        return set()
    return set(
        await session.scalars(
            select(User.id).where(
                User.tenant_id == current_tenant(), User.id.in_(user_ids), User.is_active
            )
        )
    )


@dataclass(frozen=True)
class Reader:
    """Who reads an email about a student: the student, or the guardian of a child."""

    email: str
    name: str
    locale: str
    # The child's name when a guardian reads it, else empty.
    student: str


async def get_readers(session: AsyncSession, user_ids: set[UUID]) -> dict[UUID, Reader]:
    """Who to write to about each student, in their language, by student id.

    Accounts without an address (made by a school) are left out.
    """
    students = await get_user_contacts(session, user_ids)
    guardians = await get_user_contacts(
        session, {c.guardian_id for c in students.values() if c.guardian_id}
    )
    out = {}
    for user_id, student in students.items():
        reader = guardians.get(student.guardian_id, student) if student.guardian_id else student
        if reader.email:
            child = student.full_name if reader is not student else ""
            out[user_id] = Reader(reader.email, reader.full_name, reader.locale, child)
    return out


async def list_user_ids(session: AsyncSession) -> list[UUID]:
    """Every account of the current tenant, deleted ones too (tracing a leak, #165)."""
    rows = await session.scalars(select(User.id).where(User.tenant_id == current_tenant()))
    return list(rows)


# --- Privacy: export, deletion and retention (#159) ---------------------------------
# The email a deleted account gets: unique per user, on a domain we own, never sent to.
DELETED_EMAIL = "deleted-{hex}@deleted.edurima.com"


async def export_my_data(session: AsyncSession, user_id: UUID) -> dict[str, Any]:
    """Everything the platform holds about the caller, by section (PDPL right of access).

    Raises:
        UnauthorizedError: The account is gone or disabled.
    """
    user = await session.get(User, user_id)
    if user is None or not user.is_active or user.tenant_id != current_tenant():
        raise UnauthorizedError()
    return {"exported_at": _now().isoformat(), **await export_user_data(session, user.id)}


async def delete_account(session: AsyncSession, *, user_id: UUID, password: str) -> None:
    """Delete the caller's account at their request (PDPL right of erasure).

    Needs the password again, so an open session alone can't do it. Every
    module erases its own data first; then the account row is anonymised
    (not dropped, because purchase records the law makes us keep point to it),
    sign-in records and MFA data are deleted, every session ends, and queued
    events or emails that name the person are dropped.

    Raises:
        UnauthorizedError: The account is gone or disabled.
        StaffAccountError: Admins and instructors are closed by an operator.
        ManagedAccountError: A child's account is deleted by the guardian (#373),
            and a school's by the school (#382).
        WrongPasswordError: ``password`` is wrong.
    """
    user = await session.get(User, user_id)
    if user is None or not user.is_active or user.tenant_id != current_tenant():
        raise UnauthorizedError()
    if user.role in PRIVILEGED_ROLES:
        raise StaffAccountError()
    if user.email is None:
        raise ManagedAccountError()
    if user.password_hash is None or not verify_password(user.password_hash, password):
        raise WrongPasswordError()
    await erase_account(session, user)


async def erase_account(session: AsyncSession, user: User) -> None:
    """Erase every module's data about ``user``, then anonymise the account.

    The caller has already checked who is asking.
    """
    # Lock the row so a parallel request can't act on a half-deleted account.
    await session.execute(select(User.id).where(User.id == user.id).with_for_update())
    original_email = user.email

    # Other modules first (waitlists...), while the account still exists.
    erased = await erase_user_data(session, user.id)

    # Sign-in history, one-time links and MFA recovery codes go entirely.
    for model in (RefreshToken, OneTimeToken, MfaRecoveryCode):
        await session.execute(
            delete(model).where(model.tenant_id == current_tenant(), model.user_id == user.id)
        )
    # Messages about a child went to the guardian's address: only the id finds them,
    # or the guardian's own messages would go too.
    await purge_queue_rows_for(session, original_email, user.id)

    # Anonymise the account: nothing left identifies the person, and no one can log in.
    user.email = DELETED_EMAIL.format(hex=user.id.hex)
    user.username = None
    user.guardian_id = None
    user.school_account = False
    user.full_name = ""
    user.phone = None
    user.password_hash = None
    user.google_sub = None
    user.is_active = False
    user.email_verified_at = None
    user.last_login_at = None
    user.mfa_enabled = False
    user.mfa_secret_encrypted = None
    user.mfa_last_step = None
    user.deleted_at = _now()
    await session.flush()
    log.info("account_deleted", user_id=str(user.id), erased=erased)


async def purge_old_auth_records(session: AsyncSession, settings: Settings) -> int:
    """Delete sign-in records and one-time tokens past retention; return the count.

    A sign-in record (refresh token: IP, browser, country) is a security log.
    It is kept ``retention_sign_in_days`` after it stopped being usable
    (expired, revoked or replaced). One-time links go a week after expiry.
    """
    now = _now()
    cutoff = now - timedelta(days=settings.retention_sign_in_days)
    sign_ins = await session.execute(
        delete(RefreshToken).where(
            RefreshToken.tenant_id == current_tenant(),
            RefreshToken.created_at < cutoff,
            func.coalesce(
                RefreshToken.revoked_at, RefreshToken.replaced_at, RefreshToken.expires_at
            )
            < cutoff,
        )
    )
    links = await session.execute(
        delete(OneTimeToken).where(
            OneTimeToken.tenant_id == current_tenant(),
            OneTimeToken.expires_at < now - timedelta(days=7),
        )
    )
    return int(sign_ins.rowcount or 0) + int(links.rowcount or 0)  # type: ignore[attr-defined]
