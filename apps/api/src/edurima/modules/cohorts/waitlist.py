"""Waitlist queue operations for full cohorts (#127). Internal to the cohorts module.

Other modules use the functions re-exported by ``service.py``; this file holds
the queue mechanics so ``service.py`` stays readable.

How a seat moves:

1. A cohort is full; students join its waitlist (status "waiting").
2. A seat frees up (checkout expired, refund, student left). ``service.release_seat``
   locks the cohort row and calls :func:`offer_next_seat`: the seat stays counted
   in ``seats_taken`` and is held for the first waiting student ("offered"), who
   gets an email. Nobody else can buy it, because the cohort still looks full.
3. The student starts checkout before ``offer_expires_at``: :func:`claim_offer`
   turns the offer into "claimed" and checkout uses the held seat.
4. The offer runs out (the periodic task calls :func:`expire_due_offers`) or the
   student leaves: the seat is released again, which offers it to the next person.

Every state change is a single conditional UPDATE (or a row lock), so a claim and
an expiry racing on the same offer can't both win.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import get_settings
from edurima.core.queue.jobs import enqueue_job
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.service import get_user_contact
from edurima.modules.catalog.service import get_courses
from edurima.modules.cohorts.models import ACTIVE_WAITLIST_STATUSES, Cohort, WaitlistEntry

# How many expired offers one sweep handles (the rest wait for the next minute).
EXPIRY_BATCH = 100


@dataclass(frozen=True)
class WaitlistStatus:
    """A student's place on a cohort's waitlist."""

    # "waiting" or "offered".
    status: str
    # 1 = next in line. None while a seat is offered (they're no longer queued).
    position: int | None
    # Start checkout before this moment to keep the held seat (offers only).
    offer_expires_at: datetime | None


def _now() -> datetime:
    """Current UTC time (one place, so tests can reason about it)."""
    return datetime.now(UTC)


async def _active_entry(
    session: AsyncSession, cohort_id: UUID, user_id: UUID, *, lock: bool = False
) -> WaitlistEntry | None:
    """The student's waiting or offered entry for a cohort, if any."""
    stmt = select(WaitlistEntry).where(
        WaitlistEntry.tenant_id == current_tenant(),
        WaitlistEntry.cohort_id == cohort_id,
        WaitlistEntry.user_id == user_id,
        WaitlistEntry.status.in_(ACTIVE_WAITLIST_STATUSES),
    )
    if lock:
        stmt = stmt.with_for_update()
    return await session.scalar(stmt)


async def status_of(session: AsyncSession, cohort_id: UUID, user_id: UUID) -> WaitlistStatus | None:
    """Return the student's waitlist status for a cohort (None = not on it)."""
    entry = await _active_entry(session, cohort_id, user_id)
    if entry is None:
        return None
    if entry.status == "offered":
        return WaitlistStatus("offered", None, entry.offer_expires_at)

    # Position = waiting entries ahead in the queue (earlier, or same time with smaller id) + 1.
    ahead = await session.scalar(
        select(func.count()).where(
            WaitlistEntry.tenant_id == current_tenant(),
            WaitlistEntry.cohort_id == cohort_id,
            WaitlistEntry.status == "waiting",
            or_(
                WaitlistEntry.created_at < entry.created_at,
                and_(
                    WaitlistEntry.created_at == entry.created_at,
                    WaitlistEntry.id < entry.id,
                ),
            ),
        )
    )
    return WaitlistStatus("waiting", int(ahead or 0) + 1, None)


async def add(session: AsyncSession, cohort_id: UUID, user_id: UUID) -> None:
    """Queue the student; joining twice is a no-op (the partial unique index decides)."""
    await session.execute(
        insert(WaitlistEntry)
        .values(tenant_id=current_tenant(), cohort_id=cohort_id, user_id=user_id, status="waiting")
        .on_conflict_do_nothing()
    )


async def remove(session: AsyncSession, cohort_id: UUID, user_id: UUID) -> bool:
    """Take the student off the waitlist; return True if they held an offered seat.

    The caller must release that seat (so it moves on to the next person).
    """
    entry = await _active_entry(session, cohort_id, user_id, lock=True)
    if entry is None:
        return False
    held_seat = entry.status == "offered"
    entry.status = "left"
    await session.flush()
    return held_seat


async def list_active(session: AsyncSession, cohort_id: UUID) -> list[UUID]:
    """Everybody who waits for a seat in the group or was offered one."""
    rows = await session.scalars(
        select(WaitlistEntry.user_id).where(
            WaitlistEntry.tenant_id == current_tenant(),
            WaitlistEntry.cohort_id == cohort_id,
            WaitlistEntry.status.in_(ACTIVE_WAITLIST_STATUSES),
        )
    )
    return list(rows)


async def close(session: AsyncSession, cohort_id: UUID) -> list[UUID]:
    """End the waitlist of a cancelled group (#465); return who was on it."""
    people = await list_active(session, cohort_id)
    await session.execute(
        update(WaitlistEntry)
        .where(
            WaitlistEntry.tenant_id == current_tenant(),
            WaitlistEntry.cohort_id == cohort_id,
            WaitlistEntry.status.in_(ACTIVE_WAITLIST_STATUSES),
        )
        .values(status="left")
    )
    return people


async def drop_waiting(session: AsyncSession, cohort_id: UUID, user_id: UUID) -> None:
    """Remove a still-waiting entry once the student got a seat another way."""
    await session.execute(
        update(WaitlistEntry)
        .where(
            WaitlistEntry.tenant_id == current_tenant(),
            WaitlistEntry.cohort_id == cohort_id,
            WaitlistEntry.user_id == user_id,
            WaitlistEntry.status == "waiting",
        )
        .values(status="left")
    )


async def claim_offer(session: AsyncSession, cohort_id: UUID, user_id: UUID) -> bool:
    """Use a live offer: return True if the student now owns the held seat."""
    claimed = await session.scalar(
        update(WaitlistEntry)
        .where(
            WaitlistEntry.tenant_id == current_tenant(),
            WaitlistEntry.cohort_id == cohort_id,
            WaitlistEntry.user_id == user_id,
            WaitlistEntry.status == "offered",
            WaitlistEntry.offer_expires_at > _now(),
        )
        .values(status="claimed")
        .returning(WaitlistEntry.id)
    )
    return claimed is not None


async def offer_next_seat(
    session: AsyncSession, cohort: Cohort, booking_closes_at: datetime | None
) -> bool:
    """Hold a freed seat for the first waiting student; return False if nobody can take it.

    The caller holds a lock on the cohort row, so two freed seats are handed out
    one after the other. Nobody gets an offer once booking has closed.
    """
    now = _now()
    if cohort.status not in ("open", "full"):
        return False
    if booking_closes_at is not None and booking_closes_at <= now:
        return False

    # First in line; SKIP LOCKED so a student leaving at this moment doesn't block us.
    entry = await session.scalar(
        select(WaitlistEntry)
        .where(
            WaitlistEntry.tenant_id == current_tenant(),
            WaitlistEntry.cohort_id == cohort.id,
            WaitlistEntry.status == "waiting",
        )
        .order_by(WaitlistEntry.created_at, WaitlistEntry.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if entry is None:
        return False

    # The offer lasts the configured hours, but never past the booking deadline.
    settings = get_settings()
    expires_at = now + timedelta(hours=settings.waitlist_offer_hours)
    if booking_closes_at is not None:
        expires_at = min(expires_at, booking_closes_at)
    entry.status = "offered"
    entry.offered_at = now
    entry.offer_expires_at = expires_at
    await session.flush()

    # Email the student (sent by the worker after this transaction commits).
    contact = await get_user_contact(session, entry.user_id)
    if contact is not None:
        course = (await get_courses(session, {cohort.course_id}))[cohort.course_id]
        arabic = contact.locale == "ar"
        await enqueue_job(
            session,
            "notifications.send_waitlist_offer",
            {
                "email": contact.email,
                "name": contact.full_name,
                "locale": contact.locale,
                "course_title": course.title_ar if arabic else course.title_en,
                "cohort_name": cohort.name_ar if arabic else cohort.name_en,
                "cohort_starts_on": cohort.starts_on.isoformat(),
                "timezone": cohort.timezone,
                "offer_expires_at": expires_at.isoformat(),
                "link": f"{settings.web_base_url}/{contact.locale}/checkout/{cohort.slug}"
                # A child's guardian gets this email, and buys for the child (#374).
                + (f"?student={entry.user_id}" if contact.guardian_id else ""),
            },
            tenant_id=current_tenant(),
            # One email per offer, however often the job is retried.
            dedupe_key=f"waitlist-offer:{entry.id}:{expires_at.isoformat()}",
        )
    return True


async def expire_due_offers(session: AsyncSession) -> list[UUID]:
    """Mark offers past their deadline expired; return one cohort id per freed seat.

    The caller releases each returned seat, which offers it to the next person.
    """
    rows = await session.scalars(
        update(WaitlistEntry)
        .where(
            WaitlistEntry.id.in_(
                select(WaitlistEntry.id)
                .where(
                    WaitlistEntry.tenant_id == current_tenant(),
                    WaitlistEntry.status == "offered",
                    WaitlistEntry.offer_expires_at <= _now(),
                )
                .limit(EXPIRY_BATCH)
                .with_for_update(skip_locked=True)
            ),
            # Re-checked on the locked row: a claim that won the race stays claimed.
            WaitlistEntry.status == "offered",
        )
        .values(status="expired")
        .returning(WaitlistEntry.cohort_id)
    )
    return list(rows)


async def cohorts_with_free_seats_and_queue(session: AsyncSession) -> list[UUID]:
    """Open cohorts that have free seats while students wait (the seat limit was raised)."""
    waiting = (
        select(WaitlistEntry.id)
        .where(
            WaitlistEntry.tenant_id == Cohort.tenant_id,
            WaitlistEntry.cohort_id == Cohort.id,
            WaitlistEntry.status == "waiting",
        )
        .exists()
    )
    rows = await session.scalars(
        select(Cohort.id).where(
            Cohort.tenant_id == current_tenant(),
            Cohort.status == "open",
            Cohort.seats_taken < Cohort.seat_limit,
            waiting,
        )
    )
    return list(rows)
