"""Classes of an organisation and what their pages show (#382).

The router has already checked who is asking (``permissions``).
"""

from collections import defaultdict
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import ConflictError, NotFoundError
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.managed import get_accounts
from edurima.modules.catalog.service import get_courses
from edurima.modules.organisations import seats
from edurima.modules.organisations.agreements import (
    course_ids_of,
    get_agreement,
    list_agreements,
    state_of,
)
from edurima.modules.organisations.models import (
    Agreement,
    AgreementCourse,
    ClassCourse,
    ClassMember,
    OrganisationClass,
    OrganisationInvitation,
    OrganisationMember,
)
from edurima.modules.organisations.permissions import Access, taught_by
from edurima.modules.organisations.schemas import (
    AgreementSummaryOut,
    ClassDetailOut,
    ClassIn,
    ClassOut,
    CourseOut,
    InvitationOut,
    OrganisationHomeOut,
    PersonOut,
)

# The text a school confirms before it makes accounts. Change it together with
# ``organisation.consentItems`` in the web dictionaries.
CONSENT_VERSION = "2026-12-24.1"


def check_open(agreement: Agreement) -> None:
    """People and classes are added only while the agreement is ahead or running.

    Raises:
        ConflictError: Still a draft, or over (``agreement_not_active``).
    """
    if state_of(agreement) not in ("upcoming", "running"):
        raise ConflictError("This agreement isn't active.", reason="agreement_not_active")


# --- Changes ---------------------------------------------------------------------------------
async def _set_courses(
    session: AsyncSession, found: OrganisationClass, course_ids: list[UUID]
) -> None:
    """Give the class exactly these courses.

    Raises:
        ConflictError: One isn't in the agreement (``course_not_agreed``).
    """
    tenant = current_tenant()
    rows = await session.execute(
        select(AgreementCourse.course_id, AgreementCourse.id).where(
            AgreementCourse.tenant_id == tenant, AgreementCourse.agreement_id == found.agreement_id
        )
    )
    agreed = {course_id: row_id for course_id, row_id in rows}
    if not set(course_ids) <= agreed.keys():
        raise ConflictError("The agreement has no such course.", reason="course_not_agreed")
    wanted = {agreed[c] for c in course_ids}
    have = set(
        await session.scalars(
            select(ClassCourse.agreement_course_id).where(
                ClassCourse.tenant_id == tenant, ClassCourse.class_id == found.id
            )
        )
    )
    await session.execute(
        delete(ClassCourse).where(
            ClassCourse.tenant_id == tenant,
            ClassCourse.class_id == found.id,
            ClassCourse.agreement_course_id.in_(have - wanted),
        )
    )
    session.add_all(
        ClassCourse(tenant_id=tenant, class_id=found.id, agreement_course_id=row_id)
        for row_id in wanted - have
    )
    await session.flush()


async def add_class(
    session: AsyncSession, organisation_id: UUID, agreement_id: UUID, body: ClassIn
) -> OrganisationClass:
    """A new, empty class.

    Raises:
        NotFoundError: The agreement belongs to somebody else.
        ConflictError: See ``check_open`` and ``_set_courses``.
    """
    agreement = await get_agreement(session, agreement_id)
    if agreement.organisation_id != organisation_id:
        raise NotFoundError()
    check_open(agreement)
    found = OrganisationClass(
        tenant_id=current_tenant(),
        organisation_id=organisation_id,
        agreement_id=agreement_id,
        name=body.name,
    )
    session.add(found)
    await session.flush()
    await _set_courses(session, found, body.course_ids)
    return found


async def save_class(session: AsyncSession, found: OrganisationClass, body: ClassIn) -> None:
    """Change the name and the courses."""
    found.name = body.name
    await _set_courses(session, found, body.course_ids)


async def delete_class(session: AsyncSession, found: OrganisationClass) -> None:
    """Delete a class without students.

    Raises:
        ConflictError: Move or remove its students first (``class_not_empty``).
    """
    # Its agreement is locked, so nobody joins while we look.
    await get_agreement(session, found.agreement_id)
    student = await session.scalar(
        select(ClassMember.id)
        .join(OrganisationMember, OrganisationMember.id == ClassMember.member_id)
        .where(ClassMember.class_id == found.id, OrganisationMember.role == "student")
        .limit(1)
    )
    if student is not None:
        raise ConflictError("The class still has students.", reason="class_not_empty")
    await session.delete(found)
    await session.flush()


# --- Pages -----------------------------------------------------------------------------------
async def _people(session: AsyncSession, members: list[OrganisationMember]) -> list[PersonOut]:
    """Members with their names and classes, by name."""
    accounts = await get_accounts(session, {m.user_id for m in members})
    rows = await session.execute(
        select(ClassMember.member_id, ClassMember.class_id).where(
            ClassMember.tenant_id == current_tenant(),
            ClassMember.member_id.in_({m.id for m in members}),
        )
    )
    classes: dict[UUID, list[UUID]] = defaultdict(list)
    for member_id, class_id in rows:
        classes[member_id].append(class_id)
    people = [
        PersonOut(
            member_id=m.id,
            role=m.role,
            full_name=accounts[m.user_id].full_name,
            email=accounts[m.user_id].email or "",
            username=accounts[m.user_id].username,
            school_account=accounts[m.user_id].school_account,
            class_ids=classes[m.id],
        )
        for m in members
    ]
    return sorted(people, key=lambda p: (p.full_name.casefold(), str(p.member_id)))


async def _invitations(
    session: AsyncSession, organisation_id: UUID, class_id: UUID | None = None
) -> list[InvitationOut]:
    """Invitations that wait for an answer, newest first."""
    query = select(OrganisationInvitation).where(
        OrganisationInvitation.tenant_id == current_tenant(),
        OrganisationInvitation.organisation_id == organisation_id,
        OrganisationInvitation.expires_at > datetime.now(UTC),
    )
    if class_id is not None:
        query = query.where(OrganisationInvitation.class_id == class_id)
    rows = await session.scalars(query.order_by(OrganisationInvitation.id.desc()))
    return [InvitationOut.model_validate(row, from_attributes=True) for row in rows]


async def _members(session: AsyncSession, organisation_id: UUID) -> list[OrganisationMember]:
    """Everybody in the organisation."""
    rows = await session.scalars(
        select(OrganisationMember).where(
            OrganisationMember.tenant_id == current_tenant(),
            OrganisationMember.organisation_id == organisation_id,
        )
    )
    return list(rows)


async def _class_course_ids(session: AsyncSession, class_ids: set[UUID]) -> dict[UUID, list[UUID]]:
    """The courses of each class, in the agreement's order."""
    rows = await session.execute(
        select(ClassCourse.class_id, AgreementCourse.course_id)
        .join(AgreementCourse, AgreementCourse.id == ClassCourse.agreement_course_id)
        .where(ClassCourse.tenant_id == current_tenant(), ClassCourse.class_id.in_(class_ids))
        .order_by(AgreementCourse.id)
    )
    found: dict[UUID, list[UUID]] = defaultdict(list)
    for class_id, course_id in rows:
        found[class_id].append(course_id)
    return found


async def _courses(session: AsyncSession, course_ids: set[UUID]) -> dict[UUID, CourseOut]:
    """Titles of courses."""
    return {
        c.id: CourseOut(
            id=c.id,
            title_en=c.title_en,
            title_ar=c.title_ar,
            kind="live" if c.kind == "live" else "recorded",
        )
        for c in (await get_courses(session, course_ids)).values()
    }


async def home(session: AsyncSession, access: Access) -> OrganisationHomeOut:
    """The organisation's page: everything for a manager, their own classes for a teacher."""
    organisation = access.organisation
    tenant = current_tenant()
    query = select(OrganisationClass).where(
        OrganisationClass.tenant_id == tenant,
        OrganisationClass.organisation_id == organisation.id,
    )
    if not access.manager:
        query = query.where(OrganisationClass.id.in_(await taught_by(session, access.user_id)))
    classes = list(await session.scalars(query.order_by(OrganisationClass.id)))
    agreements = await list_agreements(session, {organisation.id})
    states = {a.id: state_of(a) for a in agreements}
    people = await _people(session, await _members(session, organisation.id))
    course_ids = await _class_course_ids(session, {c.id for c in classes})
    result = OrganisationHomeOut(
        id=organisation.id,
        name=organisation.name,
        org_type=organisation.org_type,
        manager=access.manager,
        agreements=[],
        classes=[
            ClassOut(
                id=c.id,
                name=c.name,
                agreement_id=c.agreement_id,
                state=states[c.agreement_id],
                course_ids=course_ids[c.id],
                teachers=[
                    p.full_name for p in people if c.id in p.class_ids and p.role != "student"
                ],
                students=sum(c.id in p.class_ids and p.role == "student" for p in people),
            )
            for c in classes
        ],
        staff=[],
        without_class=[],
        invitations=[],
        consent_version=CONSENT_VERSION,
    )
    if not access.manager:
        return result

    # A draft is still between the two of us, not for everybody who manages the school.
    shown = [a for a in agreements if access.admin or states[a.id] != "draft"]
    taken = await seats.used(session, {a.id for a in shown})
    agreed = await course_ids_of(session, {a.id for a in shown})
    courses = await _courses(session, {c for ids in agreed.values() for c in ids})
    result.agreements = [
        AgreementSummaryOut(
            id=a.id,
            title=a.title,
            state=states[a.id],
            starts_on=a.starts_on,
            ends_on=a.ends_on,
            seats=a.seats,
            seats_used=taken[a.id],
            courses=[courses[c] for c in agreed[a.id]],
        )
        for a in shown
    ]
    result.staff = [p for p in people if p.role != "student"]
    result.without_class = [p for p in people if p.role == "student" and not p.class_ids]
    result.invitations = await _invitations(session, organisation.id)
    return result


async def detail(session: AsyncSession, access: Access, found: OrganisationClass) -> ClassDetailOut:
    """One class with its people. Invitations have emails, so only managers see them."""
    organisation = access.organisation
    members = await session.scalars(
        select(OrganisationMember)
        .join(ClassMember, ClassMember.member_id == OrganisationMember.id)
        .where(ClassMember.tenant_id == current_tenant(), ClassMember.class_id == found.id)
    )
    people = await _people(session, list(members))
    course_ids = (await _class_course_ids(session, {found.id}))[found.id]
    courses = await _courses(session, set(course_ids))
    agreement = next(
        a for a in await list_agreements(session, {organisation.id}) if a.id == found.agreement_id
    )
    return ClassDetailOut(
        id=found.id,
        name=found.name,
        agreement_id=found.agreement_id,
        state=state_of(agreement),
        course_ids=course_ids,
        teachers=[p.full_name for p in people if p.role != "student"],
        students=sum(p.role == "student" for p in people),
        organisation_id=organisation.id,
        organisation_name=organisation.name,
        org_type=organisation.org_type,
        manager=access.manager,
        courses=[courses[c] for c in course_ids],
        people=people,
        invitations=await _invitations(session, organisation.id, found.id)
        if access.manager
        else [],
        consent_version=CONSENT_VERSION,
    )
