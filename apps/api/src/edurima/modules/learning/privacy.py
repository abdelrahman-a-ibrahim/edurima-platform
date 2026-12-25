"""Personal data held by ``learning`` (#159): enrollments and lesson progress.

Enrollments are kept when an account is deleted: they link to purchase
records the law makes us keep, and once the account is anonymised they no
longer identify the person. Progress (#15) has no such reason: it is deleted.
"""

from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.privacy import personal_data_eraser, personal_data_exporter, rows_to_json
from edurima.core.tenancy import current_tenant
from edurima.modules.learning.models import Enrollment, LessonProgress

ENROLLMENT_FIELDS = (
    "id",
    "cohort_id",
    "course_id",
    "status",
    "source",
    "order_id",
    "bought_cohort_id",
    "created_at",
)
PROGRESS_FIELDS = ("lesson_id", "position_seconds", "completed_at", "updated_at")


@personal_data_exporter("enrollments")
async def export_enrollments(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """Every enrollment of the user, oldest first."""
    rows = await session.scalars(
        select(Enrollment)
        .where(Enrollment.tenant_id == current_tenant(), Enrollment.user_id == user_id)
        .order_by(Enrollment.created_at)
    )
    return rows_to_json(list(rows), ENROLLMENT_FIELDS)


@personal_data_exporter("lesson_progress")
async def export_progress(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """How far the user got in each lesson."""
    rows = await session.scalars(
        select(LessonProgress)
        .where(LessonProgress.tenant_id == current_tenant(), LessonProgress.user_id == user_id)
        .order_by(LessonProgress.id)
    )
    return rows_to_json(list(rows), PROGRESS_FIELDS)


@personal_data_eraser("lesson_progress")
async def erase_progress(session: AsyncSession, user_id: UUID) -> None:
    """Delete the user's progress."""
    await session.execute(
        delete(LessonProgress).where(
            LessonProgress.tenant_id == current_tenant(), LessonProgress.user_id == user_id
        )
    )
