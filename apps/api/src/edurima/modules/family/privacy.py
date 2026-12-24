"""Personal data held by ``family`` (#373): birth dates and guardians' answers.

A guardian who deletes their account takes the children's accounts with it: no
child's account may be left without an adult.
"""

from typing import Any
from uuid import UUID

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.privacy import personal_data_eraser, personal_data_exporter, rows_to_json
from edurima.core.tenancy import current_tenant
from edurima.modules.auth import managed
from edurima.modules.family.models import ConsentRecord, YoungStudent

CONSENT_FIELDS = ("student_id", "action", "text_version", "locale", "ip_address", "created_at")


@personal_data_exporter("young_student")
async def export_young(session: AsyncSession, user_id: UUID) -> dict[str, Any] | None:
    """The birth date, for a young student."""
    birth_date = await session.scalar(
        select(YoungStudent.birth_date).where(
            YoungStudent.tenant_id == current_tenant(), YoungStudent.user_id == user_id
        )
    )
    return {"birth_date": birth_date.isoformat()} if birth_date else None


@personal_data_exporter("guardian_consents")
async def export_consents(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """Answers given by this guardian, or about this student."""
    rows = await session.scalars(
        select(ConsentRecord)
        .where(
            ConsentRecord.tenant_id == current_tenant(),
            or_(ConsentRecord.guardian_id == user_id, ConsentRecord.student_id == user_id),
        )
        .order_by(ConsentRecord.id)
    )
    return rows_to_json(list(rows), CONSENT_FIELDS)


@personal_data_eraser("family")
async def erase_family(session: AsyncSession, user_id: UUID) -> None:
    """Erase the children first, then the person's own rows."""
    for child in await managed.list_children(session, user_id):
        await managed.erase_child(session, child)
    await session.execute(
        delete(ConsentRecord).where(
            ConsentRecord.tenant_id == current_tenant(), ConsentRecord.student_id == user_id
        )
    )
    await session.execute(
        delete(YoungStudent).where(
            YoungStudent.tenant_id == current_tenant(), YoungStudent.user_id == user_id
        )
    )
