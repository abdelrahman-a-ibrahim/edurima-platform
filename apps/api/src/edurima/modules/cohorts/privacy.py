"""Personal data held by ``cohorts`` (#159): the student's waitlist places.

Export: every waitlist entry. Erase: leave any active waitlist first (a seat
held for the student moves on to the next person), then delete the history.
Instructor assignments are staff data; staff accounts are not self-deleted.
"""

from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.privacy import personal_data_eraser, personal_data_exporter, rows_to_json
from edurima.core.tenancy import current_tenant
from edurima.modules.cohorts.models import ACTIVE_WAITLIST_STATUSES, WaitlistEntry
from edurima.modules.cohorts.service import leave_waitlist

WAITLIST_FIELDS = ("cohort_id", "status", "created_at", "offered_at", "offer_expires_at")


async def _entries(session: AsyncSession, user_id: UUID) -> list[WaitlistEntry]:
    """The user's waitlist entries in this tenant, oldest first."""
    rows = await session.scalars(
        select(WaitlistEntry)
        .where(WaitlistEntry.tenant_id == current_tenant(), WaitlistEntry.user_id == user_id)
        .order_by(WaitlistEntry.created_at)
    )
    return list(rows)


@personal_data_exporter("waitlist")
async def export_waitlist(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """Every waitlist entry of the user."""
    return rows_to_json(await _entries(session, user_id), WAITLIST_FIELDS)


@personal_data_eraser("cohorts.waitlist")
async def erase_waitlist(session: AsyncSession, user_id: UUID) -> None:
    """Leave active waitlists (freeing held seats), then delete every entry."""
    for entry in await _entries(session, user_id):
        if entry.status in ACTIVE_WAITLIST_STATUSES:
            await leave_waitlist(session, entry.cohort_id, user_id)
    await session.execute(
        delete(WaitlistEntry).where(
            WaitlistEntry.tenant_id == current_tenant(), WaitlistEntry.user_id == user_id
        )
    )
