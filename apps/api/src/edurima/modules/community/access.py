"""Who may see which space (#356). Every community query starts here.

- Students aged 9 to 17 have no community: it is written by and for adults (#375).
- A general space is open to every other account of the academy.
- A course space is open to people with an active enrollment in that course (any
  live group, or the recorded course), to instructors who teach one of its
  groups, and to admins. For everybody else it does not exist (404).
"""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import ForbiddenError, NotFoundError
from edurima.core.tenancy import current_tenant
from edurima.modules.cohorts.service import courses_of, taught_cohort_ids
from edurima.modules.community.models import CommunitySpace
from edurima.modules.family.service import is_young
from edurima.modules.learning.service import list_user_cohorts, list_user_courses


@dataclass(frozen=True)
class Member:
    """The caller, with the courses that open spaces for them."""

    user_id: UUID
    role: str
    # Courses they study.
    studies: frozenset[UUID]
    # Courses they teach.
    teaches: frozenset[UUID]

    @property
    def is_admin(self) -> bool:
        """Admins see and moderate every space."""
        return self.role == "admin"

    def is_staff_in(self, space: CommunitySpace) -> bool:
        """Whether they moderate this space: admins, and the course's own instructors."""
        return self.is_admin or (space.course_id is not None and space.course_id in self.teaches)

    def may_see(self, space: CommunitySpace) -> bool:
        """Whether the space exists for them."""
        if self.is_admin:
            return True
        if space.archived:
            return False
        return space.course_id is None or space.course_id in self.studies | self.teaches


async def get_member(session: AsyncSession, user_id: UUID, role: str) -> Member:
    """Look up what the caller studies and teaches.

    Raises:
        ForbiddenError: A young student (``young_account``).
    """
    if role == "student" and await is_young(session, user_id):
        raise ForbiddenError("The community is for adults.", reason="young_account")
    studied = set(await list_user_cohorts(session, user_id))
    taught = set(await taught_cohort_ids(session, user_id)) if role == "instructor" else set()
    course_of = await courses_of(session, studied | taught)
    return Member(
        user_id=user_id,
        role=role,
        studies=frozenset(
            {course for cohort, course in course_of.items() if cohort in studied}
            | set(await list_user_courses(session, user_id))
        ),
        teaches=frozenset(course for cohort, course in course_of.items() if cohort in taught),
    )


async def list_spaces(session: AsyncSession, member: Member) -> list[CommunitySpace]:
    """The spaces the member sees, in the admin's order."""
    rows = await session.scalars(
        select(CommunitySpace)
        .where(CommunitySpace.tenant_id == current_tenant())
        .order_by(CommunitySpace.position, CommunitySpace.id)
    )
    return [space for space in rows if member.may_see(space)]


async def get_space(session: AsyncSession, member: Member, space_id: UUID) -> CommunitySpace:
    """One space the member sees.

    Raises:
        NotFoundError: Unknown, or not for this member (indistinguishable on purpose).
    """
    space = await session.scalar(
        select(CommunitySpace).where(
            CommunitySpace.tenant_id == current_tenant(), CommunitySpace.id == space_id
        )
    )
    if space is None or not member.may_see(space):
        raise NotFoundError("Space not found.")
    return space
