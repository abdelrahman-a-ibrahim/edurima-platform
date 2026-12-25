"""Files that come with a lesson (#15): students download, admins add and remove."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.core.errors import ConflictError, NotFoundError
from edurima.core.storage import Storage
from edurima.core.tenancy import current_tenant
from edurima.modules.admin.service import record as audit
from edurima.modules.auth.deps import AppSettings, CurrentUser, Principal, require_role
from edurima.modules.learning import lessons
from edurima.modules.learning.models import LessonAttachment
from edurima.modules.media import service as media

router = APIRouter()
AdminUser = Annotated[Principal, Depends(require_role("admin"))]
MAX_PER_LESSON = 20


class AttachmentOut(BaseModel):
    """One file; ask for its download address when it is clicked."""

    id: UUID
    name: str
    bytes: int


class DownloadOut(BaseModel):
    """An address that works for minutes."""

    url: str


# A file name, not a path; no control characters.
FileName = Annotated[str, Field(min_length=3, max_length=200, pattern=r"^[^/\\\x00-\x1f]+$")]


class AttachmentUploadIn(BaseModel):
    """The file an admin is about to upload."""

    name: FileName
    size: int = Field(ge=1)


class AttachmentUploadOut(BaseModel):
    """Where to ``PUT`` the file, and with which headers."""

    key: str
    url: str
    headers: dict[str, str]
    expires_at: datetime


class AttachmentIn(BaseModel):
    """A finished upload."""

    name: FileName
    key: str = Field(max_length=300)


async def _list(session: AsyncSession, lesson_id: UUID) -> list[AttachmentOut]:
    """The lesson's files, oldest first."""
    rows = await session.scalars(
        select(LessonAttachment)
        .where(
            LessonAttachment.tenant_id == current_tenant(),
            LessonAttachment.lesson_id == lesson_id,
        )
        .order_by(LessonAttachment.id)
    )
    return [AttachmentOut(id=row.id, name=row.name, bytes=row.bytes) for row in rows]


async def _get(session: AsyncSession, attachment_id: UUID) -> LessonAttachment:
    """One file of the current tenant."""
    row = await session.scalar(
        select(LessonAttachment).where(
            LessonAttachment.tenant_id == current_tenant(), LessonAttachment.id == attachment_id
        )
    )
    if row is None:
        raise NotFoundError("File not found.")
    return row


@router.get("/lessons/{lesson_id}/attachments", tags=["lessons"])
async def lesson_attachments(
    lesson_id: UUID, user: CurrentUser, session: ReadSession
) -> list[AttachmentOut]:
    """Files of a lesson the student may watch."""
    await lessons.get_watchable(session, lesson_id, user_id=user.user_id, role=user.role)
    return await _list(session, lesson_id)


@router.get("/attachments/{attachment_id}/download", tags=["lessons"])
async def download_attachment(
    attachment_id: UUID,
    user: CurrentUser,
    session: ReadSession,
    storage: Storage,
    settings: AppSettings,
) -> DownloadOut:
    """A short-lived download address, for students who may watch the lesson."""
    row = await _get(session, attachment_id)
    await lessons.get_watchable(session, row.lesson_id, user_id=user.user_id, role=user.role)
    return DownloadOut(url=media.attachment_url(storage, settings, row.key, row.name))


@router.post("/admin/lessons/{lesson_id}/attachments/upload", tags=["admin"])
async def admin_start_attachment(
    lesson_id: UUID,
    body: AttachmentUploadIn,
    _: AdminUser,
    session: ReadSession,
    storage: Storage,
    settings: AppSettings,
) -> AttachmentUploadOut:
    """A signed upload address for one file."""
    lesson = await lessons.get_lesson(session, lesson_id)
    ticket = media.create_attachment_upload(
        storage,
        settings,
        prefix=media.lesson_prefix(lesson.tenant_id, lesson.id),
        name=body.name,
        size=body.size,
    )
    return AttachmentUploadOut(
        key=ticket.key, url=ticket.url, headers=ticket.headers, expires_at=ticket.expires_at
    )


@router.post(
    "/admin/lessons/{lesson_id}/attachments", tags=["admin"], status_code=status.HTTP_201_CREATED
)
async def admin_add_attachment(
    lesson_id: UUID,
    body: AttachmentIn,
    admin: AdminUser,
    request: Request,
    session: WriteSession,
    storage: Storage,
    settings: AppSettings,
) -> list[AttachmentOut]:
    """Attach a finished upload; audited."""
    lesson = await lessons.get_lesson(session, lesson_id)
    count = await session.scalar(
        select(func.count(LessonAttachment.id)).where(LessonAttachment.lesson_id == lesson.id)
    )
    if (count or 0) >= MAX_PER_LESSON:
        raise ConflictError("This lesson has too many files.", reason="too_many_attachments")
    size = await media.verify_attachment_upload(
        storage,
        settings,
        prefix=media.lesson_prefix(lesson.tenant_id, lesson.id),
        key=body.key,
    )
    session.add(
        LessonAttachment(
            tenant_id=lesson.tenant_id,
            lesson_id=lesson.id,
            name=body.name,
            key=body.key,
            bytes=size,
        )
    )
    await session.flush()
    await audit(
        session,
        request,
        admin,
        action="lesson.attach",
        target_type="lesson",
        target_id=lesson.id,
        after={"name": body.name},
    )
    return await _list(session, lesson_id)


@router.delete("/admin/attachments/{attachment_id}", tags=["admin"])
async def admin_delete_attachment(
    attachment_id: UUID,
    admin: AdminUser,
    request: Request,
    session: WriteSession,
    storage: Storage,
) -> list[AttachmentOut]:
    """Remove a file from its lesson and from storage; audited."""
    row = await _get(session, attachment_id)
    await session.delete(row)
    await session.flush()
    await audit(
        session,
        request,
        admin,
        action="lesson.detach",
        target_type="lesson",
        target_id=row.lesson_id,
        before={"name": row.name},
    )
    await storage.delete(row.key)
    return await _list(session, row.lesson_id)
