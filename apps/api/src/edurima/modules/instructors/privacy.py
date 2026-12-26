"""Personal data held by ``instructors`` (#159): the public profile and its photo."""

from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.privacy import personal_data_eraser, personal_data_exporter, rows_to_json
from edurima.modules.instructors import photos, service

FIELDS = ("slug", "draft", "photo_status", "waiting", "published", "published_at")


@personal_data_exporter("instructor_profile")
async def export_profile(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """What they wrote and what visitors see."""
    row = await service.own(session, user_id)
    return rows_to_json([row], FIELDS) if row else []


@personal_data_eraser("instructor_profile")
async def erase_profile(session: AsyncSession, user_id: UUID) -> None:
    """Delete the profile and every photo."""
    row = await service.own(session, user_id, lock=True)
    if row is not None:
        await photos.delete_files(session, photos.folder(row))
        await session.delete(row)
