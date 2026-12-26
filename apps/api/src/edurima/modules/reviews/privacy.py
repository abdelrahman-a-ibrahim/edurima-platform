"""Personal data held by ``reviews`` (#159): what the student, or their guardian, wrote."""

from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.privacy import personal_data_eraser, personal_data_exporter, rows_to_json
from edurima.core.tenancy import current_tenant
from edurima.modules.reviews.models import Review

FIELDS = (
    "course_id",
    "by_guardian",
    "rating",
    "text",
    "shown_name",
    "consent_at",
    "status",
    "hidden_reason",
)


@personal_data_exporter("reviews")
async def export_reviews(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """Every review, oldest first."""
    rows = await session.scalars(
        select(Review)
        .where(Review.tenant_id == current_tenant(), Review.user_id == user_id)
        .order_by(Review.id)
    )
    return rows_to_json(list(rows), FIELDS)


@personal_data_eraser("reviews")
async def erase_reviews(session: AsyncSession, user_id: UUID) -> None:
    """The consent ends with the account, and the reviews with it."""
    await session.execute(
        delete(Review).where(Review.tenant_id == current_tenant(), Review.user_id == user_id)
    )
