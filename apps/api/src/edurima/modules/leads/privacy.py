"""Personal data held by ``leads`` (#159): requests sent with the account's email.

A request is not tied to an account, so it is found by email. That is safe:
nobody can log in before proving that the address is theirs.
"""

from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.privacy import personal_data_eraser, personal_data_exporter, rows_to_json
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.service import get_user_contact
from edurima.modules.leads.models import Lead

FIELDS = (
    "created_at",
    "kind",
    "status",
    "name",
    "email",
    "company",
    "phone",
    "org_type",
    "team_size",
    "students",
    "grades",
    "message",
)


@personal_data_exporter("team_requests")
async def export_leads(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """Every request sent with the user's email, oldest first."""
    contact = await get_user_contact(session, user_id)
    # A child's contact is the guardian's email, whose requests aren't the child's (#373).
    if contact is None or not contact.email or contact.guardian_id is not None:
        return []
    rows = await session.scalars(
        select(Lead)
        .where(Lead.tenant_id == current_tenant(), Lead.email == contact.email)
        .order_by(Lead.id)
    )
    return rows_to_json(list(rows), FIELDS)


@personal_data_eraser("leads")
async def erase_leads(session: AsyncSession, user_id: UUID) -> None:
    """Delete every request sent with the user's email."""
    contact = await get_user_contact(session, user_id)
    if contact is not None and contact.email and contact.guardian_id is None:
        await session.execute(
            delete(Lead).where(Lead.tenant_id == current_tenant(), Lead.email == contact.email)
        )
