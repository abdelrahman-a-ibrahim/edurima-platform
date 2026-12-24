"""Personal data held by ``protection`` (#159): capture attempts."""

from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.privacy import personal_data_eraser, personal_data_exporter, rows_to_json
from edurima.core.tenancy import current_tenant
from edurima.modules.protection.models import CaptureEvent

FIELDS = ("kind", "platform", "content_type", "content_id", "created_at", "reviewed_at")


@personal_data_exporter("capture_events")
async def export_captures(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """Every attempt stored for the user, oldest first."""
    rows = await session.scalars(
        select(CaptureEvent)
        .where(CaptureEvent.tenant_id == current_tenant(), CaptureEvent.user_id == user_id)
        .order_by(CaptureEvent.id)
    )
    return rows_to_json(list(rows), FIELDS)


@personal_data_eraser("capture_events")
async def erase_captures(session: AsyncSession, user_id: UUID) -> None:
    """Delete the user's attempts."""
    await session.execute(
        delete(CaptureEvent).where(
            CaptureEvent.tenant_id == current_tenant(), CaptureEvent.user_id == user_id
        )
    )
