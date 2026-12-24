"""Rules for capture attempts (#169): warn first, then ask an admin to look.

Nothing is blocked automatically. A screenshot can be an accident, and the app
already hides the video; what repeated attempts deserve is a person's decision.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy import ColumnElement, CursorResult, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings
from edurima.core.tenancy import current_tenant
from edurima.modules.protection.models import CaptureEvent

log = structlog.get_logger(__name__)

# Unreviewed attempts inside the window that put an account on the admin's list.
REVIEW_AFTER = 5
WINDOW = timedelta(days=30)
# Apps repeat the report while a recording runs. Closer together than this, it is one attempt.
SAME_ATTEMPT = timedelta(minutes=1)


@dataclass(frozen=True)
class FlaggedAccount:
    """An account with repeated attempts nobody has looked at."""

    user_id: UUID
    attempts: int
    first_at: datetime
    last_at: datetime
    platforms: list[str]


def _counting() -> list[ColumnElement[bool]]:
    """Attempts that count: this tenant's, recent, and not reviewed yet."""
    return [
        CaptureEvent.tenant_id == current_tenant(),
        CaptureEvent.reviewed_at.is_(None),
        CaptureEvent.created_at > datetime.now(UTC) - WINDOW,
    ]


async def report(session: AsyncSession, user_id: UUID, fields: dict[str, Any]) -> bool:
    """Store an attempt; returns whether the account now awaits a review."""
    # A repeat only moves the attempt's end, so an hour of recording stays one attempt.
    repeated = await session.scalar(
        update(CaptureEvent)
        .where(
            CaptureEvent.tenant_id == current_tenant(),
            CaptureEvent.user_id == user_id,
            CaptureEvent.updated_at > datetime.now(UTC) - SAME_ATTEMPT,
        )
        .values(updated_at=func.now())
        .returning(CaptureEvent.id)
    )
    if repeated is None:
        session.add(CaptureEvent(tenant_id=current_tenant(), user_id=user_id, **fields))
        await session.flush()
    attempts = (
        await session.scalar(
            select(func.count()).where(*_counting(), CaptureEvent.user_id == user_id)
        )
        or 0
    )
    # Once, at the moment the account reaches the limit.
    if repeated is None and attempts == REVIEW_AFTER:
        log.warning("capture_review_needed", user_id=str(user_id), attempts=attempts)
    return attempts >= REVIEW_AFTER


async def list_flagged(session: AsyncSession, *, limit: int = 100) -> list[FlaggedAccount]:
    """Accounts that await a review, the latest attempt first."""
    last_at = func.max(CaptureEvent.created_at)
    rows = await session.execute(
        select(
            CaptureEvent.user_id,
            func.count(),
            func.min(CaptureEvent.created_at),
            last_at,
            func.array_agg(CaptureEvent.platform.distinct()),
        )
        .where(*_counting())
        .group_by(CaptureEvent.user_id)
        .having(func.count() >= REVIEW_AFTER)
        .order_by(last_at.desc())
        .limit(limit)
    )
    return [
        FlaggedAccount(user_id, attempts, first, last, list(platforms))
        for user_id, attempts, first, last, platforms in rows
    ]


async def mark_reviewed(session: AsyncSession, user_id: UUID) -> int:
    """The admin looked: these attempts stop counting. Returns how many there were."""
    done: CursorResult[Any] = await session.execute(  # type: ignore[assignment]
        update(CaptureEvent)
        .where(
            CaptureEvent.tenant_id == current_tenant(),
            CaptureEvent.user_id == user_id,
            CaptureEvent.reviewed_at.is_(None),
        )
        .values(reviewed_at=func.now())
    )
    return done.rowcount


async def purge_old(session: AsyncSession, settings: Settings) -> int:
    """Delete attempts older than ``RETENTION_CAPTURE_DAYS``."""
    cutoff = datetime.now(UTC) - timedelta(days=settings.retention_capture_days)
    gone: CursorResult[Any] = await session.execute(  # type: ignore[assignment]
        delete(CaptureEvent).where(
            CaptureEvent.tenant_id == current_tenant(), CaptureEvent.created_at < cutoff
        )
    )
    return gone.rowcount
