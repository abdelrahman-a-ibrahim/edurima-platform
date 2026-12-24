"""Counting seats (#382).

A seat belongs to a student of an agreement, however many of its classes they
are in. An invitation that waits for an answer holds one too, so accepting it
never fails for lack of room.

Whoever adds a student or an invitation first locks the agreement's row
(``agreements.get_agreement``), then calls ``check_room``: two requests at the
same moment take turns, and the second one sees the first one's students.
"""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import ConflictError
from edurima.core.tenancy import current_tenant
from edurima.modules.organisations.models import (
    Agreement,
    ClassMember,
    OrganisationClass,
    OrganisationInvitation,
    OrganisationMember,
)


async def used(session: AsyncSession, agreement_ids: set[UUID]) -> dict[UUID, int]:
    """Seats taken in each agreement."""
    tenant = current_tenant()
    students = await session.execute(
        select(OrganisationClass.agreement_id, func.count(distinct(OrganisationMember.user_id)))
        .join(ClassMember, ClassMember.class_id == OrganisationClass.id)
        .join(OrganisationMember, OrganisationMember.id == ClassMember.member_id)
        .where(
            OrganisationClass.tenant_id == tenant,
            OrganisationClass.agreement_id.in_(agreement_ids),
            OrganisationMember.role == "student",
        )
        .group_by(OrganisationClass.agreement_id)
    )
    waiting = await session.execute(
        select(OrganisationClass.agreement_id, func.count())
        .join(OrganisationInvitation, OrganisationInvitation.class_id == OrganisationClass.id)
        .where(
            OrganisationClass.tenant_id == tenant,
            OrganisationClass.agreement_id.in_(agreement_ids),
            OrganisationInvitation.role == "student",
            OrganisationInvitation.expires_at > datetime.now(UTC),
        )
        .group_by(OrganisationClass.agreement_id)
    )
    counts = dict.fromkeys(agreement_ids, 0)
    for rows in (students, waiting):
        for agreement_id, count in rows:
            counts[agreement_id] += count
    return counts


async def check_room(session: AsyncSession, agreement: Agreement) -> None:
    """Refuse the change that was just made if it needs more seats than agreed.

    Call it after the rows are flushed: the error rolls them back.

    Raises:
        ConflictError: Too many students (``no_seats``).
    """
    if (await used(session, {agreement.id}))[agreement.id] > agreement.seats:
        raise ConflictError("There are not enough seats.", reason="no_seats")
