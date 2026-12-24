"""Projects with organisations in the admin panel (#385): stage, dates, notes and files.

Writing a curriculum takes months and several versions. This keeps where each one
stands in one place. Admin only: the organisation sees nothing of it. Every
change is audited; the notes stay out of the log, which is kept for good.
"""

from collections import defaultdict
from datetime import date, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.core.errors import ConflictError, NotFoundError
from edurima.core.storage import Storage
from edurima.core.tenancy import current_tenant
from edurima.modules.admin.service import changed, snapshot
from edurima.modules.admin.service import record as audit
from edurima.modules.auth.deps import AppSettings, Principal, require_role
from edurima.modules.media import service as media
from edurima.modules.organisations.agreements import get_organisation
from edurima.modules.organisations.dates import today
from edurima.modules.organisations.models import Organisation, Project, ProjectFile, Stage

router = APIRouter(prefix="/admin", tags=["admin"])
AdminUser = Annotated[Principal, Depends(require_role("admin"))]

MAX_FILES = 50
# Nothing left to do in these stages, so a passed date is no problem.
CLOSED = ("delivered", "stopped")
LOGGED = ("title", "stage", "starts_on", "due_on")
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
# A file name, not a path; no control characters.
FileName = Annotated[str, Field(min_length=3, max_length=200, pattern=r"^[^/\\\x00-\x1f]+$")]


class ProjectIn(BaseModel):
    """The whole form."""

    title: Title
    stage: Stage = "planning"
    starts_on: date | None = None
    due_on: date | None = None
    notes: str = Field(default="", max_length=10_000)

    @model_validator(mode="after")
    def _in_order(self) -> "ProjectIn":
        """It can't be due before it starts."""
        if self.starts_on and self.due_on and self.due_on < self.starts_on:
            raise ValueError("The due date is before the start.")
        return self


class ProjectFileOut(BaseModel):
    """One file; ask for its download address when it is clicked."""

    id: UUID
    name: str
    bytes: int
    created_at: datetime


class ProjectOut(ProjectIn):
    """A project with its files, newest file first."""

    id: UUID
    organisation_id: UUID
    organisation_name: str
    # Past its date and not finished.
    late: bool
    updated_at: datetime
    files: list[ProjectFileOut]


class ProjectUploadIn(BaseModel):
    """The file an admin is about to upload."""

    name: FileName
    size: int = Field(ge=1)


class ProjectUploadOut(BaseModel):
    """Where to ``PUT`` the file, and with which headers."""

    key: str
    url: str
    headers: dict[str, str]
    expires_at: datetime


class ProjectFileIn(BaseModel):
    """A finished upload."""

    name: FileName
    key: str = Field(max_length=300)


class ProjectDownloadOut(BaseModel):
    """An address that works for minutes."""

    url: str


async def _out(
    session: AsyncSession, *, organisation_id: UUID | None = None, project_id: UUID | None = None
) -> list[ProjectOut]:
    """Projects with their files: open ones first, then by due date."""
    tenant = current_tenant()
    query = (
        select(Project, Organisation.name)
        .join(Organisation, Organisation.id == Project.organisation_id)
        .where(Project.tenant_id == tenant)
        .order_by(Project.stage.in_(CLOSED), Project.due_on.nulls_last(), Project.id.desc())
    )
    if organisation_id is not None:
        query = query.where(Project.organisation_id == organisation_id)
    if project_id is not None:
        query = query.where(Project.id == project_id)
    # An admin follows tens of projects, not thousands.
    rows = (await session.execute(query.limit(200))).all()
    files: dict[UUID, list[ProjectFileOut]] = defaultdict(list)
    for f in await session.scalars(
        select(ProjectFile)
        .where(ProjectFile.tenant_id == tenant, ProjectFile.project_id.in_([p.id for p, _ in rows]))
        .order_by(ProjectFile.id.desc())
    ):
        files[f.project_id].append(ProjectFileOut.model_validate(f, from_attributes=True))
    day = today()
    return [
        ProjectOut(
            id=p.id,
            organisation_id=p.organisation_id,
            organisation_name=name,
            title=p.title,
            stage=p.stage,
            starts_on=p.starts_on,
            due_on=p.due_on,
            notes=p.notes,
            late=p.due_on is not None and p.due_on < day and p.stage not in CLOSED,
            updated_at=p.updated_at,
            files=files[p.id],
        )
        for p, name in rows
    ]


async def _get(session: AsyncSession, project_id: UUID) -> Project:
    """One project, locked for a change."""
    found = await session.scalar(
        select(Project)
        .where(Project.tenant_id == current_tenant(), Project.id == project_id)
        .with_for_update()
    )
    if found is None:
        raise NotFoundError("Project not found.")
    return found


async def _get_file(session: AsyncSession, file_id: UUID) -> ProjectFile:
    """One file of the current tenant."""
    found = await session.scalar(
        select(ProjectFile).where(
            ProjectFile.tenant_id == current_tenant(), ProjectFile.id == file_id
        )
    )
    if found is None:
        raise NotFoundError("File not found.")
    return found


# --- Projects -------------------------------------------------------------------------------------
@router.get("/projects")
async def admin_projects(
    _: AdminUser, session: ReadSession, organisation_id: UUID | None = None
) -> list[ProjectOut]:
    """Every project, or those of one organisation."""
    return await _out(session, organisation_id=organisation_id)


@router.post("/organisations/{organisation_id}/projects", status_code=status.HTTP_201_CREATED)
async def admin_add_project(
    organisation_id: UUID,
    body: ProjectIn,
    user: AdminUser,
    request: Request,
    session: WriteSession,
) -> ProjectOut:
    """Start following a project; audited."""
    organisation = await get_organisation(session, organisation_id)
    row = Project(tenant_id=current_tenant(), organisation_id=organisation.id, **body.model_dump())
    session.add(row)
    await session.flush()
    await audit(
        session,
        request,
        user,
        action="project.create",
        target_type="project",
        target_id=row.id,
        after={"organisation": organisation.name, **snapshot(row, LOGGED)},
    )
    return (await _out(session, project_id=row.id))[0]


@router.put("/projects/{project_id}")
async def admin_save_project(
    project_id: UUID, body: ProjectIn, user: AdminUser, request: Request, session: WriteSession
) -> ProjectOut:
    """Change the stage, dates, title or notes; audited."""
    row = await _get(session, project_id)
    old, old_notes = snapshot(row, LOGGED), row.notes
    for name, value in body.model_dump().items():
        setattr(row, name, value)
    await session.flush()
    before, after = changed(old, snapshot(row, LOGGED))
    if row.notes != old_notes:
        after["notes"] = "changed"
    if after:
        await audit(
            session,
            request,
            user,
            action="project.update",
            target_type="project",
            target_id=row.id,
            before=before,
            after=after,
        )
    await session.refresh(row)
    return (await _out(session, project_id=row.id))[0]


# --- Files ----------------------------------------------------------------------------------------
@router.post("/projects/{project_id}/files/upload")
async def admin_start_project_file(
    project_id: UUID,
    body: ProjectUploadIn,
    _: AdminUser,
    session: WriteSession,
    storage: Storage,
    settings: AppSettings,
) -> ProjectUploadOut:
    """A signed upload address for one file."""
    row = await _get(session, project_id)
    ticket = media.create_attachment_upload(
        storage,
        settings,
        prefix=media.project_prefix(row.tenant_id, row.id),
        name=body.name,
        size=body.size,
    )
    return ProjectUploadOut(
        key=ticket.key, url=ticket.url, headers=ticket.headers, expires_at=ticket.expires_at
    )


@router.post("/projects/{project_id}/files", status_code=status.HTTP_201_CREATED)
async def admin_add_project_file(
    project_id: UUID,
    body: ProjectFileIn,
    user: AdminUser,
    request: Request,
    session: WriteSession,
    storage: Storage,
    settings: AppSettings,
) -> ProjectOut:
    """Keep a finished upload; audited."""
    # The project is locked, so two uploads can't pass the limit together.
    row = await _get(session, project_id)
    kept = await session.scalars(select(ProjectFile.key).where(ProjectFile.project_id == row.id))
    keys = set(kept)
    if len(keys) >= MAX_FILES:
        raise ConflictError("This project has too many files.", reason="too_many_attachments")
    if body.key in keys:
        raise ConflictError("This file is already here.", reason="file_exists")
    size = await media.verify_attachment_upload(
        storage, settings, prefix=media.project_prefix(row.tenant_id, row.id), key=body.key
    )
    session.add(
        ProjectFile(
            tenant_id=row.tenant_id, project_id=row.id, name=body.name, key=body.key, bytes=size
        )
    )
    await session.flush()
    await audit(
        session,
        request,
        user,
        action="project.attach",
        target_type="project",
        target_id=row.id,
        after={"name": body.name},
    )
    return (await _out(session, project_id=row.id))[0]


@router.get("/project-files/{file_id}/download")
async def admin_download_project_file(
    file_id: UUID, _: AdminUser, session: ReadSession, storage: Storage, settings: AppSettings
) -> ProjectDownloadOut:
    """A short-lived download address."""
    row = await _get_file(session, file_id)
    return ProjectDownloadOut(url=media.attachment_url(storage, settings, row.key, row.name))


@router.delete("/project-files/{file_id}")
async def admin_delete_project_file(
    file_id: UUID, user: AdminUser, request: Request, session: WriteSession, storage: Storage
) -> ProjectOut:
    """Remove a file from the project and from storage; audited."""
    row = await _get_file(session, file_id)
    await session.delete(row)
    await session.flush()
    await audit(
        session,
        request,
        user,
        action="project.detach",
        target_type="project",
        target_id=row.project_id,
        before={"name": row.name},
    )
    await storage.delete(row.key)
    return (await _out(session, project_id=row.project_id))[0]
