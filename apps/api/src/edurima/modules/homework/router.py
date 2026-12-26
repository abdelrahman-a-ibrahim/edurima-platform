"""The student's side of homework (#456): read it, hand in, change it.

Every request checks that the student is in the group and that the work is
theirs. A guardian reads a child's list; only the child hands in.
"""

from uuid import UUID

from fastapi import APIRouter, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.core.errors import ForbiddenError, NotFoundError
from edurima.core.storage import Storage
from edurima.modules.auth import managed
from edurima.modules.auth.deps import AppSettings, CurrentUser, Principal, enforce_rate_limit
from edurima.modules.cohorts.access import ensure_access, ensure_teaches, teaches
from edurima.modules.homework import files, service
from edurima.modules.homework.models import Homework
from edurima.modules.homework.schemas import (
    DownloadOut,
    FileIn,
    MyHomeworkDetailOut,
    MyHomeworkOut,
    UploadIn,
    UploadOut,
    WorkIn,
)

router = APIRouter(tags=["homework"])


async def _own(session: AsyncSession, user: Principal, homework_id: UUID) -> Homework:
    """A homework the caller has to do: 404 for strangers, 403 for whoever teaches the group."""
    homework = await service.get_homework(session, homework_id)
    await ensure_access(session, user, homework.cohort_id)
    if await teaches(session, user, homework.cohort_id):
        raise ForbiddenError("Only students hand in.", reason="students_only")
    return homework


@router.get("/me/homework")
async def my_homework(user: CurrentUser, session: ReadSession) -> list[MyHomeworkOut]:
    """Homework of the caller's groups, the nearest last day first."""
    return await service.my_homework(session, user.user_id)


@router.get("/family/children/{child_id}/homework")
async def child_homework(
    child_id: UUID, user: CurrentUser, session: ReadSession
) -> list[MyHomeworkOut]:
    """The same list of the caller's own child."""
    child = await managed.get_child(session, user.user_id, child_id, lock=False)
    return await service.my_homework(session, child.id)


@router.get("/homework/{homework_id}")
async def open_homework(
    homework_id: UUID, user: CurrentUser, session: ReadSession
) -> MyHomeworkDetailOut:
    """One homework with the caller's own work."""
    homework = await _own(session, user, homework_id)
    return await service.my_detail(session, homework, user.user_id)


@router.put("/homework/{homework_id}/work")
async def hand_in(
    homework_id: UUID, body: WorkIn, user: CurrentUser, session: WriteSession
) -> MyHomeworkDetailOut:
    """Hand in, or replace what was handed in and not answered yet."""
    homework = await _own(session, user, homework_id)
    await service.hand_in(session, homework, user.user_id, body)
    return await service.my_detail(session, homework, user.user_id)


@router.post("/homework/{homework_id}/files/upload")
async def start_homework_file(
    homework_id: UUID,
    body: UploadIn,
    user: CurrentUser,
    request: Request,
    session: WriteSession,
    storage: Storage,
    settings: AppSettings,
) -> UploadOut:
    """A signed upload address for one file."""
    homework = await _own(session, user, homework_id)
    await service.ensure_open(session, homework, user.user_id)
    # Uploads that are never attached cost storage too.
    await enforce_rate_limit(
        request, f"homework-file:{user.user_id}", limit=40, window_seconds=3600
    )
    ticket = files.start_upload(
        storage, settings, homework, user.user_id, name=body.name, size=body.size
    )
    return UploadOut(
        key=ticket.key, url=ticket.url, headers=ticket.headers, expires_at=ticket.expires_at
    )


@router.post("/homework/{homework_id}/files", status_code=status.HTTP_201_CREATED)
async def add_homework_file(
    homework_id: UUID,
    body: FileIn,
    user: CurrentUser,
    session: WriteSession,
    storage: Storage,
    settings: AppSettings,
) -> MyHomeworkDetailOut:
    """Attach a finished upload; it can be opened after the virus scan."""
    homework = await _own(session, user, homework_id)
    await service.ensure_open(session, homework, user.user_id)
    await files.add(
        session, storage, settings, homework, user.user_id, name=body.name, key=body.key
    )
    await service.files_changed(session, homework, user.user_id)
    return await service.my_detail(session, homework, user.user_id)


@router.delete("/homework-files/{file_id}")
async def remove_homework_file(
    file_id: UUID, user: CurrentUser, session: WriteSession
) -> MyHomeworkDetailOut:
    """Take one of the caller's own files off."""
    row = await files.get_file(session, file_id)
    if row.user_id != user.user_id:
        raise NotFoundError("File not found.")
    homework = await _own(session, user, row.homework_id)
    await service.ensure_open(session, homework, user.user_id)
    await files.remove(session, row)
    await service.files_changed(session, homework, user.user_id)
    return await service.my_detail(session, homework, user.user_id)


@router.get("/homework-files/{file_id}/download")
async def download_homework_file(
    file_id: UUID,
    user: CurrentUser,
    session: ReadSession,
    storage: Storage,
    settings: AppSettings,
) -> DownloadOut:
    """A short-lived download address, for the file's student and the group's staff."""
    row = await files.get_file(session, file_id)
    homework = await service.get_homework(session, row.homework_id)
    if row.user_id == user.user_id:
        await ensure_access(session, user, homework.cohort_id)
    elif user.role not in ("admin", "instructor"):
        # Another student's file doesn't exist, as far as they can tell.
        raise NotFoundError("File not found.")
    else:
        await ensure_teaches(session, user, homework.cohort_id)
        # Before handing in, files are the student's own business.
        if await service.get_work(session, homework.id, row.user_id) is None:
            raise NotFoundError("File not found.")
    return DownloadOut(url=await files.download_url(storage, settings, row))
