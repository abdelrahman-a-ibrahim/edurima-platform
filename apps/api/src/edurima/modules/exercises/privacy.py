"""Personal data held by ``exercises`` (#159): the student's tries."""

from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.privacy import personal_data_eraser, personal_data_exporter, rows_to_json
from edurima.core.tenancy import current_tenant
from edurima.modules.exercises.models import ExerciseAttempt

FIELDS = ("exercise_id", "number", "answers", "right_count", "total", "created_at")


@personal_data_exporter("exercise_attempts")
async def export_attempts(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """Every try, oldest first."""
    rows = await session.scalars(
        select(ExerciseAttempt)
        .where(ExerciseAttempt.tenant_id == current_tenant(), ExerciseAttempt.user_id == user_id)
        .order_by(ExerciseAttempt.id)
    )
    return rows_to_json(list(rows), FIELDS)


@personal_data_eraser("exercise_attempts")
async def erase_attempts(session: AsyncSession, user_id: UUID) -> None:
    """Delete the student's tries."""
    await session.execute(
        delete(ExerciseAttempt).where(
            ExerciseAttempt.tenant_id == current_tenant(), ExerciseAttempt.user_id == user_id
        )
    )
