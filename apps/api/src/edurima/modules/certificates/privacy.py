"""Personal data held by ``certificates`` (#159): the names on them."""

from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.privacy import personal_data_eraser, personal_data_exporter, rows_to_json
from edurima.core.tenancy import current_tenant
from edurima.modules.certificates.models import Certificate

FIELDS = (
    "code",
    "student_name",
    "public_name",
    "course_title_en",
    "issued_at",
    "withdrawn_at",
)


@personal_data_exporter("certificates")
async def export_certificates(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """Every certificate, withdrawn ones too, oldest first."""
    rows = await session.scalars(
        select(Certificate)
        .where(Certificate.tenant_id == current_tenant(), Certificate.user_id == user_id)
        .order_by(Certificate.id)
    )
    return rows_to_json(list(rows), FIELDS)


@personal_data_eraser("certificates")
async def erase_certificates(session: AsyncSession, user_id: UUID) -> None:
    """Delete them: a certificate is a name, so its check page stops working."""
    await session.execute(
        delete(Certificate).where(
            Certificate.tenant_id == current_tenant(), Certificate.user_id == user_id
        )
    )
