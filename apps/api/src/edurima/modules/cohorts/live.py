"""Live-session access: join windows, instructor controls and Jitsi tokens (#29, #175).

Access rights vs. technical tokens (docs/architecture/security.md §7):
- The RIGHT to join comes from an active enrollment and lasts until the
  instructor ends the session (not the scheduled end), so overruns never kick
  anyone out.
- The Jitsi JWT is a short-lived ENTRY ticket. The web page asks for a fresh one
  on every (re)connect, so a copied room link is useless to anyone else while
  students never notice the expiry.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings
from edurima.core.errors import ConflictError, ForbiddenError, NotFoundError
from edurima.core.names import short_name
from edurima.core.tenancy import current_tenant
from edurima.modules.cohorts.models import CohortSession

# The entry ticket only needs to survive the redirect into the room.
JOIN_TOKEN_TTL = timedelta(minutes=5)
STAFF_ROLES = ("instructor", "admin")


@dataclass(frozen=True)
class JoinWindow:
    """Whether joining is possible now, and why not if it isn't."""

    open: bool
    # "open", "not_open_yet", "ended" or "cancelled".
    reason: str


def join_window(s: CohortSession, settings: Settings, now: datetime | None = None) -> JoinWindow:
    """Decide whether a session can be joined at ``now``.

    Opens ``join_opens_minutes_before`` the start; stays open until the
    instructor ends it, with a hard cap long after the planned end in case they
    forget.
    """
    now = now or datetime.now(UTC)
    if s.status == "cancelled":
        return JoinWindow(False, "cancelled")
    if s.status == "ended":
        return JoinWindow(False, "ended")
    opens = s.starts_at - timedelta(minutes=settings.join_opens_minutes_before)
    hard_close = (
        s.starts_at
        + timedelta(minutes=s.duration_minutes)
        + timedelta(hours=settings.join_hard_close_hours_after_end)
    )
    if now < opens:
        return JoinWindow(False, "not_open_yet")
    if now > hard_close:
        return JoinWindow(False, "ended")
    return JoinWindow(True, "open")


async def get_session(session: AsyncSession, session_id: UUID) -> CohortSession:
    """Return a cohort session of the current tenant.

    Raises:
        NotFoundError: Unknown id.
    """
    record = await session.scalar(
        select(CohortSession).where(
            CohortSession.tenant_id == current_tenant(), CohortSession.id == session_id
        )
    )
    if record is None:
        raise NotFoundError("Session not found.")
    return record


@dataclass(frozen=True)
class JoinTicket:
    """What the web page needs to open the Jitsi room."""

    domain: str
    room: str
    token: str
    expires_at: datetime


def issue_join_ticket(
    settings: Settings,
    s: CohortSession,
    *,
    user_id: UUID,
    name: str,
    email: str,
    role: str,
    young: bool = False,
) -> JoinTicket:
    """Sign a Jitsi JWT for one person and one room.

    Staff (instructor/admin) join as moderators and may record; students can't.
    The display name is locked to the account name, so attendance is attributable.
    A young student (``young``) appears as "Omar A.", and their guardian's email
    stays out of the room (#375).

    Raises:
        ConflictError: The session isn't joinable right now (``reason`` says why).
    """
    window = join_window(s, settings)
    is_staff = role in STAFF_ROLES
    # Staff may enter early to prepare, but never after the session ended.
    if not window.open and not (is_staff and window.reason == "not_open_yet"):
        raise ConflictError("This session can't be joined right now.", reason=window.reason)

    if young and not is_staff:
        name, email = short_name(name), ""
    now = datetime.now(UTC)
    expires = now + JOIN_TOKEN_TTL
    claims = {
        "aud": "jitsi",
        "iss": settings.jitsi_app_id,
        "sub": settings.jitsi_domain,
        "room": s.room_name,
        "nbf": now - timedelta(seconds=10),
        "exp": expires,
        "context": {
            "user": {"id": str(user_id), "name": name, "email": email, "moderator": is_staff},
            "features": {"recording": is_staff, "livestreaming": False},
        },
    }
    token = jwt.encode(claims, settings.jitsi_app_secret.get_secret_value(), algorithm="HS256")
    return JoinTicket(settings.jitsi_domain, s.room_name, token, expires)


def ensure_staff(role: str) -> None:
    """Raise ForbiddenError unless the caller is an instructor or admin."""
    if role not in STAFF_ROLES:
        raise ForbiddenError()


def start_session(s: CohortSession) -> None:
    """Instructor marks the session live (idempotent)."""
    if s.status in ("ended", "cancelled"):
        raise ConflictError("This session is already over.", reason=s.status)
    s.status = "live"


def end_session(s: CohortSession) -> None:
    """Instructor ends the session: joining closes for everyone (idempotent)."""
    if s.status != "ended":
        s.status = "ended"
        s.ended_at = datetime.now(UTC)
