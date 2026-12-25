"""Files of live lectures (#424): slides, code and manifests.

Students of the group download them before and after the lecture. An admin or
an instructor of the group adds and removes them. The checks are those of
lesson files (#15): the same types and size limit, stored under a generated
name and always served as a download.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.core.errors import ConflictError, NotFoundError
from edurima.core.storage import Storage
from edurima.core.tenancy import current_tenant
from edurima.modules.admin.service import record as audit
from edurima.modules.auth.deps import AppSettings, CurrentUser
from edurima.modules.cohorts import live
from edurima.modules.cohorts.access import ensure_access, ensure_teaches
from edurima.modules.cohorts.models import SessionFile
from edurima.modules.media import service as media

router = APIRouter(tags=["live sessions"])
MAX_PER_LECTURE = 20


class SessionFileOut(BaseModel):
    """One file; ask for its download address when it is clicked."""

    id: UUID
    name: str
    bytes: int


class SessionFileDownloadOut(BaseModel):
    """An address that works for minutes."""

    url: str


# A file name, not a path; no control characters.
SessionFileName = Annotated[str, Field(min_length=3, max_length=200, pattern=r"^[^/\\\x00-\x1f]+$")]


class SessionFileUploadIn(BaseModel):
    """The file someone is about to upload."""

    name: SessionFileName
    size: int = Field(ge=1)


class SessionFileUploadOut(BaseModel):
    """Where to ``PUT`` the file, and with which headers."""

    key: str
    url: str
    headers: dict[str, str]
    expires_at: datetime


class SessionFileIn(BaseModel):
    """A finished upload."""

    name: SessionFileName
    key: str = Field(max_length=300)


async def files_of(
    session: AsyncSession, session_ids: Sequence[UUID]
) -> dict[UUID, list[SessionFileOut]]:
    """The files of many lectures in one query, oldest first (the caller checked access)."""
    rows = await session.scalars(
        select(SessionFile)
        .where(SessionFile.tenant_id == current_tenant(), SessionFile.session_id.in_(session_ids))
        .order_by(SessionFile.id)
    )
    out: dict[UUID, list[SessionFileOut]] = {}
    for row in rows:
        file = SessionFileOut(id=row.id, name=row.name, bytes=row.bytes)
        out.setdefault(row.session_id, []).append(file)
    return out


async def _list(session: AsyncSession, session_id: UUID) -> list[SessionFileOut]:
    """One lecture's files."""
    return (await files_of(session, [session_id])).get(session_id, [])


async def _get(session: AsyncSession, file_id: UUID) -> SessionFile:
    """One file of the current tenant."""
    row = await session.scalar(
        select(SessionFile).where(
            SessionFile.tenant_id == current_tenant(), SessionFile.id == file_id
        )
    )
    if row is None:
        raise NotFoundError("File not found.")
    return row


@router.get("/sessions/{session_id}/files")
async def session_files(
    session_id: UUID, user: CurrentUser, session: ReadSession
) -> list[SessionFileOut]:
    """Files of a lecture, for the group's students and staff."""
    lecture = await live.get_session(session, session_id)
    await ensure_access(session, user, lecture.cohort_id)
    return await _list(session, session_id)


@router.get("/session-files/{file_id}/download")
async def download_session_file(
    file_id: UUID,
    user: CurrentUser,
    session: ReadSession,
    storage: Storage,
    settings: AppSettings,
) -> SessionFileDownloadOut:
    """A short-lived download address, for the group's students and staff."""
    row = await _get(session, file_id)
    lecture = await live.get_session(session, row.session_id)
    await ensure_access(session, user, lecture.cohort_id)
    return SessionFileDownloadOut(url=media.attachment_url(storage, settings, row.key, row.name))


@router.post("/sessions/{session_id}/files/upload")
async def start_session_file(
    session_id: UUID,
    body: SessionFileUploadIn,
    user: CurrentUser,
    session: ReadSession,
    storage: Storage,
    settings: AppSettings,
) -> SessionFileUploadOut:
    """A signed upload address for one file (staff of the group only)."""
    lecture = await live.get_session(session, session_id)
    await ensure_teaches(session, user, lecture.cohort_id)
    ticket = media.create_attachment_upload(
        storage,
        settings,
        prefix=media.lecture_prefix(lecture.tenant_id, lecture.id),
        name=body.name,
        size=body.size,
    )
    return SessionFileUploadOut(
        key=ticket.key, url=ticket.url, headers=ticket.headers, expires_at=ticket.expires_at
    )


@router.post("/sessions/{session_id}/files", status_code=status.HTTP_201_CREATED)
async def add_session_file(
    session_id: UUID,
    body: SessionFileIn,
    user: CurrentUser,
    request: Request,
    session: WriteSession,
    storage: Storage,
    settings: AppSettings,
) -> list[SessionFileOut]:
    """Attach a finished upload (staff of the group only); audited."""
    lecture = await live.get_session(session, session_id)
    await ensure_teaches(session, user, lecture.cohort_id)
    count = await session.scalar(
        select(func.count(SessionFile.id)).where(SessionFile.session_id == lecture.id)
    )
    if (count or 0) >= MAX_PER_LECTURE:
        raise ConflictError("This lecture has too many files.", reason="too_many_attachments")
    size = await media.verify_attachment_upload(
        storage,
        settings,
        prefix=media.lecture_prefix(lecture.tenant_id, lecture.id),
        key=body.key,
    )
    session.add(
        SessionFile(
            tenant_id=lecture.tenant_id,
            session_id=lecture.id,
            name=body.name,
            key=body.key,
            bytes=size,
        )
    )
    await session.flush()
    await audit(
        session,
        request,
        user,
        action="session.attach",
        target_type="session",
        target_id=lecture.id,
        after={"name": body.name},
    )
    return await _list(session, session_id)


@router.delete("/session-files/{file_id}")
async def delete_session_file(
    file_id: UUID,
    user: CurrentUser,
    request: Request,
    session: WriteSession,
    storage: Storage,
) -> list[SessionFileOut]:
    """Remove a file from its lecture and from storage (staff of the group only); audited."""
    row = await _get(session, file_id)
    lecture = await live.get_session(session, row.session_id)
    await ensure_teaches(session, user, lecture.cohort_id)
    await session.delete(row)
    await session.flush()
    await audit(
        session,
        request,
        user,
        action="session.detach",
        target_type="session",
        target_id=lecture.id,
        before={"name": row.name},
    )
    await storage.delete(row.key)
    return await _list(session, lecture.id)
