"""How students pay by InstaPay: what an admin sets in the admin panel (#484).

Read from the database for each order, page and email, so a change counts at
once and needs no restart. Internal to billing.
"""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings
from edurima.core.queue.jobs import enqueue_job
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.people import admin_contacts
from edurima.modules.billing.models import TransferSettings

# What counts while nobody has set anything.
HOLD_HOURS, REMINDER_HOURS = 48, 12
# Lets a developer book on a fresh computer. Never used in production: students
# would send real money to somebody else.
EXAMPLE_ADDRESS = "edurima@instapay"


@dataclass(frozen=True)
class TransferRules:
    """What counts now. Without an address nobody can pay by InstaPay."""

    address: str | None = None
    # The name the student's bank app shows, so they know the address is right.
    holder: str | None = None
    hold_hours: int = HOLD_HOURS
    # Hours before the end of a hold when the payer gets one email; 0: none (#445).
    reminder_hours: int = REMINDER_HOURS


async def saved_rules(session: AsyncSession) -> TransferRules | None:
    """What an admin of this academy set, or None while nobody did."""
    row = await _row(session)
    if row is None:
        return None
    return TransferRules(row.address, row.holder, row.hold_hours, row.reminder_hours)


async def get_rules(session: AsyncSession, settings: Settings) -> TransferRules:
    """What counts now; outside production an example stands in for a missing address."""
    found = await saved_rules(session)
    if found is not None:
        return found
    return TransferRules(None if settings.is_production else EXAMPLE_ADDRESS)


async def _row(session: AsyncSession, *, lock: bool = False) -> TransferSettings | None:
    """This academy's row; ``lock`` before changing it."""
    query = select(TransferSettings).where(TransferSettings.tenant_id == current_tenant())
    found: TransferSettings | None = await session.scalar(
        query.with_for_update() if lock else query
    )
    return found


async def save_rules(
    session: AsyncSession, rules: TransferRules, *, changed_by: str
) -> TransferSettings:
    """Set or replace the rules.

    Another address or name sends the students' money somewhere else, so every
    admin gets an email about it. If one admin account is stolen, the others see it.
    """
    row = await _row(session, lock=True)
    old = (row.address, row.holder) if row else None
    if row is None:
        row = TransferSettings(tenant_id=current_tenant())
        session.add(row)
    row.address, row.holder = rules.address or "", rules.holder or ""
    row.hold_hours, row.reminder_hours = rules.hold_hours, rules.reminder_hours
    await session.flush()
    if old != (row.address, row.holder):
        for admin in await admin_contacts(session):
            await enqueue_job(
                session,
                "notifications.send_transfer_address_changed",
                {
                    "email": admin.email,
                    "name": admin.full_name,
                    "locale": admin.locale,
                    "user_id": str(admin.user_id),
                    "changed_by": changed_by,
                    "old_address": old[0] if old else "",
                    "address": row.address,
                    "holder": row.holder,
                },
                tenant_id=current_tenant(),
            )
    return row
