"""Personal data held by ``homework`` (#159): what the student handed in, and its files."""

from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.privacy import personal_data_eraser, personal_data_exporter, rows_to_json
from edurima.core.tenancy import current_tenant
from edurima.modules.homework.files import delete_later
from edurima.modules.homework.models import HomeworkFile, HomeworkWork
from edurima.modules.media.service import homework_prefix

WORK_FIELDS = ("homework_id", "text", "links", "status", "handed_in_at", "comment", "answered_at")
FILE_FIELDS = ("homework_id", "name", "bytes", "status", "created_at")


@personal_data_exporter("homework")
async def export_works(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """Everything handed in with the answers, oldest first."""
    rows = await session.scalars(
        select(HomeworkWork)
        .where(HomeworkWork.tenant_id == current_tenant(), HomeworkWork.user_id == user_id)
        .order_by(HomeworkWork.id)
    )
    return rows_to_json(list(rows), WORK_FIELDS)


@personal_data_exporter("homework_files")
async def export_files(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """The names of the files; the student downloads them from the homework's page."""
    rows = await session.scalars(
        select(HomeworkFile)
        .where(HomeworkFile.tenant_id == current_tenant(), HomeworkFile.user_id == user_id)
        .order_by(HomeworkFile.id)
    )
    return rows_to_json(list(rows), FILE_FIELDS)


@personal_data_eraser("homework")
async def erase_homework(session: AsyncSession, user_id: UUID) -> None:
    """Delete the work and every file, also uploads that were never attached."""
    for table in (HomeworkWork, HomeworkFile):
        await session.execute(
            delete(table).where(table.tenant_id == current_tenant(), table.user_id == user_id)
        )
    await delete_later(session, homework_prefix(current_tenant(), user_id))
