"""Public interface of the learning module: who may access what.

``grant_access`` is idempotent, so a payment processed twice (webhook retries,
admin double-click) still results in exactly one active enrollment.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.tenancy import current_tenant
from edurima.modules.learning.models import Enrollment


async def has_cohort_access(session: AsyncSession, user_id: UUID, cohort_id: UUID) -> bool:
    """Return True if the user holds an active enrollment in the cohort."""
    found = await session.scalar(
        select(Enrollment.id).where(
            Enrollment.tenant_id == current_tenant(),
            Enrollment.user_id == user_id,
            Enrollment.cohort_id == cohort_id,
            Enrollment.status == "active",
        )
    )
    return found is not None


async def grant_cohort_access(
    session: AsyncSession, *, user_id: UUID, cohort_id: UUID, source: str, order_id: UUID | None
) -> bool:
    """Give the user access to the cohort; return False if they already had it."""
    if await has_cohort_access(session, user_id, cohort_id):
        return False
    session.add(
        Enrollment(
            tenant_id=current_tenant(),
            user_id=user_id,
            cohort_id=cohort_id,
            status="active",
            source=source,
            order_id=order_id,
        )
    )
    await session.flush()
    return True
