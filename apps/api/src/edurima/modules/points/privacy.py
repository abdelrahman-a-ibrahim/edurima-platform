"""Personal data held by ``points`` (#159): what was earned, and the nickname."""

from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.privacy import personal_data_eraser, personal_data_exporter, rows_to_json
from edurima.core.tenancy import current_tenant
from edurima.modules.points.models import PointEntry, PointProfile
from edurima.modules.points.nicknames import shown
from edurima.modules.points.service import get_profile


@personal_data_exporter("points")
async def export_points(session: AsyncSession, user_id: UUID) -> dict[str, Any]:
    """The nickname, the choices, and every entry, oldest first."""
    profile = await get_profile(session, user_id)
    rows = await session.scalars(
        select(PointEntry)
        .where(PointEntry.tenant_id == current_tenant(), PointEntry.user_id == user_id)
        .order_by(PointEntry.id)
    )
    return {
        "nickname": shown(profile.nick_word, profile.nick_number)[0] if profile else None,
        "on_board": profile.on_board if profile else None,
        "guardian_allows": profile.guardian_allows if profile else None,
        "entries": rows_to_json(list(rows), ("kind", "source_id", "points", "earned_at")),
    }


@personal_data_eraser("points")
async def erase_points(session: AsyncSession, user_id: UUID) -> None:
    """Delete the entries and the nickname."""
    for table in (PointEntry, PointProfile):
        await session.execute(
            delete(table).where(table.tenant_id == current_tenant(), table.user_id == user_id)
        )
