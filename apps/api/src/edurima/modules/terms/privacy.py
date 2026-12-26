"""Personal data held by ``terms`` (#159, #486): what the person agreed to.

The records prove the agreement behind an order, so they stay like the order
does. Deleting the account anonymises the person, and here the address goes too.
"""

from typing import Any
from uuid import UUID

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.privacy import personal_data_eraser, personal_data_exporter, rows_to_json
from edurima.core.tenancy import current_tenant
from edurima.modules.terms import service
from edurima.modules.terms.models import TermsRecord

FIELDS = ("place", "documents", "text_version", "locale", "ip_address", "order_id", "created_at")


@personal_data_exporter("terms_agreements")
async def export_terms(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """Every time this person agreed, newest first."""
    return rows_to_json(list(await service.list_for(session, user_id)), FIELDS)


@personal_data_eraser("terms")
async def erase_terms(session: AsyncSession, user_id: UUID) -> None:
    """Forget the address; the record itself stays with the anonymised account."""
    await session.execute(
        update(TermsRecord)
        .where(TermsRecord.tenant_id == current_tenant(), TermsRecord.user_id == user_id)
        .values(ip_address=None)
    )
