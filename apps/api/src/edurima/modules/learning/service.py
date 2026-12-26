"""Public interface of the learning module: who may access what.

There are two ways in: the student's own enrollment (they paid, or an admin gave
it to them), and a class of an organisation whose agreement runs (#383).

- ``has_*_access`` and ``list_user_*`` count both. Everything that opens a course,
  a lecture or a file asks these.
- ``owns_*`` and ``list_own_*`` count only the first. Selling asks these: what a
  school lends doesn't stop its student from buying, and what they buy stays
  theirs after the agreement ends.

``grant_access`` is idempotent, so a payment processed twice (webhook retries,
admin double-click) still results in exactly one active enrollment.
"""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import NotFoundError
from edurima.core.tenancy import current_tenant
from edurima.modules.learning.models import Enrollment
from edurima.modules.organisations import access


async def owns_cohort(session: AsyncSession, user_id: UUID, cohort_id: UUID) -> bool:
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


async def owns_course(session: AsyncSession, user_id: UUID, course_id: UUID) -> bool:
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


async def has_cohort_access(session: AsyncSession, user_id: UUID, cohort_id: UUID) -> bool:
    """Whether the user is in the group, by their own enrollment or through a class."""
    return await owns_cohort(session, user_id, cohort_id) or cohort_id in (
        await access.list_cohorts(session, user_id)
    )


async def has_course_access(session: AsyncSession, user_id: UUID, course_id: UUID) -> bool:
    """Whether the user may open the course, by their own enrollment or through a class."""
    return await owns_course(session, user_id, course_id) or course_id in (
        await access.list_courses(session, user_id)
    )


async def grant_cohort_access(
    session: AsyncSession, *, user_id: UUID, cohort_id: UUID, source: str, order_id: UUID | None
) -> bool:
    """Give the user access to the cohort; return False if they already had it."""
    if await owns_cohort(session, user_id, cohort_id):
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
    if await owns_course(session, user_id, course_id):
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


async def end_enrollment(session: AsyncSession, *, order_id: UUID, item_id: UUID) -> UUID | None:
    """Close a refunded group or recorded course; returns the group or course that closed.

    That is another group than ``item_id`` when the student was moved (#434). None
    when the order gave no access: the student already had the course another way.
    """
    ended = (
        await session.execute(
            update(Enrollment)
            .where(
                Enrollment.tenant_id == current_tenant(),
                Enrollment.order_id == order_id,
                func.coalesce(
                    Enrollment.bought_cohort_id, Enrollment.cohort_id, Enrollment.course_id
                )
                == item_id,
                Enrollment.status == "active",
            )
            .values(status="refunded")
            .returning(Enrollment.cohort_id, Enrollment.course_id)
        )
    ).one_or_none()
    return (ended.cohort_id or ended.course_id) if ended else None


async def groups_of_order(session: AsyncSession, order_id: UUID) -> dict[UUID, UUID]:
    """The group each bought group became, for students an admin moved (#434, #487)."""
    rows = await session.execute(
        select(Enrollment.bought_cohort_id, Enrollment.cohort_id).where(
            Enrollment.tenant_id == current_tenant(),
            Enrollment.order_id == order_id,
            Enrollment.bought_cohort_id.is_not(None),
            Enrollment.status == "active",
        )
    )
    return {bought: now for bought, now in rows if bought and now}


async def _own_place(session: AsyncSession, user_id: UUID, item_id: UUID) -> Enrollment:
    """The person's own open place in a group or recorded course, locked.

    Raises:
        NotFoundError: They have none, or only through a class.
    """
    row = await session.scalar(
        select(Enrollment)
        .where(
            Enrollment.tenant_id == current_tenant(),
            Enrollment.user_id == user_id,
            or_(Enrollment.cohort_id == item_id, Enrollment.course_id == item_id),
            Enrollment.status == "active",
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row is None:
        raise NotFoundError("They have no place there.")
    return row


async def move_enrollment(
    session: AsyncSession, *, user_id: UUID, from_cohort_id: UUID, to_cohort_id: UUID
) -> None:
    """Close the place in one group and open one in another (#434); seats are the caller's.

    A new row, so the time they joined the new group is right: they didn't miss its
    earlier lectures. The order stays with them.
    """
    old = await _own_place(session, user_id, from_cohort_id)
    old.status = "moved"
    await session.flush()
    session.add(
        Enrollment(
            tenant_id=current_tenant(),
            user_id=user_id,
            cohort_id=to_cohort_id,
            status="active",
            source=old.source,
            order_id=old.order_id,
            # Moved twice: the order still names the first group.
            bought_cohort_id=(old.bought_cohort_id or from_cohort_id) if old.order_id else None,
        )
    )
    await session.flush()


@dataclass(frozen=True)
class PaidPlace:
    """An open place in a group that an order paid for."""

    user_id: UUID
    cohort_id: UUID
    order_id: UUID
    # What the order names: another group when an admin moved the student (#434).
    item_id: UUID


async def list_paid_places(session: AsyncSession, cohort_ids: set[UUID]) -> list[PaidPlace]:
    """The open places of these groups that an order paid for, oldest first."""
    if not cohort_ids:
        return []
    rows = await session.scalars(
        select(Enrollment)
        .where(
            Enrollment.tenant_id == current_tenant(),
            Enrollment.cohort_id.in_(cohort_ids),
            Enrollment.status == "active",
            Enrollment.order_id.is_not(None),
        )
        .order_by(Enrollment.id)
    )
    return [
        PaidPlace(e.user_id, e.cohort_id, e.order_id, e.bought_cohort_id or e.cohort_id)
        for e in rows
        if e.cohort_id is not None and e.order_id is not None
    ]


async def end_free_place(session: AsyncSession, *, user_id: UUID, item_id: UUID) -> bool:
    """Close a place that no order paid for (#434); False if an order did."""
    row = await _own_place(session, user_id, item_id)
    if row.order_id is not None:
        return False
    row.status = "cancelled"
    await session.flush()
    return True


async def list_cohort_members(session: AsyncSession, cohort_id: UUID) -> list[UUID]:
    """The students of the group: enrolled, or in a class that studies in it."""
    rows = await session.scalars(
        select(Enrollment.user_id).where(
            Enrollment.tenant_id == current_tenant(),
            Enrollment.cohort_id == cohort_id,
            Enrollment.status == "active",
        )
    )
    return list(dict.fromkeys([*rows, *await access.students_of(session, cohort_id)]))


async def list_course_members(session: AsyncSession, course_id: UUID) -> dict[UUID, datetime]:
    """The students of a recorded course, bought or through a class, and since when (#425)."""
    rows = await session.execute(
        select(Enrollment.user_id, Enrollment.created_at).where(
            Enrollment.tenant_id == current_tenant(),
            Enrollment.course_id == course_id,
            Enrollment.status == "active",
        )
    )
    own = {user_id: since for user_id, since in rows}
    return {**await access.students_of_course(session, course_id), **own}


async def list_own_cohorts(session: AsyncSession, user_id: UUID) -> list[UUID]:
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


async def list_user_cohorts(session: AsyncSession, user_id: UUID) -> list[UUID]:
    """The groups the user may enter: their own, then those of their classes."""
    own = await list_own_cohorts(session, user_id)
    return list(dict.fromkeys([*own, *await access.list_cohorts(session, user_id)]))


async def list_enrollment_dates(session: AsyncSession, user_id: UUID) -> dict[UUID, datetime]:
    """When the user got their place, as a student, in each group they are in now."""
    rows = await session.execute(
        select(Enrollment.cohort_id, Enrollment.created_at).where(
            Enrollment.tenant_id == current_tenant(),
            Enrollment.user_id == user_id,
            Enrollment.status == "active",
            Enrollment.cohort_id.is_not(None),
        )
    )
    own = {cohort_id: since for cohort_id, since in rows if cohort_id is not None}
    return {**await access.places_of(session, user_id), **own}


async def list_own_courses(session: AsyncSession, user_id: UUID) -> list[UUID]:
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


async def list_user_courses(session: AsyncSession, user_id: UUID) -> list[UUID]:
    """The courses the user may open: their own recorded ones, then those of their classes.

    A class can also study a live course, with or without a group of ours.
    """
    own = await list_own_courses(session, user_id)
    return list(dict.fromkeys([*own, *await access.list_courses(session, user_id)]))


@dataclass(frozen=True)
class EnrollmentRow:
    """One enrollment for the admin list and CSV export (#115)."""

    user_id: UUID
    status: str
    source: str
    order_id: UUID | None
    enrolled_at: datetime


@dataclass(frozen=True)
class OwnedItem:
    """One enrollment of a person, for the admin's page about them (#422)."""

    item_type: str
    item_id: UUID
    status: str
    source: str
    since: datetime
    # An order paid for it: it ends with a refund, not by hand.
    ordered: bool


async def enrollments_of(session: AsyncSession, user_id: UUID) -> list[OwnedItem]:
    """Every enrollment of the user in any status, newest first."""
    rows = await session.scalars(
        select(Enrollment)
        .where(Enrollment.tenant_id == current_tenant(), Enrollment.user_id == user_id)
        .order_by(Enrollment.id.desc())
    )
    out = []
    for e in rows:
        kind, item_id = ("cohort", e.cohort_id) if e.cohort_id else ("course", e.course_id)
        assert item_id is not None  # noqa: S101 (a database constraint: exactly one is set)
        out.append(
            OwnedItem(kind, item_id, e.status, e.source, e.created_at, e.order_id is not None)
        )
    return out


async def list_cohort_enrollments(session: AsyncSession, cohort_id: UUID) -> list[EnrollmentRow]:
    """Every enrollment of a cohort (any status), oldest first; then students of classes."""
    rows = await session.scalars(
        select(Enrollment)
        .where(Enrollment.tenant_id == current_tenant(), Enrollment.cohort_id == cohort_id)
        .order_by(Enrollment.created_at)
    )
    out = [EnrollmentRow(e.user_id, e.status, e.source, e.order_id, e.created_at) for e in rows]
    active = {e.user_id for e in out if e.status == "active"}
    through_class = await access.students_of(session, cohort_id)
    out += [
        EnrollmentRow(user_id, "active", "organisation", None, since)
        for user_id, since in sorted(through_class.items(), key=lambda x: x[1])
        if user_id not in active
    ]
    return out
