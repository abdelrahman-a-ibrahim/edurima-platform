"""Counting seats (#382) and places for staff (#413).

A seat belongs to a student of an agreement, however many of its classes they
are in. An invitation that waits for an answer holds one too, so accepting it
never fails for lack of room.

Whoever adds a student or an invitation first locks the agreement's row
(``agreements.get_agreement``), then calls ``check_room``: two requests at the
same moment take turns, and the second one sees the first one's students.

Teachers and managers need no seat. They open the courses too, so an agreement
limits them on its own: a school can't add its students as teachers.
"""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import ConflictError
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.service import get_user_contacts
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


async def staff_used(session: AsyncSession, agreements: list[Agreement]) -> dict[UUID, int]:
    """Places taken by staff in each agreement: people, and invitations that wait.

    The managers of an organisation count in all its agreements; a teacher in
    those of their classes. Somebody who is both, or teaches several classes,
    takes one place.
    """
    tenant = current_tenant()
    ids = {a.id for a in agreements}
    organisations = {a.organisation_id for a in agreements}
    now = datetime.now(UTC)
    members: dict[UUID, set[UUID]] = {i: set() for i in ids}
    invited: dict[UUID, set[str]] = {i: set() for i in ids}

    # Teachers and invited teachers, by the agreement of their class.
    for agreement_id, user_id in await session.execute(
        select(OrganisationClass.agreement_id, OrganisationMember.user_id)
        .join(ClassMember, ClassMember.class_id == OrganisationClass.id)
        .join(OrganisationMember, OrganisationMember.id == ClassMember.member_id)
        .where(
            OrganisationClass.tenant_id == tenant,
            OrganisationClass.agreement_id.in_(ids),
            OrganisationMember.role != "student",
        )
    ):
        members[agreement_id].add(user_id)
    for agreement_id, email in await session.execute(
        select(OrganisationClass.agreement_id, OrganisationInvitation.email)
        .join(OrganisationInvitation, OrganisationInvitation.class_id == OrganisationClass.id)
        .where(
            OrganisationClass.tenant_id == tenant,
            OrganisationClass.agreement_id.in_(ids),
            OrganisationInvitation.role != "student",
            OrganisationInvitation.expires_at > now,
        )
    ):
        invited[agreement_id].add(email)

    # Managers and invited managers, by organisation.
    managers = await session.execute(
        select(OrganisationMember.organisation_id, OrganisationMember.user_id).where(
            OrganisationMember.tenant_id == tenant,
            OrganisationMember.organisation_id.in_(organisations),
            OrganisationMember.role == "manager",
        )
    )
    for organisation_id, user_id in managers:
        for a in agreements:
            if a.organisation_id == organisation_id:
                members[a.id].add(user_id)
    managers_invited = await session.execute(
        select(OrganisationInvitation.organisation_id, OrganisationInvitation.email).where(
            OrganisationInvitation.tenant_id == tenant,
            OrganisationInvitation.organisation_id.in_(organisations),
            OrganisationInvitation.role == "manager",
            OrganisationInvitation.expires_at > now,
        )
    )
    for organisation_id, email in managers_invited:
        for a in agreements:
            if a.organisation_id == organisation_id:
                invited[a.id].add(email)

    # A member who is invited again (a second class, or as a manager) is still one person.
    contacts = await get_user_contacts(session, set().union(*members.values()))
    emails = {user_id: contact.email.lower() for user_id, contact in contacts.items()}
    return {i: len(members[i]) + len(invited[i] - {emails.get(u) for u in members[i]}) for i in ids}


async def check_room(session: AsyncSession, agreement: Agreement) -> None:
    """Refuse the change that was just made if it needs more seats or staff than agreed.

    Call it after the rows are flushed: the error rolls them back.

    Raises:
        ConflictError: Too many students (``no_seats``), or too many teachers and
            managers (``no_staff_places``).
    """
    if (await used(session, {agreement.id}))[agreement.id] > agreement.seats:
        raise ConflictError("There are not enough seats.", reason="no_seats")
    if (await staff_used(session, [agreement]))[agreement.id] > agreement.staff_places:
        raise ConflictError("Too many teachers and managers.", reason="no_staff_places")
