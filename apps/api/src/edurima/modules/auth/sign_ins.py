"""Where an account is signed in, and browsers it has not used before (#468).

A sign-in is a session: a family of refresh tokens (see ``models.RefreshToken``).
A browser is recognised by a random value that it keeps in a cookie. The
database holds only a hash of that value together with the account, so the same
browser can't be linked from one account to another.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import NotFoundError
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.models import RefreshToken
from edurima.modules.auth.tokens import hash_token, new_opaque_token

# Emails about new browsers per account in a day. A private window is a new browser
# every time, so somebody who signs in again and again would fill the inbox.
NOTICES_PER_DAY = 5
# Longer than any value we make: anything else in the cookie is not ours.
MAX_TOKEN_LENGTH = 100

# What to look for in a user agent, first match wins: Edge and the others also say
# "Chrome", Chrome also says "Safari", and Android also says "Linux".
_BROWSERS = (
    ("Edg", "Edge"),
    ("OPR/", "Opera"),
    ("SamsungBrowser/", "Samsung Internet"),
    ("Firefox/", "Firefox"),
    ("FxiOS/", "Firefox"),
    ("CriOS/", "Chrome"),
    ("Chrome/", "Chrome"),
    ("Safari/", "Safari"),
)
_SYSTEMS = (
    ("iPhone", "iPhone"),
    ("iPad", "iPad"),
    ("Android", "Android"),
    ("Windows", "Windows"),
    ("CrOS", "ChromeOS"),
    ("Macintosh", "macOS"),
    ("Linux", "Linux"),
)


# --- Browsers ----------------------------------------------------------------------
@dataclass(frozen=True)
class Browser:
    """Names a person knows; None for what the user agent doesn't say."""

    name: str | None
    system: str | None


def describe(user_agent: str | None) -> Browser:
    """The browser and system in ``user_agent``, without versions.

    An iPad with its default settings calls itself a Mac, so it shows as macOS.
    """
    agent = user_agent or ""
    name = next((label for mark, label in _BROWSERS if mark in agent), None)
    system = next((label for mark, label in _SYSTEMS if mark in agent), None)
    return Browser(name, system)


def browser_token(held: str | None) -> str:
    """The value that this browser keeps: the one it holds, else a new one."""
    return held if held and len(held) <= MAX_TOKEN_LENGTH else new_opaque_token()


def browser_hash(user_id: UUID, token: str) -> str:
    """What the database stores: another value for every account in the same browser."""
    return hash_token(f"{user_id}:{token}")


async def is_worth_a_notice(session: AsyncSession, user_id: UUID, hashed: str) -> bool:
    """Whether to write about a sign-in from this browser (call it before storing the sign-in).

    No for a browser with an earlier sign-in to the account, and no when the
    account already had ``NOTICES_PER_DAY`` new browsers in the last day.
    """
    # Each browser of the account, with its first sign-in that is still on record.
    first = func.min(RefreshToken.created_at)
    rows = await session.execute(
        select(RefreshToken.browser_hash, first)
        .where(
            RefreshToken.tenant_id == current_tenant(),
            RefreshToken.user_id == user_id,
            RefreshToken.browser_hash.is_not(None),
        )
        .group_by(RefreshToken.browser_hash)
    )
    known = {known_hash: since for known_hash, since in rows}
    day_ago = datetime.now(UTC) - timedelta(days=1)
    return hashed not in known and sum(s >= day_ago for s in known.values()) < NOTICES_PER_DAY


# --- The list ------------------------------------------------------------------------
@dataclass(frozen=True)
class SignIn:
    """One live session, as its owner sees it."""

    id: UUID
    browser: Browser
    country: str | None
    first_used_at: datetime
    last_used_at: datetime


async def list_sign_ins(session: AsyncSession, user_id: UUID) -> list[SignIn]:
    """The user's live sessions, last used first.

    As for the device limit, a session is live while its current token is neither
    revoked nor expired, and its last use is when that token was issued.
    """
    # The first token of each session tells when it began.
    started = (
        select(RefreshToken.family_id, func.min(RefreshToken.created_at).label("at"))
        .where(RefreshToken.tenant_id == current_tenant(), RefreshToken.user_id == user_id)
        .group_by(RefreshToken.family_id)
        .subquery()
    )
    rows = await session.execute(
        select(RefreshToken, started.c.at)
        .join(started, started.c.family_id == RefreshToken.family_id)
        .where(
            RefreshToken.tenant_id == current_tenant(),
            RefreshToken.user_id == user_id,
            RefreshToken.replaced_at.is_(None),
            RefreshToken.revoked_at.is_(None),
            RefreshToken.expires_at > datetime.now(UTC),
        )
        .order_by(RefreshToken.created_at.desc(), RefreshToken.id.desc())
    )
    return [
        SignIn(token.family_id, describe(token.user_agent), token.country, at, token.created_at)
        for token, at in rows
    ]


async def end_sign_in(session: AsyncSession, *, user_id: UUID, sign_in_id: UUID) -> None:
    """End one of the user's own sessions; its access token lasts at most 15 minutes more.

    Raises:
        NotFoundError: No such session, it is somebody else's, or it has ended already.
    """
    ended = await session.execute(
        update(RefreshToken)
        .where(
            RefreshToken.tenant_id == current_tenant(),
            RefreshToken.user_id == user_id,
            RefreshToken.family_id == sign_in_id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(UTC))
    )
    if not ended.rowcount:  # type: ignore[attr-defined]
        raise NotFoundError()
