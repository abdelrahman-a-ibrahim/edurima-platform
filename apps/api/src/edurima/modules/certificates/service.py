"""Issuing, withdrawing and checking certificates of completion (#425).

There is no automatic rule: the admin sees what each student did and decides.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings, get_settings
from edurima.core.errors import BadRequestError, NotFoundError
from edurima.core.ids import new_id
from edurima.core.names import short_name
from edurima.core.queue.jobs import drop_queued, enqueue_job
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.managed import get_accounts
from edurima.modules.auth.service import get_readers
from edurima.modules.catalog.service import CourseInfo, get_courses
from edurima.modules.certificates.codes import clean, new_code
from edurima.modules.certificates.models import Certificate
from edurima.modules.cohorts.attendance import lectures_of_many
from edurima.modules.cohorts.service import get_cohort
from edurima.modules.exercises.service import published_in, results_by
from edurima.modules.family.service import OLDEST, ages_of
from edurima.modules.learning.lessons import lesson_counts
from edurima.modules.learning.progress import completed_by
from edurima.modules.learning.service import list_cohort_enrollments, list_course_members

EMAIL = "notifications.send_certificate"
# The admin can withdraw a mistake before anybody reads about it.
EMAIL_AFTER = timedelta(minutes=5)


@dataclass(frozen=True)
class Item:
    """What a certificate is for: a group of a live course, or a recorded course."""

    course: CourseInfo
    cohort_id: UUID | None


@dataclass(frozen=True)
class Candidate:
    """A student, what they did, and their valid certificate if they have one."""

    user_id: UUID
    name: str
    login: str
    # Lectures that took place while they were in the group.
    attended: int
    held: int
    lessons_done: int
    lessons: int
    exercises_solved: int
    exercises: int
    certificate: Certificate | None
    # False: they left since, but still hold a certificate.
    member: bool


async def find_item(
    session: AsyncSession, *, cohort_id: UUID | None, course_id: UUID | None
) -> Item:
    """The group or the recorded course; exactly one of the ids is given."""
    if (cohort_id is None) == (course_id is None):
        raise BadRequestError("Give a group or a course.")
    if cohort_id is not None:
        course_id = (await get_cohort(session, cohort_id)).course_id
    assert course_id is not None  # noqa: S101 (checked above)
    course = (await get_courses(session, {course_id})).get(course_id)
    if course is None:
        raise NotFoundError("Course not found.")
    if cohort_id is None and course.kind != "recorded":
        # Students of a live course are in groups, with lectures to look at.
        raise BadRequestError("Choose a group of this course.")
    return Item(course, cohort_id)


async def _members(session: AsyncSession, item: Item) -> dict[UUID, datetime]:
    """The students of the item now, and since when. A deleted account is nobody."""
    if item.cohort_id is None:
        found = await list_course_members(session, item.course.id)
    else:
        rows = await list_cohort_enrollments(session, item.cohort_id)
        found = {row.user_id: row.enrolled_at for row in rows if row.status == "active"}
    accounts = await get_accounts(session, set(found))
    return {
        user_id: since
        for user_id, since in found.items()
        if user_id in accounts and accounts[user_id].deleted_at is None
    }


async def _valid(session: AsyncSession, item: Item) -> dict[UUID, Certificate]:
    """The valid certificates of the item, by student."""
    query = select(Certificate).where(
        Certificate.tenant_id == current_tenant(),
        Certificate.withdrawn_at.is_(None),
        Certificate.cohort_id == item.cohort_id
        if item.cohort_id
        else Certificate.cohort_id.is_(None),
        Certificate.course_id == item.course.id,
    )
    return {row.user_id: row for row in await session.scalars(query)}


async def candidates(session: AsyncSession, settings: Settings, item: Item) -> list[Candidate]:
    """Everybody the admin can give a certificate to, by name, with a fixed number of queries."""
    members, valid = await _members(session, item), await _valid(session, item)
    ids = set(members) | set(valid)
    accounts = await get_accounts(session, ids)
    course_id = item.course.id
    lessons = (await lesson_counts(session, {course_id})).get(course_id, 0)
    watched = await completed_by(session, ids, {course_id})
    exercises = {e.id for e in await published_in(session, {course_id})}
    results = await results_by(session, ids, exercises)
    # Only this group: what else they study is not the question here.
    places = {u: {item.cohort_id: since} if item.cohort_id else {} for u, since in members.items()}
    lectures = await lectures_of_many(session, settings, places)

    out = []
    for user_id in ids:
        account = accounts[user_id]
        states = [x.state for x in lectures.get(user_id, [])]
        solved = [r for (student, _), r in results.items() if student == user_id]
        out.append(
            Candidate(
                user_id=user_id,
                name=account.full_name,
                login=account.email or account.username or "",
                attended=states.count("attended"),
                held=states.count("attended") + states.count("missed"),
                lessons_done=watched.get((user_id, course_id), (0, None))[0],
                lessons=lessons,
                exercises_solved=sum(r.right == r.total for r in solved),
                exercises=len(exercises),
                certificate=valid.get(user_id),
                member=user_id in members,
            )
        )
    return sorted(out, key=lambda c: (c.name.casefold(), str(c.user_id)))


async def issue(session: AsyncSession, item: Item, user_ids: set[UUID]) -> list[Certificate]:
    """Give each of these students a certificate; those who have a valid one are skipped.

    The names and titles are copied: a later change of either doesn't touch it.
    """
    if not user_ids <= set(await _members(session, item)):
        raise BadRequestError("Only students of this course can get its certificate.")
    accounts, ages = await get_accounts(session, user_ids), await ages_of(session, user_ids)
    now = datetime.now(UTC)
    made: list[Certificate] = []
    for user_id in sorted(user_ids):
        account = accounts[user_id]
        # A minor by age, by course, or because a guardian or a school runs the account.
        minor = (
            ages.get(user_id, OLDEST + 1) <= OLDEST
            or item.course.audience == "young"
            or account.guardian_id is not None
            or account.school_account
        )
        # Two admins at once: the index lets one of them in, the other adds nothing.
        row = await session.scalar(
            insert(Certificate)
            .values(
                id=new_id(),
                tenant_id=current_tenant(),
                user_id=user_id,
                course_id=item.course.id,
                cohort_id=item.cohort_id,
                code=new_code(),
                student_name=account.full_name,
                public_name=short_name(account.full_name) if minor else account.full_name,
                course_title_en=item.course.title_en,
                course_title_ar=item.course.title_ar,
                issued_at=now,
            )
            .on_conflict_do_nothing()
            .returning(Certificate)
        )
        if row is not None:
            made.append(row)
    await _email(session, made)
    return made


async def _email(session: AsyncSession, rows: list[Certificate]) -> None:
    """Tell the students, or the guardian of a child, in a few minutes (#432)."""
    readers = await get_readers(session, {row.user_id for row in rows})
    for row in rows:
        reader = readers.get(row.user_id)
        # An account made by a school has no address.
        if reader is None:
            continue
        arabic = reader.locale == "ar"
        await enqueue_job(
            session,
            EMAIL,
            {
                "certificate_id": str(row.id),
                # Erasing the student finds this email too.
                "user_id": str(row.user_id),
                "email": reader.email,
                "name": reader.name,
                "locale": reader.locale,
                "student": reader.student,
                "course_title": row.course_title_ar if arabic else row.course_title_en,
                "link": f"{get_settings().web_base_url}/{reader.locale}/certificates/{row.id}",
            },
            tenant_id=current_tenant(),
            run_at=row.issued_at + EMAIL_AFTER,
            dedupe_key=f"certificate:{row.id}",
        )


async def certified_courses(session: AsyncSession, user_id: UUID) -> set[UUID]:
    """The courses a student holds a valid certificate of (their reviews, #458)."""
    rows = await session.scalars(
        select(Certificate.course_id).where(
            Certificate.tenant_id == current_tenant(),
            Certificate.user_id == user_id,
            Certificate.withdrawn_at.is_(None),
            Certificate.course_id.is_not(None),
        )
    )
    return {course_id for course_id in rows if course_id is not None}


async def withdraw(session: AsyncSession, certificate_id: UUID) -> tuple[Certificate, bool]:
    """Withdraw a certificate; also whether this call did it (asking twice is fine)."""
    row = await session.scalar(
        select(Certificate)
        .where(Certificate.tenant_id == current_tenant(), Certificate.id == certificate_id)
        .with_for_update()
    )
    if row is None:
        raise NotFoundError("Certificate not found.")
    if row.withdrawn_at is not None:
        return row, False
    row.withdrawn_at = datetime.now(UTC)
    # An email that didn't go out yet would lead to a page that is gone.
    await drop_queued(session, EMAIL, {"certificate_id": str(row.id)})
    await session.flush()
    return row, True


async def list_mine(session: AsyncSession, user_id: UUID) -> list[Certificate]:
    """The student's valid certificates, newest first."""
    rows = await session.scalars(
        select(Certificate)
        .where(
            Certificate.tenant_id == current_tenant(),
            Certificate.user_id == user_id,
            Certificate.withdrawn_at.is_(None),
        )
        .order_by(Certificate.id.desc())
    )
    return list(rows)


async def get_to_print(
    session: AsyncSession, certificate_id: UUID, *, user_id: UUID, role: str
) -> Certificate:
    """A valid certificate with its full name; 404 for strangers.

    For its owner, the guardian of a child's account, and admins.
    """
    row = await session.scalar(
        select(Certificate).where(
            Certificate.tenant_id == current_tenant(),
            Certificate.id == certificate_id,
            Certificate.withdrawn_at.is_(None),
        )
    )
    if row is None:
        raise NotFoundError("Certificate not found.")
    if row.user_id != user_id and role != "admin":
        owner = (await get_accounts(session, {row.user_id})).get(row.user_id)
        if owner is None or owner.guardian_id != user_id:
            raise NotFoundError("Certificate not found.")
    return row


async def check(session: AsyncSession, typed: str) -> Certificate:
    """The certificate with this code, withdrawn ones too."""
    code = clean(typed)
    if code is None:
        raise NotFoundError("Certificate not found.")
    row = await session.scalar(
        select(Certificate).where(
            Certificate.tenant_id == current_tenant(), Certificate.code == code
        )
    )
    if row is None:
        raise NotFoundError("Certificate not found.")
    return row
