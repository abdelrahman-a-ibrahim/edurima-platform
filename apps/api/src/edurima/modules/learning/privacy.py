"""Personal data held by ``learning`` (#159): the student's enrollments.

Enrollments are kept when an account is deleted: they link to purchase
records the law makes us keep, and once the account is anonymised they no
longer identify the person. So there is an exporter but no eraser.
"""

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.privacy import personal_data_exporter, rows_to_json
from edurima.core.tenancy import current_tenant
from edurima.modules.learning.models import Enrollment

ENROLLMENT_FIELDS = ("id", "cohort_id", "course_id", "status", "source", "order_id", "created_at")


@personal_data_exporter("enrollments")
async def export_enrollments(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """Every enrollment of the user, oldest first."""
    rows = await session.scalars(
        select(Enrollment)
        .where(Enrollment.tenant_id == current_tenant(), Enrollment.user_id == user_id)
        .order_by(Enrollment.created_at)
    )
    return rows_to_json(list(rows), ENROLLMENT_FIELDS)
