"""Public interface of the cohorts module (other modules may import this file only).

Seat accounting is atomic in the database: one UPDATE checks availability and
takes the seat, so two buyers can never get the last seat (and the CHECK
constraint on ``cohorts`` is a second safety net).

Booking closes one hour before a cohort's first lecture, so nobody pays for a
group that is about to start (or already did). The same UPDATE enforces it.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from sqlalchemy import case, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import ConflictError, NotFoundError
from edurima.core.tenancy import current_tenant
from edurima.modules.cohorts.models import Cohort, CohortSession

# Cohorts that appear in the public catalog.
LISTED_STATUSES = ("open", "full", "running")

# Booking closes this long before the cohort's first lecture.
BOOKING_CLOSES_BEFORE = timedelta(hours=1)

# Start of the cohort's first lecture that isn't cancelled (None = no lectures yet).
FIRST_LECTURE_AT = (
    select(func.min(CohortSession.starts_at))
    .where(
        CohortSession.tenant_id == Cohort.tenant_id,
        CohortSession.cohort_id == Cohort.id,
        CohortSession.status != "cancelled",
    )
    .correlate(Cohort)
    .scalar_subquery()
)


class SoldOutError(ConflictError):
    """No seats left (or the cohort isn't open for sale)."""

    code = "sold_out"
    title = "This cohort is full"


class BookingClosedError(ConflictError):
    """The first lecture starts in less than an hour (or already started)."""

    code = "booking_closed"
    title = "Booking is closed for this cohort"


@dataclass(frozen=True)
class CohortInfo:
    """What other modules need to know about a cohort."""

    id: UUID
    course_id: UUID
    slug: str
    name_en: str
    name_ar: str
    status: str
    starts_on: date
    timezone: str
    seat_limit: int
    seats_taken: int
    # None = use the course price.
    price_egp_minor: int | None
    price_usd_minor: int | None
    # When booking closes (an hour before the first lecture); None = no lectures yet.
    booking_closes_at: datetime | None

    @property
    def seats_left(self) -> int:
        """Seats still available."""
        return max(0, self.seat_limit - self.seats_taken)


@dataclass(frozen=True)
class SessionInfo:
    """Schedule entry (never includes the room name or recording key)."""

    id: UUID
    position: int
    title_en: str
    title_ar: str
    starts_at: datetime
    duration_minutes: int
    status: str


def _info(c: Cohort, first_lecture_at: datetime | None) -> CohortInfo:
    """Build the public view of a cohort row and its first lecture time."""
    return CohortInfo(
        id=c.id,
        course_id=c.course_id,
        slug=c.slug,
        name_en=c.name_en,
        name_ar=c.name_ar,
        status=c.status,
        starts_on=c.starts_on,
        timezone=c.timezone,
        seat_limit=c.seat_limit,
        seats_taken=c.seats_taken,
        price_egp_minor=c.price_egp_minor,
        price_usd_minor=c.price_usd_minor,
        booking_closes_at=first_lecture_at - BOOKING_CLOSES_BEFORE if first_lecture_at else None,
    )


async def get_cohort(session: AsyncSession, cohort_id: UUID) -> CohortInfo:
    """Return a cohort of the current tenant by id.

    Raises:
        NotFoundError: No such cohort in this tenant.
    """
    row = (
        await session.execute(
            select(Cohort, FIRST_LECTURE_AT).where(
                Cohort.tenant_id == current_tenant(), Cohort.id == cohort_id
            )
        )
    ).one_or_none()
    if row is None:
        raise NotFoundError("Cohort not found.")
    return _info(row[0], row[1])


async def list_listed_cohorts(
    session: AsyncSession, *, limit: int, after_id: UUID | None
) -> list[CohortInfo]:
    """Return publicly listed cohorts in creation order, keyset-paginated by id."""
    stmt = (
        select(Cohort, FIRST_LECTURE_AT)
        .where(Cohort.tenant_id == current_tenant(), Cohort.status.in_(LISTED_STATUSES))
        .order_by(Cohort.id)
        .limit(limit)
    )
    if after_id is not None:
        stmt = stmt.where(Cohort.id > after_id)
    return [_info(c, first) for c, first in (await session.execute(stmt)).all()]


async def get_listed_cohort_by_slug(session: AsyncSession, slug: str) -> CohortInfo:
    """Return a publicly listed cohort by slug.

    Raises:
        NotFoundError: Unknown slug, or the cohort is draft/cancelled/completed.
    """
    row = (
        await session.execute(
            select(Cohort, FIRST_LECTURE_AT).where(
                Cohort.tenant_id == current_tenant(),
                Cohort.slug == slug,
                Cohort.status.in_(LISTED_STATUSES),
            )
        )
    ).one_or_none()
    if row is None:
        raise NotFoundError("Cohort not found.")
    return _info(row[0], row[1])


async def get_schedule(session: AsyncSession, cohort_id: UUID) -> list[SessionInfo]:
    """Return the cohort's sessions in order (public fields only)."""
    rows = await session.scalars(
        select(CohortSession)
        .where(CohortSession.tenant_id == current_tenant(), CohortSession.cohort_id == cohort_id)
        .order_by(CohortSession.position)
    )
    return [
        SessionInfo(
            s.id, s.position, s.title_en, s.title_ar, s.starts_at, s.duration_minutes, s.status
        )
        for s in rows
    ]


async def reserve_seat(
    session: AsyncSession, cohort_id: UUID, *, ignore_closing_time: bool = False
) -> int:
    """Atomically take one seat in an open cohort; return the seats left.

    The cohort becomes "full" when the last seat is taken.

    Args:
        session: Database session (the caller's transaction).
        cohort_id: The cohort to book.
        ignore_closing_time: True only when money already arrived for an order
            placed before booking closed, so the student isn't turned away.

    Raises:
        BookingClosedError: The first lecture starts in less than an hour.
        SoldOutError: The cohort is not open or has no seats left.
    """
    conditions = [
        Cohort.tenant_id == current_tenant(),
        Cohort.id == cohort_id,
        Cohort.status == "open",
        Cohort.seats_taken < Cohort.seat_limit,
    ]
    # Booking closes an hour before the first lecture (checked in the same statement).
    latest_start = datetime.now(UTC) + BOOKING_CLOSES_BEFORE
    if not ignore_closing_time:
        conditions.append(or_(FIRST_LECTURE_AT.is_(None), latest_start < FIRST_LECTURE_AT))

    # One statement: check availability, take the seat, flip to "full" if it was the last.
    taken = await session.scalar(
        update(Cohort)
        .where(*conditions)
        .values(
            seats_taken=Cohort.seats_taken + 1,
            status=case((Cohort.seats_taken + 1 >= Cohort.seat_limit, "full"), else_="open"),
        )
        .returning(Cohort.seat_limit - Cohort.seats_taken)
    )
    if taken is None:
        # Say why: an open cohort past its closing time is "closed", not "full".
        cohort = await get_cohort(session, cohort_id)
        closes_at = cohort.booking_closes_at
        if not ignore_closing_time and closes_at and closes_at <= datetime.now(UTC):
            raise BookingClosedError()
        raise SoldOutError()
    return int(taken)


async def release_seat(session: AsyncSession, cohort_id: UUID) -> None:
    """Give a seat back (expired checkout or refund); a full cohort reopens."""
    await session.execute(
        update(Cohort)
        .where(
            Cohort.tenant_id == current_tenant(),
            Cohort.id == cohort_id,
            Cohort.seats_taken > 0,
        )
        .values(
            seats_taken=Cohort.seats_taken - 1,
            status=case((Cohort.status == "full", "open"), else_=Cohort.status),
        )
    )
