"""The staff's side of homework (#456): give it, read what came in, answer.

Admins, and instructors of the group only.
"""

from uuid import UUID

from fastapi import APIRouter, Request

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.modules.admin.service import record as audit
from edurima.modules.auth.deps import CurrentUser
from edurima.modules.cohorts.access import ensure_teaches
from edurima.modules.homework import service
from edurima.modules.homework.schemas import AnswerIn, HomeworkIn, HomeworkOut, WorksOut

router = APIRouter(tags=["homework"])


@router.get("/cohorts/{cohort_id}/homework")
async def group_homework(
    cohort_id: UUID, user: CurrentUser, session: ReadSession
) -> list[HomeworkOut]:
    """The group's homework with how many handed in."""
    await ensure_teaches(session, user, cohort_id)
    return await service.list_for_staff(session, cohort_id)


@router.put("/cohorts/{cohort_id}/homework/{homework_id}")
async def save_homework(
    cohort_id: UUID,
    homework_id: UUID,
    body: HomeworkIn,
    user: CurrentUser,
    request: Request,
    session: WriteSession,
) -> list[HomeworkOut]:
    """Give homework and email the students, or change it (no email); audited.

    The browser chooses the id, so a second click gives nothing twice.
    """
    await ensure_teaches(session, user, cohort_id)
    row, new = await service.save(session, cohort_id, homework_id, body)
    await audit(
        session,
        request,
        user,
        action="homework.create" if new else "homework.update",
        target_type="homework",
        target_id=row.id,
        after={"title": row.title, "last_day": row.last_day.isoformat()},
    )
    return await service.list_for_staff(session, cohort_id)


@router.delete("/homework/{homework_id}")
async def delete_homework(
    homework_id: UUID, user: CurrentUser, request: Request, session: WriteSession
) -> list[HomeworkOut]:
    """Take back homework nobody worked on yet; audited."""
    row = await service.get_homework(session, homework_id)
    await ensure_teaches(session, user, row.cohort_id)
    await service.delete(session, row)
    await audit(
        session,
        request,
        user,
        action="homework.delete",
        target_type="homework",
        target_id=homework_id,
        before={"title": row.title},
    )
    return await service.list_for_staff(session, row.cohort_id)


@router.get("/homework/{homework_id}/works")
async def homework_works(homework_id: UUID, user: CurrentUser, session: ReadSession) -> WorksOut:
    """Everything handed in for one homework, and who is missing."""
    row = await service.get_homework(session, homework_id)
    await ensure_teaches(session, user, row.cohort_id)
    return await service.works_for_staff(session, row)


@router.put("/homework-works/{work_id}/answer")
async def answer_work(
    work_id: UUID, body: AnswerIn, user: CurrentUser, request: Request, session: WriteSession
) -> WorksOut:
    """Accept one student's work or ask for another try, and email the student; audited."""
    work, homework = await service.find_work(session, work_id)
    await ensure_teaches(session, user, homework.cohort_id)
    await service.answer(session, work, homework, user.user_id, body)
    await audit(
        session,
        request,
        user,
        action="homework.answer",
        target_type="homework",
        target_id=homework.id,
        # The comment is between the instructor and the student.
        after={"work": str(work.id), "result": body.result},
    )
    return await service.works_for_staff(session, homework)
