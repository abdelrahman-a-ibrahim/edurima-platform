"""Who may open a group's lectures. Internal to the cohorts module.

Unknown and forbidden groups both answer 404, so ids can't be probed.
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import NotFoundError
from edurima.modules.auth.deps import Principal
from edurima.modules.cohorts import live, service
from edurima.modules.learning.service import has_cohort_access


async def teaches(session: AsyncSession, user: Principal, cohort_id: UUID) -> bool:
    """Admins teach every cohort; instructors only those they are assigned to (#255)."""
    if user.role == "admin":
        return True
    return user.role == "instructor" and await service.is_cohort_instructor(
        session, cohort_id, user.user_id
    )


async def ensure_access(session: AsyncSession, user: Principal, cohort_id: UUID) -> None:
    """Allow the cohort's staff and enrolled students; everyone else gets 404."""
    if await teaches(session, user, cohort_id):
        return
    if not await has_cohort_access(session, user.user_id, cohort_id):
        raise NotFoundError("Cohort not found.")


async def ensure_teaches(session: AsyncSession, user: Principal, cohort_id: UUID) -> None:
    """Staff work: students get 403; instructors of other cohorts get 404 (no probing)."""
    live.ensure_staff(user.role)
    if not await teaches(session, user, cohort_id):
        raise NotFoundError("Session not found.")
