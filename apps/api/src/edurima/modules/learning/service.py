"""Public interface of the learning module: who may access what.

``grant_access`` is idempotent, so a payment processed twice (webhook retries,
admin double-click) still results in exactly one active enrollment.
"""

from dataclasses import dataclass
from datetime import datetime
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


async def has_course_access(session: AsyncSession, user_id: UUID, course_id: UUID) -> bool:
    """Return True if the user holds an active enrollment in the recorded course."""
    found = await session.scalar(
        select(Enrollment.id).where(
            Enrollment.tenant_id == current_tenant(),
            Enrollment.user_id == user_id,
            Enrollment.course_id == course_id,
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


async def grant_course_access(
    session: AsyncSession, *, user_id: UUID, course_id: UUID, source: str, order_id: UUID | None
) -> bool:
    """Give the user access to a recorded course; return False if they already had it."""
    if await has_course_access(session, user_id, course_id):
        return False
    session.add(
        Enrollment(
            tenant_id=current_tenant(),
            user_id=user_id,
            course_id=course_id,
            status="active",
            source=source,
            order_id=order_id,
        )
    )
    await session.flush()
    return True


async def list_cohort_members(session: AsyncSession, cohort_id: UUID) -> list[UUID]:
    """Return the user ids with an active enrollment in the cohort."""
    rows = await session.scalars(
        select(Enrollment.user_id).where(
            Enrollment.tenant_id == current_tenant(),
            Enrollment.cohort_id == cohort_id,
            Enrollment.status == "active",
        )
    )
    return list(rows)


async def list_user_cohorts(session: AsyncSession, user_id: UUID) -> list[UUID]:
    """Return the cohort ids the user is actively enrolled in."""
    rows = await session.scalars(
        select(Enrollment.cohort_id).where(
            Enrollment.tenant_id == current_tenant(),
            Enrollment.user_id == user_id,
            Enrollment.status == "active",
            Enrollment.cohort_id.is_not(None),
        )
    )
    return [r for r in rows if r is not None]


async def list_enrollment_dates(session: AsyncSession, user_id: UUID) -> dict[UUID, datetime]:
    """When the user got their place in each group they are in now."""
    rows = await session.execute(
        select(Enrollment.cohort_id, Enrollment.created_at).where(
            Enrollment.tenant_id == current_tenant(),
            Enrollment.user_id == user_id,
            Enrollment.status == "active",
            Enrollment.cohort_id.is_not(None),
        )
    )
    return {cohort_id: since for cohort_id, since in rows if cohort_id is not None}


async def list_user_courses(session: AsyncSession, user_id: UUID) -> list[UUID]:
    """Return the recorded courses the user is actively enrolled in, newest first."""
    rows = await session.scalars(
        select(Enrollment.course_id)
        .where(
            Enrollment.tenant_id == current_tenant(),
            Enrollment.user_id == user_id,
            Enrollment.status == "active",
            Enrollment.course_id.is_not(None),
        )
        .order_by(Enrollment.id.desc())
    )
    return [r for r in rows if r is not None]


@dataclass(frozen=True)
class EnrollmentRow:
    """One enrollment for the admin list and CSV export (#115)."""

    user_id: UUID
    status: str
    source: str
    order_id: UUID | None
    enrolled_at: datetime


async def list_cohort_enrollments(session: AsyncSession, cohort_id: UUID) -> list[EnrollmentRow]:
    """Every enrollment of a cohort (any status), oldest first."""
    rows = await session.scalars(
        select(Enrollment)
        .where(Enrollment.tenant_id == current_tenant(), Enrollment.cohort_id == cohort_id)
        .order_by(Enrollment.created_at)
    )
    return [EnrollmentRow(e.user_id, e.status, e.source, e.order_id, e.created_at) for e in rows]
