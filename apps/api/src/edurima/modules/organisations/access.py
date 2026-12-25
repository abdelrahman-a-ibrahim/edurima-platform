"""What a running agreement opens to the people of its classes (#383).

Nothing is copied when an agreement starts and nothing is cleaned up when it
ends: every question is answered from the agreement itself, so access closes by
itself after the last day, or at once when we stop the agreement, take a course
out of it, or somebody leaves the class.

``learning.service`` adds these answers to the student's own enrollments; every
other module asks there. This file imports only the models and the dates, so
that ``learning`` can use it without a circle.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.modules.organisations.dates import running
from edurima.modules.organisations.models import (
    Agreement,
    AgreementCourse,
    ClassCourse,
    ClassMember,
    Organisation,
    OrganisationClass,
    OrganisationMember,
)


def _open_classes(user_id: UUID) -> Select[UUID]:
    """Classes whose courses this person may open today.

    Their students and teachers, and the managers of the organisation, who see
    what they pay for without belonging to a class.
    """
    return (
        select(OrganisationClass.id)
        .join(Agreement, Agreement.id == OrganisationClass.agreement_id)
        .join(Organisation, Organisation.id == OrganisationClass.organisation_id)
        .join(OrganisationMember, OrganisationMember.organisation_id == Organisation.id)
        .outerjoin(
            ClassMember,
            and_(
                ClassMember.class_id == OrganisationClass.id,
                ClassMember.member_id == OrganisationMember.id,
            ),
        )
        .where(
            running(),
            Organisation.archived.is_(False),
            OrganisationMember.user_id == user_id,
            or_(OrganisationMember.role == "manager", ClassMember.id.is_not(None)),
        )
    )


async def list_courses(session: AsyncSession, user_id: UUID) -> list[UUID]:
    """The courses open to this person, live and recorded."""
    rows = await session.scalars(
        select(AgreementCourse.course_id)
        .join(ClassCourse, ClassCourse.agreement_course_id == AgreementCourse.id)
        .where(ClassCourse.class_id.in_(_open_classes(user_id)))
        .order_by(AgreementCourse.id)
    )
    # Two classes can study the same course: keep the first.
    return list(dict.fromkeys(rows))


async def list_cohorts(session: AsyncSession, user_id: UUID) -> list[UUID]:
    """The live groups that we teach for this person's classes."""
    rows = await session.scalars(
        select(ClassCourse.cohort_id)
        .where(
            ClassCourse.class_id.in_(_open_classes(user_id)),
            ClassCourse.cohort_id.is_not(None),
        )
        .distinct()
    )
    return [r for r in rows if r is not None]


def _places() -> Select[UUID, UUID | None, datetime]:
    """Students of running classes with each live group and since when they have it."""
    # Both had to happen: the student joined, and the class got the group.
    since = func.greatest(ClassMember.created_at, ClassCourse.updated_at)
    return (
        select(OrganisationMember.user_id, ClassCourse.cohort_id, func.min(since))
        .join(ClassMember, ClassMember.member_id == OrganisationMember.id)
        .join(OrganisationClass, OrganisationClass.id == ClassMember.class_id)
        .join(Agreement, Agreement.id == OrganisationClass.agreement_id)
        .join(Organisation, Organisation.id == OrganisationClass.organisation_id)
        .join(ClassCourse, ClassCourse.class_id == OrganisationClass.id)
        .where(
            running(),
            Organisation.archived.is_(False),
            OrganisationMember.role == "student",
            ClassCourse.cohort_id.is_not(None),
        )
        .group_by(OrganisationMember.user_id, ClassCourse.cohort_id)
    )


async def students_of(session: AsyncSession, cohort_id: UUID) -> dict[UUID, datetime]:
    """The students who are in a live group through their class, and since when."""
    rows = await session.execute(_places().where(ClassCourse.cohort_id == cohort_id))
    return {user_id: since for user_id, _, since in rows}


async def students_of_course(session: AsyncSession, course_id: UUID) -> dict[UUID, datetime]:
    """The students who study a course through their class, and since when (#425)."""
    since = func.greatest(ClassMember.created_at, ClassCourse.created_at)
    rows = await session.execute(
        select(OrganisationMember.user_id, func.min(since))
        .join(ClassMember, ClassMember.member_id == OrganisationMember.id)
        .join(OrganisationClass, OrganisationClass.id == ClassMember.class_id)
        .join(Agreement, Agreement.id == OrganisationClass.agreement_id)
        .join(Organisation, Organisation.id == OrganisationClass.organisation_id)
        .join(ClassCourse, ClassCourse.class_id == OrganisationClass.id)
        .join(AgreementCourse, AgreementCourse.id == ClassCourse.agreement_course_id)
        .where(
            running(),
            Organisation.archived.is_(False),
            OrganisationMember.role == "student",
            AgreementCourse.course_id == course_id,
        )
        .group_by(OrganisationMember.user_id)
    )
    return {user_id: since for user_id, since in rows}


async def places_of(session: AsyncSession, user_id: UUID) -> dict[UUID, datetime]:
    """The live groups a student is in through their classes, and since when."""
    rows = await session.execute(_places().where(OrganisationMember.user_id == user_id))
    return {cohort_id: since for _, cohort_id, since in rows if cohort_id is not None}
