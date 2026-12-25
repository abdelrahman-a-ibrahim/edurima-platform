"""Who may see or change what inside an organisation (#382).

Every endpoint that members use starts here. Our admins may do everything; a
manager, everything in their own organisation; a teacher sees their own classes.
Anybody else gets a 404, which doesn't tell whether the organisation exists.
"""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import ForbiddenError, NotFoundError
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.deps import Principal, require_second_step
from edurima.modules.organisations.models import (
    ClassMember,
    Organisation,
    OrganisationClass,
    OrganisationMember,
)


@dataclass(frozen=True)
class Access:
    """What the caller may do in one organisation."""

    organisation: Organisation
    user_id: UUID
    # May change classes and people.
    manager: bool
    # One of our admins, who doesn't have to belong to it.
    admin: bool


async def _roles(session: AsyncSession, organisation_id: UUID, user_id: UUID) -> set[str]:
    """The caller's roles there, without "student"."""
    rows = await session.scalars(
        select(OrganisationMember.role).where(
            OrganisationMember.tenant_id == current_tenant(),
            OrganisationMember.organisation_id == organisation_id,
            OrganisationMember.user_id == user_id,
            OrganisationMember.role != "student",
        )
    )
    return set(rows)


async def organisation_access(
    session: AsyncSession, user: Principal, organisation_id: UUID, *, manage: bool = False
) -> Access:
    """The caller's rights in an organisation.

    Raises:
        NotFoundError: Unknown, archived, or the caller isn't on its staff.
        SecondStepError: The caller's session has only a password (#402).
        ForbiddenError: ``manage`` is asked and the caller is only a teacher.
    """
    organisation = await session.scalar(
        select(Organisation).where(
            Organisation.tenant_id == current_tenant(), Organisation.id == organisation_id
        )
    )
    if organisation is None:
        raise NotFoundError()
    if user.role == "admin":
        return Access(organisation, user.user_id, manager=True, admin=True)
    roles = await _roles(session, organisation_id, user.user_id)
    if organisation.archived or not roles:
        raise NotFoundError()
    # The pages show students, many of them under 18: a password isn't enough (#402).
    # After the check above, so it tells nothing to people who don't belong.
    require_second_step(user)
    if manage and "manager" not in roles:
        raise ForbiddenError()
    return Access(organisation, user.user_id, manager="manager" in roles, admin=False)


async def class_access(
    session: AsyncSession, user: Principal, class_id: UUID, *, manage: bool = False
) -> tuple[Access, OrganisationClass]:
    """The caller's rights in a class, and the class.

    Raises:
        NotFoundError: Unknown, or a teacher who doesn't teach it.
        ForbiddenError: ``manage`` is asked and the caller is only its teacher.
    """
    found = await session.scalar(
        select(OrganisationClass).where(
            OrganisationClass.tenant_id == current_tenant(), OrganisationClass.id == class_id
        )
    )
    if found is None:
        raise NotFoundError()
    access = await organisation_access(session, user, found.organisation_id)
    if not access.manager:
        if class_id not in await taught_by(session, user.user_id):
            raise NotFoundError()
        if manage:
            raise ForbiddenError()
    return access, found


async def taught_by(session: AsyncSession, user_id: UUID) -> set[UUID]:
    """The classes this person teaches."""
    rows = await session.scalars(
        select(ClassMember.class_id)
        .join(OrganisationMember, OrganisationMember.id == ClassMember.member_id)
        .where(
            OrganisationMember.tenant_id == current_tenant(),
            OrganisationMember.user_id == user_id,
            OrganisationMember.role != "student",
        )
    )
    return set(rows)
