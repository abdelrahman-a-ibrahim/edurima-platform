"""Rules of organisations and agreements (#381). Admin only: the router checks.

An agreement gives access while it is ``active`` and today is between its two
dates. Nothing has to run at midnight to open or close it: whoever asks compares
the dates (``state_of`` here, ``running`` in SQL).
"""

from datetime import date, datetime
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, and_, delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import ConflictError, NotFoundError
from edurima.core.tenancy import current_tenant
from edurima.modules.catalog.service import get_courses
from edurima.modules.organisations.models import Agreement, AgreementCourse, Organisation
from edurima.modules.organisations.schemas import State
from edurima.modules.organisations.seats import check_room

CAIRO = ZoneInfo("Africa/Cairo")

ORG_FIELDS = (
    "name",
    "org_type",
    "contact_name",
    "contact_email",
    "contact_phone",
    "notes",
    "archived",
)
AGREEMENT_FIELDS = ("title", "seats", "starts_on", "ends_on", "status", "notes")


def today() -> date:
    """The date in Cairo, which the agreements are written in (tests move it here)."""
    return datetime.now(CAIRO).date()


def state_of(agreement: Agreement, day: date | None = None) -> State:
    """What an agreement is today: its status and its dates together."""
    day = day or today()
    if agreement.status == "draft":
        return "draft"
    if agreement.status == "ended":
        return "ended"
    if day < agreement.starts_on:
        return "upcoming"
    return "running" if day <= agreement.ends_on else "finished"


def running() -> ColumnElement[bool]:
    """The same rule as a condition on ``Agreement``, for queries that give access."""
    day = today()
    return and_(
        Agreement.tenant_id == current_tenant(),
        Agreement.status == "active",
        Agreement.starts_on <= day,
        Agreement.ends_on >= day,
    )


# --- Organisations ---------------------------------------------------------------------------
async def list_organisations(
    session: AsyncSession, *, archived: bool, limit: int, before_id: UUID | None
) -> list[Organisation]:
    """Newest first; ``before_id`` continues a page."""
    query = select(Organisation).where(
        Organisation.tenant_id == current_tenant(), Organisation.archived.is_(archived)
    )
    if before_id is not None:
        query = query.where(Organisation.id < before_id)
    return list(await session.scalars(query.order_by(Organisation.id.desc()).limit(limit)))


async def get_organisation(
    session: AsyncSession, organisation_id: UUID, *, lock: bool = False
) -> Organisation:
    """One organisation, locked for a change if asked.

    Raises:
        NotFoundError: No such organisation in this tenant.
    """
    query = select(Organisation).where(
        Organisation.tenant_id == current_tenant(), Organisation.id == organisation_id
    )
    found = await session.scalar(query.with_for_update() if lock else query)
    if found is None:
        raise NotFoundError("Organisation not found.")
    return found


async def save_organisation(
    session: AsyncSession, values: dict[str, Any], organisation: Organisation | None = None
) -> Organisation:
    """Add an organisation, or change one.

    Raises:
        ConflictError: Archiving while an agreement runs (``agreement_running``).
    """
    if organisation is None:
        organisation = Organisation(tenant_id=current_tenant())
    elif values.get("archived") and not organisation.archived:
        agreements = await list_agreements(session, {organisation.id})
        if any(state_of(a) in ("running", "upcoming") for a in agreements):
            raise ConflictError("End the agreement first.", reason="agreement_running")
    for name, value in values.items():
        setattr(organisation, name, value)
    session.add(organisation)
    await session.flush()
    return organisation


# --- Agreements ------------------------------------------------------------------------------
async def list_agreements(session: AsyncSession, organisation_ids: set[UUID]) -> list[Agreement]:
    """Agreements of these organisations, latest start first."""
    rows = await session.scalars(
        select(Agreement)
        .where(
            Agreement.tenant_id == current_tenant(),
            Agreement.organisation_id.in_(organisation_ids),
        )
        .order_by(Agreement.starts_on.desc(), Agreement.id.desc())
    )
    return list(rows)


async def course_ids_of(session: AsyncSession, agreement_ids: set[UUID]) -> dict[UUID, list[UUID]]:
    """The courses of each agreement, in the order they were added."""
    rows = await session.execute(
        select(AgreementCourse.agreement_id, AgreementCourse.course_id)
        .where(
            AgreementCourse.tenant_id == current_tenant(),
            AgreementCourse.agreement_id.in_(agreement_ids),
        )
        .order_by(AgreementCourse.id)
    )
    found: dict[UUID, list[UUID]] = {i: [] for i in agreement_ids}
    for agreement_id, course_id in rows:
        found[agreement_id].append(course_id)
    return found


async def get_agreement(session: AsyncSession, agreement_id: UUID) -> Agreement:
    """One agreement, locked for a change.

    Raises:
        NotFoundError: No such agreement in this tenant.
    """
    found = await session.scalar(
        select(Agreement)
        .where(Agreement.tenant_id == current_tenant(), Agreement.id == agreement_id)
        .with_for_update()
    )
    if found is None:
        raise NotFoundError("Agreement not found.")
    return found


async def _check_courses(session: AsyncSession, course_ids: list[UUID], *, active: bool) -> None:
    """Every course exists; an active agreement needs at least one, all published.

    Raises:
        NotFoundError: An unknown course.
        ConflictError: ``courses_missing`` or ``course_not_published``.
    """
    courses = await get_courses(session, set(course_ids))
    if len(courses) != len(set(course_ids)):
        raise NotFoundError("Course not found.")
    if not active:
        return
    if not course_ids:
        raise ConflictError("Choose at least one course.", reason="courses_missing")
    if any(c.status != "published" for c in courses.values()):
        raise ConflictError("Publish the courses first.", reason="course_not_published")


async def save_agreement(
    session: AsyncSession,
    organisation_id: UUID,
    values: dict[str, Any],
    course_ids: list[UUID],
    agreement: Agreement | None = None,
) -> Agreement:
    """Add a draft, or change an agreement. New dates also extend or reopen it.

    Raises:
        ConflictError: See ``_check_courses``; also when it was ended early, or
            when more seats are used than the new number (``no_seats``).
    """
    if agreement is None:
        agreement = Agreement(
            tenant_id=current_tenant(), organisation_id=organisation_id, status="draft"
        )
    elif agreement.status == "ended":
        raise ConflictError("This agreement has ended.", reason="agreement_ended")
    await _check_courses(session, course_ids, active=agreement.status == "active")
    for name, value in values.items():
        setattr(agreement, name, value)
    session.add(agreement)
    await session.flush()
    await check_room(session, agreement)

    # Only the difference changes, so what stays keeps its row.
    have = set((await course_ids_of(session, {agreement.id}))[agreement.id])
    gone = have - set(course_ids)
    await session.execute(
        delete(AgreementCourse).where(
            AgreementCourse.tenant_id == current_tenant(),
            AgreementCourse.agreement_id == agreement.id,
            AgreementCourse.course_id.in_(gone),
        )
    )
    for course_id in dict.fromkeys(course_ids):
        if course_id not in have:
            session.add(
                AgreementCourse(
                    tenant_id=current_tenant(), agreement_id=agreement.id, course_id=course_id
                )
            )
    await session.flush()
    return agreement


async def activate(session: AsyncSession, agreement: Agreement) -> None:
    """Both sides agreed: access opens on the first day.

    Raises:
        ConflictError: It is not a draft, the organisation is archived, or its
            courses aren't ready.
    """
    if agreement.status != "draft":
        raise ConflictError("Only a draft can be activated.", reason="agreement_not_draft")
    organisation = await get_organisation(session, agreement.organisation_id, lock=True)
    if organisation.archived:
        raise ConflictError("The organisation is archived.", reason="organisation_archived")
    courses = (await course_ids_of(session, {agreement.id}))[agreement.id]
    await _check_courses(session, courses, active=True)
    agreement.status = "active"
    await session.flush()


async def end(session: AsyncSession, agreement: Agreement) -> None:
    """Stop an agreement now, before its last day. It can't be undone.

    Raises:
        ConflictError: It isn't active (``agreement_not_active``).
    """
    if agreement.status != "active":
        raise ConflictError("This agreement isn't active.", reason="agreement_not_active")
    agreement.status = "ended"
    await session.flush()
