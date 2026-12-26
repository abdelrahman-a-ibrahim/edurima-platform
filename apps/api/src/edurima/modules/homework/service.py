"""Rules of homework (#456): who gives it, who hands in, and when.

A student hands in until the end of the last day, and can change it until the
instructor answers. "Please try again" opens it once more, whatever the day;
"accepted" closes it. Who may call each function is checked by the routers.
"""

from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import get_settings
from edurima.core.errors import BadRequestError, ConflictError, NotFoundError
from edurima.core.queue.jobs import enqueue_job
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.service import (
    active_users,
    get_readers,
    get_user_contact,
    get_user_contacts,
)
from edurima.modules.catalog.service import get_courses
from edurima.modules.cohorts import service as cohorts
from edurima.modules.homework import files
from edurima.modules.homework.models import Homework, HomeworkFile, HomeworkWork
from edurima.modules.homework.schemas import (
    AnswerIn,
    FileOut,
    HomeworkIn,
    HomeworkOut,
    MyHomeworkDetailOut,
    MyHomeworkOut,
    MyStatus,
    WorkIn,
    WorkOut,
    WorksOut,
)
from edurima.modules.learning.service import list_cohort_members, list_user_cohorts

# Every homework is one email per student, and the relay has a daily limit.
MAX_PER_DAY = 3
# A last day further away than this is a typing mistake.
FURTHEST = timedelta(days=365)
# Groups that aren't there yet or were called off have no students to ask.
CLOSED_GROUPS = ("draft", "cancelled")


def _today(timezone: str) -> date:
    """The day it is now for the group."""
    return datetime.now(ZoneInfo(timezone)).date()


def _can_hand_in(homework: Homework, work: HomeworkWork | None, timezone: str) -> bool:
    """Whether the student can hand in or change their work now."""
    if work is not None and work.status != "handed_in":
        return work.status == "again"
    return _today(timezone) <= homework.last_day


def _my_status(homework: Homework, work: HomeworkWork | None, timezone: str) -> MyStatus:
    """Where the student stands with one homework."""
    if work is not None:
        return work.status
    return "todo" if _today(timezone) <= homework.last_day else "missed"


# --- Reading ----------------------------------------------------------------------------
async def get_homework(session: AsyncSession, homework_id: UUID) -> Homework:
    """One homework of the current tenant (the caller checks the group next)."""
    row = await session.scalar(
        select(Homework).where(Homework.tenant_id == current_tenant(), Homework.id == homework_id)
    )
    if row is None:
        raise NotFoundError("Homework not found.")
    return row


async def _homework_of(session: AsyncSession, cohort_ids: Sequence[UUID]) -> list[Homework]:
    """The homework of some groups, the nearest last day first."""
    rows = await session.scalars(
        select(Homework)
        .where(Homework.tenant_id == current_tenant(), Homework.cohort_id.in_(cohort_ids))
        .order_by(Homework.last_day, Homework.id)
    )
    return list(rows)


async def get_work(
    session: AsyncSession, homework_id: UUID, user_id: UUID, *, lock: bool = False
) -> HomeworkWork | None:
    """What one student handed in; ``lock`` holds off an answer or change at the same moment."""
    query = select(HomeworkWork).where(
        HomeworkWork.tenant_id == current_tenant(),
        HomeworkWork.homework_id == homework_id,
        HomeworkWork.user_id == user_id,
    )
    return await session.scalar(query.with_for_update() if lock else query)


async def my_homework(session: AsyncSession, user_id: UUID) -> list[MyHomeworkOut]:
    """The homework of every group the student is in, with where they stand."""
    rows = await _homework_of(session, await list_user_cohorts(session, user_id))
    works = {
        w.homework_id: w
        for w in await session.scalars(
            select(HomeworkWork).where(
                HomeworkWork.tenant_id == current_tenant(),
                HomeworkWork.user_id == user_id,
                HomeworkWork.homework_id.in_([h.id for h in rows]),
            )
        )
    }
    zones = {
        cohort_id: (await cohorts.get_cohort(session, cohort_id)).timezone
        for cohort_id in {h.cohort_id for h in rows}
    }
    return [_line(h, works.get(h.id), zones[h.cohort_id]) for h in rows]


def _line(homework: Homework, work: HomeworkWork | None, timezone: str) -> MyHomeworkOut:
    """One homework in the student's list."""
    return MyHomeworkOut(
        id=homework.id,
        cohort_id=homework.cohort_id,
        title=homework.title,
        last_day=homework.last_day,
        status=_my_status(homework, work, timezone),
        comment=work.comment if work else "",
    )


async def my_detail(
    session: AsyncSession, homework: Homework, user_id: UUID
) -> MyHomeworkDetailOut:
    """One homework with the student's own work and files."""
    cohort = await cohorts.get_cohort(session, homework.cohort_id)
    work = await get_work(session, homework.id, user_id)
    own = await files.files_of(session, homework.id, [user_id])
    return MyHomeworkDetailOut(
        **_line(homework, work, cohort.timezone).model_dump(),
        cohort_name_en=cohort.name_en,
        cohort_name_ar=cohort.name_ar,
        body=homework.body,
        open=_can_hand_in(homework, work, cohort.timezone),
        text=work.text if work else "",
        links=work.links if work else [],
        files=[_file(f) for f in own],
        handed_in_at=work.handed_in_at if work else None,
    )


def _file(row: HomeworkFile) -> FileOut:
    """A file as shown to its student and the group's staff."""
    return FileOut(id=row.id, name=row.name, bytes=row.bytes, status=row.status)


# --- The student ------------------------------------------------------------------------
async def ensure_open(session: AsyncSession, homework: Homework, user_id: UUID) -> None:
    """Refuse a change after the last day or after the answer.

    Raises:
        ConflictError: ``homework_closed`` or ``homework_accepted``.
    """
    # One change at a time per student: no second row, no sixth file.
    await session.execute(
        select(func.pg_advisory_xact_lock(func.hashtextextended(f"{homework.id}:{user_id}", 0)))
    )
    cohort = await cohorts.get_cohort(session, homework.cohort_id)
    work = await get_work(session, homework.id, user_id, lock=True)
    if _can_hand_in(homework, work, cohort.timezone):
        return
    if work is not None and work.status == "accepted":
        raise ConflictError("The instructor accepted this work.", reason="homework_accepted")
    raise ConflictError("The last day is over.", reason="homework_closed")


async def hand_in(session: AsyncSession, homework: Homework, user_id: UUID, body: WorkIn) -> None:
    """Hand in, or replace what was handed in and not answered yet.

    Raises:
        ConflictError: Too late, or already accepted.
        BadRequestError: ``homework_empty``: no text, no link and no file.
    """
    await ensure_open(session, homework, user_id)
    own = await files.files_of(session, homework.id, [user_id])
    if not (body.text or body.links or any(f.status != "refused" for f in own)):
        raise BadRequestError("There is nothing to hand in.", reason="homework_empty")
    work = await get_work(session, homework.id, user_id)
    if work is None:
        work = HomeworkWork(tenant_id=homework.tenant_id, homework_id=homework.id, user_id=user_id)
        session.add(work)
    work.text, work.links = body.text.replace("\r\n", "\n"), body.links
    work.status, work.handed_in_at = "handed_in", datetime.now(UTC)
    await session.flush()


async def files_changed(session: AsyncSession, homework: Homework, user_id: UUID) -> None:
    """The student added or removed a file: an instructor reading the old version must notice.

    Raises:
        BadRequestError: Nothing would be left of work that waits for its answer.
    """
    work = await get_work(session, homework.id, user_id)
    if work is None or work.status != "handed_in":
        return
    own = await files.files_of(session, homework.id, [user_id])
    if not (work.text or work.links or any(f.status != "refused" for f in own)):
        raise BadRequestError("There is nothing to hand in.", reason="homework_empty")
    work.handed_in_at = datetime.now(UTC)
    await session.flush()


# --- The group's staff ------------------------------------------------------------------
async def _works_of(
    session: AsyncSession, homework_ids: Sequence[UUID], members: set[UUID]
) -> list[HomeworkWork]:
    """Work of students who are still in the group, the oldest first."""
    rows = await session.scalars(
        select(HomeworkWork)
        .where(
            HomeworkWork.tenant_id == current_tenant(),
            HomeworkWork.homework_id.in_(homework_ids),
            HomeworkWork.user_id.in_(members),
        )
        .order_by(HomeworkWork.handed_in_at)
    )
    return list(rows)


def _for_staff(
    homework: Homework, works: Sequence[HomeworkWork], students: int, timezone: str
) -> HomeworkOut:
    """One homework with its numbers."""
    own = [w for w in works if w.homework_id == homework.id]
    return HomeworkOut(
        id=homework.id,
        title=homework.title,
        body=homework.body,
        last_day=homework.last_day,
        open=_today(timezone) <= homework.last_day,
        students=students,
        handed_in=len(own),
        waiting=sum(w.status == "handed_in" for w in own),
    )


async def list_for_staff(session: AsyncSession, cohort_id: UUID) -> list[HomeworkOut]:
    """The group's homework, the latest last day first."""
    cohort = await cohorts.get_cohort(session, cohort_id)
    rows = await _homework_of(session, [cohort_id])
    members = set(await list_cohort_members(session, cohort_id))
    works = await _works_of(session, [h.id for h in rows], members)
    return [_for_staff(h, works, len(members), cohort.timezone) for h in reversed(rows)]


async def works_for_staff(session: AsyncSession, homework: Homework) -> WorksOut:
    """Everything handed in for one homework, and who is missing."""
    cohort = await cohorts.get_cohort(session, homework.cohort_id)
    members = set(await list_cohort_members(session, homework.cohort_id))
    works = await _works_of(session, [homework.id], members)
    people = await get_user_contacts(session, members)
    names = {user_id: p.full_name for user_id, p in people.items()}
    own: dict[UUID, list[FileOut]] = {}
    for f in await files.files_of(session, homework.id, [w.user_id for w in works]):
        if f.status != "refused":
            own.setdefault(f.user_id, []).append(_file(f))
    # What waits for an answer first; the order by time stays inside each half.
    works.sort(key=lambda w: w.status != "handed_in")
    return WorksOut(
        **_for_staff(homework, works, len(members), cohort.timezone).model_dump(),
        cohort_id=cohort.id,
        cohort_name_en=cohort.name_en,
        cohort_name_ar=cohort.name_ar,
        timezone=cohort.timezone,
        works=[
            WorkOut(
                id=w.id,
                name=names.get(w.user_id, ""),
                text=w.text,
                links=w.links,
                files=own.get(w.user_id, []),
                status=w.status,
                handed_in_at=w.handed_in_at,
                comment=w.comment,
                answered_at=w.answered_at,
            )
            for w in works
        ],
        missing=sorted(names[u] for u in members - {w.user_id for w in works} if u in names),
    )


async def save(
    session: AsyncSession, cohort_id: UUID, homework_id: UUID, body: HomeworkIn
) -> tuple[Homework, bool]:
    """Give a new homework and email the group, or change one; returns it and "is new".

    Raises:
        ConflictError: ``group_closed`` or ``homework_today`` (new homework only).
        BadRequestError: ``homework_day``: the last day is over already or a year away.
    """
    cohort = await cohorts.lock_cohort(session, cohort_id)
    known = await session.get(Homework, homework_id)
    if known is not None and known.cohort_id != cohort_id:
        raise NotFoundError("Homework not found.")
    # Correcting a word in old homework doesn't need a new last day.
    today = _today(cohort.timezone)
    moved = known is None or known.last_day != body.last_day
    if moved and not today <= body.last_day <= today + FURTHEST:
        raise BadRequestError("Choose a day from today on.", reason="homework_day")
    text = body.body.replace("\r\n", "\n")
    if known is not None:
        known.title, known.body, known.last_day = body.title, text, body.last_day
        await session.flush()
        return known, False

    if cohort.status in CLOSED_GROUPS:
        raise ConflictError("This group has no students to write to.", reason="group_closed")
    given = await session.scalar(
        select(func.count(Homework.id)).where(
            Homework.tenant_id == current_tenant(),
            Homework.cohort_id == cohort_id,
            Homework.created_at > datetime.now(UTC) - timedelta(days=1),
        )
    )
    if (given or 0) >= MAX_PER_DAY:
        raise ConflictError("Too much homework today.", reason="homework_today")
    row = Homework(
        id=homework_id,
        tenant_id=current_tenant(),
        cohort_id=cohort_id,
        title=body.title,
        body=text,
        last_day=body.last_day,
    )
    session.add(row)
    await session.flush()
    members = set(await list_cohort_members(session, cohort_id))
    await _email(session, row, members, "notifications.send_homework_new", f"homework:{row.id}")
    return row, True


async def delete(session: AsyncSession, homework: Homework) -> None:
    """Take back homework nobody worked on yet.

    Raises:
        ConflictError: ``homework_has_work``: a student handed in or uploaded something.
    """
    for table in (HomeworkWork, HomeworkFile):
        found = await session.scalar(
            select(table.id).where(table.homework_id == homework.id).limit(1)
        )
        if found is not None:
            raise ConflictError("Students handed in work.", reason="homework_has_work")
    await session.delete(homework)
    await session.flush()


async def find_work(session: AsyncSession, work_id: UUID) -> tuple[HomeworkWork, Homework]:
    """One student's work and its homework (the caller checks the group next)."""
    row = (
        await session.execute(
            select(HomeworkWork, Homework)
            .join(Homework, Homework.id == HomeworkWork.homework_id)
            .where(HomeworkWork.tenant_id == current_tenant(), HomeworkWork.id == work_id)
        )
    ).one_or_none()
    if row is None:
        raise NotFoundError("Work not found.")
    return row[0], row[1]


async def answer(
    session: AsyncSession, work: HomeworkWork, homework: Homework, by: UUID, body: AnswerIn
) -> None:
    """Accept the work or ask for another try, and tell the student.

    Raises:
        ConflictError: ``homework_changed``: the student changed it since it was read.
        BadRequestError: ``homework_comment``: "try again" needs to say what to do.
    """
    if body.result == "again" and not body.comment:
        raise BadRequestError("Say what to improve.", reason="homework_comment")
    # The student may be changing it right now.
    await session.refresh(work, with_for_update=True)
    if work.handed_in_at != body.seen:
        raise ConflictError("The student changed this work.", reason="homework_changed")
    now = datetime.now(UTC)
    work.status, work.comment = body.result, body.comment.replace("\r\n", "\n")
    work.answered_at = now
    work.answered_by = by if await get_user_contact(session, by) else None
    await session.flush()
    await _email(
        session,
        homework,
        {work.user_id},
        "notifications.send_homework_answered",
        f"homework-answer:{work.id}:{int(now.timestamp() * 1000)}",
        accepted=body.result == "accepted",
        comment=work.comment,
    )


# --- Emails -----------------------------------------------------------------------------
async def _email(
    session: AsyncSession,
    homework: Homework,
    students: set[UUID],
    job: str,
    key: str,
    **more: object,
) -> None:
    """One email per student about one homework; a child's goes to the guardian."""
    cohort = await cohorts.get_cohort(session, homework.cohort_id)
    course = (await get_courses(session, {cohort.course_id}))[cohort.course_id]
    readers = await get_readers(session, await active_users(session, students))
    base = get_settings().web_base_url
    for user_id, reader in readers.items():
        arabic = reader.locale == "ar"
        # The child hands in from their own account; the guardian reads along.
        page = f"family/{user_id}" if reader.student else f"homework/{homework.id}"
        await enqueue_job(
            session,
            job,
            {
                "user_id": str(user_id),
                "email": reader.email,
                "name": reader.name,
                "locale": reader.locale,
                "student": reader.student,
                "course_title": course.title_ar if arabic else course.title_en,
                "cohort_name": cohort.name_ar if arabic else cohort.name_en,
                "title": homework.title,
                "last_day": homework.last_day.isoformat(),
                "link": f"{base}/{reader.locale}/{page}",
                **more,
            },
            tenant_id=current_tenant(),
            dedupe_key=f"{key}:{user_id}",
        )
