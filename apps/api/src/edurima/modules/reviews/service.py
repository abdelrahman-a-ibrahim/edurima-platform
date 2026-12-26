"""Rules of course reviews (#458): who writes, what shows, and what admins may do.

Only somebody who finished the course writes, once per course. An admin publishes
or hides, never edits; the course page says how many are hidden or still waiting,
so nobody can keep only the good ones in silence.
"""

from collections import Counter
from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings
from edurima.core.errors import ConflictError, ForbiddenError, NotFoundError
from edurima.core.ids import new_id
from edurima.core.tenancy import current_tenant
from edurima.modules.auth import managed
from edurima.modules.catalog.service import get_courses, get_published_course
from edurima.modules.certificates.service import certified_courses
from edurima.modules.cohorts.attendance import lectures_of_many
from edurima.modules.cohorts.service import courses_of
from edurima.modules.family.service import is_young
from edurima.modules.learning.lessons import lesson_counts
from edurima.modules.learning.progress import completed_by
from edurima.modules.learning.service import list_enrollment_dates, list_own_courses
from edurima.modules.reviews.models import Review, ReviewStatus
from edurima.modules.reviews.schemas import (
    AdminReviewOut,
    CourseReviewsOut,
    DecisionIn,
    MyReviewOut,
    PublicReviewOut,
    ReviewableOut,
    ReviewIn,
)

# With fewer, one opinion looks like a verdict.
MIN_REVIEWS = 3
# How many a course page and the admin's list show.
SHOWN = 50


# --- Who may write ----------------------------------------------------------------------
async def finished(session: AsyncSession, settings: Settings, user_id: UUID) -> set[UUID]:
    """The courses a student really took to the end.

    A valid certificate says so. Without one: a group whose lectures are all over
    and who was not absent from all of them, or every lesson of a recorded course.
    """
    done = await certified_courses(session, user_id)

    places = await list_enrollment_dates(session, user_id)
    lectures = (await lectures_of_many(session, settings, {user_id: places}))[user_id]
    states: dict[UUID, set[str]] = {}
    for lecture in lectures:
        states.setdefault(lecture.cohort_id, set()).add(lecture.state)
    # "unknown": we have no attendance for it, which isn't the student's fault.
    over = {
        cohort_id
        for cohort_id, seen in states.items()
        if seen & {"attended", "unknown"} and not seen & {"coming", "open"}
    }
    done |= set((await courses_of(session, over)).values())

    recorded = set(await list_own_courses(session, user_id))
    if recorded:
        lessons = await lesson_counts(session, recorded)
        watched = await completed_by(session, {user_id}, recorded)
        done |= {c for c, n in lessons.items() if watched.get((user_id, c), (0, None))[0] >= n > 0}
    return done


async def _writes_alone(session: AsyncSession, account: managed.Account) -> bool:
    """Adults with their own account write for themselves.

    A child's account doesn't: the guardian writes. Nor does a school's: we don't
    know the age, and nobody at home agreed.
    """
    if account.guardian_id is not None or account.school_account:
        return False
    return not await is_young(session, account.id)


async def _student(session: AsyncSession, caller: UUID, child_id: UUID | None) -> tuple[UUID, bool]:
    """Whose course it is, and whether a guardian writes.

    Raises:
        NotFoundError: Not the caller's child.
        ForbiddenError: ``review_guardian``: a child or a school's account asks for itself;
            ``review_adult``: the "child" is 18 now and writes alone.
    """
    if child_id is not None:
        child = await managed.get_child(session, caller, child_id, lock=False)
        if not await is_young(session, child.id):
            raise ForbiddenError("The student is an adult now.", reason="review_adult")
        return child.id, True
    account = (await managed.get_accounts(session, {caller})).get(caller)
    if account is None or not await _writes_alone(session, account):
        raise ForbiddenError("Only an adult can write a review.", reason="review_guardian")
    return account.id, False


async def reviewable(
    session: AsyncSession, settings: Settings, caller: UUID
) -> list[ReviewableOut]:
    """Courses the caller can review or has reviewed, then those of each child."""
    account = (await managed.get_accounts(session, {caller})).get(caller)
    people: list[tuple[UUID, UUID | None, str]] = []
    if account is not None and await _writes_alone(session, account):
        people.append((caller, None, ""))
        for child in await managed.list_children(session, caller):
            if await is_young(session, child.id):
                people.append((child.id, child.id, child.full_name))

    out = []
    for user_id, child_id, child_name in people:
        rows = await session.scalars(
            select(Review).where(Review.tenant_id == current_tenant(), Review.user_id == user_id)
        )
        written = {row.course_id: row for row in rows}
        courses = await get_courses(
            session, await finished(session, settings, user_id) | set(written)
        )
        out += [
            ReviewableOut(
                course_id=c.id,
                title_en=c.title_en,
                title_ar=c.title_ar,
                child_id=child_id,
                child_name=child_name,
                review=_mine(written[c.id]) if c.id in written else None,
            )
            for c in sorted(courses.values(), key=lambda c: c.title_en)
        ]
    return out


def _mine(row: Review) -> MyReviewOut:
    """A review as its writer sees it."""
    return MyReviewOut(
        rating=row.rating,
        text=row.text,
        shown_name=row.shown_name,
        status=row.status,
        hidden_reason=row.hidden_reason,
    )


async def write(
    session: AsyncSession,
    settings: Settings,
    caller: UUID,
    course_id: UUID,
    child_id: UUID | None,
    body: ReviewIn,
) -> None:
    """Write the one review of a course, or change it; either way an admin reads it next.

    Raises:
        ForbiddenError: ``review_unfinished``, or see ``_student``.
    """
    user_id, by_guardian = await _student(session, caller, child_id)
    known = await _find(session, course_id, user_id)
    # Whoever wrote one may always change it, also when lectures were added later.
    if known is None and course_id not in await finished(session, settings, user_id):
        raise ForbiddenError("Finish the course first.", reason="review_unfinished")
    now = datetime.now(UTC)
    values = {
        "by_guardian": by_guardian,
        "rating": body.rating,
        "text": body.text.replace("\r\n", "\n"),
        # Egyptian children carry their father's name: a guardian's review shows none.
        "shown_name": "none" if by_guardian else body.shown_name,
        "consent_at": now,
        "status": "waiting",
        "hidden_reason": None,
        "decided_at": None,
        "updated_at": now,
    }
    # One per student and course, whatever arrives twice.
    query = insert(Review).values(
        id=new_id(), tenant_id=current_tenant(), course_id=course_id, user_id=user_id, **values
    )
    await session.execute(
        query.on_conflict_do_update(index_elements=["course_id", "user_id"], set_=values)
    )


async def take_back(
    session: AsyncSession, caller: UUID, course_id: UUID, child_id: UUID | None
) -> None:
    """Delete the review; it is gone from the page at once.

    Taking back asks for less than writing: also when the student is 18 by now, or
    the account got a guardian since.
    """
    if child_id is not None:
        user_id = (await managed.get_child(session, caller, child_id, lock=False)).id
    else:
        user_id = caller
    row = await _find(session, course_id, user_id)
    if row is None:
        raise NotFoundError("Review not found.")
    await session.delete(row)
    await session.flush()


async def _find(session: AsyncSession, course_id: UUID, user_id: UUID) -> Review | None:
    """A student's review of a course."""
    return await session.scalar(
        select(Review).where(
            Review.tenant_id == current_tenant(),
            Review.course_id == course_id,
            Review.user_id == user_id,
        )
    )


# --- The course page --------------------------------------------------------------------
def _name(row: Review, full_name: str) -> str:
    """The name visitors see: what the writer chose, and never a child's."""
    if row.by_guardian or row.shown_name == "none":
        return ""
    return full_name if row.shown_name == "full" else (full_name.split() or [""])[0]


async def of_course(session: AsyncSession, slug: str) -> CourseReviewsOut:
    """The published reviews of a course, for all its groups, and the count of the others.

    Raises:
        NotFoundError: No published course at this address.
    """
    course = await get_published_course(session, slug)
    here = (Review.tenant_id == current_tenant(), Review.course_id == course.id)
    counts: Counter[str] = Counter()
    average = None
    for status, count, mean in await session.execute(
        select(Review.status, func.count(), func.avg(Review.rating))
        .where(*here)
        .group_by(Review.status)
    ):
        counts[status] = count
        if status == "published" and count >= MIN_REVIEWS:
            average = round(float(mean), 1)
    rows = list(
        await session.scalars(
            select(Review)
            .where(*here, Review.status == "published")
            .order_by(Review.consent_at.desc(), Review.id)
            .limit(SHOWN)
        )
    )
    people = await managed.get_accounts(session, {row.user_id for row in rows})
    return CourseReviewsOut(
        published=counts["published"],
        average=average,
        needed=MIN_REVIEWS,
        hidden=counts["hidden"],
        waiting=counts["waiting"],
        reviews=[
            PublicReviewOut(
                id=row.id,
                rating=row.rating,
                text=row.text,
                name=_name(row, people[row.user_id].full_name),
                by_guardian=row.by_guardian,
                month=row.consent_at.strftime("%Y-%m"),
            )
            for row in rows
        ],
    )


# --- Admins -----------------------------------------------------------------------------
async def list_for_admin(session: AsyncSession, status: ReviewStatus) -> list[AdminReviewOut]:
    """Reviews with this status: what waits oldest first, the rest newest first."""
    order = Review.updated_at if status == "waiting" else Review.updated_at.desc()
    rows = list(
        await session.scalars(
            select(Review)
            .where(Review.tenant_id == current_tenant(), Review.status == status)
            .order_by(order, Review.id)
            .limit(SHOWN)
        )
    )
    return await _for_admin(session, rows)


async def count_waiting(session: AsyncSession) -> int:
    """How many reviews nobody has read yet."""
    return (
        await session.scalar(
            select(func.count())
            .select_from(Review)
            .where(Review.tenant_id == current_tenant(), Review.status == "waiting")
        )
        or 0
    )


async def _for_admin(session: AsyncSession, rows: Sequence[Review]) -> list[AdminReviewOut]:
    """Reviews with their course and student."""
    courses = await get_courses(session, {row.course_id for row in rows})
    people = await managed.get_accounts(session, {row.user_id for row in rows})
    return [
        AdminReviewOut(
            id=row.id,
            course_title_en=courses[row.course_id].title_en,
            course_title_ar=courses[row.course_id].title_ar,
            user_id=row.user_id,
            student=people[row.user_id].full_name,
            by_guardian=row.by_guardian,
            rating=row.rating,
            text=row.text,
            shown_name=row.shown_name,
            status=row.status,
            hidden_reason=row.hidden_reason,
            updated_at=row.updated_at,
        )
        for row in rows
    ]


async def decide(
    session: AsyncSession, review_id: UUID, body: DecisionIn
) -> tuple[AdminReviewOut, ReviewStatus]:
    """Publish or hide; returns the review and its status before.

    Raises:
        NotFoundError: Unknown, or taken back.
        ConflictError: ``review_changed``: it was rewritten since the admin read it.
    """
    row = await session.scalar(
        select(Review)
        .where(Review.tenant_id == current_tenant(), Review.id == review_id)
        .with_for_update()
    )
    if row is None:
        raise NotFoundError("Review not found.")
    if row.updated_at != body.seen:
        raise ConflictError("The review changed.", reason="review_changed")
    before = row.status
    row.status, row.hidden_reason = body.status, body.reason
    row.decided_at = datetime.now(UTC)
    await session.flush()
    await session.refresh(row)
    return (await _for_admin(session, [row]))[0], before
