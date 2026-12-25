"""Certificates of completion (#425): the admin's list, the student's page, the public check."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.modules.admin.service import record as audit
from edurima.modules.auth.deps import AppSettings, CurrentUser, Principal, require_role
from edurima.modules.certificates import service
from edurima.modules.certificates.codes import show
from edurima.modules.certificates.models import Certificate

router = APIRouter(tags=["certificates"])
AdminUser = Annotated[Principal, Depends(require_role("admin"))]


class CertificateCheckOut(BaseModel):
    """What strangers learn from a code, and nothing else about the student."""

    code: str
    # Short ("Omar A.") for somebody who was under 18.
    name: str
    course_title_en: str
    course_title_ar: str
    issued_at: datetime
    valid: bool


class CertificateOut(BaseModel):
    """A certificate for its owner, with the full name."""

    id: UUID
    code: str
    name: str
    course_title_en: str
    course_title_ar: str
    issued_at: datetime


class CandidateOut(BaseModel):
    """A student with what they did, for the admin who decides."""

    user_id: UUID
    name: str
    login: str
    attended: int
    held: int
    lessons_done: int
    lessons: int
    exercises_solved: int
    exercises: int
    # False: they left the course since.
    member: bool
    certificate: CertificateOut | None


class CertificateListOut(BaseModel):
    """The certificates page of a group or a recorded course."""

    course_title_en: str
    course_title_ar: str
    students: list[CandidateOut]


class CertificateIssueIn(BaseModel):
    """Who gets a certificate for which group or recorded course (one of the two ids)."""

    cohort_id: UUID | None = None
    course_id: UUID | None = None
    user_ids: list[UUID] = Field(min_length=1, max_length=200)


def _out(row: Certificate) -> CertificateOut:
    """The owner's view."""
    return CertificateOut(
        id=row.id,
        code=show(row.code),
        name=row.student_name,
        course_title_en=row.course_title_en,
        course_title_ar=row.course_title_ar,
        issued_at=row.issued_at,
    )


async def _list(
    session: ReadSession | WriteSession, settings: AppSettings, item: service.Item
) -> CertificateListOut:
    """The admin's page."""
    return CertificateListOut(
        course_title_en=item.course.title_en,
        course_title_ar=item.course.title_ar,
        students=[
            CandidateOut(
                user_id=c.user_id,
                name=c.name,
                login=c.login,
                attended=c.attended,
                held=c.held,
                lessons_done=c.lessons_done,
                lessons=c.lessons,
                exercises_solved=c.exercises_solved,
                exercises=c.exercises,
                member=c.member,
                certificate=_out(c.certificate) if c.certificate else None,
            )
            for c in await service.candidates(session, settings, item)
        ],
    )


# --- Everybody ----------------------------------------------------------------------------
@router.get("/certificates/{code}")
async def check_certificate(
    code: Annotated[str, Field(max_length=40)], session: ReadSession, response: Response
) -> CertificateCheckOut:
    """Whether a certificate is real; no login. An unknown code is a 404."""
    row = await service.check(session, code)
    # Search engines and shared caches keep no names.
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Robots-Tag"] = "noindex"
    return CertificateCheckOut(
        code=show(row.code),
        name=row.public_name,
        course_title_en=row.course_title_en,
        course_title_ar=row.course_title_ar,
        issued_at=row.issued_at,
        valid=row.withdrawn_at is None,
    )


# --- The student --------------------------------------------------------------------------
@router.get("/me/certificates")
async def my_certificates(user: CurrentUser, session: ReadSession) -> list[CertificateOut]:
    """The caller's valid certificates, newest first."""
    return [_out(row) for row in await service.list_mine(session, user.user_id)]


@router.get("/me/certificates/{certificate_id}")
async def my_certificate(
    certificate_id: UUID, user: CurrentUser, session: ReadSession
) -> CertificateOut:
    """One certificate to print: the owner's, their child's, or any for an admin."""
    return _out(
        await service.get_to_print(session, certificate_id, user_id=user.user_id, role=user.role)
    )


# --- Admin --------------------------------------------------------------------------------
@router.get("/admin/certificates", tags=["admin"])
async def admin_certificates(
    _: AdminUser,
    session: ReadSession,
    settings: AppSettings,
    cohort_id: UUID | None = None,
    course_id: UUID | None = None,
) -> CertificateListOut:
    """The students of a group or a recorded course, what they did, and who has a certificate."""
    item = await service.find_item(session, cohort_id=cohort_id, course_id=course_id)
    return await _list(session, settings, item)


@router.post("/admin/certificates", tags=["admin"])
async def admin_issue_certificates(
    body: CertificateIssueIn,
    admin: AdminUser,
    request: Request,
    session: WriteSession,
    settings: AppSettings,
) -> CertificateListOut:
    """Issue to these students; those who already have one are skipped. Audited per student."""
    item = await service.find_item(session, cohort_id=body.cohort_id, course_id=body.course_id)
    for row in await service.issue(session, item, set(body.user_ids)):
        await audit(
            session,
            request,
            admin,
            action="certificate.issue",
            target_type="user",
            target_id=row.user_id,
            after={"course": row.course_title_en, "code": show(row.code)},
        )
    return await _list(session, settings, item)


@router.post("/admin/certificates/{certificate_id}/withdraw", tags=["admin"], status_code=204)
async def admin_withdraw_certificate(
    certificate_id: UUID, admin: AdminUser, request: Request, session: WriteSession
) -> None:
    """Withdraw one; its check page says so from now on. Audited."""
    row, done = await service.withdraw(session, certificate_id)
    if done:
        await audit(
            session,
            request,
            admin,
            action="certificate.withdraw",
            target_type="user",
            target_id=row.user_id,
            before={"course": row.course_title_en, "code": show(row.code)},
        )
