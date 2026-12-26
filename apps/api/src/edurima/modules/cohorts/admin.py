"""Admin management of cohorts and their lectures (#113).

Rules that keep running cohorts safe:
- A cohort is created as a draft; publishing ("open") needs at least one
  scheduled lecture and a price (its own or the course's).
- A cohort with booked seats can't go back to draft, and its seat limit can't
  drop below the seats already taken. Opening a cohort with no seats left
  makes it "full".
- A "private" group is for the classes of an organisation (#383): only a draft
  can become one, it needs no price, and it never goes on sale afterwards.
- Lectures are numbered by start time; numbers are recomputed after every
  change. Lectures that started can't be edited; lectures of a cohort with
  students are cancelled rather than deleted.
"""

import secrets
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import BadRequestError, ConflictError, NotFoundError
from edurima.core.tenancy import current_tenant
from edurima.modules.catalog.service import CourseInfo, get_courses
from edurima.modules.cohorts import service
from edurima.modules.cohorts.models import Cohort, CohortInstructor, CohortSession
from edurima.modules.cohorts.pricing import price_now
from edurima.modules.media.service import lecture_prefix
from edurima.modules.media.videos import delete_files_later

# Statuses an admin may set by hand ("full" is automatic, see reserve_seat; a group is
# cancelled by ``cancel``, which also tells its students).
ADMIN_STATUSES = ("draft", "open", "running", "private", "completed")


def new_room_name() -> str:
    """Unguessable Jitsi room name (entry still needs a personal JWT).

    Lower case only: XMPP lower-cases room names, so two names must never
    differ in case alone.
    """
    return f"edu-{secrets.token_hex(16)}"


async def get_cohort_row(session: AsyncSession, cohort_id: UUID) -> Cohort:
    """Load a cohort of the current tenant for editing."""
    cohort = await session.scalar(
        select(Cohort).where(Cohort.tenant_id == current_tenant(), Cohort.id == cohort_id)
    )
    if cohort is None:
        raise NotFoundError("Cohort not found.")
    return cohort


async def list_cohort_rows(session: AsyncSession) -> list[tuple[Cohort, int]]:
    """Every cohort (any status), newest start first, with its lecture count."""
    counts = (
        select(CohortSession.cohort_id, func.count().label("n"))
        .where(CohortSession.tenant_id == current_tenant())
        .group_by(CohortSession.cohort_id)
        .subquery()
    )
    rows = await session.execute(
        select(Cohort, func.coalesce(counts.c.n, 0))
        .outerjoin(counts, counts.c.cohort_id == Cohort.id)
        .where(Cohort.tenant_id == current_tenant())
        .order_by(Cohort.starts_on.desc())
    )
    return [(c, int(n)) for c, n in rows.all()]


async def list_session_rows(session: AsyncSession, cohort_id: UUID) -> list[CohortSession]:
    """A cohort's lectures in order."""
    rows = await session.scalars(
        select(CohortSession)
        .where(CohortSession.tenant_id == current_tenant(), CohortSession.cohort_id == cohort_id)
        .order_by(CohortSession.position)
    )
    return list(rows)


async def _ensure_slug_free(session: AsyncSession, slug: str, *, except_id: UUID | None) -> None:
    """Refuse a slug another cohort of this tenant already uses."""
    other = await session.scalar(
        select(Cohort.id).where(Cohort.tenant_id == current_tenant(), Cohort.slug == slug)
    )
    if other is not None and other != except_id:
        raise ConflictError("Another cohort already uses this address.", reason="slug_taken")


async def create_cohort(
    session: AsyncSession,
    *,
    course_id: UUID,
    slug: str,
    name_en: str,
    name_ar: str,
    starts_on: date,
    timezone: str,
    seat_limit: int,
    price_egp_minor: int | None,
    price_usd_minor: int | None,
) -> Cohort:
    """Create a draft cohort."""
    await _ensure_slug_free(session, slug, except_id=None)
    cohort = Cohort(
        tenant_id=current_tenant(),
        course_id=course_id,
        slug=slug,
        name_en=name_en,
        name_ar=name_ar,
        status="draft",
        starts_on=starts_on,
        timezone=timezone,
        seat_limit=seat_limit,
        seats_taken=0,
        price_egp_minor=price_egp_minor,
        price_usd_minor=price_usd_minor,
    )
    session.add(cohort)
    await session.flush()
    return cohort


async def update_cohort(
    session: AsyncSession,
    cohort_id: UUID,
    changes: dict[str, Any],
    *,
    course_price_egp_minor: int | None,
) -> Cohort:
    """Apply admin edits (only the keys present in ``changes``), enforcing the rules above.

    ``course_price_egp_minor`` is the course's price, used to check that an
    opened cohort has a price.
    """
    cohort = await get_cohort_row(session, cohort_id)

    # Address: must stay unique.
    if "slug" in changes and changes["slug"] != cohort.slug:
        await _ensure_slug_free(session, changes["slug"], except_id=cohort.id)

    # Seats: never below the seats already sold.
    if "seat_limit" in changes and changes["seat_limit"] < cohort.seats_taken:
        raise ConflictError(
            f"{cohort.seats_taken} seats are already taken.", reason="below_seats_taken"
        )

    # Classes of a school may already study in it, for this course.
    if cohort.status == "private" and changes.get("course_id", cohort.course_id) != (
        cohort.course_id
    ):
        raise ConflictError("A private group keeps its course.", reason="private_group")

    for key in (
        "course_id", "slug", "name_en", "name_ar", "starts_on", "timezone",
        "seat_limit", "price_egp_minor", "price_usd_minor",
    ):  # fmt: skip
        if key in changes:
            setattr(cohort, key, changes[key])

    # Status changes, checked against the cohort as it is after the edits above.
    if "status" in changes and changes["status"] != cohort.status:
        await _apply_status(session, cohort, changes["status"], course_price_egp_minor)
    elif cohort.status in ("open", "full"):
        # Seat limit changed on a bookable cohort: keep open/full consistent.
        cohort.status = "full" if cohort.seats_taken >= cohort.seat_limit else "open"
    await session.flush()
    return cohort


async def set_early_price(
    session: AsyncSession,
    cohort: Cohort,
    *,
    price_egp_minor: int,
    price_usd_minor: int | None,
    until: datetime,
    course: CourseInfo,
) -> None:
    """Sell places for less until ``until`` (#485). Replaces an earlier one.

    Raises:
        ConflictError: The group is not on sale and never will be (``not_for_sale``).
        BadRequestError: The moment is over (``past_date``), or the price is not
            lower than the normal one (``early_not_lower``).
    """
    if cohort.status not in ("draft", "open", "full"):
        raise ConflictError("This group is not on sale.", reason="not_for_sale")
    if until <= datetime.now(UTC):
        raise BadRequestError("This moment is over.", reason="past_date")
    normal = price_now(cohort, course)
    if price_egp_minor >= normal.regular_egp_minor or (
        price_usd_minor is not None and price_usd_minor >= normal.regular_usd_minor
    ):
        raise BadRequestError("The early price must be lower.", reason="early_not_lower")
    cohort.early_price_egp_minor = price_egp_minor
    cohort.early_price_usd_minor = price_usd_minor
    cohort.early_until = until
    await session.flush()


async def end_early_price(session: AsyncSession, cohort: Cohort) -> None:
    """Back to the normal price now. Orders that were made keep their price."""
    cohort.early_price_egp_minor = cohort.early_price_usd_minor = cohort.early_until = None
    await session.flush()


async def _apply_status(
    session: AsyncSession, cohort: Cohort, target: str, course_price: int | None
) -> None:
    """Move a cohort to ``target`` if the rules allow it."""
    if target not in ADMIN_STATUSES:
        raise BadRequestError("Unknown cohort status.", reason="bad_status")
    # Its students were told that it is over.
    if cohort.status == "cancelled":
        raise ConflictError("A cancelled group stays cancelled.", reason="group_cancelled")
    # Private is a one-way street: nobody who paid gets in, and no class ends up on sale.
    if (target == "private" and cohort.status != "draft") or (
        cohort.status == "private" and target != "completed"
    ):
        raise ConflictError("A private group is never on sale.", reason="private_group")
    if target == "draft" and cohort.seats_taken > 0:
        raise ConflictError("Students already booked this cohort.", reason="has_students")
    if target == "open":
        lectures = await session.scalar(
            select(func.count()).where(
                CohortSession.cohort_id == cohort.id, CohortSession.status == "scheduled"
            )
        )
        if not lectures:
            raise ConflictError("Add at least one lecture first.", reason="no_lectures")
        if cohort.price_egp_minor is None and not course_price:
            raise ConflictError("Set a price first.", reason="no_price")
        target = "full" if cohort.seats_taken >= cohort.seat_limit else "open"
    if cohort.status == "draft" and target != "draft":
        # The schedule as it is now is the first one people see: no email about it (#423).
        await session.execute(
            update(CohortSession)
            .where(
                CohortSession.tenant_id == current_tenant(),
                CohortSession.cohort_id == cohort.id,
                CohortSession.status == "scheduled",
            )
            .values(announced_starts_at=CohortSession.starts_at, changed_at=None)
        )
    cohort.status = target


async def lock(session: AsyncSession, cohort_ids: set[UUID]) -> None:
    """Hold several groups, in the order every checkout locks them (no deadlock)."""
    await session.execute(
        select(Cohort.id)
        .where(Cohort.tenant_id == current_tenant(), Cohort.id.in_(cohort_ids))
        .order_by(Cohort.id)
        .with_for_update()
    )


async def cancel(session: AsyncSession, cohort_id: UUID, reason: str) -> Cohort | None:
    """Call a group off with every lecture still to come (#465); None if it already is.

    Orders and emails are the caller's work (``billing.cancellations``).

    Raises:
        NotFoundError: Unknown cohort.
        ConflictError: ``group_over``: it was completed; ``lecture_live``: people are in
            its room right now.
    """
    # Locked: a checkout that takes a seat at this moment is seen, or finds it closed.
    cohort = await session.scalar(
        select(Cohort)
        .where(Cohort.tenant_id == current_tenant(), Cohort.id == cohort_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if cohort is None:
        raise NotFoundError("Cohort not found.")
    if cohort.status == "cancelled":
        return None
    if cohort.status == "completed":
        raise ConflictError("This group is over.", reason="group_over")
    lectures = await list_session_rows(session, cohort_id)
    if any(x.status == "live" for x in lectures):
        raise ConflictError("A lecture is running now. End it first.", reason="lecture_live")
    now = datetime.now(UTC)
    cohort.status, cohort.cancelled_at, cohort.cancel_reason = "cancelled", now, reason
    for lecture in lectures:
        # One whose time is over and that nobody started may have taken place elsewhere.
        over = lecture.starts_at + timedelta(minutes=lecture.duration_minutes) <= now
        if lecture.status == "scheduled" and not over:
            lecture.status = "cancelled"
        # One email says it all: none about each lecture (#423).
        lecture.changed_at = None
    await session.flush()
    return cohort


async def cancelled_ids(session: AsyncSession) -> set[UUID]:
    """Every group that was called off."""
    rows = await session.scalars(
        select(Cohort.id).where(Cohort.tenant_id == current_tenant(), Cohort.status == "cancelled")
    )
    return set(rows)


async def _renumber(session: AsyncSession, cohort_id: UUID) -> None:
    """Number a cohort's lectures 1..n by start time (two passes: positions are unique)."""
    rows = await list_session_rows(session, cohort_id)
    ordered = sorted(rows, key=lambda s: (s.starts_at, s.position))
    for i, s in enumerate(ordered):
        s.position = -(i + 1)
    await session.flush()
    for s in ordered:
        s.position = -s.position
    await session.flush()


async def add_session(
    session: AsyncSession,
    cohort_id: UUID,
    *,
    title_en: str,
    title_ar: str,
    starts_at: datetime,
    duration_minutes: int,
) -> CohortSession:
    """Add a lecture to a cohort (numbered by its start time)."""
    cohort = await get_cohort_row(session, cohort_id)
    if cohort.status in ("completed", "cancelled"):
        raise ConflictError("This cohort is closed.", reason="cohort_closed")
    # A workshop is one live event: it gets one lecture (cancelled ones don't count).
    course = (await get_courses(session, {cohort.course_id})).get(cohort.course_id)
    if course is not None and course.kind == "workshop":
        booked = await session.scalar(
            select(func.count()).where(
                CohortSession.cohort_id == cohort_id, CohortSession.status != "cancelled"
            )
        )
        if booked:
            raise ConflictError(
                "A workshop has a single session.", reason="workshop_single_session"
            )
    last = await session.scalar(
        select(func.coalesce(func.max(CohortSession.position), 0)).where(
            CohortSession.cohort_id == cohort_id
        )
    )
    lecture = CohortSession(
        tenant_id=current_tenant(),
        cohort_id=cohort_id,
        position=int(last or 0) + 1,
        title_en=title_en,
        title_ar=title_ar,
        starts_at=starts_at,
        duration_minutes=duration_minutes,
        status="scheduled",
        room_name=new_room_name(),
        # Students hear about it once the schedule settles (#423).
        changed_at=datetime.now(UTC),
    )
    session.add(lecture)
    await session.flush()
    await _renumber(session, cohort_id)
    return lecture


async def get_session_row(session: AsyncSession, session_id: UUID) -> CohortSession:
    """Load a lecture of the current tenant for editing."""
    lecture = await session.scalar(
        select(CohortSession).where(
            CohortSession.tenant_id == current_tenant(), CohortSession.id == session_id
        )
    )
    if lecture is None:
        raise NotFoundError("Lecture not found.")
    return lecture


async def update_session(
    session: AsyncSession, session_id: UUID, changes: dict[str, Any]
) -> CohortSession:
    """Edit a lecture that hasn't started (title, time, length), or cancel it."""
    lecture = await get_session_row(session, session_id)
    if lecture.status != "scheduled":
        raise ConflictError("Only upcoming lectures can be changed.", reason="not_scheduled")
    moved = "starts_at" in changes and changes["starts_at"] != lecture.starts_at
    if moved or changes.get("status") == "cancelled":
        # Remember what people were told before it changes (#423): a lecture that
        # was never marked as changed is known at its current time.
        if lecture.announced_starts_at is None and lecture.changed_at is None:
            lecture.announced_starts_at = lecture.starts_at
        lecture.changed_at = datetime.now(UTC)
    for key in ("title_en", "title_ar", "starts_at", "duration_minutes"):
        if key in changes:
            setattr(lecture, key, changes[key])
    if changes.get("status") == "cancelled":
        lecture.status = "cancelled"
    await session.flush()
    if "starts_at" in changes:
        await _renumber(session, lecture.cohort_id)
    return lecture


async def get_cohort_row_for_session(session: AsyncSession, session_id: UUID) -> Cohort:
    """The cohort a lecture belongs to."""
    lecture = await get_session_row(session, session_id)
    return await get_cohort_row(session, lecture.cohort_id)


async def delete_session(session: AsyncSession, session_id: UUID) -> None:
    """Delete a lecture of a cohort nobody booked yet (otherwise cancel it)."""
    lecture = await get_session_row(session, session_id)
    cohort = await get_cohort_row(session, lecture.cohort_id)
    # A private group has no seats of its own to count, but classes study in it.
    if cohort.seats_taken > 0 or cohort.status == "private":
        raise ConflictError(
            "Students are booked: cancel the lecture instead.", reason="has_students"
        )
    # Its files go too, in the background, once this commits (#424).
    await delete_files_later(session, lecture_prefix(lecture.tenant_id, lecture.id))
    await session.delete(lecture)
    await session.flush()
    await _renumber(session, cohort.id)


async def cohort_counts(session: AsyncSession) -> dict[UUID, int]:
    """How many cohorts each course has (course id -> count)."""
    rows = await session.execute(
        select(Cohort.course_id, func.count())
        .where(Cohort.tenant_id == current_tenant())
        .group_by(Cohort.course_id)
    )
    return {course_id: int(n) for course_id, n in rows.all()}


async def cohort_slugs_of_course(session: AsyncSession, course_id: UUID) -> list[str]:
    """Slugs of a course's cohorts (to clear their cached catalog pages)."""
    rows = await session.scalars(
        select(Cohort.slug).where(
            Cohort.tenant_id == current_tenant(), Cohort.course_id == course_id
        )
    )
    return list(rows)


# --- Instructors (#255) ----------------------------------------------------------------
async def list_instructor_ids(session: AsyncSession, cohort_id: UUID) -> list[UUID]:
    """Who teaches a cohort, in the order they were assigned."""
    return await service.instructors_of(session, cohort_id)


async def assign_instructor(session: AsyncSession, cohort_id: UUID, user_id: UUID) -> None:
    """Assign an instructor to a cohort (the caller checked the account's role).

    Raises:
        NotFoundError: Unknown cohort.
        ConflictError: Already assigned (``reason`` "already_assigned").
    """
    await get_cohort_row(session, cohort_id)
    if user_id in await list_instructor_ids(session, cohort_id):
        raise ConflictError("Already teaches this cohort.", reason="already_assigned")
    session.add(CohortInstructor(tenant_id=current_tenant(), cohort_id=cohort_id, user_id=user_id))
    await session.flush()


async def remove_instructor(session: AsyncSession, cohort_id: UUID, user_id: UUID) -> None:
    """Unassign an instructor; they lose access to this cohort at once.

    Raises:
        NotFoundError: The instructor isn't assigned to this cohort.
    """
    row = await session.scalar(
        select(CohortInstructor).where(
            CohortInstructor.tenant_id == current_tenant(),
            CohortInstructor.cohort_id == cohort_id,
            CohortInstructor.user_id == user_id,
        )
    )
    if row is None:
        raise NotFoundError("This instructor isn't assigned to the cohort.")
    await session.delete(row)
    await session.flush()
