"""Public interface of the cohorts module (other modules may import this file only).

Seat accounting is atomic in the database: one UPDATE checks availability and
takes the seat, so two buyers can never get the last seat (and the CHECK
constraint on ``cohorts`` is a second safety net).
"""

from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

from sqlalchemy import case, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import ConflictError, NotFoundError
from edurima.core.tenancy import current_tenant
from edurima.modules.cohorts.models import Cohort, CohortSession

# Cohorts that appear in the public catalog.
LISTED_STATUSES = ("open", "full", "running")


class SoldOutError(ConflictError):
    """No seats left (or the cohort isn't open for sale)."""

    code = "sold_out"
    title = "This cohort is full"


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


def _info(c: Cohort) -> CohortInfo:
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
    )


async def get_cohort(session: AsyncSession, cohort_id: UUID) -> CohortInfo:
    """Return a cohort of the current tenant by id.

    Raises:
        NotFoundError: No such cohort in this tenant.
    """
    cohort = await session.scalar(
        select(Cohort).where(Cohort.tenant_id == current_tenant(), Cohort.id == cohort_id)
    )
    if cohort is None:
        raise NotFoundError("Cohort not found.")
    return _info(cohort)


async def list_listed_cohorts(
    session: AsyncSession, *, limit: int, after_id: UUID | None
) -> list[CohortInfo]:
    """Return publicly listed cohorts in creation order, keyset-paginated by id."""
    stmt = (
        select(Cohort)
        .where(Cohort.tenant_id == current_tenant(), Cohort.status.in_(LISTED_STATUSES))
        .order_by(Cohort.id)
        .limit(limit)
    )
    if after_id is not None:
        stmt = stmt.where(Cohort.id > after_id)
    return [_info(c) for c in await session.scalars(stmt)]


async def get_listed_cohort_by_slug(session: AsyncSession, slug: str) -> CohortInfo:
    """Return a publicly listed cohort by slug.

    Raises:
        NotFoundError: Unknown slug, or the cohort is draft/cancelled/completed.
    """
    cohort = await session.scalar(
        select(Cohort).where(
            Cohort.tenant_id == current_tenant(),
            Cohort.slug == slug,
            Cohort.status.in_(LISTED_STATUSES),
        )
    )
    if cohort is None:
        raise NotFoundError("Cohort not found.")
    return _info(cohort)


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


async def reserve_seat(session: AsyncSession, cohort_id: UUID) -> int:
    """Atomically take one seat in an open cohort; return the seats left.

    The cohort becomes "full" when the last seat is taken.

    Raises:
        SoldOutError: The cohort is not open or has no seats left.
    """
    # One statement: check availability, take the seat, flip to "full" if it was the last.
    taken = await session.scalar(
        update(Cohort)
        .where(
            Cohort.tenant_id == current_tenant(),
            Cohort.id == cohort_id,
            Cohort.status == "open",
            Cohort.seats_taken < Cohort.seat_limit,
        )
        .values(
            seats_taken=Cohort.seats_taken + 1,
            status=case((Cohort.seats_taken + 1 >= Cohort.seat_limit, "full"), else_="open"),
        )
        .returning(Cohort.seat_limit - Cohort.seats_taken)
    )
    if taken is None:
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
