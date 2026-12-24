"""Personal data held by ``reports`` (#159): the choice about the weekly email."""

from typing import Any
from uuid import UUID

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.privacy import personal_data_eraser, personal_data_exporter
from edurima.core.tenancy import current_tenant
from edurima.modules.reports.models import WeeklyEmail
from edurima.modules.reports.weekly import is_wanted


@personal_data_exporter("weekly_email")
async def export_weekly_email(session: AsyncSession, user_id: UUID) -> dict[str, Any]:
    """The choice in force."""
    return {"wanted": await is_wanted(session, user_id)}


@personal_data_eraser("reports")
async def erase_weekly_email(session: AsyncSession, user_id: UUID) -> None:
    """Delete the choice."""
    await session.execute(
        delete(WeeklyEmail).where(
            WeeklyEmail.tenant_id == current_tenant(), WeeklyEmail.user_id == user_id
        )
    )
