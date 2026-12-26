"""Public interface of the cohorts module (other modules may import this file only).

Seat accounting is atomic in the database: one UPDATE checks availability and
takes the seat, so two buyers can never get the last seat (and the CHECK
constraint on ``cohorts`` is a second safety net).

Booking closes one hour before a cohort's first lecture, so nobody pays for a
group that is about to start (or already did). The same UPDATE enforces it.

A full cohort has a waitlist (#127): a freed seat is held for the next student
in line instead of going back on sale (see ``waitlist.py`` for the mechanics).
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from sqlalchemy import and_, case, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import ConflictError, NotFoundError
from edurima.core.tenancy import current_tenant
from edurima.modules.cohorts import waitlist
from edurima.modules.cohorts.models import Cohort, CohortInstructor, CohortSession

# Re-exported: other modules and routers see waitlist places through this file.
from edurima.modules.cohorts.waitlist import WaitlistStatus as WaitlistStatus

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


class WaitlistUnavailableError(ConflictError):
    """The cohort still has seats, isn't on sale, or booking has closed."""

    code = "waitlist_unavailable"
    title = "This cohort has no waitlist right now"


class AlreadyInCohortError(ConflictError):
    """The student already has a seat, so the waitlist makes no sense."""

    code = "already_enrolled"
    title = "You're already in this cohort"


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
    # What the students of a cancelled group were told (#465).
    cancel_reason: str | None = None
    # A lower price until a moment (#485); ask ``pricing.price_now`` what counts.
    early_price_egp_minor: int | None = None
    early_price_usd_minor: int | None = None
    early_until: datetime | None = None

    @property
    def seats_left(self) -> int:
        """Seats still available."""
        return max(0, self.seat_limit - self.seats_taken)

    @property
    def bookable(self) -> bool:
        """Whether checkout would accept a new student now (for display; see ``reserve_seat``)."""
        closes_at = self.booking_closes_at
        return (
            self.status == "open"
            and self.seats_left > 0
            and (closes_at is None or closes_at > datetime.now(UTC))
        )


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
    updated_at: datetime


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
        cancel_reason=c.cancel_reason,
        early_price_egp_minor=c.early_price_egp_minor,
        early_price_usd_minor=c.early_price_usd_minor,
        early_until=c.early_until,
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


async def lock_cohort(session: AsyncSession, cohort_id: UUID) -> CohortInfo:
    """The same as ``get_cohort``, and changes that ask for it wait for each other."""
    await session.execute(
        select(Cohort.id)
        .where(Cohort.tenant_id == current_tenant(), Cohort.id == cohort_id)
        .with_for_update()
    )
    return await get_cohort(session, cohort_id)


async def courses_of(session: AsyncSession, cohort_ids: set[UUID]) -> dict[UUID, UUID]:
    """The course of each cohort (any status), keyed by cohort id."""
    if not cohort_ids:
        return {}
    rows = await session.execute(
        select(Cohort.id, Cohort.course_id).where(
            Cohort.tenant_id == current_tenant(), Cohort.id.in_(cohort_ids)
        )
    )
    return {cohort_id: course_id for cohort_id, course_id in rows}


async def list_listed_cohorts(
    session: AsyncSession,
    *,
    limit: int,
    after_id: UUID | None,
    course_ids: set[UUID] | None = None,
) -> list[CohortInfo]:
    """Return publicly listed cohorts in creation order, keyset-paginated by id.

    ``course_ids`` limits the list to cohorts of those courses (the kind filter);
    filtering in the query keeps every page full.
    """
    stmt = (
        select(Cohort, FIRST_LECTURE_AT)
        .where(Cohort.tenant_id == current_tenant(), Cohort.status.in_(LISTED_STATUSES))
        .order_by(Cohort.id)
        .limit(limit)
    )
    if after_id is not None:
        stmt = stmt.where(Cohort.id > after_id)
    if course_ids is not None:
        stmt = stmt.where(Cohort.course_id.in_(course_ids))
    return [_info(c, first) for c, first in (await session.execute(stmt)).all()]


async def list_listed_by_id(session: AsyncSession, cohort_ids: set[UUID]) -> list[CohortInfo]:
    """Those of ``cohort_ids`` that visitors can see, the next to start first."""
    if not cohort_ids:
        return []
    rows = await session.execute(
        select(Cohort, FIRST_LECTURE_AT)
        .where(
            Cohort.tenant_id == current_tenant(),
            Cohort.id.in_(cohort_ids),
            Cohort.status.in_(LISTED_STATUSES),
        )
        .order_by(Cohort.starts_on, Cohort.id)
    )
    return [_info(c, first) for c, first in rows]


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
            s.id,
            s.position,
            s.title_en,
            s.title_ar,
            s.starts_at,
            s.duration_minutes,
            s.status,
            s.updated_at,
        )
        for s in rows
    ]


@dataclass(frozen=True)
class RecordingInfo:
    """A lecture's recording, for making a recorded course from a group (#30)."""

    title_en: str
    title_ar: str
    key: str


async def list_recordings(session: AsyncSession, cohort_id: UUID) -> list[RecordingInfo]:
    """The recordings of a cohort's lectures, in lecture order. Never public."""
    rows = await session.scalars(
        select(CohortSession)
        .where(
            CohortSession.tenant_id == current_tenant(),
            CohortSession.cohort_id == cohort_id,
            CohortSession.recording_key.is_not(None),
        )
        .order_by(CohortSession.position)
    )
    return [RecordingInfo(s.title_en, s.title_ar, s.recording_key or "") for s in rows]


async def reserve_seat(
    session: AsyncSession,
    cohort_id: UUID,
    *,
    user_id: UUID | None = None,
    ignore_closing_time: bool = False,
    by_admin: bool = False,
) -> int:
    """Atomically take one seat in an open cohort; return the seats left.

    The cohort becomes "full" when the last seat is taken. A student holding a
    live waitlist offer gets the seat already held for them.

    Args:
        session: Database session (the caller's transaction).
        cohort_id: The cohort to book.
        user_id: The buyer; lets a waitlist offer be claimed and removes them
            from the waitlist once they have a seat.
        ignore_closing_time: True only when money already arrived for an order
            placed before booking closed, so the student isn't turned away.
        by_admin: An admin places the student (#434): also after booking closed
            and in a group that is running, but never without a free seat.

    Raises:
        BookingClosedError: The first lecture starts in less than an hour.
        SoldOutError: The cohort is not open or has no seats left.
    """
    # A seat freed for this student from the waitlist is already counted as taken.
    if user_id is not None and await waitlist.claim_offer(session, cohort_id, user_id):
        return (await get_cohort(session, cohort_id)).seats_left

    conditions = [
        Cohort.tenant_id == current_tenant(),
        Cohort.id == cohort_id,
        Cohort.status.in_(("open", "running") if by_admin else ("open",)),
        Cohort.seats_taken < Cohort.seat_limit,
    ]
    ignore_closing_time = ignore_closing_time or by_admin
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
            status=case(
                (
                    and_(Cohort.status == "open", Cohort.seats_taken + 1 >= Cohort.seat_limit),
                    "full",
                ),
                else_=Cohort.status,
            ),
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

    # Bought without waiting for an offer (e.g. the seat limit was raised): leave the queue.
    if user_id is not None:
        await waitlist.drop_waiting(session, cohort_id, user_id)
    return int(taken)


async def move_seat(
    session: AsyncSession, *, from_cohort_id: UUID, to_cohort_id: UUID, user_id: UUID
) -> None:
    """Take a seat in one group and give back the one in another (#434).

    Raises:
        SoldOutError: The new group has no free seat; nothing changes.
    """
    # Both rows first, always in the same order: two moves in opposite directions
    # would otherwise wait for each other forever.
    await session.execute(
        select(Cohort.id)
        .where(Cohort.tenant_id == current_tenant(), Cohort.id.in_((from_cohort_id, to_cohort_id)))
        .order_by(Cohort.id)
        .with_for_update()
    )
    await reserve_seat(session, to_cohort_id, user_id=user_id, by_admin=True)
    await release_seat(session, from_cohort_id)


async def release_seat(session: AsyncSession, cohort_id: UUID) -> None:
    """Give a seat back (expired checkout, refund, offer ran out).

    If students are waiting, the seat stays taken and is offered to the first
    one; otherwise it goes back on sale and a full cohort reopens.
    """
    # Lock the cohort row so concurrent releases hand seats out one at a time.
    row = (
        await session.execute(
            select(Cohort, FIRST_LECTURE_AT)
            .where(Cohort.tenant_id == current_tenant(), Cohort.id == cohort_id)
            .with_for_update(of=Cohort)
            # Fresh values even if this cohort was loaded earlier in the transaction.
            .execution_options(populate_existing=True)
        )
    ).one_or_none()
    if row is None:
        return
    cohort, first_lecture_at = row
    closes_at = first_lecture_at - BOOKING_CLOSES_BEFORE if first_lecture_at else None

    # Next student in line gets the seat (held, not put back on sale).
    if await waitlist.offer_next_seat(session, cohort, closes_at):
        return

    # Nobody waiting: the seat goes back on sale.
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


async def join_waitlist(session: AsyncSession, cohort_id: UUID, user_id: UUID) -> WaitlistStatus:
    """Queue a student for a full cohort; joining again returns their current place.

    The caller checks the student isn't already enrolled.

    Raises:
        NotFoundError: No such cohort.
        WaitlistUnavailableError: The cohort has seats, isn't on sale, or booking closed.
    """
    # Already queued (or holding an offer): nothing to do.
    current = await waitlist.status_of(session, cohort_id, user_id)
    if current is not None:
        return current

    # Only a full cohort that is still taking bookings has a waitlist.
    cohort = await get_cohort(session, cohort_id)
    closes_at = cohort.booking_closes_at
    if cohort.status != "full" or (closes_at is not None and closes_at <= datetime.now(UTC)):
        raise WaitlistUnavailableError()

    await waitlist.add(session, cohort_id, user_id)
    status = await waitlist.status_of(session, cohort_id, user_id)
    # Just inserted (or by a concurrent double click); missing only if that one rolled back.
    if status is None:
        raise WaitlistUnavailableError()
    return status


async def leave_waitlist(session: AsyncSession, cohort_id: UUID, user_id: UUID) -> None:
    """Take a student off the waitlist; a seat held for them moves to the next person."""
    if await waitlist.remove(session, cohort_id, user_id):
        await release_seat(session, cohort_id)


async def get_waitlist_status(
    session: AsyncSession, cohort_id: UUID, user_id: UUID
) -> WaitlistStatus | None:
    """The student's place on a cohort's waitlist (None = not on it)."""
    return await waitlist.status_of(session, cohort_id, user_id)


async def expire_waitlist_offers(session: AsyncSession) -> int:
    """Expire offers past their deadline and pass their seats on; return how many expired."""
    cohort_ids = await waitlist.expire_due_offers(session)
    for cohort_id in cohort_ids:
        await release_seat(session, cohort_id)
    return len(cohort_ids)


async def offer_free_seats(session: AsyncSession) -> int:
    """Offer seats to waiting students when an open cohort has free ones; return offers made.

    Happens when an admin raises the seat limit of a full cohort. Each seat is
    taken first (atomically, like a purchase), then offered; if nobody can take
    it after all, it is released again.
    """
    offered = 0
    for cohort_id in await waitlist.cohorts_with_free_seats_and_queue(session):
        # Offer at most one seat per waiting student; stop when seats or students run out.
        while True:
            try:
                await reserve_seat(session, cohort_id)
            except (SoldOutError, BookingClosedError):
                break
            row = (
                await session.execute(
                    select(Cohort, FIRST_LECTURE_AT)
                    .where(Cohort.tenant_id == current_tenant(), Cohort.id == cohort_id)
                    .with_for_update(of=Cohort)
                    .execution_options(populate_existing=True)
                )
            ).one()
            closes_at = row[1] - BOOKING_CLOSES_BEFORE if row[1] else None
            if not await waitlist.offer_next_seat(session, row[0], closes_at):
                await release_seat(session, cohort_id)
                break
            offered += 1
    return offered


# --- Instructors (#255) ----------------------------------------------------------------
async def is_cohort_instructor(session: AsyncSession, cohort_id: UUID, user_id: UUID) -> bool:
    """True when ``user_id`` is assigned to teach ``cohort_id`` in this tenant."""
    found = await session.scalar(
        select(CohortInstructor.id).where(
            CohortInstructor.tenant_id == current_tenant(),
            CohortInstructor.cohort_id == cohort_id,
            CohortInstructor.user_id == user_id,
        )
    )
    return found is not None


async def instructors_of(session: AsyncSession, cohort_id: UUID) -> list[UUID]:
    """Who teaches a cohort, in the order they were assigned."""
    rows = await session.scalars(
        select(CohortInstructor.user_id)
        .where(
            CohortInstructor.tenant_id == current_tenant(), CohortInstructor.cohort_id == cohort_id
        )
        .order_by(CohortInstructor.created_at)
    )
    return list(rows)


async def taught_cohort_ids(session: AsyncSession, user_id: UUID) -> list[UUID]:
    """The cohorts an instructor teaches, oldest assignment first."""
    rows = await session.scalars(
        select(CohortInstructor.cohort_id)
        .where(CohortInstructor.tenant_id == current_tenant(), CohortInstructor.user_id == user_id)
        .order_by(CohortInstructor.created_at)
    )
    return list(rows)
